"""
Reporte diario CONSOLIDADO de todas las corridas (Arbolado + Espacios Verdes).

Junta en un solo PDF el resultado del dia de todos los flujos:
  - Puntuales (poda)            -> reportes/historial_YYYY-MM-DD.json
  - Extracciones                -> reportes/extracciones_historial_YYYY-MM-DD.json
  - Agrandar plantera           -> reportes/plantaciones_historial_YYYY-MM-DD.json
  - Plantaciones                -> reportes/aceptar_plantaciones_historial_YYYY-MM-DD.json
  - Reposiciones ejecutadas     -> reportes/reposiciones_historial_YYYY-MM-DD.json
  - Poda lineal                 -> ../reportes/poda_lineal_historial_YYYY-MM-DD.json
  - Carga de poda lineal        -> ../reportes/carga_poda_lineal_historial_YYYY-MM-DD.json
  - Puntuales sin aviso (Niño)  -> ../reportes/puntuales_sin_aviso_historial_YYYY-MM-DD.json
  - Bajada de reclamos          -> ../reportes/bajada_reclamos_historial_YYYY-MM-DD.json
  - Cancelar denegados          -> arbolado.log  (no tiene JSON propio; se parsea)
  - Arbolado en espacios verdes -> arbolado.log  (solapa EEVV; se parsea)
  - Rubro B: Espacios Verdes    -> ../espacios verdes/ultima_corrida.json

NOTA de nomenclatura: los nombres de archivo se mantienen estables (son ids
internos); solo cambian las etiquetas visibles. "plantaciones_historial" = el
flujo que ahora se llama "Agrandar plantera"; "aceptar_plantaciones_historial" =
el que ahora se llama "Plantaciones".

Para cada flujo muestra: si corrio, cuantas ordenes se cargaron OK (con sus
numeros), cuantas fallaron y el motivo del error.

Salida: C:\\Users\\GCBA\\Desktop\\claude\\reportes\\reporte_consolidado_YYYY-MM-DD.pdf

Uso:
    py generar_reporte_diario.py                # dia de hoy
    py generar_reporte_diario.py --fecha 2026-06-24
"""

import argparse
import json
import re
import warnings
from datetime import datetime, date
from pathlib import Path

from fpdf import FPDF

# fpdf2 deprecto el parametro ln= (lo seguimos usando, igual que report_pdf.py).
# Silenciamos el warning para no ensuciar el log del scheduler.
warnings.filterwarnings("ignore", category=DeprecationWarning)

# --- Rutas absolutas (el script corre desde Task Scheduler, cwd no garantizado) ---
BASE = Path(r"C:\Users\GCBA\Desktop\claude")
ARB = BASE / "arbolado"
ARB_REP = ARB / "reportes"
ARB_LOG = ARB / "arbolado.log"
EXT_LOG = ARB / "extracciones.log"
EV_DIR = BASE / "espacios verdes"
EV_ULTIMA = EV_DIR / "ultima_corrida.json"
OUT_DIR = BASE / "reportes"

FLUJO_INTERVENCION = "Problemas de intervención"
FLUJO_BAJADA = "Bajada de reclamos (de SAP al Drive)"
FLUJO_BAJADA_RU = "Bajada de reclamos · Resoluciones Urbanas"
# No cargan órdenes: van en el resumen y en el detalle, pero no suman al "Total del
# día" (mismo criterio que el mensual, 15/12/2026).
FLUJOS_SIN_ORDENES = (FLUJO_INTERVENCION, FLUJO_BAJADA, FLUJO_BAJADA_RU)

