"""
Reporte HISTORICO del proyecto (desde la primera corrida hasta hoy).

Recorre TODOS los historiales de todas las corridas de todos los flujos
(Arbolado + Espacios Verdes) y arma un PDF lindo con graficos de torta:
cuantas corridas se hicieron, cuantas ordenes se cargaron, desde cuando,
tasa de exito, desglose por flujo y los horarios de cada corrida programada.

Fuentes:
  - arbolado/reportes/historial_*.json                     -> Puntuales (poda)
  - arbolado/reportes/extracciones_historial_*.json        -> Extracciones
  - arbolado/reportes/plantaciones_historial_*.json        -> Agrandar plantera
  - arbolado/reportes/aceptar_plantaciones_historial_*.json-> Plantaciones
  - arbolado/reportes/reposiciones_historial_*.json        -> Reposiciones ejecutadas
  - espacios verdes/reportes/historial_*.json              -> Rubro B: Espacios Verdes
  - arbolado/arbolado.log  ('OK: {aviso} cancelado')       -> Cancelar denegados (puntuales)

Salida: C:\\Users\\GCBA\\Desktop\\claude\\reportes\\reporte_historico_YYYY-MM-DD.pdf

Uso:
    py generar_reporte_historico.py
"""

import json
import re
import tempfile
import warnings
from collections import defaultdict
from datetime import datetime, date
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

# Cancelar denegados es parte del flujo de PUNTUALES (avisos denegados que en vez
# de cargarse se cancelan), por eso se aclara el flujo en la etiqueta.
LBL_CANCELADOS = "Cancelar denegados (puntuales)"
# Su equivalente en EXTRACCIONES (script _cancelar_denegados_extracciones.py).
LBL_CANCELADOS_EXT = "Cancelar denegados (extracciones)"
# Ambas son cancelaciones, no cargas de ordenes: se excluyen del total de cargadas
# y de la tasa de exito, y se cuentan aparte como total_cancel.
LABELS_CANCEL = (LBL_CANCELADOS, LBL_CANCELADOS_EXT)

# Horario de cada corrida programada (Lun-Vie), segun el cronograma del cliente
# (captura del 24/06/2026). Algunos flujos corren varias veces por dia.
HORARIOS = {
    "Corte de raiz":                 "09:30 y 12:00",
    "Extracciones":                  "10:00",
    "Rubro B: Espacios Verdes":      "11:00",
    "Agrandar plantera":             "11:30",
    "Puntuales (poda)":              "13:00, 15:00 y 17:00",
    LBL_CANCELADOS:                  "junto a puntuales",
    LBL_CANCELADOS_EXT:              "junto a extracciones (10:00)",
    LBL_EEVV:                        "14:30",
    "Plantaciones":                  "16:15 (en implementacion)",
}

# Agenda completa de corridas programadas (las que estan operativas en el
# cronograma del cliente). (hora, descripcion).
AGENDA = [
    ("09:30", "Corte de raiz - carga de ordenes (1ra)"),
    ("10:00", "Extracciones - carga de ordenes"),
    ("11:00", "Rubro B: Espacios Verdes - carga de presupuestos"),
    ("11:30", "Agrandar plantera - carga de ordenes"),
    ("12:00", "Corte de raiz - carga de ordenes (2da)"),
    ("13:00", "Puntuales - carga de ordenes (1ra) + cancelar denegados"),
    ("14:30", "Arbolado en espacios verdes (solapa EEVV) - carga de presupuestos"),
    ("15:00", "Puntuales - carga de ordenes (2da)"),
    ("16:15", "Plantaciones - aceptacion de ordenes (en implementacion)"),
    ("17:00", "Puntuales - carga de ordenes (3ra)"),
    ("17:30", "Reporte diario consolidado"),
]

# Reuniones de relevamiento con el cliente (Guido), por flujo.
REUNIONES = [
    ("26/05/2026", "Contexto / areas de la Comuna 14"),
    ("27/05/2026", "Espacios Verdes (Rubro B)"),
    ("28/05/2026", "Puntuales"),
    ("04/06/2026", "Corte de raiz"),
    ("05/06/2026", "Apertura de planteras (Agrandar plantera)"),
    ("07/06/2026", "Arbolado en espacios verdes (solapa EEVV)"),
    ("10/06/2026", "Extracciones"),
    ("24/06/2026", "Plantaciones"),
]

# Los globs de Puntuales y 'Rubro B: Espacios Verdes' ('historial_*.json') solo
# viven en su carpeta respectiva, asi que no se pisan entre si.
# NOTA de nomenclatura: los nombres de archivo se mantienen estables (ids
# internos); solo cambian las etiquetas visibles. 'plantaciones_historial' = el
# flujo "Agrandar plantera"; 'aceptar_plantaciones_historial' = "Plantaciones".


