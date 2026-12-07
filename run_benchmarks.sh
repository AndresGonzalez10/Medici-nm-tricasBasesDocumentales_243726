#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# run_benchmarks.sh
# BDA en la Nube 2026 — IT2iD | Universidad Politécnica de Chiapas
#
# Automatiza:
#   - Matriz base: 2 motores × 3 perfiles × 2 queries × 3 concurrencias × 3 reps = 108 runs
#   - Variante de memoria (PG Q1 work_mem=64MB): 3 perfiles × 3 concurrencias × 3 reps = 27 runs
#
# Protocolo exacto del playbook por run:
#   1. Verificar salud del contenedor (reiniciar si cayó por OOM)
#   2. Flush de caché (sync; echo 3 > /proc/sys/vm/drop_caches)
#   3. Warmup 60s (--skip-csv)
#   4. Medición 300s -> runner.py (llena resultados.csv, resultados_m3.csv y series/)
#   5. Cooldown 60s
#
# Uso:
#   bash run_benchmarks.sh                  # Corre base + variantes (135 runs)
#   bash run_benchmarks.sh --resume         # Reanuda saltando runs ya en resultados.csv
#   bash run_benchmarks.sh --phase base     # Solo matriz base (108 runs)
#   bash run_benchmarks.sh --phase variantes # Solo PG Q1 work_mem=64MB (27 runs)
#   bash run_benchmarks.sh --dry-run        # Solo imprime los comandos
# ─────────────────────────────────────────────────────────────

set -uo pipefail

# ── Parámetros exactos del Playbook ──
WARMUP=60
MEASURE=300
COOLDOWN=60
REPS=3

ENGINES=("mongo" "postgres")
PROFILES=("baseline" "medium" "severe")
QUERIES=("q1" "q2")
CONCURRENCIES=(1 10 50)

PYTHON_BIN="/mnt/c/Users/USER/AppData/Local/Python/pythoncore-3.14-64/python.exe"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN=$(command -v python3 || command -v python)
fi

DRY_RUN=false
RESUME=false
PHASE="all"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)  DRY_RUN=true; shift ;;
    --resume)   RESUME=true; shift ;;
    --phase)    PHASE="${2:-all}"; shift 2 ;;
    *)          echo "Opción desconocida: $1"; exit 1 ;;
  esac
done

LOG_DIR="entregables/logs"
CSV_FILE="entregables/ESQUEMA_CSV/resultados.csv"
mkdir -p "$LOG_DIR" "entregables/ESQUEMA_CSV" "entregables/series"

# Si no es --resume ni --dry-run y existe un CSV previo, respaldarlo para iniciar limpio
if ! $RESUME && ! $DRY_RUN && [[ -f "$CSV_FILE" ]]; then
  ts=$(date +%Y%m%d_%H%M%S)
  mv "$CSV_FILE" "entregables/ESQUEMA_CSV/resultados_backup_${ts}.csv"
  echo "[info] CSV previo respaldado en resultados_backup_${ts}.csv"
fi

container_name() {
  local engine=$1 profile=$2
  echo "${engine}_${profile}"
}

is_completed() {
  local engine=$1 profile=$2 qlabel=$3 conc=$4 rep=$5
  if ! $RESUME || [[ ! -f "$CSV_FILE" ]]; then
    return 1
  fi
  "$PYTHON_BIN" -c "
import csv, sys
with open('$CSV_FILE', encoding='utf-8') as f:
    for r in csv.DictReader(f):
        if (r['engine'], r['profile'], r['query_id'], str(r['concurrency']), str(r['run_number'])) == ('$engine', '$profile', '$qlabel', '$conc', '$rep'):
            sys.exit(0)
sys.exit(1)
" 2>/dev/null
}

wait_for_db() {
  local engine=$1 cname=$2 profile=$3
  if $DRY_RUN; then return 0; fi

  local ok=false
  for attempt in $(seq 1 15); do
    if [[ "$engine" == "mongo" ]]; then
      if docker exec "$cname" mongosh --quiet --eval "db.runCommand({ping:1})" >/dev/null 2>&1; then
        ok=true; break
      fi
    else
      if docker exec "$cname" pg_isready -U bench -d benchmark >/dev/null 2>&1; then
        ok=true; break
      fi
    fi
    sleep 2
  done

  if ! $ok; then
    echo "  [health] $cname no responde; reiniciando contenedor..."
    docker compose --profile "$profile" restart "$cname" || docker compose --profile "$profile" up -d "$cname"
    sleep 8
    for attempt in $(seq 1 15); do
      if [[ "$engine" == "mongo" ]]; then
        docker exec "$cname" mongosh --quiet --eval "db.runCommand({ping:1})" >/dev/null 2>&1 && break
      else
        docker exec "$cname" pg_isready -U bench -d benchmark >/dev/null 2>&1 && break
      fi
      sleep 2
    done
  fi
}