# Flujos que dejan historial JSON estructurado: (nombre visible, prefijo de archivo)
FLUJOS_JSON = [
    # Nomenclatura del 14/12/2026: "Carga de órdenes · X" (orden programada) / "Aceptación · X" (aceptada).
    ("Carga de órdenes · Puntuales", "historial"),
    ("Carga de órdenes · Extracciones", "extracciones_historial"),
    # Corte de raíz faltaba en este reporte (lo tenía sólo el mensual): auditoría
    # de flujos del 16/12/2026. Su historial vive en corte-raiz/reportes.
    ("Carga de órdenes · Corte de raíz", "historial", BASE / "corte-raiz" / "reportes"),
    ("Carga de órdenes · Agrandar plantera", "plantaciones_historial"),
    ("Aceptación · Plantaciones", "aceptar_plantaciones_historial"),
    # L-V 14:30 desde el 14/12/2026 (antes semanal, lunes 09:00).
    ("Aceptación · Reposiciones ejecutadas", "reposiciones_historial"),
    # Poda lineal (13/12/2026): su historial vive en claude/reportes, no en arbolado.
    ("Aceptación · Poda lineal", "poda_lineal_historial", OUT_DIR),
    # Carga de órdenes de poda lineal (22/12/2026): el relevamiento, queda en OPER.
    ("Carga de órdenes · Poda lineal", "carga_poda_lineal_historial", OUT_DIR),
    # Puntuales aceptados (14/12/2026): tarea propia, 14:45.
    ("Aceptación · Puntuales aceptados", "puntuales_aceptados_historial", OUT_DIR),
    # Emergencias de poda (11:30) y aceptación de extracciones (15:45), 15/12/2026.
    ("Aceptación · Emergencias de poda", "emergencias_poda_historial", OUT_DIR),
    ("Aceptación · Extracciones", "aceptar_extracciones_historial", OUT_DIR),
    # Rubro B arbolado y aceptación de corte de raíz (16/12/2026), a mano por ahora.
    ("Aceptación · Rubro B arbolado", "rubro_b_historial", OUT_DIR),
    ("Aceptación · Corte de raíz", "aceptar_corte_raiz_historial", OUT_DIR),
    # Resoluciones Urbanas (21/12/2026), a mano por ahora: aviso + RURE + RUME.
    ("Carga de órdenes · Fachada", "ru_fachadas_historial", OUT_DIR),
    ("Carga de órdenes · Vereda", "ru_veredas_historial", OUT_DIR),
    # Problemas de intervención (14/12/2026): no crea órdenes; deriva o cancela.
    (FLUJO_INTERVENCION, "intervencion_historial", OUT_DIR),
    # Puntuales sin aviso (fenómeno del Niño): faltaba en este reporte; tarea propia
    # 14:30 desde el 14/12/2026.
    ("Aceptación · Puntuales sin aviso (fenómeno del Niño)", "puntuales_sin_aviso_historial", OUT_DIR),
    # Bajada de reclamos (15/12/2026): 09:00, 12:00 y 19:00. Por eso el reporte
    # corre a las 19:30: tiene que incluir todas las corridas del día.
    (FLUJO_BAJADA, "bajada_reclamos_historial", OUT_DIR),
    # Bajada de reclamos de RU (29/12/2026): 09:15, a Cuadrilla fachadas / veredas.
    (FLUJO_BAJADA_RU, "bajada_ru_historial", OUT_DIR),
]


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _limpiar(texto) -> str:
    """fpdf2 con fuente core soporta latin-1; reemplaza chars problematicos."""
    if not isinstance(texto, str):
        texto = str(texto)
    return texto.encode("latin-1", errors="replace").decode("latin-1")


def _ident(d: dict) -> str:
    """Identificador legible de una fila (aviso, direccion o nro de fila)."""
    for k in ("aviso", "direccion", "espacio"):
        v = d.get(k)
        if v:
            return str(v)
    for k in ("fila", "row"):
        v = d.get(k)
        if v not in (None, ""):
            return f"fila {v}"
    return "-"


def _orden(d: dict) -> str:
    for k in ("orden", "arre", "iw31"):
        v = d.get(k)
        if v:
            return str(v)
    return ""


def _arme(d: dict) -> str:
    for k in ("arme", "iw36"):
        v = d.get(k)
        if v:
            return str(v)
    return ""


# ---------------------------------------------------------------------------
# Lectura de fuentes
# ---------------------------------------------------------------------------