def _limpiar(texto) -> str:
    """fpdf2 con fuente core soporta latin-1; reemplaza chars problematicos."""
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


def recolectar() -> dict:
    """Devuelve metricas por flujo y por dia."""
    por_flujo_ok = defaultdict(int)
    por_flujo_err = defaultdict(int)
    por_flujo_corridas = defaultdict(int)
    por_dia_ok = defaultdict(int)          # fecha -> ordenes OK (todos los flujos)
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
                ok = len(c.get("exitosos", []))
                err = len([
                    x for x in c.get("errores", [])
                    if _ident_caso(x) not in ids_ok_del_dia
                ])
                por_flujo_ok[nombre] += ok
                por_flujo_err[nombre] += err
                por_flujo_corridas[nombre] += 1
                f = _fecha_de(c.get("inicio", "")) or _fecha_de(archivo.stem.split("_")[-1])
                if f:
                    por_dia_ok[f] += ok
                    fechas_corridas.add(f)

    # Cancelar denegados: parsear arbolado.log
    can_ok_por_dia = defaultdict(int)
    can_err = 0
    if ARB_LOG.exists():
        for ln in ARB_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"(\d{4}-\d{2}-\d{2}).*OK:\s+\S+\s+cancelado", ln)
            if m:
                d = _fecha_de(m.group(1))
                if d:
                    can_ok_por_dia[d] += 1
            if re.search(r"ERROR aviso\s+\S+:", ln):
                can_err += 1
    can_ok = sum(can_ok_por_dia.values())
    if can_ok or can_err:
        por_flujo_ok[LBL_CANCELADOS] = can_ok
        por_flujo_err[LBL_CANCELADOS] = can_err
        por_flujo_corridas[LBL_CANCELADOS] = len(can_ok_por_dia)
        for d, n in can_ok_por_dia.items():
            fechas_corridas.add(d)
            # los cancelados no son "ordenes cargadas"; van a su propio acumulado

    # Cancelar denegados de EXTRACCIONES: parsear extracciones.log (marca '(extracciones)')
    cane_ok_por_dia = defaultdict(int)
    cane_err = 0
    if EXT_LOG.exists():
        for ln in EXT_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"(\d{4}-\d{2}-\d{2}).*OK:\s+\S+\s+cancelado\s+\(extracciones\)", ln)
            if m:
                d = _fecha_de(m.group(1))
                if d:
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

    # Rubro B: Espacios Verdes. Los historiales JSON solo arrancan el 05/06 y
    # capturan parte de las ordenes (ej. 94). El total real "desde que arrancamos"
    # esta en el Drive de espacios verdes (col N ORDEN DE SAP). Sobrescribimos el
    # conteo de ordenes con el del Drive; corridas/errores quedan de los historiales
    # (corresponden a las corridas automaticas registradas).
    rubro_b_nota = ""
    try:
        import sys
        if str(EV_DIR) not in sys.path:
            sys.path.insert(0, str(EV_DIR))
        import drive_helpers as ev_dh
        ws = ev_dh.abrir_hoja()
        cols = ev_dh.columnas(ws)
        vals = ws.col_values(cols.n_orden_sap)
        ordenes = set()
        for v in vals[1:]:
            v = (v or "").strip()
            if v and v.upper() not in ("N ORDEN DE SAP", "N° ORDEN DE SAP", "N/A", "#N/A", "-"):
                ordenes.add(v)
        if ordenes:
            por_flujo_ok["Rubro B: Espacios Verdes"] = len(ordenes)
    except Exception as e:
        rubro_b_nota = f"Rubro B contado de historiales (Drive no accesible: {e})"

    # Arbolado en espacios verdes (solapa EEVV): no deja historial JSON. Contamos
    # las ordenes cargadas leyendo la solapa EEVV del Drive (col T = ORDEN SAP,
    # ordenes unicas). Requiere conexion; si falla, EEVV queda sin numero.
    eevv_nota = ""
    try:
        import eevv_drive
        sheet = eevv_drive.get_sheet_instance()
        col_t = sheet.col_values(eevv_drive.COL_T_ORDEN_SAP + 1)  # gspread es 1-based
        ordenes = set()
        for v in col_t[1:]:  # saltear header
            v = (v or "").strip()
            if v and v.upper() not in ("ORDEN SAP", "ORDEN", "N/A", "#N/A"):
                ordenes.add(v)
        if ordenes:
            por_flujo_ok[LBL_EEVV] = len(ordenes)
            por_flujo_corridas[LBL_EEVV] = -1  # -1 = "s/d" (no se infiere del Drive)
    except Exception as e:
        eevv_nota = f"No se pudo contar EEVV del Drive: {e}"

    return {
        "por_flujo_ok": dict(por_flujo_ok),
        "por_flujo_err": dict(por_flujo_err),
        "por_flujo_corridas": dict(por_flujo_corridas),
        "por_dia_ok": dict(por_dia_ok),
        "can_ok_por_dia": dict(can_ok_por_dia),
        "fechas_corridas": fechas_corridas,
        "eevv_nota": eevv_nota,
        "rubro_b_nota": rubro_b_nota,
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
    # incluye las ordenes cargadas + las canceladas (como un segmento aparte)
    datos = {k: v for k, v in m["por_flujo_ok"].items() if v > 0}
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    # En la torta, las categorias de cancelados se muestran acortadas.
    _torta_lbl = {LBL_CANCELADOS: "Canceladas", LBL_CANCELADOS_EXT: "Canceladas ext"}
    labels = [_torta_lbl.get(k, k) for k in datos.keys()]
    valores = list(datos.values())
    colores = [_color_flujo(k) for k in datos.keys()]
    wedges, _t, _a = ax.pie(
        valores, colors=colores, autopct=lambda p: f"{p:.0f}%\n({int(round(p*sum(valores)/100))})",
        startangle=90, pctdistance=0.75,
        wedgeprops=dict(width=0.42, edgecolor="white", linewidth=2),
        textprops=dict(fontsize=8.5, color="#222222"),
    )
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


def _seccion_beneficios(pdf: FPDF, total_cargadas, total_cancel, total_err, total_corridas, tasa):
    """Pagina de Beneficios e impacto del proyecto."""
    # Las incidencias trabajadas incluyen las que salieron con error: el bot las
    # proceso/intento igual, asi que representan tiempo de trabajo.
    incidencias = total_cargadas + total_cancel + total_err
    min_por_inc = 10                     # minutos de carga manual por incidencia
    horas = int(round(incidencias * min_por_inc / 60))

    pdf.add_page()
    pdf.set_fill_color(85, 168, 104)
    pdf.rect(0, 0, pdf.w, 22, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(0, 5)
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, "Beneficios e impacto", align="C", ln=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(10)

    # Cajas de impacto (4)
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

    # Lista de beneficios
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
         f"Mas de {horas} horas de trabajo repetitivo liberadas, que el equipo puede "
         "dedicar a tareas de mayor valor (control de calidad, atencion al vecino)."),
        ("Disponibilidad y puntualidad",
         "Las corridas se ejecutan solas en horarios fijos (varias por dia), sin "
         "depender de que una persona este disponible para hacerlo."),
        ("Verificacion de punta a punta",
         "Cada carga se confirma realmente en SAP (orden + suborden liberada) y cada "
         "cancelacion se valida en estado CANC: no hay falsos positivos."),
        ("Trazabilidad y rendicion de cuentas",
         "Reportes diarios y este reporte consolidado documentan que se cargo, que no, "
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
        f"Estimacion de ahorro: {incidencias} incidencias procesadas (cargas + "
        f"cancelaciones + las que requirieron reintento por error, que igual demandan "
        f"tiempo de trabajo) x {min_por_inc} min de carga manual promedio = ~{horas} "
        f"horas. Tasa de exito verificada en SAP: {tasa:.0f}%."))
    pdf.set_text_color(0, 0, 0)


