"""
generate_report_charts.py
BDA en la Nube 2026 — IT2iD | Universidad Politécnica de Chiapas

Procesa:
  - entregables/ESQUEMA_CSV/resultados.csv
  - entregables/ESQUEMA_CSV/resultados_m3.csv
  - entregables/series/*.json

Genera:
  - entregables/ESQUEMA_CSV/resumen_celdas.csv (medianas y rangos min-max por celda)
  - entregables/graficas/q1_latencia_p99.png
  - entregables/graficas/q2_latencia_p99.png
  - entregables/graficas/throughput_qps_contencion.png
  - entregables/graficas/throttling_vs_qps.png
  - entregables/graficas/curva_rss_tiempo.png
  - entregables/graficas/rss_max_vs_concurrencia.png
  - entregables/graficas/variante_wm64_memoria.png
"""

import csv
import json
import os
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

CSV_PATH = Path("entregables/ESQUEMA_CSV/resultados.csv")
M3_CSV_PATH = Path("entregables/ESQUEMA_CSV/resultados_m3.csv")
SERIES_DIR = Path("entregables/series")
OUT_DIR = Path("entregables/graficas")
RESUMEN_PATH = Path("entregables/ESQUEMA_CSV/resumen_celdas.csv")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def med(vals: list[float]) -> float:
    return round(statistics.median(vals), 4) if vals else 0.0