def leer_flujo_json(prefijo: str, dia: date, carpeta: Path = ARB_REP) -> dict:
    """Devuelve {corrio, ok:[...], err:[...], corridas, nota} de un flujo con JSON."""
    path = carpeta / f"{prefijo}_{dia.isoformat()}.json"
    if not path.exists():
        return {"corrio": False, "ok": [], "err": [], "corridas": 0,
                "nota": "Sin ordenes cargadas hoy (0 pendientes o no se corrio)."}
    try:
        corridas = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return {"corrio": False, "ok": [], "err": [], "corridas": 0,
                "nota": f"No se pudo leer el historial: {e}"}
    ok, err, por_corrida = [], [], []
    for c in corridas:
        hora = str(c.get("inicio", ""))[11:16]
        por_corrida.append((hora, len(c.get("exitosos", [])), len(c.get("errores", []))))
        for e in c.get("exitosos", []):
            ok.append({"id": _ident(e), "orden": _orden(e), "arme": _arme(e),
                       # Problemas de intervención no crea órdenes: dice qué hizo.
                       "direccion": str(e.get("direccion") or ""),
                       "hecho": ", ".join(str(e[k]) for k in ("sap", "drive") if e.get(k)),
                       # Bajada de reclamos: a qué solapa fue y en qué corrida.
                       "solapa": str(e.get("solapa") or ""), "hora": hora})
        for x in c.get("errores", []):
            err.append({"id": _ident(x), "motivo": x.get("error", "(sin detalle)")})

    # Un caso que fallo en una corrida y cargo en otra del MISMO dia no es un
    # error pendiente: ya esta cargado. Sin esto, el reporte le muestra a Guido
    # casos para revisar que en realidad no tienen nada que revisar — el 10/08 se
    # cayo SAP en mitad del lote de reposiciones y las 110 filas que quedaron a
    # medio procesar cargaron bien al relanzar, pero figuraban como 111 errores.
    ids_ok = {e["id"] for e in ok if e["id"] != "-"}
    err = [x for x in err if x["id"] not in ids_ok]

    return {"corrio": True, "ok": ok, "err": err, "corridas": len(corridas), "nota": "",
            "por_corrida": por_corrida}


def _lineas_log_del_dia(log_path: Path, dia: date) -> list[str]:
    if not log_path.exists():
        return []
    prefijo = dia.isoformat()  # los logs usan 'YYYY-MM-DD HH:MM:SS,mmm'
    out = []
    for ln in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if ln.startswith(prefijo):
            out.append(ln)
    return out


def leer_cancelados(dia: date) -> dict:
    """Parsea arbolado.log: 'OK: {aviso} cancelado' y 'ERROR aviso {aviso}: ...'."""
    lineas = _lineas_log_del_dia(ARB_LOG, dia)
    corrio = any("Cancelar denegados" in ln or "Cancelando aviso" in ln for ln in lineas)
    ok, err = [], []
    vistos_ok = set()
    for ln in lineas:
        m = re.search(r"OK:\s+(\S+)\s+cancelado", ln)
        if m and m.group(1) not in vistos_ok:
            vistos_ok.add(m.group(1))
            ok.append({"id": m.group(1), "orden": "", "arme": ""})
        m = re.search(r"ERROR aviso\s+(\S+):\s*(.*)", ln)
        if m:
            err.append({"id": m.group(1), "motivo": m.group(2) or "(sin detalle)"})
    nota = "" if corrio else "No se corrio la cancelacion de denegados hoy."
    return {"corrio": corrio, "ok": ok, "err": err, "corridas": 1 if corrio else 0, "nota": nota}


def leer_cancelados_extracciones(dia: date) -> dict:
    """Parsea extracciones.log: 'OK: {aviso} cancelado (extracciones)' + errores.

    Es el par del flujo de puntuales `leer_cancelados`, pero para la solapa
    EXTRACCIONES (script `_cancelar_denegados_extracciones.py`, que loguea a
    extracciones.log con la marca '(extracciones)')."""
    lineas = _lineas_log_del_dia(EXT_LOG, dia)
    corrio = any("Cancelar denegados EXTRACCIONES" in ln for ln in lineas)
    ok, err = [], []
    vistos_ok = set()
    for ln in lineas:
        m = re.search(r"OK:\s+(\S+)\s+cancelado\s+\(extracciones\)", ln)
        if m and m.group(1) not in vistos_ok:
            vistos_ok.add(m.group(1))
            ok.append({"id": m.group(1), "orden": "", "arme": ""})
        m = re.search(r"ERROR aviso\s+(\S+):\s*(.*)", ln)
        if m:
            err.append({"id": m.group(1), "motivo": m.group(2) or "(sin detalle)"})
    nota = "" if corrio else "No se corrio la cancelacion de denegados de extracciones hoy."
    return {"corrio": corrio, "ok": ok, "err": err, "corridas": 1 if corrio else 0, "nota": nota}


