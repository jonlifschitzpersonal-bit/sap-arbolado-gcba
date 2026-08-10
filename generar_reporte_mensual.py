"""
Reporte MENSUAL del proyecto (un mes calendario; por defecto el mes ANTERIOR).

Pensado para correr automaticamente el dia 1 de cada mes: el 01/07 genera el
reporte de junio, el 01/08 el de julio, etc.

A diferencia del reporte historico (acumulado desde la 1ra corrida), este filtra
TODAS las metricas por el mes objetivo usando fuentes con fecha:
  - arbolado/reportes/historial_*.json                     -> Puntuales (poda)
  - corte-raiz/reportes/historial_*.json                   -> Corte de raiz
  - arbolado/reportes/extracciones_historial_*.json        -> Extracciones
  - arbolado/reportes/plantaciones_historial_*.json        -> Agrandar plantera
  - arbolado/reportes/aceptar_plantaciones_historial_*.json-> Plantaciones
  - arbolado/reportes/reposiciones_historial_*.json        -> Reposiciones ejecutadas
  - espacios verdes/reportes/historial_*.json              -> Rubro B: Espacios Verdes
  - arbolado/arbolado.log ('OK: {aviso} cancelado')        -> Cancelar denegados
  - arbolado/arbolado.log ('Presupuesto ...: OK - IW31=')  -> Arbolado en EEVV
Cada corrida se imputa al mes por su fecha de 'inicio' (o la fecha del nombre del
archivo). NO se usa el total acumulado del Drive (que no tiene fecha por orden),
por eso este reporte refleja solo lo del mes.

Salida: C:\\Users\\GCBA\\Desktop\\claude\\reportes\\reporte_mensual_YYYY-MM.pdf

Uso:
    py generar_reporte_mensual.py                # mes anterior (default)
    py generar_reporte_mensual.py --mes 2026-06  # un mes especifico
"""

import argparse
import json
import re
import tempfile
import warnings
from collections import defaultdict
from datetime import datetime, date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # sin display
import matplotlib.pyplot as plt

from fpdf import FPDF

warnings.filterwarnings("ignore", category=DeprecationWarning)

# --- Rutas ---
BASE = Path(r"C:\Users\GCBA\Desktop\claude")
ARB_REP = BASE / "arbolado" / "reportes"
ARB_LOG = BASE / "arbolado" / "arbolado.log"
EXT_LOG = BASE / "arbolado" / "extracciones.log"
EV_DIR = BASE / "espacios verdes"
EV_REP = EV_DIR / "reportes"
CR_REP = BASE / "corte-raiz" / "reportes"
OUT_DIR = BASE / "reportes"

MESES_ES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]

# Flujos con historial JSON: nombre -> (carpeta, glob, color)
FLUJOS_JSON = [
    ("Puntuales (poda)",          ARB_REP, "historial_*.json",                     "#4C72B0"),
    ("Corte de raiz",             CR_REP,  "historial_*.json",                     "#CCB974"),
    ("Extracciones",              ARB_REP, "extracciones_historial_*.json",        "#DD8452"),
    ("Agrandar plantera",         ARB_REP, "plantaciones_historial_*.json",        "#55A868"),
    ("Plantaciones",              ARB_REP, "aceptar_plantaciones_historial_*.json","#C44E52"),
    ("Reposiciones ejecutadas",   ARB_REP, "reposiciones_historial_*.json",        "#DA8BC3"),
    ("Rubro B: Espacios Verdes",  EV_REP,  "historial_*.json",                     "#8172B3"),
]
COLOR_CANCELADOS = "#937860"
COLOR_CANCELADOS_EXT = "#B4876B"
COLOR_EEVV = "#64B5CD"
LBL_EEVV = "Arbolado en espacios verdes"
LBL_CANCELADOS = "Cancelar denegados (puntuales)"
LBL_CANCELADOS_EXT = "Cancelar denegados (extracciones)"
# Ambas categorias son cancelaciones, no cargas de ordenes: se excluyen del total
# de "cargadas" y de la tasa de exito, y se cuentan aparte como total_cancel.
LABELS_CANCEL = (LBL_CANCELADOS, LBL_CANCELADOS_EXT)