# 1. Leer resultados_m3.csv (contiene todas las columnas del playbook + M3 + WS)
cells = defaultdict(list)
with open(M3_CSV_PATH, "r", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        key = (row["engine"], row["profile"], row["query_id"], int(row["concurrency"]))
        cells[key].append({
            "qps": float(row["throughput_qps"]),
            "p50": float(row["latency_p50_ms"]),
            "p95": float(row["latency_p95_ms"]),
            "p99": float(row["latency_p99_ms"]),
            "thr": float(row["cpu_throttled_seconds"]) if row["cpu_throttled_seconds"] else 0.0,
            "rss": float(row["max_rss_mb"]) if row["max_rss_mb"] else 0.0,
            "ws": float(row["max_working_set_mb"]) if row["max_working_set_mb"] else 0.0,
            "cpu_1k": float(row["cpu_ms_per_1k_docs"]) if row["cpu_ms_per_1k_docs"] else None,
            "queries_ok": int(row["queries_ok"]),
            "spill": row["disk_spill"] == "True",
            "status": row["status"],
        })

# 2. Consolidar por celda (mediana de 3 repeticiones)
summary = {}
resumen_rows = []
for key in sorted(cells.keys(), key=lambda x: (x[2], x[0], ["baseline", "medium", "severe"].index(x[1]), x[3])):
    recs = cells[key]
    ok_recs = [r for r in recs if r["queries_ok"] > 0]
    p99_ok = [r["p99"] for r in ok_recs]
    cpu_1k_ok = [r["cpu_1k"] for r in ok_recs if r["cpu_1k"] is not None]

    s = {
        "qps": round(med([r["qps"] for r in recs]), 4),
        "p50": round(med([r["p50"] for r in ok_recs]), 2) if ok_recs else None,
        "p95": round(med([r["p95"] for r in ok_recs]), 2) if ok_recs else None,
        "p99": round(med(p99_ok), 2) if p99_ok else None,
        "p99_min": round(min(p99_ok), 2) if p99_ok else None,
        "p99_max": round(max(p99_ok), 2) if p99_ok else None,
        "thr": round(med([r["thr"] for r in recs]), 1),
        "rss": round(med([r["rss"] for r in recs]), 1),
        "ws": round(med([r["ws"] for r in recs]), 1),
        "cpu_1k": round(med(cpu_1k_ok), 2) if cpu_1k_ok else None,
        "spill_count": sum(1 for r in recs if r["spill"]),
        "oom_count": sum(1 for r in recs if r["status"] == "oom"),
        "statuses": ",".join(r["status"] for r in recs),
    }
    summary[key] = s
    resumen_rows.append({
        "engine": key[0], "profile": key[1], "query_id": key[2], "concurrency": key[3],
        **s
    })

with open(RESUMEN_PATH, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(resumen_rows[0].keys()))
    w.writeheader()
    w.writerows(resumen_rows)
print(f"[+] Resumen guardado en {RESUMEN_PATH} ({len(resumen_rows)} celdas)")

concurrencies = [1, 10, 50]
profiles = ["baseline", "medium", "severe"]
profile_labels = {"baseline": "Baseline (4 CPU / 4 GB)", "medium": "Medium (2 CPU / 2 GB)", "severe": "Severe (1 CPU / 1 GB)"}
colors = {
    ("mongo", "baseline"): "#1b9e77",
    ("mongo", "medium"): "#d95f02",
    ("mongo", "severe"): "#e7298a",
    ("postgres", "baseline"): "#1f78b4",
    ("postgres", "medium"): "#7570b3",
    ("postgres", "severe"): "#e31a1c",
}


# ─────────────────────────────────────────────────────────────
# Gráfica 1 y 2: Latencia P99 vs Concurrencia (Q1 y Q2)
# ─────────────────────────────────────────────────────────────
def plot_p99(query_id: str, title: str, out_name: str):
    plt.figure(figsize=(10, 6))
    for engine in ["mongo", "postgres"]:
        for profile in profiles:
            xs, ys = [], []
            for c in concurrencies:
                s = summary.get((engine, profile, query_id, c))
                if s and s["p99"] is not None and s["p99"] > 0:
                    xs.append(c)
                    ys.append(s["p99"])
            if xs:
                lbl = f"{'MongoDB' if engine=='mongo' else 'PostgreSQL'} ({profile.capitalize()})"
                marker = "o" if engine == "mongo" else "s"
                plt.plot(xs, ys, marker=marker, linewidth=2, label=lbl, color=colors[(engine, profile)])
    plt.title(title, fontsize=13, fontweight="bold")
    plt.xlabel("Clientes Concurrentes", fontsize=11)
    plt.ylabel("Latencia P99 (ms) [Escala Logarítmica]", fontsize=11)
    plt.yscale("log")
    plt.xticks(concurrencies)
    plt.grid(True, which="both", linestyle="--", alpha=0.4)
    plt.legend(fontsize=9)
    plt.tight_layout()
    plt.savefig(OUT_DIR / out_name, dpi=300)
    plt.close()


plot_p99("q1", "Q1: Latencia P99 vs Concurrencia (Unwind & Grouping)", "q1_latencia_p99.png")
plot_p99("q2", "Q2: Latencia P99 vs Concurrencia (Top-1000 Sort)", "q2_latencia_p99.png")


# ─────────────────────────────────────────────────────────────
# Gráfica 3: Throughput (QPS) a 50 Clientes vs Nivel de Contención
# ─────────────────────────────────────────────────────────────
fig, axes = plt.subplots(1, 2, figsize=(12, 5))
for ax, qid, qtitle in zip(axes, ["q1", "q2"], ["Q1 (50 Clientes)", "Q2 (50 Clientes)"]):
    idx = [0, 1, 2]
    w = 0.35
    m_qps = [summary[( "mongo", p, qid, 50)]["qps"] for p in profiles]
    p_qps = [summary[("postgres", p, qid, 50)]["qps"] for p in profiles]
    ax.bar([i - w/2 for i in idx], m_qps, width=w, label="MongoDB", color="#1b9e77")
    ax.bar([i + w/2 for i in idx], p_qps, width=w, label="PostgreSQL JSONB", color="#1f78b4")
    ax.set_title(f"Throughput {qtitle}", fontsize=12, fontweight="bold")
    ax.set_xticks(idx)
    ax.set_xticklabels(["Baseline\n(4 CPU)", "Medium\n(2 CPU)", "Severe\n(1 CPU)"])
    ax.set_ylabel("Throughput (QPS)")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend()
plt.tight_layout()
plt.savefig(OUT_DIR / "throughput_qps_contencion.png", dpi=300)
plt.close()


# ─────────────────────────────────────────────────────────────
# Gráfica 4 (Obligatoria Playbook): Throttling de CPU vs QPS
# ─────────────────────────────────────────────────────────────
fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
for ax, qid, qtitle in zip(axes, ["q1", "q2"], ["Q1: Unwind & Grouping", "Q2: Top-1000 Sort"]):
    for engine, marker, color in [("mongo", "o", "#1b9e77"), ("postgres", "s", "#d95f02")]:
        xs, ys = [], []
        for p in profiles:
            for c in concurrencies:
                s = summary[(engine, p, qid, c)]
                if s["qps"] > 0:
                    xs.append(s["thr"])
                    ys.append(s["qps"])
                    if c == 50:
                        ax.annotate(f"{'M' if engine=='mongo' else 'PG'} {p[0].upper()}/50",
                                    (s["thr"], s["qps"]), textcoords="offset points", xytext=(5, 4), fontsize=8)
        ax.scatter(xs, ys, marker=marker, s=60, alpha=0.85,
                   label="MongoDB" if engine == "mongo" else "PostgreSQL JSONB", color=color)
    ax.set_title(f"Throttling de CPU vs Throughput — {qtitle}", fontsize=11, fontweight="bold")
    ax.set_xlabel("CPU Throttled en ventana 300s (s)")
    ax.set_ylabel("Throughput (QPS) [Log]")
    ax.set_yscale("log")
    ax.grid(True, which="both", linestyle="--", alpha=0.4)
    ax.legend()
plt.tight_layout()
plt.savefig(OUT_DIR / "throttling_vs_qps.png", dpi=300)
plt.close()


# ─────────────────────────────────────────────────────────────
# Gráfica 5 (Obligatoria Playbook): Curva RSS en el tiempo (Severe Q1 c=50)
# ─────────────────────────────────────────────────────────────
plt.figure(figsize=(11, 5.5))
for engine, lbl, color in [
    ("mongo", "MongoDB (ok)", "#1b9e77"),
    ("postgres", "PostgreSQL JSONB (oom)", "#d95f02"),
]:
    spath = SERIES_DIR / f"{engine}_severe_q1_c50_r1.json"
    if spath.exists():
        d = json.loads(spath.read_text(encoding="utf-8"))
        pts = d.get("rss_mb", [])
        if pts:
            plt.plot([p[0] for p in pts], [p[1] for p in pts], linewidth=1.8, label=lbl, color=color)
plt.axhline(1024, color="gray", linestyle="--", linewidth=1.2, label="Límite cgroup (1,024 MB)")
plt.title("Curva de Memoria RSS en el Tiempo — Q1, Perfil Severe (1 CPU / 1,024 MB), 50 Clientes", fontsize=12, fontweight="bold")
plt.xlabel("Segundos en ventana de medición (300 s)")
plt.ylabel("Memoria RSS (MB)")
plt.grid(True, linestyle="--", alpha=0.4)
plt.legend()
plt.tight_layout()
plt.savefig(OUT_DIR / "curva_rss_tiempo.png", dpi=300)
plt.close()


# ─────────────────────────────────────────────────────────────
# Gráfica 6: RSS Máximo vs Concurrencia por Perfil y Query
# ─────────────────────────────────────────────────────────────
fig, axes = plt.subplots(2, 3, figsize=(14, 8), sharex=True)
limits_mb = {"baseline": 4096, "medium": 2048, "severe": 1024}
for row_i, qid in enumerate(["q1", "q2"]):
    for col_i, p in enumerate(profiles):
        ax = axes[row_i][col_i]
        for engine, marker, color, lbl in [("mongo", "o", "#1b9e77", "MongoDB"), ("postgres", "s", "#d95f02", "PostgreSQL")]:
            ys = [summary[(engine, p, qid, c)]["rss"] for c in concurrencies]
            ax.plot(concurrencies, ys, marker=marker, linewidth=2, color=color, label=lbl)
        ax.axhline(limits_mb[p], color="gray", linestyle="--", linewidth=1, label="Límite RAM")
        ax.set_title(f"{qid.upper()} — {p.capitalize()}", fontsize=10, fontweight="bold")
        ax.set_xticks(concurrencies)
        ax.grid(True, linestyle="--", alpha=0.4)
        if col_i == 0:
            ax.set_ylabel("RSS Máximo (MB)")
        if row_i == 1:
            ax.set_xlabel("Clientes Concurrentes")
        if row_i == 0 and col_i == 0:
            ax.legend(fontsize=8)
plt.suptitle("Memoria Residente Máxima (RSS) vs Concurrencia", fontsize=13, fontweight="bold")
plt.tight_layout()
plt.savefig(OUT_DIR / "rss_max_vs_concurrencia.png", dpi=300)
plt.close()


# ─────────────────────────────────────────────────────────────
# Gráfica 7: Variante work_mem 4MB vs 64MB (Working Set máximo)
# ─────────────────────────────────────────────────────────────
fig, axes = plt.subplots(1, 3, figsize=(14, 4.5), sharex=True)
for col_i, p in enumerate(profiles):
    ax = axes[col_i]
    ws4 = [summary[("postgres", p, "q1", c)]["ws"] for c in concurrencies]
    ws64 = [summary[("postgres", p, "q1_wm64", c)]["ws"] for c in concurrencies]
    ax.plot(concurrencies, ws4, marker="o", linewidth=2, color="#1f78b4", label="work_mem = 4MB")
    ax.plot(concurrencies, ws64, marker="s", linewidth=2, color="#e31a1c", label="work_mem = 64MB")
    ax.axhline(limits_mb[p], color="gray", linestyle="--", linewidth=1, label="Límite RAM")
    ax.set_title(f"PG Q1 — {p.capitalize()}", fontsize=10, fontweight="bold")
    ax.set_xticks(concurrencies)
    ax.set_xlabel("Clientes Concurrentes")
    if col_i == 0:
        ax.set_ylabel("Working Set Máximo (MB)")
        ax.legend(fontsize=8)
    ax.grid(True, linestyle="--", alpha=0.4)
plt.suptitle("Variante de Memoria en PostgreSQL Q1: work_mem 4MB vs 64MB", fontsize=12, fontweight="bold")
plt.tight_layout()
plt.savefig(OUT_DIR / "variante_wm64_memoria.png", dpi=300)
plt.close()

print("[+] Todas las gráficas generadas en:", OUT_DIR)