def leer_eevv(dia: date) -> dict:
    """Parsea arbolado.log: 'Presupuesto X: OK - IW31=.. IW36=..' + deteccion de 0 pendientes."""
    lineas = _lineas_log_del_dia(ARB_LOG, dia)
    # Detecta el header nuevo ("ARBOLADO EN ESPACIOS VERDES") y el viejo
    # ("ARBOLADO EEVV") para no perder corridas historicas del log.
    corrio = any(("ARBOLADO EN ESPACIOS VERDES" in ln or "ARBOLADO EEVV" in ln)
                 for ln in lineas)
    cero_pend = any(re.search(r"EEVV:\s*0 fila", ln) for ln in lineas)
    ok, err = [], []
    for ln in lineas:
        m = re.search(r"Presupuesto\s+(.+?):\s*OK.*IW31=(\S+)\s+IW36=(\S+)", ln)
        if m:
            ok.append({"id": f"Ppto {m.group(1)}", "orden": m.group(2), "arme": m.group(3)})
        m = re.search(r"Presupuesto\s+(.+?):\s*ERROR\s*(.*)", ln)
        if m:
            err.append({"id": f"Ppto {m.group(1)}", "motivo": m.group(2) or "(sin detalle)"})
    if not corrio:
        nota = "No se corrio Arbolado en espacios verdes (solapa EEVV) hoy."
    elif cero_pend and not ok and not err:
        nota = "Corrio sin pendientes (0 filas para procesar)."
    else:
        nota = ""
    return {"corrio": corrio, "ok": ok, "err": err, "corridas": 1 if corrio else 0, "nota": nota}


def leer_espacios_verdes(dia: date) -> dict:
    """Lee ultima_corrida.json de espacios verdes (si el timestamp es de hoy)."""
    if not EV_ULTIMA.exists():
        return {"corrio": False, "ok": [], "err": [], "corridas": 0,
                "nota": "Sin registro de corrida (ultima_corrida.json no existe)."}
    try:
        d = json.loads(EV_ULTIMA.read_text(encoding="utf-8"))
        ts = datetime.fromisoformat(d.get("timestamp", "")).date()
    except Exception as e:
        return {"corrio": False, "ok": [], "err": [], "corridas": 0,
                "nota": f"No se pudo leer ultima_corrida.json: {e}"}
    if ts != dia:
        return {"corrio": False, "ok": [], "err": [], "corridas": 0,
                "nota": f"La ultima corrida registrada es del {ts.isoformat()}, no de hoy."}
    n_ok = int(d.get("ok", 0) or 0)
    n_fail = int(d.get("fail", 0) or 0)
    pend = d.get("pendientes", "?")
    motivos = d.get("motivos", []) or []
    # EV no detalla numeros de orden en el JSON resumen; mostramos contadores + motivos.
    ok = [{"id": f"{n_ok} orden(es) cargada(s)", "orden": "", "arme": ""}] if n_ok else []
    err = [{"id": "Rubro B: Espacios Verdes", "motivo": m} for m in motivos] if n_fail else []
    nota = (f"Resumen del wrapper: OK={n_ok}, FAIL={n_fail}, pendientes sin procesar={pend}. "
            "(El JSON resumen de EV no incluye los numeros de orden; ver su PDF propio "
            "en 'espacios verdes/reportes/' para el detalle.)")
    return {"corrio": True, "ok": ok, "err": err, "corridas": 1, "nota": nota}


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