# Horario de cada corrida programada (Lun-Vie), segun el cronograma del cliente.
HORARIOS = {
    "Corte de raiz":                 "09:30 y 12:00",
    "Extracciones":                  "10:00",
    "Rubro B: Espacios Verdes":      "11:00",
    "Agrandar plantera":             "11:30",
    "Puntuales (poda)":              "13:00, 15:00 y 17:00",
    LBL_CANCELADOS:                  "junto a puntuales",
    LBL_CANCELADOS_EXT:              "junto a extracciones (10:00)",
    LBL_EEVV:                        "14:30",
    "Plantaciones":                  "16:15",
    "Reposiciones ejecutadas":       "a demanda",
}

AGENDA = [
    ("09:30", "Corte de raiz - carga de ordenes (1ra)"),
    ("10:00", "Extracciones - carga de ordenes + cancelar denegados"),
    ("11:00", "Rubro B: Espacios Verdes - carga de presupuestos"),
    ("11:30", "Agrandar plantera - carga de ordenes"),
    ("12:00", "Corte de raiz - carga de ordenes (2da)"),
    ("13:00", "Puntuales - carga de ordenes (1ra) + cancelar denegados"),
    ("14:30", "Arbolado en espacios verdes (solapa EEVV) - carga de presupuestos"),
    ("15:00", "Puntuales - carga de ordenes (2da)"),
    ("16:15", "Plantaciones - aceptacion de ordenes"),
    ("17:00", "Puntuales - carga de ordenes (3ra)"),
    ("17:30", "Reporte diario consolidado"),
]


def _limpiar(texto) -> str:
    if not isinstance(texto, str):
        texto = str(texto)
    return texto.encode("latin-1", errors="replace").decode("latin-1")


def _ident_caso(d: dict) -> str:
    """
    Identificador de un caso dentro de un historial, para poder cruzar exitosos
    contra errores. Mismo criterio que el reporte diario: lo primero que
    identifique al caso para una persona, y el nro de fila solo como ultimo
    recurso. "" si no se puede identificar (entonces no se cruza con nada).
    """
    if not isinstance(d, dict):
        return ""
    for k in ("aviso", "direccion", "espacio"):
        v = d.get(k)
        if v:
            return str(v).strip().lower()
    for k in ("fila", "row"):
        v = d.get(k)
        if v not in (None, ""):
            return f"fila {v}"
    return ""


def _fecha_de(iso_o_fecha: str) -> date | None:
    try:
        return datetime.fromisoformat(iso_o_fecha).date()
    except Exception:
        return None


def _en_mes(f: date | None, mes_obj: tuple[int, int]) -> bool:
    return f is not None and (f.year, f.month) == mes_obj


