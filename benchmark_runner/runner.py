"""
benchmark_runner/runner.py
BDA en la Nube 2026 — IT2iD | Universidad Politécnica de Chiapas

Ejecuta Q1 y Q2 (y variantes de memoria) contra MongoDB y PostgreSQL con
concurrencia configurable (1 / 10 / 50 clientes), mide latencias P50/P95/P99,
telemetría de cgroups v2 / Prometheus (throttling, RSS, working set, CPU usada),
volcado a disco (disk_spill), eventos OOM y huella M3.

Guarda:
  - entregables/ESQUEMA_CSV/resultados.csv  (esquema exacto del playbook, 14 columnas)
  - entregables/ESQUEMA_CSV/resultados_m3.csv (métricas extendidas + M3)
  - entregables/series/<run_id>.json         (serie por segundo para Curva RSS)
"""

import argparse
import csv
import json
import subprocess
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
from pymongo import MongoClient

# ─────────────────────────────────────────
# Conexiones y rutas
# ─────────────────────────────────────────
MONGO_URI = "mongodb://localhost:27017"
MONGO_DB = "benchmark"
MONGO_COL = "orders"

PG_DSN = "host=localhost port=5432 dbname=benchmark user=bench password=bench1234"
PROM_URL = "http://localhost:9090"

ROOT_DIR = Path(__file__).parent.parent
QUERIES_DIR = ROOT_DIR / "queries"
ENTREGABLES_DIR = ROOT_DIR / "entregables"
CSV_DIR = ENTREGABLES_DIR / "ESQUEMA_CSV"
SERIES_DIR = ENTREGABLES_DIR / "series"
CSV_DIR.mkdir(parents=True, exist_ok=True)
SERIES_DIR.mkdir(parents=True, exist_ok=True)

CSV_FILE = CSV_DIR / "resultados.csv"
M3_CSV_FILE = CSV_DIR / "resultados_m3.csv"

CSV_HEADERS = [
    "timestamp_epoch", "engine", "profile", "query_id",
    "concurrency", "run_number",
    "throughput_qps", "latency_p50_ms", "latency_p95_ms", "latency_p99_ms",
    "cpu_throttled_seconds", "max_rss_mb", "disk_spill", "status",
]

M3_HEADERS = CSV_HEADERS + [
    "cpu_used_seconds", "cpu_ms_per_1k_docs", "max_working_set_mb",
    "docs_per_query", "queries_ok", "queries_err", "oom_kill_events",
]


# ─────────────────────────────────────────
# Telemetría cgroups v2 + Prometheus + Motor
# ─────────────────────────────────────────
def read_cgroup_stats(container_name: str) -> dict:
    """Lee cpu.stat (usage_usec, throttled_usec) y memory.events (oom_kill) del contenedor."""
    stats = {"usage_usec": None, "throttled_usec": None, "oom_kill": 0}
    try:
        cmd = [
            "docker", "exec", container_name, "sh", "-c",
            "cat /sys/fs/cgroup/cpu.stat; echo '---'; cat /sys/fs/cgroup/memory.events"
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if res.returncode != 0:
            return stats
        for line in res.stdout.splitlines():
            parts = line.strip().split()
            if len(parts) == 2 and parts[1].isdigit():
                k, v = parts[0], int(parts[1])
                if k in stats:
                    stats[k] = v
    except Exception:
        pass
    return stats


def query_prom_range(metric: str, container_name: str, start_ts: float, end_ts: float) -> list:
    """Consulta una serie temporal por segundo desde Prometheus."""
    promql = f'{metric}{{name="{container_name}"}}'
    params = urllib.parse.urlencode({
        "query": promql,
        "start": f"{start_ts:.3f}",
        "end": f"{end_ts:.3f}",
        "step": "1s",
    })
    url = f"{PROM_URL}/api/v1/query_range?{params}"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = data.get("data", {}).get("result", [])
        if not results:
            return []
        return [(float(ts), float(val)) for ts, val in results[0].get("values", [])]
    except Exception:
        return []


def get_pg_temp_stats() -> tuple[int, int]:
    """Obtiene (temp_files, temp_bytes) acumulados en pg_stat_database."""
    try:
        conn = psycopg2.connect(PG_DSN, connect_timeout=5)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COALESCE(temp_files, 0), COALESCE(temp_bytes, 0) "
                "FROM pg_stat_database WHERE datname = 'benchmark';"
            )
            row = cur.fetchone()
        conn.close()
        return (int(row[0]), int(row[1])) if row else (0, 0)
    except Exception:
        return (0, 0)


