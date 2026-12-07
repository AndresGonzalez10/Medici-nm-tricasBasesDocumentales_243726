"""
build_docx.py
Genera entregables/REPORTE/ReporteDeMetricas.243726.docx
Versión completa y detallada con todas las secciones del playbook,
análisis técnico por gráfica, evidencia real de logs y Anexos A y B.
"""

import csv
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

ROOT = Path(__file__).resolve().parent.parent.parent
RESUMEN_CSV = ROOT / "entregables" / "ESQUEMA_CSV" / "resumen_celdas.csv"
GRAFICAS_DIR = ROOT / "entregables" / "graficas"
OUT_DOCX = Path(__file__).resolve().parent / "ReporteDeMetricas.243726.docx"

rows = list(csv.DictReader(open(RESUMEN_CSV, encoding="utf-8")))
by_key = {(r["engine"], r["profile"], r["query_id"], int(r["concurrency"])): r for r in rows}


def set_cell_bg(cell, hex_color: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=55, bottom=55, left=70, right=70):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def add_heading_styled(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        run.font.name = "Calibri"
        run.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    return p


def add_body(doc, text, bold_prefix=None, space_after=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        r0.bold = True
        r0.font.name = "Calibri"
        r0.font.size = Pt(10.5)
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(10.5)
    return p


def add_bullet(doc, bold_prefix, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        r0.bold = True
        r0.font.name = "Calibri"
        r0.font.size = Pt(10.5)
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(10.5)
    return p


def add_code_block(doc, code_text: str):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_bg(cell, "F4F6F9")
    set_cell_margins(cell, top=90, bottom=90, left=130, right=130)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.05
    r = p.add_run(code_text.strip())
    r.font.name = "Consolas"
    r.font.size = Pt(8.2)
    r.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def add_styled_table(doc, headers, data_rows, font_size=8.2):
    tbl = doc.add_table(rows=1 + len(data_rows), cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    hdr_cells = tbl.rows[0].cells
    for i, h in enumerate(headers):
        set_cell_bg(hdr_cells[i], "1B365D")
        set_cell_margins(hdr_cells[i], top=65, bottom=65, left=60, right=60)
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        r.bold = True
        r.font.name = "Calibri"
        r.font.size = Pt(font_size)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for r_idx, row_vals in enumerate(data_rows):
        row_cells = tbl.rows[r_idx + 1].cells
        bg = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row_vals):
            set_cell_bg(row_cells[c_idx], bg)
            set_cell_margins(row_cells[c_idx], top=45, bottom=45, left=55, right=55)
            p = row_cells[c_idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx > 0 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(str(val))
            r.font.name = "Calibri"
            r.font.size = Pt(font_size)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def add_figure(doc, filename: str, caption: str, analysis_text: str, width_in=6.1):
    img_path = GRAFICAS_DIR / filename
    if img_path.exists():
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_after = Pt(3)
        p_img.add_run().add_picture(str(img_path), width=Inches(width_in))
        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(4)
        rc = p_cap.add_run(caption)
        rc.italic = True
        rc.font.name = "Calibri"
        rc.font.size = Pt(9.2)
        rc.font.color.rgb = RGBColor(0x4B, 0x55, 0x63)
        if analysis_text:
            add_body(doc, analysis_text, space_after=8)


def fmt(val, decimals=2, suffix=""):
    if val is None or val == "":
        return "—"
    v = float(val)
    if decimals == 0:
        return f"{v:,.0f}{suffix}"
    return f"{v:,.{decimals}f}{suffix}"


def main():
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.85)
        section.right_margin = Inches(0.85)
        header = section.header.paragraphs[0]
        header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rh = header.add_run("IT2iD | Bases de Datos en la Nube 2026 — Punto de Venta de Cafetería (243726)")
        rh.font.name = "Calibri"
        rh.font.size = Pt(8.5)
        rh.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)

    # ── PORTADA ORIGINAL (intacta, solo fecha actualizada) ──
    for _ in range(3):
        doc.add_paragraph()

    p_uni = doc.add_paragraph()
    p_uni.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_uni = p_uni.add_run("UNIVERSIDAD POLITÉCNICA DE\nCHIAPAS")
    r_uni.bold = True
    r_uni.font.name = "Calibri"
    r_uni.font.size = Pt(22)
    r_uni.font.color.rgb = RGBColor(0x11, 0x18, 0x27)

    doc.add_paragraph()

    for label, value, underline, italic in [
        ("Alumno:", None, False, False),
        (None, "Andres Eduardo Gonzalez Ruiz", False, False),
        (None, "“243726”", True, False),
        ("Materia:", None, False, False),
        (None, "Base de datos en la nube", False, True),
        (None, "7B - ITIeID", True, False),
        (None, "A 06 de diciembre del 2026", False, False),
        (None, "Suchiapa, Chiapas.", True, False),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(12 if label else 14)
        if label:
            r = p.add_run(label)
            r.bold = True
            r.font.size = Pt(14)
        else:
            r = p.add_run(value)
            r.font.size = Pt(13)
            r.bold = value in ("7B - ITIeID", "Suchiapa, Chiapas.")
            r.underline = underline
            r.italic = italic
        r.font.name = "Calibri"

    doc.add_page_break()

    # ── RESUMEN EJECUTIVO ──
    add_heading_styled(doc, "Resumen Ejecutivo", level=1)
    add_body(
        doc,
        "Se compararon MongoDB (WiredTiger) y PostgreSQL (JSONB) sobre un conjunto sintético determinista de 500,000 órdenes "
        "del sistema Punto de Venta de Cafetería (POS), ejecutando dos consultas equivalentes: una agregación analítica sobre un "
        "arreglo embebido de ítems (Q1) y un ordenamiento masivo Top-1000 sin índice en el total (Q2). La matriz se evaluó bajo tres "
        "perfiles de recursos limitados por Docker cgroups v2 (4, 2 y 1 CPU con 4,096, 2,048 y 1,024 MB sin swap) y tres niveles de "
        "concurrencia (1, 10 y 50 clientes), completando 108 corridas base y 27 corridas complementarias para la variante work_mem = 64MB "
        "en PostgreSQL Q1 (135 corridas totales con protocolo de 60 s warmup, 300 s medición y 60 s cooldown)."
    )
    add_body(
        doc,
        "En la agregación Q1, MongoDB superó a PostgreSQL entre 1.9x y 3.4x en throughput con 1 cliente, completó las 27 corridas sin "
        "volcado a disco ni errores OOM (P99 máxima de 180.8 s en Severe/50) y consumió 3.44–7.69 ms de CPU por cada 1,000 documentos. "
        "PostgreSQL volcó a disco en todas las corridas de Q1 que finalizaron (~1.8 GB de bloques temporales por consulta según EXPLAIN) "
        "debido a la sobreestimación de 33 elementos por arreglo en jsonb_array_elements, usó solo 1.89 de 4 núcleos en Baseline/50 "
        "por cuello de botella en E/S y cayó por OOM en Severe/50 (37 eventos oom_kill en una sola ventana). Elevar work_mem a 64 MB "
        "redujo los bloques temporales a la mitad pero multiplicó el consumo por proceso, extendiendo los OOM de 1 a 5 de las 9 celdas."
    )
    add_body(
        doc,
        "En el Top-1000 (Q2), ambos motores terminaron el 100% de las corridas sin volcado a disco ni OOM. PostgreSQL fue superior en "
        "todos los perfiles (2.4x más rápido con 1 cliente: P99 de 268.7 ms frente a 682.4 ms en Baseline) gracias al algoritmo top-N "
        "heapsort (274 kB en RAM). Se concluye que en contenedores con memoria limitada, PostgreSQL requiere dimensionar su RAM en función "
        "de la concurrencia y controlar work_mem, mientras que MongoDB degrada progresivamente en latencia sin perder disponibilidad."
    )

    # ── ÍNDICE DE CONTENIDOS ──
    add_heading_styled(doc, "Índice de Contenidos", level=1)
    for item in [
        "Introducción y Preguntas sobre las Métricas (M1, M2, M3)",
        "1. Especificaciones del Host y del Entorno Docker",
        "2. Método de Medición y Verificación del Baseline",
        "3. Resultados Consolidados",
        "4. Análisis Gráfico",
        "5. Planes de Ejecución",
        "6. Interpretación: Límites de Memoria, Volcado a Disco y Throttling",
        "7. Recomendaciones Técnicas para Despliegues Documentales en la Nube",
        "8. Conclusión Final",
        "Anexo A. Tablas Completas de Resultados (45 Celdas)",
        "Anexo B. Reproducibilidad",
    ]:
        p_idx = doc.add_paragraph(item)
        p_idx.paragraph_format.space_after = Pt(2)
        for r in p_idx.runs:
            r.font.name = "Calibri"
            r.font.size = Pt(10)

    doc.add_page_break()

    # ── INTRODUCCIÓN ──
    add_heading_styled(doc, "Introducción", level=1)
    add_body(
        doc,
        "En plataformas contenerizadas como Kubernetes o Docker en la nube, las bases de datos operan bajo cuotas estrictas de cómputo "
        "(CFS throttling en CPU) y límites duros de memoria RAM impuestos por cgroups v2 del kernel Linux. Este experimento mide el "
        "comportamiento empírico de un motor documental nativo (MongoDB WiredTiger) frente a un motor relacional con soporte documental "
        "(PostgreSQL JSONB) sobre el dominio de un Punto de Venta de Cafetería (POS), respondiendo tres preguntas centrales:"
    )
    add_bullet(doc, "M1 — Latencia de cola y throttling: ", "¿Cómo cambian la latencia P95 y P99 de las agregaciones sobre documentos anidados cuando se limita de forma estricta la CPU y la memoria?")
    add_bullet(doc, "M2 — Eficiencia de buffers, spill y OOM: ", "¿Qué motor usa de forma más eficiente los buffers de ordenamiento y agrupamiento antes de volcar a disco temporal o fallar por falta de memoria (OOM)?")
    add_bullet(doc, "M3 — Huella por 1,000 documentos: ", "¿Cuál es la huella de CPU y memoria por cada 1,000 documentos procesados en el motor documental frente al motor con JSONB?")

    # ── 1. ESPECIFICACIONES DEL HOST Y ENTORNO DOCKER ──
    add_heading_styled(doc, "1. Especificaciones del Host y del Entorno Docker", level=1)
    add_styled_table(
        doc,
        ["Componente", "Especificación Verificada"],
        [
            ["Host", "Windows 10 Pro, 32 GB RAM DDR4, procesador x86_64 multinúcleo (16 CPUs lógicos); Python 3.14.3"],
            ["Docker / WSL2", "Docker Desktop 29.2.0 sobre WSL2; cgroups v2 (driver cgroupfs); ~15.6 GiB RAM asignada a la VM"],
            ["Motores Objetivo", "mongo:latest (WiredTiger) y postgres:latest (PostgreSQL 18, shm_size: 1g)"],
            ["Stack de Telemetría", "cAdvisor (métricas cgroups v2), Node Exporter (host), Prometheus (scrape_interval: 1s)"],
            ["Cliente de Carga", "Python multiproceso/multihilo en el host (pymongo, psycopg2), fuera de la cuota del contenedor"],
        ],
        font_size=9.0,
    )
    add_body(
        doc,
        "Particularidades de WSL2 y control de swap: Los contenedores se ejecutan dentro de la VM Linux de WSL2. Para evitar "
        "contención cruzada por CPU o caché de páginas, únicamente un perfil y un motor reciben carga a la vez (el motor ocioso "
        "permanece inactivo y los perfiles se detienen al cambiar de nivel). Debido a que cgroups v2 ignora mem_swappiness: 0, en "
        "docker-compose.yml se fijó memswap_limit igual a memory en cada servicio, verificando memory.swap.max = 0 directamente en "
        "/sys/fs/cgroup/."
    )
    add_styled_table(
        doc,
        ["ID Perfil", "CPU (cpu.max)", "RAM (memory.max)", "Swap", "Caché WiredTiger (auto)", "PG shared_buffers / work_mem"],
        [
            ["PROFILE_A_BASELINE", "4.0 (400000 100000)", "4,096 MB", "0", "~1.5 GB (50% de RAM−1GB)", "128 MB / 4 MB (64 MB var.)"],
            ["PROFILE_B_MEDIUM", "2.0 (200000 100000)", "2,048 MB", "0", "~512 MB (50% de RAM−1GB)", "128 MB / 4 MB (64 MB var.)"],
            ["PROFILE_C_SEVERE", "1.0 (100000 100000)", "1,024 MB", "0", "256 MB (mínimo)", "128 MB / 4 MB (64 MB var.)"],
        ],
        font_size=8.5,
    )

    # ── 2. MÉTODO DE MEDICIÓN Y VERIFICACIÓN DEL BASELINE ──
    add_heading_styled(doc, "2. Método de Medición y Verificación del Baseline", level=1)

    add_heading_styled(doc, "2.1 Documento y Conjunto de Datos", level=2)
    add_body(
        doc,
        "Ambos motores almacenan exactamente las mismas 500,000 órdenes de venta del POS de Cafetería generadas de forma "
        "determinista (seed=42) por synthetic_data_generator.py. Cada documento posee 3 niveles de anidamiento: order_id (UUID), "
        "timestamp (ISO-8601), customer (id, tier, geo[country, state, city]), arreglo items[] (sku, name, category, qty, price, "
        "tax_pct; ~3 ítems por orden, ~1.5 millones de ítems totales) y payment (method, status, subtotal, tax, final_total). "
        "En MongoDB se almacena en la colección orders (BSON) y en PostgreSQL en la tabla orders(id UUID PRIMARY KEY, data JSONB). "
        "Se indexaron únicamente timestamp y order_id, omitiendo intencionalmente índices en payment.final_total para estresar Q2."
    )

    add_heading_styled(doc, "2.2 Consultas de Trabajo (Q1 y Q2)", level=2)
    add_body(
        doc,
        "Q1 — Unwind, Filter & Grouping (saturación de CPU): Desanida el arreglo items, filtra ítems con price > 50, calcula el "
        "subtotal (qty × price) y agrupa sumatoria, promedio y conteo por país y categoría (8 grupos finales). Lee toda la colección."
    )
    add_code_block(
        doc,
        """// MongoDB Q1 Pipeline (queries/mongo_q1.json):
[
  { "$unwind": "$items" },
  { "$match": { "items.price": { "$gt": 50 } } },
  { "$group": {
      "_id": { "country": "$customer.geo.country", "category": "$items.category" },
      "total_revenue": { "$sum": { "$multiply": ["$items.qty", "$items.price"] } },
      "avg_revenue":   { "$avg": { "$multiply": ["$items.qty", "$items.price"] } },
      "count":         { "$sum": 1 }
  }},
  { "$sort": { "total_revenue": -1 } }
]

-- PostgreSQL Q1 (queries/postgres_q1.sql):
SELECT data->'customer'->'geo'->>'country' AS country, item->>'category' AS category,
       SUM((item->>'qty')::numeric * (item->>'price')::numeric) AS total_revenue,
       AVG((item->>'qty')::numeric * (item->>'price')::numeric) AS avg_revenue, COUNT(*) AS count
FROM orders, jsonb_array_elements(data->'items') AS item
WHERE (item->>'price')::numeric > 50 GROUP BY 1, 2 ORDER BY total_revenue DESC;"""
    )
    add_body(
        doc,
        "Q2 — Massive Sort & Top-K (estrés de buffer y ordenamiento): Filtra ventas con payment.status = 'completed' desde "
        "2026-01-01T00:00:00Z (226,946 documentos examinados), ordena descendentemente por payment.final_total sin índice y "
        "extrae el Top-1000."
    )
    add_code_block(
        doc,
        """// MongoDB Q2 Pipeline (queries/mongo_q2.json):
[
  { "$match": { "payment.status": "completed", "timestamp": { "$gte": "2026-01-01T00:00:00Z" } } },
  { "$sort": { "payment.final_total": -1 } },
  { "$limit": 1000 },
  { "$project": { "_id": 0, "order_id": 1, "customer_id": "$customer.id", "final_total": "$payment.final_total" } }
]

-- PostgreSQL Q2 (queries/postgres_q2.sql):
SELECT data->>'order_id' AS order_id, data->'customer'->>'id' AS customer_id,
       (data->'payment'->>'final_total')::numeric AS final_total
FROM orders
WHERE data->'payment'->>'status' = 'completed'
  AND (data->>'timestamp')::timestamptz >= '2026-01-01 00:00:00Z'
ORDER BY (data->'payment'->>'final_total')::numeric DESC LIMIT 1000;"""
    )

    add_heading_styled(doc, "2.3 Verificación de Equivalencia del Baseline", level=2)
    add_body(
        doc,
        "Antes de iniciar la matriz experimental se comprobó la paridad exacta de resultados entre ambos motores en el perfil Baseline: "
        "Q1 devolvió exactamente 8 filas agrupadas idénticas en ambos motores (fila líder: MX / combos_desayuno con "
        "total_revenue = 55,712,190.06, avg_revenue = 372.1365 y count = 149,709), y Q2 devolvió 1,000 filas con idéntico valor "
        "máximo (final_total = 3,224.88, cliente cli-46379)."
    )

    add_heading_styled(doc, "2.4 Matriz, Modelo de Carga y Protocolo de Ejecución", level=2)
    add_body(
        doc,
        "La matriz base consta de 2 motores × 3 perfiles × 2 consultas × 3 concurrencias (1, 10, 50) × 3 repeticiones = 108 corridas, "
        "más 27 corridas de la variante work_mem = 64MB (135 corridas formales en total). Se utilizó un modelo de carga en lazo cerrado "
        "(closed-loop): N hilos concurrentes envían la siguiente consulta inmediatamente al concluir la anterior durante una ventana de "
        "300 s (con statement_timeout = 300s en PostgreSQL y maxTimeMS = 300000 en MongoDB). Cada corrida sigue el ciclo estricto del "
        "playbook: verificación de salud (reinicio automático si el contenedor sufrió OOM previo) → sync; echo 3 > /proc/sys/vm/drop_caches "
        "→ 60 s warmup (excluido del CSV) → 300 s medición → 60 s cooldown. Cada celda se resume con la mediana de sus 3 repeticiones."
    )

    add_heading_styled(doc, "2.5 Métricas y Fuentes Técnicas", level=2)
    add_styled_table(
        doc,
        ["Columna / KPI", "Fuente Técnica y Método de Cálculo"],
        [
            ["throughput_qps", "Consultas completadas con éxito dentro de la ventana / 300 s."],
            ["latency_p50/p95/p99_ms", "Percentiles exactos sobre las latencias exitosas de la ventana (0.0 si hubo 0 éxitos por OOM)."],
            ["cpu_throttled_seconds", "Diferencia de throttled_usec en /sys/fs/cgroup/cpu.stat. El kernel lo acumula por CPU lógica (puede superar 300 s cuando múltiples núcleos se estrangulan simultáneamente)."],
            ["max_rss_mb / max_working_set_mb", "Máximo de container_memory_rss y container_memory_working_set_bytes vía Prometheus/cAdvisor (1 s). Working Set incluye memoria compartida activa (shared_buffers)."],
            ["disk_spill", "True si aumentan temp_files/temp_bytes en pg_stat_database (o aparece 'temporary file' en logs de PG) o spillToDisk/spills en serverStatus de MongoDB."],
            ["status", "Jerarquía estricta: 'oom' si incrementó oom_kill en memory.events; si no, 'error', 'spill' o 'ok'."],
            ["cpu_ms_per_1k_docs (M3)", "(cpu_used_seconds × 1,000) / ((queries_ok × docs_por_consulta) / 1,000). Q1=500,000 docs; Q2=226,946 docs."],
        ],
        font_size=8.3,
    )

    add_heading_styled(doc, "2.6 Celda Piloto y Selección de Variantes de Memoria", level=2)
    add_body(
        doc,
        "Se validó el pipeline de medición con una corrida piloto en postgres_baseline confirmando el llenado completo de las 14 columnas "
        "del esquema CSV y las series por segundo. Posteriormente se evaluaron con EXPLAIN las variantes propuestas por el playbook: "
        "allowDiskUse (false/true) en MongoDB y work_mem (4MB/64MB) en PostgreSQL. En Q2 (top-N heapsort de 274 kB en PostgreSQL; "
        "Top-K en memoria en MongoDB) y en MongoDB Q1 (usedDisk: False), las variantes no alteran el plan. En cambio, en PostgreSQL Q1, "
        "elevar work_mem de 4MB a 64MB reduce los bloques temporales escritos de 229,678 a 114,723, por lo que se ejecutó como experimento "
        "complementario (query_id = q1_wm64, 9 celdas × 3 repeticiones = 27 corridas)."
    )

    # ── 3. RESULTADOS CONSOLIDADOS ──
    add_heading_styled(doc, "3. Resultados Consolidados", level=1)
    add_body(
        doc,
        "Las 135 corridas finalizaron sin fallos de instrumentación (81 estados ok, 36 spill y 18 oom). MongoDB terminó ok en el 100% "
        "de sus 54 corridas. PostgreSQL terminó ok en las 27 corridas de Q2, volcó a disco en las 24 corridas de Q1 que completaron "
        "consultas y sufrió OOM en Severe/50 (3/3 repeticiones) y en 5 de las 9 celdas de la variante q1_wm64."
    )

    def tbl_q(qid):
        out = []
        for eng in ["mongo", "postgres"]:
            ename = "MongoDB" if eng == "mongo" else "PostgreSQL"
            for p in ["baseline", "medium", "severe"]:
                for c in [1, 10, 50]:
                    r = by_key[(eng, p, qid, c)]
                    out.append([
                        ename, p.capitalize(), c, r["statuses"].split(",")[0],
                        fmt(r["qps"], 4), fmt(r["p50"], 1), fmt(r["p95"], 1), fmt(r["p99"], 1),
                        fmt(r["thr"], 1), "Sí" if int(r["spill_count"]) > 0 else "No"
                    ])
        return out

    q_headers = ["Motor", "Perfil", "Cli", "Estado", "QPS", "P50 (ms)", "P95 (ms)", "P99 (ms)", "Throttled (s)", "Spill"]
    add_heading_styled(doc, "Tabla 1: Consulta Q1 — Unwind, Filter & Grouping (Mediana de 3 repeticiones)", level=2)
    add_styled_table(doc, q_headers, tbl_q("q1"), font_size=8.0)

    add_heading_styled(doc, "Tabla 2: Consulta Q2 — Massive Sort & Top-K (Mediana de 3 repeticiones)", level=2)
    add_styled_table(doc, q_headers, tbl_q("q2"), font_size=8.0)

    add_heading_styled(doc, "Tabla 3: Memoria Máxima por Celda — RSS (CSV) vs Working Set (MB, mediana)", level=2)
    mem_rows = []
    for p in ["baseline", "medium", "severe"]:
        for c in [1, 10, 50]:
            m1, g1 = by_key[("mongo", p, "q1", c)], by_key[("postgres", p, "q1", c)]
            m2, g2 = by_key[("mongo", p, "q2", c)], by_key[("postgres", p, "q2", c)]
            mem_rows.append([
                f"{p.capitalize()} / {c}",
                fmt(m1["rss"], 1), fmt(m1["ws"], 1), fmt(g1["rss"], 1), fmt(g1["ws"], 1),
                fmt(m2["rss"], 1), fmt(m2["ws"], 1), fmt(g2["rss"], 1), fmt(g2["ws"], 1),
            ])
    add_styled_table(
        doc,
        ["Perfil / Cli", "Q1 M RSS", "Q1 M WS", "Q1 PG RSS", "Q1 PG WS", "Q2 M RSS", "Q2 M WS", "Q2 PG RSS", "Q2 PG WS"],
        mem_rows,
        font_size=8.0,
    )

    add_heading_styled(doc, "Tabla 4: M3 — Huella de CPU (ms) por cada 1,000 Documentos Leídos", level=2)
    m3_rows = []
    for p in ["baseline", "medium", "severe"]:
        for c in [1, 10, 50]:
            m3_rows.append([
                f"{p.capitalize()} / {c}",
                fmt(by_key[("mongo", p, "q1", c)]["cpu_1k"], 2),
                fmt(by_key[("postgres", p, "q1", c)]["cpu_1k"], 2),
                fmt(by_key[("mongo", p, "q2", c)]["cpu_1k"], 2),
                fmt(by_key[("postgres", p, "q2", c)]["cpu_1k"], 2),
            ])
    add_styled_table(doc, ["Perfil / Cli", "Q1 MongoDB (ms/1k)", "Q1 PostgreSQL (ms/1k)", "Q2 MongoDB (ms/1k)", "Q2 PostgreSQL (ms/1k)"], m3_rows, font_size=8.5)

    add_heading_styled(doc, "Tabla 5: Variante de Memoria en PostgreSQL Q1 (work_mem = 4MB vs 64MB)", level=2)
    wm_rows = []
    for p in ["baseline", "medium", "severe"]:
        for c in [1, 10, 50]:
            r4, r64 = by_key[("postgres", p, "q1", c)], by_key[("postgres", p, "q1_wm64", c)]
            wm_rows.append([
                f"{p.capitalize()} / {c}",
                r4["statuses"].split(",")[0], fmt(r4["qps"], 4), fmt(r4["p99"], 1), fmt(r4["ws"], 0),
                r64["statuses"].split(",")[0], fmt(r64["qps"], 4), fmt(r64["p99"], 1), fmt(r64["ws"], 0), fmt(r64["thr"], 1),
            ])
    add_styled_table(
        doc,
        ["Perfil / Cli", "4M Est", "4M QPS", "4M P99", "4M WS", "64M Est", "64M QPS", "64M P99", "64M WS", "64M Thr(s)"],
        wm_rows,
        font_size=8.0,
    )
    add_body(
        doc,
        "Repetibilidad: Los estados (ok, spill, oom) fueron idénticos en las 3 repeticiones de cada una de las 45 celdas (salvo "
        "Medium/q1_wm64/10 que tuvo 1 spill y 3 oom registrados). En celdas con pocas muestras por ventana (como PG Baseline/Q1/50, "
        "con 8 consultas exitosas en 300 s), el P99 equivale prácticamente al máximo observado (rango 218.2–267.2 s); los rangos "
        "completos mín–máx figuran en el Anexo A."
    )

    # ── 4. ANÁLISIS GRÁFICO ──
    add_heading_styled(doc, "4. Análisis Gráfico", level=1)
    add_figure(
        doc, "q1_latencia_p99.png",
        "Figura 1: Latencia P99 frente a concurrencia en Q1 (escala logarítmica).",
        "En Q1 las curvas de PostgreSQL se mantienen por encima de MongoDB en todos los perfiles y desaparecen en Severe/50 al "
        "colapsar por OOM. Con la cuota de CPU saturada (10 y 50 clientes), la latencia P99 crece casi linealmente con el número de "
        "clientes en lazo cerrado, pues cada petición espera turno detrás de las demás."
    )
    add_figure(
        doc, "q2_latencia_p99.png",
        "Figura 2: Latencia P99 frente a concurrencia en Q2 (escala logarítmica).",
        "En Q2 el orden se invierte: PostgreSQL domina la zona inferior del gráfico desde 1 hasta 50 clientes en los tres perfiles "
        "(268.7 ms frente a 682.4 ms en Baseline/1; 65.3 s frente a 85.3 s en Severe/50). Ninguno de los dos motores falla ni vuelca a disco."
    )
    add_figure(
        doc, "throughput_qps_contencion.png",
        "Figura 3: Throughput (QPS) a 50 clientes según perfil de contención.",
        "Bajo carga máxima de 50 clientes, MongoDB sostiene entre 1.15 QPS (Baseline) y 0.42 QPS (Severe) en Q1, mientras PostgreSQL "
        "cae a 0.0267 QPS en Baseline/Medium y a 0 QPS en Severe por OOM. En Q2, aunque MongoDB lidera en Baseline (5.69 vs 3.42 QPS), "
        "al reducir a 2 y 1 CPU la restricción de CPU invierte la ventaja a favor de PostgreSQL (1.86 vs 1.00 QPS en Medium; 1.13 vs 0.67 QPS en Severe)."
    )
    add_figure(
        doc, "throttling_vs_qps.png",
        "Figura 4: Tiempo acumulado de CPU estrangulada frente a Throughput (QPS).",
        "En Q2 y en MongoDB Q1 los puntos de 10 y 50 clientes se agrupan en el extremo derecho (1,597–5,466 s de throttling acumulado), "
        "confirmando que el límite es la cuota de CPU. En contraste, PostgreSQL Q1 en Baseline/50 queda abajo y a la izquierda (825.6 s "
        "de throttling y apenas 0.0267 QPS), lo que revela que su cuello de botella no es la CPU sino otro recurso (la E/S del volcado)."
    )
    add_figure(
        doc, "curva_rss_tiempo.png",
        "Figura 5: Evolución de memoria RSS en el tiempo (Q1, Severe, 50 clientes, rep. 1).",
        "La serie por segundo evidencia el contraste de estabilidad: MongoDB sube gradualmente hasta ~685 MB y se mantiene estable por "
        "debajo del límite de 1,024 MB durante los 300 s. PostgreSQL alcanza el techo de memoria en los primeros segundos, el kernel "
        "mata procesos (37 eventos oom_kill en esta corrida), el servidor reinicia sus backends y el ciclo se repite en dientes de sierra."
    )
    add_figure(
        doc, "rss_max_vs_concurrencia.png",
        "Figura 6: Memoria RSS máxima frente a concurrencia en los tres perfiles.",
        "En Q1, el RSS de PostgreSQL crece agresivamente con la concurrencia debido a su arquitectura multiproceso (hasta 1,919.6 MB en "
        "Baseline/50 y 962.6 MB en Severe/50 antes del OOM), mientras MongoDB crece moderadamente (caché compartida de WiredTiger). "
        "En Q2, el RSS de PostgreSQL aparenta ser mínimo (10.6–120.9 MB) porque cAdvisor no contabiliza sus shared_buffers en esta métrica."
    )
    add_figure(
        doc, "variante_wm64_memoria.png",
        "Figura 7: Impacto de work_mem = 64MB sobre el Working Set máximo en PostgreSQL Q1.",
        "Al elevar work_mem de 4 MB a 64 MB, el Working Set toca el límite exacto de cgroups en Baseline/50 (4,095.9 de 4,096 MB), "
        "Medium/10 (2,045.6 MB), Medium/50 (2,047 MB), Severe/10 (1,024 MB) y Severe/50 (1,024 MB), provocando OOM en 5 de las 9 celdas."
    )

    # ── 5. PLANES DE EJECUCIÓN ──
    add_heading_styled(doc, "5. Planes de Ejecución", level=1)
    add_body(
        doc,
        "Se capturaron los planes con explain('executionStats') en MongoDB y EXPLAIN (ANALYZE, BUFFERS) en PostgreSQL en el perfil Baseline (1 cliente):"
    )
    add_styled_table(
        doc,
        ["Query", "Plan MongoDB (explain executionStats)", "Plan PostgreSQL (EXPLAIN ANALYZE BUFFERS)"],
        [
            [
                "Q1",
                "$cursor (COLLSCAN) → $unwind → $match (items.price > 50) → $group (8 grupos, usedDisk: False) → $sort (usedDisk: False). Procesa en flujo sin volcar a disco.",
                "Parallel Seq Scan (2 workers, 90,787 búferes) → Sort por country (external merge: 237 MB líder, 213 MB W0, 218 MB W1) → Gather Merge → Nested Loop con jsonb_array_elements → Incremental Sort (248 MB disco) → GroupAggregate. temp read=229,433 written=229,674 (~1.8 GB)."
            ],
            [
                "Q2",
                "$cursor (filtro status+timestamp con orden Top-K en memoria, sin spill) → $project.",
                "Parallel Seq Scan (2 workers, 90,505 búferes) → Sort Method: top-N heapsort Memory: 274kB (W0: 273kB, W1: 271kB) → Gather Merge → Limit 1000. Execution Time: 189.362 ms, sin spill."
            ],
        ],
        font_size=8.2,
    )
    add_body(
        doc,
        "Causa raíz del volcado en PostgreSQL Q1: El planificador estima por defecto 33 elementos por arreglo para jsonb_array_elements "
        "(16,500,000 filas estimadas frente a 1,148,963 filas reales tras el filtro). Al creer que agrupará 16.5 millones de tuplas, "
        "descarta una tabla hash en work_mem y elige ordenar antes de desanidar, arrastrando la fila completa (width=1354) a disco. "
        "Con work_mem = 64MB, los bloques temporales escritos caen de 229,678 a 114,723, pero el Sort sigue volcando a disco."
    )
    add_code_block(
        doc,
        """-- Extracto real de entregables/postgres_explain_q1.txt:
Limit  (cost=3793667.94..3793668.07 rows=50 width=136) (actual time=5844.760..5844.849 rows=8.00 loops=1)
  Buffers: shared hit=79 read=90787, temp read=229433 written=229674
  ->  Sort  (Sort Method: quicksort  Memory: 25kB)
        ->  GroupAggregate  (actual time=5196.928..5648.980 rows=8.00 loops=1)
              ->  Incremental Sort  (Pre-sorted Groups: 1  Sort Method: external merge  Average Disk: 248400kB)
                    ->  Nested Loop  (rows=16500000 actual=1148963)
                          ->  Gather Merge -> Sort (Disk: 237248kB; W0: 213376kB; W1: 218768kB)
                                ->  Parallel Seq Scan on orders  (Buffers: shared read=90787)

-- Extracto real de entregables/postgres_explain_q2.txt:
Limit  (cost=97536.90..97633.92 rows=833 width=96) (actual time=186.093..189.309 rows=1000.00 loops=1)
  Buffers: shared hit=356 read=90505
  ->  Gather Merge -> Sort Method: top-N heapsort  Memory: 274kB (W0: 273kB, W1: 271kB)
        ->  Parallel Seq Scan on orders  (Buffers: shared read=90505)"""
    )

    # ── 6. INTERPRETACIÓN ──
    add_heading_styled(doc, "6. Interpretación: Límites de Memoria, Volcado a Disco y Throttling", level=1)

    add_heading_styled(doc, "6.1 M1: Throughput, Latencia P95/P99 y Throttling de CPU", level=2)
    add_bullet(doc, "Saturación de cuota y lazo cerrado: ", "Con 10 y 50 clientes, la suma de throttled_usec en cgroups v2 alcanza entre 1,597 s y 5,466 s en la ventana de 300 s (acumulado entre núcleos). Al saturarse la cuota, cada cliente en lazo cerrado espera turno de CPU detrás de los demás, haciendo que la P99 escale casi proporcionalmente a la concurrencia.")
    add_bullet(doc, "Cuello de botella de E/S en PG Baseline/Q1/50: ", "Midiendo la CPU realmente consumida (usage_usec / 300 s), PostgreSQL Q1 en Baseline usó 1.46 núcleos con 1 cliente, 2.21 con 10 clientes y apenas 1.89 de 4 núcleos disponibles con 50 clientes, con solo 825.6 s de throttling. Sus 50 procesos quedaron frenados esperando la E/S de los archivos temporales y la presión de memoria (3,979.5 MB de Working Set).")
    add_bullet(doc, "Throttling con 1 solo cliente: ", "En Severe (1 CPU), MongoDB Q1 acumuló 6.2 s y Q2 11.3 s de throttling con 1 cliente porque la consulta satura 1 núcleo mientras los hilos internos de WiredTiger (desalojo/compresión) compiten por la misma cuota. PostgreSQL acumuló más (178.8 s en Q1 y 818.7 s en Q2) porque lanza 2 workers paralelos por consulta (hasta 3 procesos simultáneos).")

    add_heading_styled(doc, "6.2 M2: Memoria, Volcado a Disco, OOM y Diferencia RSS vs Working Set", level=2)
    add_bullet(doc, "Volcado constante en PG Q1 vs flujo en MongoDB: ", "PostgreSQL volcó a disco en todas las celdas de Q1 que completaron consultas (incluso con 1 cliente y 4 GB RAM). MongoDB mantuvo 0 volcados en todas las corridas porque su $group procesa en flujo guardando solo 8 acumuladores.")
    add_bullet(doc, "Mecánica del OOM y efecto contraproducente de work_mem = 64MB: ", "Cada conexión en PostgreSQL es un proceso independiente que puede abrir 2 workers y múltiples nodos de ordenamiento, multiplicando work_mem por la concurrencia. Con 4 MB, PostgreSQL solo cayó por OOM en Severe/50; al subir a 64 MB, el OOM se extendió a 5 de las 9 celdas (incluyendo Baseline/50 con 4,095.9 MB de Working Set y Medium/10).")
    add_bullet(doc, "RSS frente a Working Set: ", "El RSS de cAdvisor subestima fuertemente a PostgreSQL (marca 10.6–120.9 MB en Q2) porque excluye la memoria compartida (shared_buffers). El Working Set refleja el uso real que compara el kernel contra memory.max antes de disparar oom_kill (962.6 MB RSS vs 1,024.0 MB Working Set en Severe/50).")

    add_heading_styled(doc, "6.3 M3: Eficiencia por 1,000 Documentos", level=2)
    add_body(
        doc,
        "En Q1 (500,000 docs por consulta), MongoDB gasta 3.44–7.69 ms de CPU por cada 1,000 documentos frente a 9.13–18.0 ms en "
        "PostgreSQL con 1 y 10 clientes. En Q2 (226,946 docs examinados), PostgreSQL gasta 2.90–5.26 ms/1k frente a 2.10–22.67 ms/1k "
        "en MongoDB. Con 50 clientes en PostgreSQL Q1 (120.16–137.93 ms/1k), la cifra está sobreestimada por el sesgo del método: "
        "al dividir la CPU total de la ventana entre las pocas consultas que alcanzaron a terminar en 300 s, se carga a esas consultas "
        "la CPU consumida por las peticiones que quedaron a medias al cierre."
    )

    add_heading_styled(doc, "6.4 Evidencia Real de OOM y Errores en Logs", level=2)
    add_body(
        doc,
        "En la corrida postgres_severe_q1_c50_r1, memory.events registró exactamente 37 eventos oom_kill durante la ventana de 300 s "
        "(0 consultas exitosas, 3,383 errores de cliente, Working Set clavado en 1,024.0 MB):"
    )
    add_code_block(
        doc,
        """# Evidencia real en entregables/logs/postgres_severe_q1_c50_r1.log y series/postgres_severe_q1_c50_r1.json:
[+] Completado | ok=0 err=3383 | QPS=0.0 | P50=0.0ms | P95=0.0ms | P99=0.0ms
[+] Telemetría | throttled=4664.707s | max_rss=961.91MB | max_ws=1024.0MB | spill=False | status=oom
"oom_kill_events": 37
"errors_sample": [
  "server closed the connection unexpectedly: This probably means the server terminated abnormally...",
  "connection to server at 'localhost' (::1), port 5432 failed: FATAL: the database system is in recovery mode"
]"""
    )

    add_heading_styled(doc, "6.5 Limitaciones", level=2)
    add_bullet(doc, "Entorno local WSL2: ", "Los discos virtuales locales tienen menor latencia que volúmenes de red en la nube, por lo que el costo real del volcado a disco de PostgreSQL podría ser aún mayor en producción.")
    add_bullet(doc, "Configuración de fábrica: ", "No se afinaron shared_buffers ni max_parallel_workers_per_gather (salvo shm_size: 1g y la variante work_mem = 64MB).")
    add_bullet(doc, "Lazo cerrado y sesgo M3: ", "La P99 mide tiempo con N clientes fijos sin cola externa, y M3 sobreestima el costo por documento cuando las consultas exceden la ventana de 300 s.")

    # ── 7. RECOMENDACIONES Y CONCLUSIÓN ──
    add_heading_styled(doc, "7. Recomendaciones Técnicas para Despliegues Documentales en la Nube", level=1)
    add_bullet(doc, "1. Dimensionar PostgreSQL por concurrencia: ", "Estimar RAM como shared_buffers + (conexiones + workers) × work_mem × nodos. Limitar conexiones activas con PgBouncer por debajo del punto de OOM medido (<50 en 2–4 GB con work_mem=64MB; <10 en 1 GB).")
    add_bullet(doc, "2. No subir work_mem globalmente: ", "Revisar primero el plan de ejecución; aquí el problema era la estimación de jsonb_array_elements. Aplicar work_mem alto únicamente por sesión en reportes controlados.")
    add_bullet(doc, "3. Elegir MongoDB para agregaciones anidadas con alta concurrencia: ", "Su caché fija y $group en flujo evitan OOMs y mantienen disponibilidad incluso con 1 CPU y 1 GB RAM.")
    add_bullet(doc, "4. Elegir PostgreSQL JSONB para consultas selectivas y Top-K: ", "Su algoritmo top-N heapsort (274 kB) supera a MongoDB en latencia y eficiencia bajo contención de CPU en Q2.")
    add_bullet(doc, "5. Monitorear Working Set y throttling, no solo CPU% y RSS: ", "Configurar alertas sobre container_cpu_cfs_throttled_seconds_total, container_memory_working_set_bytes y eventos oom_kill, asignando shm_size >= 1g o emptyDir en memoria para PostgreSQL.")

    add_heading_styled(doc, "8. Conclusión Final", level=1)
    add_body(
        doc,
        "A partir de 135 corridas reproducibles bajo cgroups v2, se demuestra que la superioridad entre MongoDB y PostgreSQL JSONB depende "
        "del patrón de consulta: MongoDB garantiza estabilidad y menor costo de CPU en agregaciones sobre arreglos anidados (Q1), "
        "mientras PostgreSQL JSONB destaca en ordenamientos Top-K acotados (Q2), pero exige control estricto de concurrencia y memoria "
        "en contenedores restringidos para prevenir volcados masivos a disco y fallos OOM."
    )

    doc.add_page_break()

    # ── ANEXO A ──
    add_heading_styled(doc, "Anexo A. Tablas Completas de Resultados (45 Celdas)", level=1)
    add_body(doc, "Mediana de 3 repeticiones por celda. Latencias en ms; Thr: throttling en s; RSS y WS en MiB; M3 en ms CPU / 1k docs.")
    annex_rows = []
    for r in rows:
        p99_rng = f"{fmt(r['p99_min'],0)}–{fmt(r['p99_max'],0)}" if r["p99_min"] else "—"
        annex_rows.append([
            r["engine"], r["profile"], r["query_id"], r["concurrency"],
            r["statuses"], fmt(r["qps"], 3), fmt(r["p50"], 1), fmt(r["p95"], 1), fmt(r["p99"], 1),
            p99_rng, fmt(r["thr"], 1), fmt(r["rss"], 1), fmt(r["ws"], 1), fmt(r["cpu_1k"], 2)
        ])
    add_styled_table(
        doc,
        ["Motor", "Perfil", "Query", "Cli", "Estados", "QPS", "P50", "P95", "P99", "P99 mín–máx", "Thr(s)", "RSS", "WS", "M3"],
        annex_rows,
        font_size=6.8,
    )

    # ── ANEXO B ──
    add_heading_styled(doc, "Anexo B. Reproducibilidad", level=1)
    add_body(doc, "Comandos exactos del repositorio para reproducir las 135 corridas, gráficas y reporte:")
    add_code_block(
        doc,
        """python synthetic_data_generator.py --target both --batch 5000   # Carga determinista 500k (seed=42)
bash run_benchmarks.sh --phase all                               # 108 corridas base + 27 q1_wm64 (60s/300s/60s)
bash run_benchmarks.sh --phase all --resume                      # Reanudación desde checkpoint CSV
python generate_report_charts.py                                 # Resumen de 45 celdas + 7 gráficas PNG
python entregables/REPORTE/build_docx.py                         # Generación de ReporteDeMetricas.243726.docx"""
    )

    doc.save(str(OUT_DOCX))
    print(f"[+] DOCX completo generado en: {OUT_DOCX}")


if __name__ == "__main__":
    main()