flush_cache() {
  local cname=$1
  echo "  [flush] Limpiando caché en $cname..."
  if ! $DRY_RUN; then
    docker exec "$cname" sh -c "sync; echo 3 > /proc/sys/vm/drop_caches" 2>/dev/null || true
  fi
}

run_with_timeout() {
  local secs=$1
  shift
  "$PYTHON_BIN" -c "import subprocess, sys; sys.exit(subprocess.run([sys.executable] + sys.argv[2:], timeout=int(sys.argv[1])).returncode)" "$secs" "$@"
}

run_single() {
  local engine=$1 profile=$2 query=$3 qlabel=$4 conc=$5 rep=$6 work_mem=$7 allow_disk=$8
  local cname
  cname=$(container_name "$engine" "$profile")
  local logfile="$LOG_DIR/${engine}_${profile}_${qlabel}_c${conc}_r${rep}.log"

  if is_completed "$engine" "$profile" "$qlabel" "$conc" "$rep"; then
    echo "  [skip] Ya completado: $engine | $profile | $qlabel | c=$conc | r=$rep"
    return 0
  fi

  echo ""
  echo "─── Run: engine=$engine | profile=$profile | query=$qlabel | c=$conc | r=$rep ───"

  if $DRY_RUN; then
    echo "    [DRY] wait_for_db $cname; flush_cache $cname; warmup ${WARMUP}s; measure ${MEASURE}s; cooldown ${COOLDOWN}s"
    return 0
  fi

  wait_for_db "$engine" "$cname" "$profile"
  flush_cache "$cname"

  echo "  [warmup] ${WARMUP}s..."
  run_with_timeout $((WARMUP + 330)) benchmark_runner/runner.py \
    --engine "$engine" --profile "$profile" --query "$query" --query-label "$qlabel" \
    --concurrency "$conc" --duration "$WARMUP" --run-number 0 \
    --work-mem "$work_mem" --allow-disk "$allow_disk" --skip-csv \
    >> "$logfile" 2>&1 || true

  wait_for_db "$engine" "$cname" "$profile"

  echo "  [medición] ${MEASURE}s..."
  run_with_timeout $((MEASURE + 360)) benchmark_runner/runner.py \
    --engine "$engine" --profile "$profile" --query "$query" --query-label "$qlabel" \
    --concurrency "$conc" --duration "$MEASURE" --run-number "$rep" \
    --work-mem "$work_mem" --allow-disk "$allow_disk" \
    >> "$logfile" 2>&1 || echo "  [warn] runner terminó con código no cero (revisar $logfile)"

  echo "  [cooldown] ${COOLDOWN}s..."
  sleep "$COOLDOWN"
}

echo "═══════════════════════════════════════════════════════"
echo "  BDA en la Nube 2026 — Benchmark Completo (Playbook)"
echo "  Phase: $PHASE | Resume: $RESUME | Dry-run: $DRY_RUN"
echo "  Tiempos: Warmup=${WARMUP}s | Measure=${MEASURE}s | Cooldown=${COOLDOWN}s"
echo "═══════════════════════════════════════════════════════"

for profile in "${PROFILES[@]}"; do
  echo ""
  echo "▶ Levantando perfil: $profile"
  if ! $DRY_RUN; then
    docker compose --profile "$profile" up -d
    sleep 10
  fi

  if [[ "$PHASE" == "all" || "$PHASE" == "base" ]]; then
    for engine in "${ENGINES[@]}"; do
      for query in "${QUERIES[@]}"; do
        for concurrency in "${CONCURRENCIES[@]}"; do
          for rep in $(seq 1 $REPS); do
            allow_disk="false"
            [[ "$query" == "q1" ]] && allow_disk="true"
            run_single "$engine" "$profile" "$query" "$query" "$concurrency" "$rep" "4MB" "$allow_disk"
          done
        done
      done
    done
  fi

  if [[ "$PHASE" == "all" || "$PHASE" == "variantes" ]]; then
    for concurrency in "${CONCURRENCIES[@]}"; do
      for rep in $(seq 1 $REPS); do
        run_single "postgres" "$profile" "q1" "q1_wm64" "$concurrency" "$rep" "64MB" "false"
      done
    done
  fi

  echo ""
  echo "■ Bajando motores del perfil: $profile (monitoreo sigue activo)"
  if ! $DRY_RUN; then
    docker compose --profile "$profile" stop "mongo_${profile}" "postgres_${profile}"
  fi
done

echo ""
echo "═══════════════════════════════════════════════════════"
echo "  BENCHMARK COMPLETADO."
echo "  Resultados en: $CSV_FILE"
echo "═══════════════════════════════════════════════════════"