def get_mongo_spill_counters() -> tuple[int, int]:
    """Obtiene contadores de volcado a disco de MongoDB (sort y group)."""
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
        ss = client["admin"].command("serverStatus")
        client.close()
        op = ss.get("metrics", {}).get("operator", {})
        sort_spills = int(op.get("sort", {}).get("spillToDisk", 0))
        group_spills = int(op.get("group", {}).get("spills", 0))
        return (sort_spills, group_spills)
    except Exception:
        return (0, 0)


def check_pg_logs_for_spill(container_name: str, since_ts: float) -> bool:
    """Respaldo: busca líneas de archivos temporales en los logs de PostgreSQL."""
    try:
        since_iso = datetime.fromtimestamp(since_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        res = subprocess.run(
            ["docker", "logs", "--since", since_iso, container_name],
            capture_output=True, text=True, timeout=10
        )
        combined = res.stdout + "\n" + res.stderr
        return "temporary file:" in combined or "pgsql_tmp" in combined
    except Exception:
        return False


def estimate_docs_per_query(engine: str, query_base: str) -> int:
    """Documentos examinados por consulta (500k en Q1; filtrados por timestamp en Q2)."""
    if query_base == "q1":
        return 500_000
    try:
        if engine == "mongo":
            client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
            cnt = client[MONGO_DB][MONGO_COL].count_documents({
                "timestamp": {"$gte": "2026-01-01T00:00:00Z"}
            })
            client.close()
            return int(cnt) if cnt > 0 else 500_000
        else:
            conn = psycopg2.connect(PG_DSN, connect_timeout=5)
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM orders "
                    "WHERE (data->>'timestamp')::timestamptz >= '2026-01-01 00:00:00Z';"
                )
                cnt = cur.fetchone()[0]
            conn.close()
            return int(cnt) if cnt > 0 else 500_000
    except Exception:
        return 500_000


# ─────────────────────────────────────────
# Funciones de query — MongoDB y PostgreSQL
# ─────────────────────────────────────────
def load_pg_sql(filename: str) -> str:
    raw = (QUERIES_DIR / filename).read_text(encoding="utf-8")
    lines = [
        line for line in raw.splitlines()
        if line.strip() and not line.strip().startswith("--")
    ]
    return "\n".join(lines).strip()


MONGO_Q1_PIPELINE = json.loads((QUERIES_DIR / "mongo_q1.json").read_text(encoding="utf-8"))
MONGO_Q2_PIPELINE = json.loads((QUERIES_DIR / "mongo_q2.json").read_text(encoding="utf-8"))
PG_Q1_SQL = load_pg_sql("postgres_q1.sql")
PG_Q2_SQL = """
SELECT
    data->>'order_id'                            AS order_id,
    data->'customer'->>'id'                      AS customer_id,
    (data->'payment'->>'final_total')::numeric   AS final_total
FROM orders
WHERE
    data->'payment'->>'status' = 'completed'
    AND (data->>'timestamp')::timestamptz >= '2026-01-01 00:00:00Z'
ORDER BY
    (data->'payment'->>'final_total')::numeric DESC
LIMIT 1000;
""".strip()


def run_mongo_query(pipeline: list, allow_disk: bool) -> float:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000, socketTimeoutMS=310000)
    try:
        col = client[MONGO_DB][MONGO_COL]
        t0 = time.perf_counter()
        list(col.aggregate(pipeline, allowDiskUse=allow_disk, maxTimeMS=300000))
        return (time.perf_counter() - t0) * 1000.0
    finally:
        client.close()


def run_pg_query(sql: str, work_mem: str) -> float:
    conn = psycopg2.connect(PG_DSN, connect_timeout=10)
    try:
        with conn.cursor() as cur:
            cur.execute(f"SET work_mem = '{work_mem}';")
            cur.execute("SET statement_timeout = '300000';")
            t0 = time.perf_counter()
            cur.execute(sql)
            cur.fetchall()
            return (time.perf_counter() - t0) * 1000.0
    finally:
        conn.close()


def make_query_fn(engine: str, query_base: str, allow_disk: bool, work_mem: str):
    if engine == "mongo":
        pipeline = MONGO_Q1_PIPELINE if query_base == "q1" else MONGO_Q2_PIPELINE
        return lambda: run_mongo_query(pipeline, allow_disk=allow_disk)
    else:
        sql = PG_Q1_SQL if query_base == "q1" else PG_Q2_SQL
        return lambda: run_pg_query(sql, work_mem=work_mem)