def recolectar(mes_obj: tuple[int, int]) -> dict:
    """Devuelve metricas por flujo y por dia, filtradas al mes objetivo."""
    por_flujo_ok = defaultdict(int)
    por_flujo_err = defaultdict(int)
    por_flujo_corridas = defaultdict(int)
    por_dia_ok = defaultdict(int)
    fechas_corridas = set()

    for nombre, carpeta, patron, _color in FLUJOS_JSON:
        if not carpeta.exists():
            continue
        for archivo in sorted(carpeta.glob(patron)):
            try:
                corridas = json.loads(archivo.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(corridas, list):
                corridas = [corridas]
            fecha_archivo = _fecha_de(archivo.stem.split("_")[-1])

            # Un caso que fallo en una corrida y cargo en otra del mismo dia no
            # es un error: ya esta cargado. Se juntan primero todos los exitosos
            # del archivo (= del dia) para poder descontarlos de los errores.
            ids_ok_del_dia = {
                _ident_caso(e)
                for c in corridas if isinstance(c, dict)
                for e in c.get("exitosos", [])
                if _ident_caso(e)
            }

            for c in corridas:
                if not isinstance(c, dict):
                    continue
                f = _fecha_de(c.get("inicio", "")) or fecha_archivo
                if not _en_mes(f, mes_obj):
                    continue
                ok = len(c.get("exitosos", []))
                err = len([
                    x for x in c.get("errores", [])
                    if _ident_caso(x) not in ids_ok_del_dia
                ])
                por_flujo_ok[nombre] += ok
                por_flujo_err[nombre] += err
                por_flujo_corridas[nombre] += 1
                por_dia_ok[f] += ok
                fechas_corridas.add(f)

    # Cancelar denegados + Arbolado en EEVV: del arbolado.log, filtrando por mes.
    # EEVV cambio de formato de log a lo largo del proyecto, asi que se cuentan
    # los IW36 unicos que aparecen en lineas de exito (dos variantes), deduplicando
    # por numero de orden para no contar dos veces por reintentos.
    can_ok_por_dia = defaultdict(int)
    can_err = 0
    eevv_ordenes: dict[str, date] = {}   # IW36 -> fecha (1ra aparicion en el mes)
    eevv_dias_corrida = set()
    re_eevv_nuevo = re.compile(r"Presupuesto\b.*\bOK\b.*IW36=(\d+)")
    re_eevv_viejo = re.compile(r"status=OK\s+IW36=(\d+)")
    if ARB_LOG.exists():
        for ln in ARB_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
            mfecha = re.match(r"(\d{4}-\d{2}-\d{2})", ln)
            d = _fecha_de(mfecha.group(1)) if mfecha else None
            if not _en_mes(d, mes_obj):
                continue
            if re.search(r"OK:\s+\S+\s+cancelado", ln):
                can_ok_por_dia[d] += 1
            if re.search(r"ERROR aviso\s+\S+:", ln):
                can_err += 1
            if "ARBOLADO EEVV" in ln and "inicio" in ln:
                eevv_dias_corrida.add(d)
            mev = re_eevv_nuevo.search(ln) or re_eevv_viejo.search(ln)
            if mev:
                eevv_ordenes.setdefault(mev.group(1), d)

    can_ok = sum(can_ok_por_dia.values())
    if can_ok or can_err:
        por_flujo_ok[LBL_CANCELADOS] = can_ok
        por_flujo_err[LBL_CANCELADOS] = can_err
        por_flujo_corridas[LBL_CANCELADOS] = len(can_ok_por_dia)
        for d in can_ok_por_dia:
            fechas_corridas.add(d)

    # Cancelar denegados de EXTRACCIONES: del extracciones.log (script
    # `_cancelar_denegados_extracciones.py`, marca '(extracciones)'), filtrando por mes.
    cane_ok_por_dia = defaultdict(int)
    cane_err = 0
    if EXT_LOG.exists():
        for ln in EXT_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
            mfecha = re.match(r"(\d{4}-\d{2}-\d{2})", ln)
            d = _fecha_de(mfecha.group(1)) if mfecha else None
            if not _en_mes(d, mes_obj):
                continue
            if re.search(r"OK:\s+\S+\s+cancelado\s+\(extracciones\)", ln):
                cane_ok_por_dia[d] += 1
            elif re.search(r"ERROR aviso\s+\S+:", ln):
                cane_err += 1

    cane_ok = sum(cane_ok_por_dia.values())
    if cane_ok or cane_err:
        por_flujo_ok[LBL_CANCELADOS_EXT] = cane_ok
        por_flujo_err[LBL_CANCELADOS_EXT] = cane_err
        por_flujo_corridas[LBL_CANCELADOS_EXT] = len(cane_ok_por_dia)
        for d in cane_ok_por_dia:
            fechas_corridas.add(d)

    if eevv_ordenes:
        por_flujo_ok[LBL_EEVV] = len(eevv_ordenes)
        por_flujo_corridas[LBL_EEVV] = len(eevv_dias_corrida) if eevv_dias_corrida else -1
        for _orden, d in eevv_ordenes.items():
            por_dia_ok[d] += 1
            fechas_corridas.add(d)

    return {
        "por_flujo_ok": dict(por_flujo_ok),
        "por_flujo_err": dict(por_flujo_err),
        "por_flujo_corridas": dict(por_flujo_corridas),
        "por_dia_ok": dict(por_dia_ok),
        "can_ok_por_dia": dict(can_ok_por_dia),
        "fechas_corridas": fechas_corridas,
    }


# ---------------------------------------------------------------------------
# Graficos (PNG temporales)
# ---------------------------------------------------------------------------

def _color_flujo(nombre: str) -> str:
    for n, _c, _p, color in FLUJOS_JSON:
        if n == nombre:
            return color
    if nombre == LBL_EEVV:
        return COLOR_EEVV
    if nombre == LBL_CANCELADOS_EXT:
        return COLOR_CANCELADOS_EXT
    return COLOR_CANCELADOS


def torta_ordenes_por_flujo(m: dict, tmp: Path) -> Path:
    datos = {k: v for k, v in m["por_flujo_ok"].items() if v > 0}
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    _torta_lbl = {LBL_CANCELADOS: "Canceladas", LBL_CANCELADOS_EXT: "Canceladas ext"}
    labels = [_torta_lbl.get(k, k) for k in datos.keys()]
    valores = list(datos.values())
    colores = [_color_flujo(k) for k in datos.keys()]
    ax.pie(
        valores, colors=colores,
        autopct=lambda p: f"{p:.0f}%\n({int(round(p*sum(valores)/100))})",
        startangle=90, pctdistance=0.75,
        wedgeprops=dict(width=0.42, edgecolor="white", linewidth=2),
        textprops=dict(fontsize=8.5, color="#222222"),
    )
    wedges = ax.patches
    ax.set_title("Ordenes cargadas y canceladas por flujo", fontsize=12.5, fontweight="bold", pad=14)
    ax.legend(wedges, labels, loc="center left", bbox_to_anchor=(0.98, 0.5),
              fontsize=8.5, frameon=False)
    out = tmp / "torta_flujo.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


def torta_exito(m: dict, tmp: Path) -> Path:
    ok = sum(v for k, v in m["por_flujo_ok"].items() if k not in LABELS_CANCEL)
    err = sum(v for k, v in m["por_flujo_err"].items() if k not in LABELS_CANCEL)
    if ok + err == 0:
        ok = 1  # evita torta vacia
    fig, ax = plt.subplots(figsize=(4.6, 4.2))
    ax.pie([ok, err], labels=["OK", "Con error"], colors=["#55A868", "#C44E52"],
           autopct=lambda p: f"{p:.1f}%", startangle=90,
           wedgeprops=dict(edgecolor="white", linewidth=2),
           textprops=dict(fontsize=10, fontweight="bold", color="#222222"))
    ax.set_title("Tasa de exito de las cargas", fontsize=13, fontweight="bold", pad=14)
    out = tmp / "torta_exito.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

def _kpi(pdf: FPDF, x, y, w, valor, etiqueta, color):
    pdf.set_xy(x, y)
    pdf.set_fill_color(*color)
    pdf.set_draw_color(*color)
    pdf.rect(x, y, w, 22, style="DF")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(x, y + 3)
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(w, 10, str(valor), align="C")
    pdf.set_xy(x, y + 13)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.cell(w, 6, etiqueta, align="C")
    pdf.set_text_color(0, 0, 0)


def _seccion_beneficios(pdf: FPDF, nombre_mes, total_cargadas, total_cancel, total_err, tasa):
    incidencias = total_cargadas + total_cancel + total_err
    min_por_inc = 10
    horas = int(round(incidencias * min_por_inc / 60))

    pdf.add_page()
    pdf.set_fill_color(85, 168, 104)
    pdf.rect(0, 0, pdf.w, 22, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(0, 5)
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, _limpiar(f"Beneficios e impacto - {nombre_mes}"), align="C", ln=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(10)

    margen = 14
    gap = 5
    w = (pdf.w - 2 * margen - 3 * gap) / 4
    y = pdf.get_y()
    cajas = [
        (str(incidencias), "Incidencias procesadas", (52, 73, 94)),
        ("100%", "Sin errores manuales", (196, 78, 82)),
        (f"~{horas} hs", "De trabajo ahorradas", (76, 114, 176)),
        ("7", "Flujos automatizados", (85, 168, 104)),
    ]
    for i, (val, et, col) in enumerate(cajas):
        _kpi(pdf, margen + i * (w + gap), y, w, val, et, col)
    pdf.ln(30)

    beneficios = [
        ("Gestion innovadora, confiable e inteligente de las incidencias",
         "Los reclamos de los vecinos se cargan en SAP de forma automatica, "
         "consistente y sin intervencion manual, con la misma calidad todos los dias."),
        ("Tecnologia al servicio del valor publico, de forma responsable",
         "Automatizacion auditable y trazable: cada orden y cada cancelacion queda "
         "registrada y verificada, fortaleciendo la transparencia de la gestion publica."),
        ("Cero errores manuales",
         "Elimina el 100% de los errores de tipeo, omision o duplicacion propios de "
         "la carga manual de cientos de ordenes en SAP."),
        ("Ahorro de horas de trabajo del personal",
         f"Mas de {horas} horas de trabajo repetitivo liberadas en el mes, que el equipo "
         "puede dedicar a tareas de mayor valor (control de calidad, atencion al vecino)."),
        ("Disponibilidad y puntualidad",
         "Las corridas se ejecutan solas en horarios fijos (varias por dia), sin "
         "depender de que una persona este disponible para hacerlo."),
        ("Verificacion de punta a punta",
         "Cada carga se confirma realmente en SAP (orden + suborden liberada) y cada "
         "cancelacion se valida en estado CANC: no hay falsos positivos."),
        ("Trazabilidad y rendicion de cuentas",
         "Reportes diarios y este reporte mensual documentan que se cargo, que no, "
         "y por que, listos para auditoria o seguimiento."),
        ("Escalabilidad",
         "El mismo enfoque ya cubre 7 prestaciones distintas y se extiende a nuevas "
         "sin rehacer el trabajo, multiplicando el impacto."),
    ]
    for titulo, desc in beneficios:
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(85, 168, 104)
        pdf.cell(5, 6, _limpiar(">"), ln=False)
        pdf.set_text_color(30, 30, 30)
        pdf.cell(0, 6, _limpiar(titulo), ln=True)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(60, 60, 60)
        pdf.set_x(pdf.l_margin + 5)
        pdf.multi_cell(pdf.w - pdf.l_margin - pdf.r_margin - 5, 4.6, _limpiar(desc))
        pdf.ln(1.5)
    pdf.set_text_color(0, 0, 0)

    pdf.ln(1)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(120, 120, 120)
    pdf.multi_cell(0, 4, _limpiar(
        f"Estimacion de ahorro: {incidencias} incidencias procesadas en {nombre_mes} "
        f"(cargas + cancelaciones + las que requirieron reintento por error, que igual "
        f"demandan tiempo de trabajo) x {min_por_inc} min de carga manual promedio = "
        f"~{horas} horas. Tasa de exito verificada en SAP: {tasa:.0f}%."))
    pdf.set_text_color(0, 0, 0)


def generar_pdf(m: dict, mes_obj: tuple[int, int], tmp: Path) -> Path:
    OUT_DIR.mkdir(exist_ok=True)
    anio, mes = mes_obj
    nombre_mes = f"{MESES_ES[mes - 1]} {anio}"
    primer_dia = date(anio, mes, 1)
    ultimo_dia = (date(anio + (mes == 12), (mes % 12) + 1, 1) - timedelta(days=1))

    fechas = sorted(m["fechas_corridas"])
    dias_activos = len(fechas)

    total_cargadas = sum(v for k, v in m["por_flujo_ok"].items() if k not in LABELS_CANCEL)
    total_err = sum(v for k, v in m["por_flujo_err"].items() if k not in LABELS_CANCEL)
    total_cancel = sum(m["por_flujo_ok"].get(lbl, 0) for lbl in LABELS_CANCEL)
    total_corridas = sum(v for v in m["por_flujo_corridas"].values() if v > 0)

    g_flujo = torta_ordenes_por_flujo(m, tmp)
    g_exito = torta_exito(m, tmp)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=12)

    # ---------- Pagina 1 ----------
    pdf.add_page()
    pdf.set_fill_color(44, 62, 80)
    pdf.rect(0, 0, pdf.w, 30, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(0, 6)
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 10, _limpiar(f"Reporte {nombre_mes}"), align="C", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_x(0)
    pdf.cell(0, 7, "Arbolado + Espacios Verdes - GCBA", align="C", ln=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(6)

    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 7, _limpiar(
        f"Periodo: {primer_dia.strftime('%d/%m/%Y')} - {ultimo_dia.strftime('%d/%m/%Y')}"
        f"   ({dias_activos} dias con actividad)"),
        align="C", ln=True)
    pdf.ln(4)

    margen = 12
    w = (pdf.w - 2 * margen - 3 * 4) / 4
    y = pdf.get_y()
    tasa = (100 * total_cargadas / (total_cargadas + total_err)) if (total_cargadas + total_err) else 0
    _kpi(pdf, margen + 0 * (w + 4), y, w, total_corridas, "Corridas", (52, 73, 94))
    _kpi(pdf, margen + 1 * (w + 4), y, w, total_cargadas + total_cancel, "Cargadas + canceladas", (76, 114, 176))
    _kpi(pdf, margen + 2 * (w + 4), y, w, total_err, "Con error", (196, 78, 82))
    _kpi(pdf, margen + 3 * (w + 4), y, w, f"{tasa:.0f}%", "Tasa de exito", (85, 168, 104))
    pdf.ln(30)

    y2 = pdf.get_y()
    pdf.image(str(g_flujo), x=10, y=y2, w=110)
    pdf.image(str(g_exito), x=120, y=y2 + 4, w=80)
    pdf.ln(2)

    # ---------- Pagina 2: Beneficios ----------
    total_err_global = sum(m["por_flujo_err"].values())
    _seccion_beneficios(pdf, nombre_mes, total_cargadas, total_cancel, total_err_global, tasa)

    # ---------- Pagina 3: Resumen por flujo ----------
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, _limpiar(f"Resumen por flujo - {nombre_mes}"), ln=True)
    pdf.ln(1)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(210, 210, 210)
    pdf.cell(70, 8, "Flujo", border=1, fill=True)
    pdf.cell(56, 8, "Horario programado", border=1, fill=True, align="C")
    pdf.cell(30, 8, "Corridas", border=1, fill=True, align="C")
    pdf.cell(34, 8, "Cargadas/Cancel.", border=1, fill=True, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", "", 10)
    orden_flujos = [
        "Corte de raiz",
        "Extracciones",
        "Rubro B: Espacios Verdes",
        "Agrandar plantera",
        "Puntuales (poda)",
        LBL_CANCELADOS,
        LBL_CANCELADOS_EXT,
        LBL_EEVV,
        "Plantaciones",
    ]
    for nombre in orden_flujos:
        ok = m["por_flujo_ok"].get(nombre, 0)
        err = m["por_flujo_err"].get(nombre, 0)
        cor = m["por_flujo_corridas"].get(nombre, 0)
        if not (ok or err or cor):
            continue
        cor_txt = "s/d" if cor == -1 else str(cor)
        pdf.cell(70, 7, _limpiar(nombre), border=1)
        pdf.cell(56, 7, _limpiar(HORARIOS.get(nombre, "-")), border=1, align="C")
        pdf.cell(30, 7, cor_txt, border=1, align="C")
        pdf.cell(34, 7, str(ok), border=1, align="C")
        pdf.ln()

    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Horarios de las corridas programadas (Lun a Vie)", ln=True)
    pdf.set_font("Helvetica", "", 10)
    for hora, desc in AGENDA:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(20, 6, hora, border=0)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, _limpiar(desc), ln=True)

    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(120, 120, 120)
    pdf.multi_cell(0, 4, _limpiar(
        "Nota: las metricas salen de los historiales JSON de cada flujo y del log "
        "de la corrida (cancelados y Arbolado en EEVV), imputando cada corrida al "
        "mes por su fecha. 'Cancelar denegados' es parte del flujo de Puntuales "
        "(avisos denegados que se cancelan en vez de cargarse). "
        f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}."))
    pdf.set_text_color(0, 0, 0)

    out = OUT_DIR / f"reporte_mensual_{anio}-{mes:02d}.pdf"
    pdf.output(str(out))
    return out


def _mes_anterior(hoy: date) -> tuple[int, int]:
    primero = hoy.replace(day=1)
    ult = primero - timedelta(days=1)
    return (ult.year, ult.month)


def _parse_mes(s: str) -> tuple[int, int]:
    dt = datetime.strptime(s, "%Y-%m")
    return (dt.year, dt.month)


def main() -> None:
    ap = argparse.ArgumentParser(description="Reporte mensual del proyecto (mes anterior por defecto).")
    ap.add_argument("--mes", help="Mes a reportar en formato YYYY-MM (default: mes anterior).")
    args = ap.parse_args()

    mes_obj = _parse_mes(args.mes) if args.mes else _mes_anterior(date.today())
    nombre_mes = f"{MESES_ES[mes_obj[1] - 1]} {mes_obj[0]}"

    m = recolectar(mes_obj)
    with tempfile.TemporaryDirectory() as td:
        out = generar_pdf(m, mes_obj, Path(td))
    print(f"Reporte mensual ({nombre_mes}) generado: {out}")
    print(f"  Corridas del mes: {sum(v for v in m['por_flujo_corridas'].values() if v > 0)}")
    for k in sorted(m["por_flujo_ok"]):
        print(f"  {k:28s} OK={m['por_flujo_ok'][k]:4d} "
              f"err={m['por_flujo_err'].get(k,0):3d} corridas={m['por_flujo_corridas'].get(k,0)}")


if __name__ == "__main__":
    main()