def _seccion_flujo(pdf: FPDF, nombre: str, data: dict) -> None:
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(0, 0, 0)
    n_ok, n_err = len(data["ok"]), len(data["err"])
    pdf.cell(0, 9, _limpiar(f"{nombre}  -  OK: {n_ok}  |  Errores: {n_err}"), ln=True)

    pdf.set_font("Helvetica", "", 10)
    if data["nota"]:
        pdf.set_text_color(90, 90, 90)
        pdf.multi_cell(0, 5, _limpiar(data["nota"]))
        pdf.set_text_color(0, 0, 0)
    if nombre in (FLUJO_BAJADA, FLUJO_BAJADA_RU) and data.get("por_corrida"):
        # Corre tres veces por día: cada corrida con lo suyo, también las que no
        # encontraron nada (si no, "0 reclamos" no se distingue de "no corrió").
        pdf.set_text_color(90, 90, 90)
        pdf.multi_cell(0, 5, _limpiar("Corridas: " + " · ".join(
            f"{h} ({n} copiado{'s' if n != 1 else ''}" + (f", {e} con error" if e else "") + ")"
            for h, n, e in data["por_corrida"])))
        pdf.set_text_color(0, 0, 0)

    # Cargados OK
    if data["ok"]:
        pdf.ln(1)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(0, 120, 0)
        pdf.cell(0, 6, _limpiar(f"Copiados al Drive ({n_ok})" if nombre in (FLUJO_BAJADA, FLUJO_BAJADA_RU)
                                 else f"Cargados correctamente ({n_ok})"), ln=True)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(225, 225, 225)
        if nombre in (FLUJO_BAJADA, FLUJO_BAJADA_RU):
            # No crea órdenes: el reclamo, a qué solapa del Drive fue y cuándo.
            pdf.cell(30, 6, "Aviso", border=1, fill=True)
            pdf.cell(80, 6, "Direccion", border=1, fill=True)
            pdf.cell(60, 6, "Solapa", border=1, fill=True)
            pdf.cell(0, 6, "Hora", border=1, fill=True, ln=True)
            pdf.set_font("Helvetica", "", 9)
            for e in data["ok"]:
                pdf.cell(30, 6, _limpiar(e["id"]), border=1)
                pdf.cell(80, 6, _limpiar(e.get("direccion", ""))[:45], border=1)
                pdf.cell(60, 6, _limpiar(e.get("solapa", ""))[:32], border=1)
                pdf.cell(0, 6, _limpiar(e.get("hora", "")), border=1, ln=True)
        elif nombre == FLUJO_INTERVENCION:
            # No crea órdenes: en vez de orden / ARME, qué se hizo con el reclamo.
            pdf.cell(75, 6, "Aviso / Direccion", border=1, fill=True)
            pdf.cell(0, 6, "Que se hizo", border=1, fill=True, ln=True)
            pdf.set_font("Helvetica", "", 9)
            for e in data["ok"]:
                ident = " - ".join(x for x in (e["id"], e.get("direccion", "")) if x)
                pdf.cell(75, 6, _limpiar(ident)[:48], border=1)
                pdf.cell(0, 6, _limpiar(e.get("hecho", ""))[:70], border=1, ln=True)
        else:
            pdf.cell(75, 6, "Aviso / Fila / Direccion", border=1, fill=True)
            pdf.cell(40, 6, "Orden / IW31", border=1, fill=True)
            pdf.cell(40, 6, "ARME / IW36", border=1, fill=True)
            pdf.ln()
            pdf.set_font("Helvetica", "", 9)
            for e in data["ok"]:
                pdf.cell(75, 6, _limpiar(e["id"])[:48], border=1)
                pdf.cell(40, 6, _limpiar(e["orden"]), border=1)
                pdf.cell(40, 6, _limpiar(e["arme"]), border=1)
                pdf.ln()

    # Errores
    if data["err"]:
        pdf.ln(1)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(180, 0, 0)
        pdf.cell(0, 6, _limpiar(f"Con error ({n_err})"), ln=True)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(225, 225, 225)
        pdf.cell(50, 6, "Aviso / Fila", border=1, fill=True)
        pdf.cell(0, 6, "Motivo", border=1, fill=True, ln=True)
        pdf.set_font("Helvetica", "", 9)
        ancho_motivo = pdf.w - pdf.l_margin - pdf.r_margin - 50
        for x in data["err"]:
            y0, x0 = pdf.get_y(), pdf.get_x()
            pdf.set_xy(x0 + 50, y0)
            pdf.multi_cell(ancho_motivo, 5, _limpiar(x["motivo"]), border=1)
            y1 = pdf.get_y()
            pdf.set_xy(x0, y0)
            pdf.cell(50, y1 - y0, _limpiar(x["id"])[:30], border=1)
            pdf.set_xy(x0, y1)

    pdf.ln(4)