def worker(query_fn, stop_at: float) -> tuple[list[float], list[str]]:
    """Ejecuta query_fn en lazo cerrado hasta stop_at. Captura errores sin abortar el pool."""
    latencies = []
    errors = []
    while time.time() < stop_at:
        try:
            ms = query_fn()
            if ms > 0 and time.time() <= stop_at + 5.0:
                latencies.append(ms)
            elif ms > 0:
                latencies.append(ms)
        except Exception as exc:
            errors.append(str(exc).replace("\n", " ")[:120])
            time.sleep(0.2)
    return latencies, errors


def percentile(data: list[float], p: float) -> float:
    if not data:
        return 0.0
    sorted_data = sorted(data)
    idx = min(int(len(sorted_data) * p / 100), len(sorted_data) - 1)
    return round(sorted_data[idx], 2)


# ─────────────────────────────────────────
# Main
# ─────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Benchmark Runner — BDA 2026")
    parser.add_argument("--engine", choices=["mongo", "postgres"], required=True)
    parser.add_argument("--profile", choices=["baseline", "medium", "severe"], required=True)
    parser.add_argument("--query", choices=["q1", "q2"], required=True)
    parser.add_argument("--query-label", default=None, help="Etiqueta para query_id en CSV (ej. q1_wm64)")
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--duration", type=int, default=300, help="Segundos de medición")
    parser.add_argument("--run-number", type=int, default=1)
    parser.add_argument("--allow-disk", choices=["true", "false"], default=None)
    parser.add_argument("--work-mem", default=None, help="Ej: 4MB o 64MB")
    parser.add_argument("--skip-csv", action="store_true", help="No escribir en CSV (útil para warmup)")
    args = parser.parse_args()

    query_label = args.query_label or args.query
    allow_disk = (args.allow_disk == "true") if args.allow_disk is not None else (args.query == "q1")
    work_mem = args.work_mem or ("4MB" if args.query == "q2" else "4MB")
    container_name = f"{args.engine}_{args.profile}"
    skip_csv = args.skip_csv or (args.run_number == 0)

    query_fn = make_query_fn(args.engine, args.query, allow_disk=allow_disk, work_mem=work_mem)

    print(f"\n{'='*60}")
    print(f"  engine={args.engine} | profile={args.profile} | query={query_label} "
          f"| concurrency={args.concurrency} | run={args.run_number}")
    print(f"  allowDiskUse={allow_disk} | work_mem={work_mem} | duration={args.duration}s")
    print(f"{'='*60}")

    # Snapshots previos a la medición
    cg_start = read_cgroup_stats(container_name)
    pg_temp_start = get_pg_temp_stats() if (args.engine == "postgres" and not skip_csv) else (0, 0)
    mg_spill_start = get_mongo_spill_counters() if (args.engine == "mongo" and not skip_csv) else (0, 0)
    docs_per_query = estimate_docs_per_query(args.engine, args.query) if not skip_csv else 0

    t_start = time.time()
    stop_at = t_start + args.duration
    all_latencies: list[float] = []
    all_errors: list[str] = []

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(worker, query_fn, stop_at) for _ in range(args.concurrency)]
        for f in as_completed(futures):
            lats, errs = f.result()
            all_latencies.extend(lats)
            all_errors.extend(errs)

    t_end = time.time()

    # Snapshots posteriores a la medición
    cg_end = read_cgroup_stats(container_name)

    if skip_csv:
        print(f"  [warmup] Completado | queries={len(all_latencies)} | errors={len(all_errors)}")
        return

    # Esperar 2s para que Prometheus complete el último scrape de la ventana
    time.sleep(2)

    rss_series = query_prom_range("container_memory_rss", container_name, t_start, t_end)
    ws_series = query_prom_range("container_memory_working_set_bytes", container_name, t_start, t_end)
    thr_series = query_prom_range("container_cpu_cfs_throttled_seconds_total", container_name, t_start, t_end)

    # Cálculo de throttling y CPU usada (preferencia: cgroup directo; respaldo: Prometheus)
    cpu_throttled_s = None
    if cg_start["throttled_usec"] is not None and cg_end["throttled_usec"] is not None:
        cpu_throttled_s = round(max(0, cg_end["throttled_usec"] - cg_start["throttled_usec"]) / 1_000_000.0, 3)
    elif len(thr_series) >= 2:
        cpu_throttled_s = round(max(0.0, thr_series[-1][1] - thr_series[0][1]), 3)

    cpu_used_s = None
    if cg_start["usage_usec"] is not None and cg_end["usage_usec"] is not None:
        cpu_used_s = round(max(0, cg_end["usage_usec"] - cg_start["usage_usec"]) / 1_000_000.0, 3)

    oom_delta = max(0, (cg_end["oom_kill"] or 0) - (cg_start["oom_kill"] or 0))

    max_rss_mb = round(max((v for _, v in rss_series), default=0.0) / (1024 * 1024), 2) if rss_series else ""
    max_ws_mb = round(max((v for _, v in ws_series), default=0.0) / (1024 * 1024), 2) if ws_series else ""

    # Detección de disk_spill
    disk_spill = False
    if args.engine == "postgres":
        pg_temp_end = get_pg_temp_stats()
        if (pg_temp_end[0] - pg_temp_start[0]) > 0 or (pg_temp_end[1] - pg_temp_start[1]) > 0:
            disk_spill = True
        elif check_pg_logs_for_spill(container_name, t_start):
            disk_spill = True
    else:
        mg_spill_end = get_mongo_spill_counters()
        if (mg_spill_end[0] - mg_spill_start[0]) > 0 or (mg_spill_end[1] - mg_spill_start[1]) > 0:
            disk_spill = True

    # Estado de la corrida
    if oom_delta > 0:
        status = "oom"
    elif len(all_latencies) == 0 and len(all_errors) > 0:
        status = f"error: {all_errors[0][:60]}"
    elif disk_spill:
        status = "spill"
    elif len(all_errors) > 0:
        status = f"partial_error ({len(all_errors)} errs)"
    else:
        status = "ok"

    # KPIs de rendimiento y M3
    elapsed = args.duration
    throughput = round(len(all_latencies) / elapsed, 4) if elapsed > 0 else 0.0
    p50 = percentile(all_latencies, 50)
    p95 = percentile(all_latencies, 95)
    p99 = percentile(all_latencies, 99)

    cpu_ms_per_1k = ""
    if cpu_used_s is not None and len(all_latencies) > 0 and docs_per_query > 0:
        total_docs_k = (len(all_latencies) * docs_per_query) / 1000.0
        cpu_ms_per_1k = round((cpu_used_s * 1000.0) / total_docs_k, 4)

    print(f"\n  [+] Completado | ok={len(all_latencies)} err={len(all_errors)} | QPS={throughput} "
          f"| P50={p50}ms | P95={p95}ms | P99={p99}ms")
    print(f"  [+] Telemetría | throttled={cpu_throttled_s}s | max_rss={max_rss_mb}MB "
          f"| max_ws={max_ws_mb}MB | spill={disk_spill} | status={status} | M3={cpu_ms_per_1k} ms/1k")

    ts_epoch = int(datetime.now(timezone.utc).timestamp())
    row = {
        "timestamp_epoch": ts_epoch,
        "engine": args.engine,
        "profile": args.profile,
        "query_id": query_label,
        "concurrency": args.concurrency,
        "run_number": args.run_number,
        "throughput_qps": throughput,
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "latency_p99_ms": p99,
        "cpu_throttled_seconds": cpu_throttled_s if cpu_throttled_s is not None else "",
        "max_rss_mb": max_rss_mb,
        "disk_spill": disk_spill,
        "status": status,
    }

    write_header = not CSV_FILE.exists()
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        if write_header:
            writer.writeheader()
        writer.writerow(row)

    m3_row = dict(row)
    m3_row.update({
        "cpu_used_seconds": cpu_used_s if cpu_used_s is not None else "",
        "cpu_ms_per_1k_docs": cpu_ms_per_1k,
        "max_working_set_mb": max_ws_mb,
        "docs_per_query": docs_per_query,
        "queries_ok": len(all_latencies),
        "queries_err": len(all_errors),
        "oom_kill_events": oom_delta,
    })
    write_m3_header = not M3_CSV_FILE.exists()
    with open(M3_CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=M3_HEADERS)
        if write_m3_header:
            writer.writeheader()
        writer.writerow(m3_row)

    # Guardar serie por segundo para Curva RSS
    run_id = f"{args.engine}_{args.profile}_{query_label}_c{args.concurrency}_r{args.run_number}"
    series_payload = {
        "run_id": run_id,
        "t_start": t_start,
        "t_end": t_end,
        "rss_mb": [[round(ts - t_start, 1), round(v / (1024 * 1024), 2)] for ts, v in rss_series],
        "working_set_mb": [[round(ts - t_start, 1), round(v / (1024 * 1024), 2)] for ts, v in ws_series],
        "errors_sample": all_errors[:5],
    }
    (SERIES_DIR / f"{run_id}.json").write_text(json.dumps(series_payload), encoding="utf-8")
    print(f"  [+] Guardado en: {CSV_FILE} y series/{run_id}.json")


if __name__ == "__main__":
    main()