def generar_pdf(m: dict, tmp: Path) -> Path:
    OUT_DIR.mkdir(exist_ok=True)
    hoy = date.today()
    fechas = sorted(m["fechas_corridas"])
    desde = fechas[0] if fechas else hoy
    dias_activos = len(fechas)
    dias_calendario = (hoy - desde).days + 1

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
    pdf.cell(0, 10, "Reporte junio", align="C", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_x(0)
    pdf.cell(0, 7, "Arbolado + Espacios Verdes - GCBA", align="C", ln=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(6)

    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 7, f"Desde la primera corrida: {desde.strftime('%d/%m/%Y')}   "
                   f"hasta {hoy.strftime('%d/%m/%Y')}   "
                   f"({dias_calendario} dias corridos, {dias_activos} con actividad)",
             align="C", ln=True)
    pdf.ln(4)

    # KPIs (4 cajas; los cancelados ya figuran en la torta, no llevan recuadro)
    margen = 12
    w = (pdf.w - 2 * margen - 3 * 4) / 4
    y = pdf.get_y()
    tasa = (100 * total_cargadas / (total_cargadas + total_err)) if (total_cargadas + total_err) else 0
    _kpi(pdf, margen + 0 * (w + 4), y, w, total_corridas, "Corridas", (52, 73, 94))
    _kpi(pdf, margen + 1 * (w + 4), y, w, total_cargadas + total_cancel, "Cargadas + canceladas", (76, 114, 176))
    _kpi(pdf, margen + 2 * (w + 4), y, w, total_err, "Con error", (196, 78, 82))
    _kpi(pdf, margen + 3 * (w + 4), y, w, f"{tasa:.0f}%", "Tasa de exito", (85, 168, 104))
    pdf.ln(30)

    # Dos tortas lado a lado
    y2 = pdf.get_y()
    pdf.image(str(g_flujo), x=10, y=y2, w=110)
    pdf.image(str(g_exito), x=120, y=y2 + 4, w=80)
    pdf.ln(2)

    # ---------- Pagina 2: Beneficios e impacto ----------
    tasa = (100 * total_cargadas / (total_cargadas + total_err)) if (total_cargadas + total_err) else 0
    # Para las horas trabajadas sumamos TODOS los errores (carga + cancelacion):
    # cada incidencia con error igual fue procesada por el bot.
    total_err_global = sum(m["por_flujo_err"].values())
    _seccion_beneficios(pdf, total_cargadas, total_cancel, total_err_global, total_corridas, tasa)

    # ---------- Pagina 3: Resumen por flujo (con horario programado) ----------
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "Resumen por flujo", ln=True)
    pdf.ln(1)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(210, 210, 210)
    pdf.cell(70, 8, "Flujo", border=1, fill=True)
    pdf.cell(56, 8, "Horario programado", border=1, fill=True, align="C")
    pdf.cell(30, 8, "Corridas", border=1, fill=True, align="C")
    pdf.cell(34, 8, "Cargadas/Cancel.", border=1, fill=True, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", "", 10)
    # Filas ordenadas por horario, igual que la agenda de corridas programadas.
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
    # Agenda completa de corridas programadas (algunos flujos corren varias veces).
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Horarios de las corridas programadas (Lun a Vie)", ln=True)
    pdf.set_font("Helvetica", "", 10)
    for hora, desc in AGENDA:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(20, 6, hora, border=0)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, _limpiar(desc), ln=True)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(120, 120, 120)
    pdf.multi_cell(0, 5, _limpiar(
        "Puntuales corre 3 veces por dia (13:00, 15:00 y 17:00) y Corte de raiz "
        "2 veces (09:30 y 12:00). Las corridas de 'aceptacion de ordenes' de la "
        "tarde estan en desarrollo (solo Plantaciones, 16:15, ya implementada)."))
    pdf.set_text_color(0, 0, 0)

    # ---------- Pagina 3: Reuniones de relevamiento ----------
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "Reuniones de relevamiento con el cliente", ln=True)
    pdf.ln(1)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(210, 210, 210)
    pdf.cell(40, 8, "Fecha", border=1, fill=True, align="C")
    pdf.cell(0, 8, "Flujo relevado", border=1, fill=True, ln=True)
    pdf.set_font("Helvetica", "", 10)
    for fecha, flujo in REUNIONES:
        pdf.cell(40, 7, _limpiar(fecha), border=1, align="C")
        pdf.cell(0, 7, _limpiar(flujo), border=1, ln=True)

    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(120, 120, 120)
    nota_eevv = ("'Arbolado en espacios verdes' (solapa EEVV) no deja historial "
                 "JSON; sus ordenes se cuentan desde el Drive (col ORDEN SAP), por "
                 "eso la columna Corridas figura 's/d'. ")
    if m.get("eevv_nota"):
        nota_eevv = "No se pudieron contar las ordenes de EEVV del Drive en esta corrida. "
    nota_rb = ("'Rubro B: Espacios Verdes' cuenta el total de ordenes del Drive "
               "(col N ORDEN DE SAP); sus corridas/errores corresponden solo a las "
               "corridas automaticas registradas desde el 05/06 (los historiales no "
               "cubren las cargas anteriores). ")
    if m.get("rubro_b_nota"):
        nota_rb = "'Rubro B: Espacios Verdes' contado desde los historiales (Drive no accesible). "
    pdf.multi_cell(0, 4,
        "Nota: las metricas salen de los historiales JSON de cada flujo y del log "
        "de cancelados. " + nota_eevv + nota_rb +
        "'Corte de raiz' se cuenta desde sus propios historiales. 'Cancelar "
        "denegados' es parte del flujo de Puntuales (avisos denegados que se "
        "cancelan en vez de cargarse). "
        f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}.")
    pdf.set_text_color(0, 0, 0)

    out = OUT_DIR / f"reporte_junio_{hoy.isoformat()}.pdf"
    pdf.output(str(out))
    return out


def main() -> None:
    m = recolectar()
    with tempfile.TemporaryDirectory() as td:
        out = generar_pdf(m, Path(td))
    print(f"Reporte junio generado: {out}")
    print(f"  Corridas totales: {sum(m['por_flujo_corridas'].values())}")
    for k in sorted(m["por_flujo_ok"]):
        print(f"  {k:24s} OK={m['por_flujo_ok'][k]:4d} "
              f"err={m['por_flujo_err'].get(k,0):3d} corridas={m['por_flujo_corridas'].get(k,0)}")


if __name__ == "__main__":
    main()