def generar_pdf(dia: date, flujos: list[tuple[str, dict]]) -> Path:
    OUT_DIR.mkdir(exist_ok=True)
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Portada
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, _limpiar("Reporte diario consolidado"), ln=True, align="C")
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, _limpiar("Arbolado + Espacios Verdes - GCBA"), ln=True, align="C")
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 9, _limpiar(f"Dia: {dia.strftime('%d/%m/%Y')}"), ln=True, align="C")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 6, _limpiar(f"Generado: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"),
             ln=True, align="C")
    pdf.ln(4)

    tot_ok = sum(len(d["ok"]) for n, d in flujos if n not in FLUJOS_SIN_ORDENES)
    tot_err = sum(len(d["err"]) for n, d in flujos if n not in FLUJOS_SIN_ORDENES)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, _limpiar(f"Total del dia:  OK = {tot_ok}   |   Errores = {tot_err}"), ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, _limpiar("(ordenes cargadas, aceptadas y canceladas; sin contar los flujos "
                            "que no cargan ordenes: intervencion y bajada de reclamos)"), ln=True)
    pdf.ln(2)

    # Tabla resumen por flujo
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(210, 210, 210)
    pdf.cell(90, 7, "Flujo", border=1, fill=True)
    pdf.cell(25, 7, "Corrio", border=1, fill=True, align="C")
    pdf.cell(25, 7, "OK", border=1, fill=True, align="C")
    pdf.cell(25, 7, "Errores", border=1, fill=True, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for nombre, d in flujos:
        corrio = "Si" if d["corrio"] else "No"
        pdf.cell(90, 6, _limpiar(nombre), border=1)
        pdf.cell(25, 6, corrio, border=1, align="C")
        if d["err"]:
            pdf.set_text_color(180, 0, 0)
        pdf.cell(25, 6, str(len(d["ok"])), border=1, align="C")
        pdf.cell(25, 6, str(len(d["err"])), border=1, align="C")
        pdf.set_text_color(0, 0, 0)
        pdf.ln()
    pdf.ln(6)

    # Detalle por flujo
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 10, _limpiar("Detalle por flujo"), ln=True)
    pdf.ln(1)
    for nombre, d in flujos:
        _seccion_flujo(pdf, nombre, d)

    out = OUT_DIR / f"reporte_consolidado_{dia.isoformat()}.pdf"
    pdf.output(str(out))
    return out


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Reporte diario consolidado de todas las corridas")
    ap.add_argument("--fecha", type=str, default=None, help="YYYY-MM-DD (default: hoy)")
    args = ap.parse_args()
    dia = date.fromisoformat(args.fecha) if args.fecha else date.today()

    flujos: list[tuple[str, dict]] = []
    for nombre, prefijo, *carpeta in FLUJOS_JSON:
        flujos.append((nombre, leer_flujo_json(prefijo, dia, *carpeta)))
    flujos.append(("Cancelar denegados", leer_cancelados(dia)))
    flujos.append(("Cancelados extracciones", leer_cancelados_extracciones(dia)))
    flujos.append(("Carga de órdenes · Arbolado en espacios verdes", leer_eevv(dia)))
    flujos.append(("Carga de órdenes · Rubro B: Espacios Verdes", leer_espacios_verdes(dia)))

    out = generar_pdf(dia, flujos)

    print(f"Reporte consolidado generado: {out}")
    for nombre, d in flujos:
        print(f"  {nombre:30s} corrio={'Si' if d['corrio'] else 'No':3s} "
              f"OK={len(d['ok'])} err={len(d['err'])}")


if __name__ == "__main__":
    main()
