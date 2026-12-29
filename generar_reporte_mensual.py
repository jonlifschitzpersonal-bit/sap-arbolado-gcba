"""
Reporte MENSUAL del proyecto (un mes calendario; por defecto el mes ANTERIOR).

Pensado para correr automaticamente el dia 1 de cada mes: el 01/07 genera el
reporte de junio, el 01/08 el de julio, etc.

A diferencia del reporte historico (acumulado desde la 1ra corrida), este filtra
TODAS las metricas por el mes objetivo usando fuentes con fecha:
  - arbolado/reportes/historial_*.json                     -> Puntuales (poda)
  - reportes/puntuales_sin_aviso_historial_*.json          -> Puntuales - Fenómeno del Niño
  - reportes/poda_lineal_historial_*.json                  -> Poda lineal
  - reportes/carga_poda_lineal_historial_*.json            -> Carga de poda lineal
  - reportes/emergencias_poda_historial_*.json             -> Emergencias de poda
  - reportes/aceptar_extracciones_historial_*.json         -> Aceptación de extracciones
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
import sys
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
FIRMA_SVG = BASE / "arbolado" / "assets" / "firma_jonathan.svg"

# --- Telegram y estado de envío (módulos compartidos en claude\_alertas) ------
# Import defensivo, igual que en `_alertar.py`: si la carpeta no está, el PDF se
# genera lo mismo y sólo se pierde el envío.
#
# Hasta el 18/08/2026 este reporte SÓLO dejaba el PDF en `reportes\` y no lo
# mandaba a ningún lado: había que acordarse de ir a buscarlo. Ahora sale por
# Telegram como el semanal.
_DIR_ALERTAS = BASE / "_alertas"
try:
    if str(_DIR_ALERTAS) not in sys.path:
        sys.path.insert(0, str(_DIR_ALERTAS))
    from reportes_estado import marcar_enviado, ya_enviado
    from telegram import enviar_documento
except Exception as _e:  # pragma: no cover
    enviar_documento = None
    marcar_enviado = ya_enviado = None
    print(f"(Telegram no disponible: {_e})")

MESES_ES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]

# Nomenclatura de cara al cliente (Jonathan, 14/12/2026): "Carga de órdenes · X"
# si la orden queda programada, "Aceptación · X" si queda aceptada (REOK/ACEP).
LBL_NINO = "Aceptación · Puntuales sin aviso (fenómeno del Niño)"
LBL_PODA_LINEAL = "Aceptación · Poda lineal"
# 22/12/2026 (videollamada con Alexis): el relevamiento, la orden queda en OPER.
LBL_CARGA_PODA_LINEAL = "Carga de órdenes · Poda lineal"
LBL_EMERGENCIAS = "Aceptación · Emergencias de poda"
LBL_ACEPTAR_EXTRACCIONES = "Aceptación · Extracciones"
LBL_ACEPTADOS = "Aceptación · Puntuales aceptados"
LBL_PUNTUALES = "Carga de órdenes · Puntuales"
LBL_CORTE_RAIZ = "Carga de órdenes · Corte de raíz"
LBL_EXTRACCIONES = "Carga de órdenes · Extracciones"
LBL_PLANTERA = "Carga de órdenes · Agrandar plantera"
LBL_PLANTACIONES = "Aceptación · Plantaciones"
LBL_REPOSICIONES = "Aceptación · Reposiciones ejecutadas"
LBL_RUBRO_B = "Carga de órdenes · Rubro B: Espacios Verdes"
# 16/12/2026 (videollamada con Alexis). "Rubro B arbolado" NO es el de arriba: es la
# solapa RUBRO B del Sheet de arbolado.
LBL_RUBRO_B_ARBOLADO = "Aceptación · Rubro B arbolado"
LBL_ACEPTAR_CORTE_RAIZ = "Aceptación · Corte de raíz"
# 21/12/2026 (videollamada con Guido): Resoluciones Urbanas, proyecto propio.
LBL_RU_FACHADAS = "Carga de órdenes · Fachada"
LBL_RU_VEREDAS = "Carga de órdenes · Vereda"

# Flujos con historial JSON: nombre -> (carpeta, glob, color)
FLUJOS_JSON = [
    (LBL_PUNTUALES,          ARB_REP, "historial_*.json",                     "#4C72B0"),
    # Puntuales SIN aviso (main_puntuales_sin_aviso.py, desde el 24/11/2026). Corre
    # dentro de la tarea de puntuales, pero en el reporte va como flujo propio
    # (pedido de Jonathan, 01/12/2026). Su historial vive en claude/reportes/,
    # no en arbolado/reportes/. Sólo deja historial cuando tuvo algo que crear.
    (LBL_NINO,                    OUT_DIR, "puntuales_sin_aviso_historial_*.json", "#2E8B8B"),
    # Poda lineal (main_poda_lineal.py, desde el 13/12/2026): historial en claude/reportes/.
    (LBL_PODA_LINEAL,             OUT_DIR, "poda_lineal_historial_*.json",         "#7A9E3B"),
    (LBL_CARGA_PODA_LINEAL,       OUT_DIR, "carga_poda_lineal_historial_*.json",   "#5E8A2E"),
    # Emergencias de poda y aceptación de extracciones (15/12/2026): historial en
    # claude/reportes/. En extracciones, los ARMEs que ya estaban aceptados a mano
    # van en "ya_aceptadas", no en "exitosos": no cuentan como órdenes del robot.
    (LBL_EMERGENCIAS,             OUT_DIR, "emergencias_poda_historial_*.json",    "#A0522D"),
    (LBL_ACEPTAR_EXTRACCIONES,    OUT_DIR, "aceptar_extracciones_historial_*.json", "#E3A857"),
    # Puntuales aceptados (main_puntuales_aceptados.py, desde el 14/12/2026).
    (LBL_ACEPTADOS,               OUT_DIR, "puntuales_aceptados_historial_*.json", "#3B6E9E"),
    (LBL_CORTE_RAIZ,             CR_REP,  "historial_*.json",                     "#CCB974"),
    (LBL_EXTRACCIONES,              ARB_REP, "extracciones_historial_*.json",        "#DD8452"),
    (LBL_PLANTERA,         ARB_REP, "plantaciones_historial_*.json",        "#55A868"),
    (LBL_PLANTACIONES,              ARB_REP, "aceptar_plantaciones_historial_*.json","#C44E52"),
    (LBL_REPOSICIONES,   ARB_REP, "reposiciones_historial_*.json",        "#DA8BC3"),
    (LBL_RUBRO_B,  EV_REP,  "historial_*.json",                     "#8172B3"),
    # Rubro B arbolado y aceptación de corte de raíz (16/12/2026): historial en
    # claude/reportes/. En corte de raíz, los ya aceptados a mano van en
    # "ya_aceptadas" (no cuentan), igual que en aceptación de extracciones.
    (LBL_RUBRO_B_ARBOLADO,        OUT_DIR, "rubro_b_historial_*.json",             "#6B8E23"),
    (LBL_ACEPTAR_CORTE_RAIZ,      OUT_DIR, "aceptar_corte_raiz_historial_*.json",  "#B8860B"),
    # Resoluciones Urbanas (21/12/2026): historial en claude/reportes/.
    (LBL_RU_FACHADAS,             OUT_DIR, "ru_fachadas_historial_*.json",         "#5F9EA0"),
    (LBL_RU_VEREDAS,              OUT_DIR, "ru_veredas_historial_*.json",          "#8B7D6B"),
]
COLOR_CANCELADOS = "#937860"
COLOR_CANCELADOS_EXT = "#B4876B"
COLOR_EEVV = "#64B5CD"
LBL_EEVV = "Carga de órdenes · Arbolado en espacios verdes"
LBL_CANCELADOS = "Cancelar denegados (puntuales)"
LBL_CANCELADOS_EXT = "Cancelar denegados (extracciones)"
LBL_INTERVENCION = "Problemas de intervención de arbolado"
LBL_BAJADA = "Bajada de reclamos (de SAP al Drive)"
LBL_BAJADA_RU = "Bajada de reclamos · Resoluciones Urbanas"

# Los flujos de CARGA, en el orden de la tabla de la pag. 3. La tabla los lista
# siempre (con 0 si el mes no cargaron) y el KPI "Flujos automatizados" sale de
# aca: va en TRES lugares del PDF (portada, Beneficios y el texto de
# Escalabilidad) y antes estaba hardcodeado en cada uno. Las cancelaciones NO
# cuentan: son parte de puntuales y de extracciones. 9 desde el 01/12/2026, con
# el fenomeno del Nino como flujo propio; 10 desde el 13/12/2026, con poda lineal;
# 11 desde el 14/12/2026, con puntuales aceptados. 13 en el KPI desde el 15/12/2026,
# sumando FLUJOS_SIN_ORDENES (abajo); 15 desde el mismo 15/12, con emergencias de
# poda y aceptación de extracciones (videollamada con Alexis); 17 desde el 16/12, con
# Rubro B arbolado y la aceptación de corte de raíz; 19 desde el 21/12, con Fachada
# y Vereda (Resoluciones Urbanas); 20 desde el 22/12, con la carga de órdenes de
# poda lineal; 21 desde el 29/12, con la bajada de reclamos de RU.
FLUJOS_DE_CARGA = (
    LBL_CORTE_RAIZ,
    LBL_EXTRACCIONES,
    LBL_RUBRO_B,
    LBL_PLANTERA,
    LBL_PUNTUALES,
    LBL_NINO,
    LBL_ACEPTADOS,
    LBL_EEVV,
    LBL_PLANTACIONES,
    LBL_REPOSICIONES,
    LBL_PODA_LINEAL,
    LBL_CARGA_PODA_LINEAL,
    LBL_EMERGENCIAS,
    LBL_ACEPTAR_EXTRACCIONES,
    LBL_RUBRO_B_ARBOLADO,
    LBL_ACEPTAR_CORTE_RAIZ,
    LBL_RU_FACHADAS,
    LBL_RU_VEREDAS,
)
# Flujos automatizados que NO cargan ordenes (14/12/2026): cuentan en el KPI y van en
# la tabla (Jonathan, 15/12/2026: "13 flujos"), pero en un bloque aparte y sin sumar a
# las ordenes, la tasa de exito ni el control del dashboard contra este mensual.
# (label, carpeta, glob, como se lee lo que hizo).
FLUJOS_SIN_ORDENES = (
    (LBL_INTERVENCION, OUT_DIR, "intervencion_historial_*.json", "reclamos gestionados"),
    (LBL_BAJADA,       OUT_DIR, "bajada_reclamos_historial_*.json", "reclamos bajados"),
    (LBL_BAJADA_RU,    OUT_DIR, "bajada_ru_historial_*.json", "reclamos bajados"),
)
FLUJOS_AUTOMATIZADOS = len(FLUJOS_DE_CARGA) + len(FLUJOS_SIN_ORDENES)
# Ambas categorias son cancelaciones, no cargas de ordenes: se excluyen del total
# de "cargadas" y de la tasa de exito, y se cuentan aparte como total_cancel.
LABELS_CANCEL = (LBL_CANCELADOS, LBL_CANCELADOS_EXT)

# Horario de cada corrida programada (Lun-Vie), segun el cronograma del cliente.
HORARIOS = {
    LBL_EXTRACCIONES:                "10:15",
    LBL_CORTE_RAIZ:                  "10:30",
    LBL_PLANTERA:                    "12:45",
    LBL_PUNTUALES:                   "13:00 y 15:15",
    LBL_NINO:                        "14:30",
    LBL_ACEPTADOS:                   "14:45",
    LBL_CANCELADOS:                  "junto a puntuales",
    LBL_CANCELADOS_EXT:              "junto a extracciones (10:15)",
    LBL_EMERGENCIAS:                 "11:30",
    LBL_ACEPTAR_EXTRACCIONES:        "15:45",
    LBL_PODA_LINEAL:                 "16:30",
    LBL_CARGA_PODA_LINEAL:           "11:00",
    LBL_REPOSICIONES:                "16:45",
    LBL_PLANTACIONES:                "17:00",
    LBL_RUBRO_B:                     "13:45",
    LBL_EEVV:                        "14:00",
    LBL_INTERVENCION:                "13:15 y 15:00",
    LBL_BAJADA:                      "09:00, 12:00 y 19:00",
    LBL_BAJADA_RU:                   "09:15",
    LBL_RUBRO_B_ARBOLADO:            "10:45",
    LBL_ACEPTAR_CORTE_RAIZ:          "15:30",
    LBL_RU_FACHADAS:                 "09:30",
    LBL_RU_VEREDAS:                  "09:45",
}

# Cronograma del cliente del 14/12/2026 (planilla de Jonathan).
AGENDA = [
    ("09:00", "Bajada de reclamos (de SAP al Drive)"),
    ("09:15", "Bajada de reclamos · Resoluciones Urbanas"),
    ("09:30", "Carga de órdenes · Fachada"),
    ("09:45", "Carga de órdenes · Vereda"),
    ("10:15", "Carga de órdenes · Extracciones + cancelar denegados"),
    ("10:30", "Carga de órdenes · Corte de raíz + cancelar denegados"),
    ("10:45", "Aceptación · Rubro B arbolado"),
    ("11:00", "Carga de órdenes · Poda lineal"),
    ("11:30", "Aceptación · Emergencias de poda"),
    ("12:00", "Bajada de reclamos (de SAP al Drive)"),
    ("12:45", "Carga de órdenes · Agrandar plantera"),
    ("13:00", "Carga de órdenes · Puntuales + cancelar denegados"),
    ("13:15", "Problemas de intervención de arbolado"),
    ("13:45", "Carga de órdenes · Rubro B: Espacios Verdes (presupuestos)"),
    ("14:00", "Carga de órdenes · Arbolado en espacios verdes (presupuestos)"),
    ("14:30", "Carga y aceptación · Puntuales fenómeno del Niño"),
    ("14:45", "Aceptación · Puntuales aceptados"),
    ("15:00", "Problemas de intervención de arbolado (2da)"),
    ("15:15", "Carga de órdenes · Puntuales (2da)"),
    ("15:30", "Aceptación · Corte de raíz"),
    ("15:45", "Aceptación · Extracciones"),
    ("16:30", "Aceptación · Poda lineal"),
    ("16:45", "Aceptación · Reposiciones ejecutadas"),
    ("17:00", "Aceptación · Plantaciones"),
    ("19:00", "Bajada de reclamos (de SAP al Drive)"),
    ("19:30", "Reporte diario consolidado"),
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
    # 'n_presupuesto' va primero: en Rubro B y EEVV el caso es el presupuesto, y
    # 'espacio' agrupa varios pptos del mismo espacio verde (uno cargado tapaba
    # a otro fallado del mismo parque).
    for k in ("n_presupuesto", "presupuesto", "aviso", "direccion", "espacio"):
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
    """Devuelve metricas por flujo y por dia, filtradas al mes objetivo.

    Los errores se cuentan POR CASO, no por intento: un caso trabado que el
    robot reintenta todos los dias es UN caso no cargado, no veinte errores.
    Contarlos por intento inflaba el numero (julio 2026: 94 "errores" que eran
    13 casos) y hundia la tasa de exito sin que hubiera nada mas roto.
    """
    por_flujo_ok = defaultdict(int)
    por_flujo_err = defaultdict(int)
    por_flujo_intentos_err = defaultdict(int)   # ocurrencias brutas, solo informativo
    por_flujo_corridas = defaultdict(int)
    por_dia_ok = defaultdict(int)
    fechas_corridas = set()

    for nombre, carpeta, patron, _color in FLUJOS_JSON:
        if not carpeta.exists():
            continue
        # Ids del MES entero (no del dia): un caso que fallo el lunes y cargo el
        # jueves esta cargado, y uno que fallo diez dias seguidos es un caso.
        ids_ok_mes: set[str] = set()
        ids_err_mes: set[str] = set()
        sin_ident = 0

        for archivo in sorted(carpeta.glob(patron)):
            try:
                corridas = json.loads(archivo.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(corridas, list):
                corridas = [corridas]
            fecha_archivo = _fecha_de(archivo.stem.split("_")[-1])

            for c in corridas:
                if not isinstance(c, dict):
                    continue
                f = _fecha_de(c.get("inicio", "")) or fecha_archivo
                if not _en_mes(f, mes_obj):
                    continue
                ok = len(c.get("exitosos", []))
                por_flujo_ok[nombre] += ok
                por_flujo_corridas[nombre] += 1
                por_dia_ok[f] += ok
                fechas_corridas.add(f)

                for e in c.get("exitosos", []):
                    if _ident_caso(e):
                        ids_ok_mes.add(_ident_caso(e))
                for x in c.get("errores", []):
                    por_flujo_intentos_err[nombre] += 1
                    ident = _ident_caso(x)
                    if not ident:
                        # Sin nada que lo identifique no se puede deduplicar:
                        # cuenta de a uno para no subestimar.
                        sin_ident += 1
                        ident = f"__sin_ident__{sin_ident}"
                    ids_err_mes.add(ident)

        if ids_err_mes:
            por_flujo_err[nombre] = len(ids_err_mes - ids_ok_mes)

    # Cancelar denegados + Arbolado en EEVV: del arbolado.log, filtrando por mes.
    # EEVV cambio de formato de log a lo largo del proyecto, asi que se cuentan
    # los IW36 unicos que aparecen en lineas de exito (dos variantes), deduplicando
    # por numero de orden para no contar dos veces por reintentos.
    # Los errores del log tambien se cuentan por aviso y no por linea: el mismo
    # aviso reintentado tres veces en la misma corrida es un caso, no tres.
    can_ok_por_dia = defaultdict(int)
    can_ok_avisos: set[str] = set()
    can_err_avisos: set[str] = set()
    can_intentos_err = 0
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
            mok = re.search(r"OK:\s+(\S+)\s+cancelado", ln)
            if mok:
                can_ok_por_dia[d] += 1
                can_ok_avisos.add(mok.group(1).lower())
            merr = re.search(r"ERROR aviso\s+(\S+):", ln)
            if merr:
                can_intentos_err += 1
                can_err_avisos.add(merr.group(1).lower())
            if "ARBOLADO EEVV" in ln and "inicio" in ln:
                eevv_dias_corrida.add(d)
            mev = re_eevv_nuevo.search(ln) or re_eevv_viejo.search(ln)
            if mev:
                eevv_ordenes.setdefault(mev.group(1), d)

    can_ok = sum(can_ok_por_dia.values())
    can_err = len(can_err_avisos - can_ok_avisos)
    if can_ok or can_err:
        por_flujo_ok[LBL_CANCELADOS] = can_ok
        por_flujo_err[LBL_CANCELADOS] = can_err
        por_flujo_intentos_err[LBL_CANCELADOS] = can_intentos_err
        por_flujo_corridas[LBL_CANCELADOS] = len(can_ok_por_dia)
        for d in can_ok_por_dia:
            fechas_corridas.add(d)

    # Cancelar denegados de EXTRACCIONES: del extracciones.log (script
    # `_cancelar_denegados_extracciones.py`, marca '(extracciones)'), filtrando por mes.
    cane_ok_por_dia = defaultdict(int)
    cane_ok_avisos: set[str] = set()
    cane_err_avisos: set[str] = set()
    cane_intentos_err = 0
    if EXT_LOG.exists():
        for ln in EXT_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
            mfecha = re.match(r"(\d{4}-\d{2}-\d{2})", ln)
            d = _fecha_de(mfecha.group(1)) if mfecha else None
            if not _en_mes(d, mes_obj):
                continue
            mok = re.search(r"OK:\s+(\S+)\s+cancelado\s+\(extracciones\)", ln)
            if mok:
                cane_ok_por_dia[d] += 1
                cane_ok_avisos.add(mok.group(1).lower())
                continue
            merr = re.search(r"ERROR aviso\s+(\S+):", ln)
            if merr:
                cane_intentos_err += 1
                cane_err_avisos.add(merr.group(1).lower())

    cane_ok = sum(cane_ok_por_dia.values())
    cane_err = len(cane_err_avisos - cane_ok_avisos)
    if cane_ok or cane_err:
        por_flujo_ok[LBL_CANCELADOS_EXT] = cane_ok
        por_flujo_err[LBL_CANCELADOS_EXT] = cane_err
        por_flujo_intentos_err[LBL_CANCELADOS_EXT] = cane_intentos_err
        por_flujo_corridas[LBL_CANCELADOS_EXT] = len(cane_ok_por_dia)
        for d in cane_ok_por_dia:
            fechas_corridas.add(d)

    if eevv_ordenes:
        por_flujo_ok[LBL_EEVV] = len(eevv_ordenes)
        por_flujo_corridas[LBL_EEVV] = len(eevv_dias_corrida) if eevv_dias_corrida else -1
        for _orden, d in eevv_ordenes.items():
            por_dia_ok[d] += 1
            fechas_corridas.add(d)

    # Lo que hicieron los flujos que no cargan ordenes: aparte, no suma a nada.
    sin_ordenes = {}
    for nombre, carpeta, patron, _texto in FLUJOS_SIN_ORDENES:
        n = 0
        for archivo in sorted(carpeta.glob(patron)) if carpeta.exists() else []:
            try:
                corridas = json.loads(archivo.read_text(encoding="utf-8"))
            except Exception:
                continue
            fecha_archivo = _fecha_de(archivo.stem.split("_")[-1])
            for c in corridas if isinstance(corridas, list) else [corridas]:
                if isinstance(c, dict) and _en_mes(_fecha_de(c.get("inicio", "")) or fecha_archivo, mes_obj):
                    n += len(c.get("exitosos", []))
        sin_ordenes[nombre] = n

    return {
        "sin_ordenes": sin_ordenes,
        "por_flujo_ok": dict(por_flujo_ok),
        "por_flujo_err": dict(por_flujo_err),
        "por_flujo_intentos_err": dict(por_flujo_intentos_err),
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


def barras_ordenes_por_flujo(m: dict, tmp: Path) -> Path:
    """Barras horizontales, de mayor a menor.

    Era una dona con el % adentro de cada porcion: con 9 flujos las etiquetas se
    encimaban y no se leia (pedido de Guido, 10/08/2026). En barras el valor va
    al final de cada barra y el nombre del flujo se lee entero.
    """
    _lbl_corto = {LBL_CANCELADOS: "Canceladas", LBL_CANCELADOS_EXT: "Canceladas ext"}
    datos = sorted(
        ((k, v) for k, v in m["por_flujo_ok"].items() if v > 0),
        key=lambda kv: kv[1],
    )
    labels = [_lbl_corto.get(k, k) for k, _v in datos]
    valores = [v for _k, v in datos]
    colores = [_color_flujo(k) for k, _v in datos]

    alto = max(2.6, 0.42 * len(datos) + 0.9)
    fig, ax = plt.subplots(figsize=(6.4, alto))
    y = range(len(datos))
    ax.barh(list(y), valores, color=colores, height=0.68)
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, fontsize=9.5)
    ax.set_xlim(0, max(valores) * 1.14)
    for i, v in enumerate(valores):
        ax.text(v + max(valores) * 0.015, i, str(v), va="center",
                fontsize=9.5, fontweight="bold", color="#222222")
    ax.set_title("Ordenes cargadas con IA",
                 fontsize=12.5, fontweight="bold", pad=12, loc="left")
    ax.tick_params(axis="x", labelsize=8.5, colors="#666666")
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color("#CCCCCC")
    ax.xaxis.grid(True, color="#EEEEEE", linewidth=0.8)
    ax.set_axisbelow(True)
    out = tmp / "barras_flujo.png"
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
    # La etiqueta se achica hasta entrar en la caja: "Casos con falta de
    # informacion" no entra a 8.5 y desbordaba sobre la caja de al lado.
    size = 8.5
    pdf.set_font("Helvetica", "", size)
    while size > 5.5 and pdf.get_string_width(etiqueta) > w - 3:
        size -= 0.5
        pdf.set_font("Helvetica", "", size)
    pdf.cell(w, 6, etiqueta, align="C")
    pdf.set_text_color(0, 0, 0)


def _firma(pdf: FPDF) -> None:
    """Firma de Jonathan abajo a la derecha de la ultima pagina."""
    if not FIRMA_SVG.exists():
        return
    ancho = 46          # mm; el SVG es 352.8 x 117.3 -> relacion 3.007
    alto = ancho * 117.31703186035156 / 352.7929992675781
    x = pdf.w - pdf.r_margin - ancho
    y = pdf.h - pdf.b_margin - alto - 9
    # No debe empujar contenido ni abrir una pagina nueva.
    pdf.set_auto_page_break(auto=False)
    pdf.image(str(FIRMA_SVG), x=x, y=y, w=ancho)
    pdf.set_xy(pdf.w - pdf.r_margin - ancho, y + alto + 1)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(60, 60, 60)
    pdf.cell(ancho, 5, "Jonathan Lifschitz", align="C")
    pdf.set_text_color(0, 0, 0)
    pdf.set_auto_page_break(auto=True, margin=12)


def _seccion_beneficios(pdf: FPDF, nombre_mes, total_ok):
    # Incidencias procesadas = lo que efectivamente se cargo y se verifico en SAP,
    # el mismo numero que el KPI de la portada y que la fila TOTAL de la tabla.
    # Los casos que no llegaron a cargarse NO se suman aca (decision del 10/08/2026):
    # el PDF va a rendicion de cuentas y contarlos infla el total con ordenes que no
    # existen en SAP. Siguen saliendo por consola al correr el script.
    incidencias = total_ok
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
        (str(FLUJOS_AUTOMATIZADOS), "Flujos automatizados", (85, 168, 104)),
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
         f"El mismo enfoque ya cubre {FLUJOS_AUTOMATIZADOS} prestaciones distintas y se extiende a nuevas "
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
    total_cancel = sum(m["por_flujo_ok"].get(lbl, 0) for lbl in LABELS_CANCEL)
    # El PDF muestra un solo numero: lo cargado y verificado en SAP. Los casos que
    # no llegaron a cargarse quedan fuera del reporte (no se suman ni se listan);
    # `por_flujo_err` se sigue calculando y sale por consola para diagnostico.
    total_ok = total_cargadas + total_cancel
    total_corridas = sum(v for v in m["por_flujo_corridas"].values() if v > 0)

    g_flujo = barras_ordenes_por_flujo(m, tmp)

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
    w = (pdf.w - 2 * margen - 2 * 5) / 3
    y = pdf.get_y()
    _kpi(pdf, margen + 0 * (w + 5), y, w, total_corridas, "Corridas", (52, 73, 94))
    _kpi(pdf, margen + 1 * (w + 5), y, w, total_ok, "Cargadas + canceladas", (76, 114, 176))
    _kpi(pdf, margen + 2 * (w + 5), y, w, FLUJOS_AUTOMATIZADOS, "Flujos automatizados", (85, 168, 104))
    pdf.ln(30)

    # El grafico de barras queda solo y centrado: la torta de tasa de exito se
    # saco junto con el KPI de casos no cargados (10/08/2026).
    y2 = pdf.get_y()
    ancho_g = 165
    pdf.image(str(g_flujo), x=(pdf.w - ancho_g) / 2, y=y2, w=ancho_g)
    pdf.ln(2)

    # ---------- Pagina 2: Beneficios ----------
    _seccion_beneficios(pdf, nombre_mes, total_ok)

    # ---------- Pagina 3: Resumen por flujo ----------
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, _limpiar(f"Resumen por flujo - {nombre_mes}"), ln=True)
    pdf.ln(1)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(210, 210, 210)
    # 86+64+40 = 190 = ancho util (A4 menos los margenes de 10mm).
    pdf.cell(86, 8, "Flujo", border=1, fill=True)
    pdf.cell(64, 8, "Horario programado", border=1, fill=True, align="C")
    pdf.cell(40, 8, "Cargadas/Cancel.", border=1, fill=True, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", "", 10)
    # Los flujos de carga van SIEMPRE, aunque el mes no hayan cargado nada (con 0):
    # son los que cuenta el KPI "Flujos automatizados" y la tabla tiene que mostrar
    # los mismos (Jonathan, 01/12/2026: la portada decia 9 y la tabla tenia 8).
    # Las cancelaciones van debajo y solo si hubo actividad: son parte de puntuales
    # y de extracciones, no flujos aparte.
    orden_flujos = list(FLUJOS_DE_CARGA) + [LBL_CANCELADOS, LBL_CANCELADOS_EXT]
    # Cualquier flujo con datos que no este en la lista va igual al final: si no,
    # la tabla no suma a los KPIs de la portada y volvemos al problema original.
    con_datos = set(m["por_flujo_ok"]) | set(m["por_flujo_err"]) | set(m["por_flujo_corridas"])
    orden_flujos += [n for n in sorted(con_datos) if n not in orden_flujos]

    for nombre in orden_flujos:
        ok = m["por_flujo_ok"].get(nombre, 0)
        err = m["por_flujo_err"].get(nombre, 0)
        cor = m["por_flujo_corridas"].get(nombre, 0)
        if nombre not in FLUJOS_DE_CARGA and not (ok or err or cor):
            continue
        pdf.cell(86, 7, _limpiar(nombre), border=1)
        pdf.cell(64, 7, _limpiar(HORARIOS.get(nombre, "-")), border=1, align="C")
        pdf.cell(40, 7, str(ok), border=1, align="C")
        pdf.ln()

    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(232, 232, 232)
    pdf.cell(86, 7, "TOTAL", border=1, fill=True)
    pdf.cell(64, 7, "", border=1, fill=True)
    pdf.cell(40, 7, str(total_ok), border=1, align="C", fill=True)
    pdf.ln()

    # Los que no cargan ordenes: en la tabla (mismos flujos que el KPI de la portada),
    # debajo del TOTAL y sin sumarse a el.
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(190, 7, _limpiar("No cargan órdenes (no suman al total)"), border=1, ln=True)
    pdf.set_font("Helvetica", "", 10)
    for nombre, _c, _p, texto in FLUJOS_SIN_ORDENES:
        pdf.cell(86, 7, _limpiar(nombre), border=1)
        pdf.cell(64, 7, _limpiar(HORARIOS.get(nombre, "-")), border=1, align="C")
        pdf.cell(40, 7, _limpiar(f"{m.get('sin_ordenes', {}).get(nombre, 0)} {texto}"), border=1, align="C")
        pdf.ln()

    # La cuenta, en texto normal y al lado de la tabla de la que sale: Guido no
    # podia deducir de donde salia el total de incidencias (10/08/2026).
    pdf.ln(3)
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 5, _limpiar(
        f"Incidencias procesadas = {total_ok} ordenes cargadas y canceladas, "
        f"cada una verificada en SAP."))
    # multi_cell deja el cursor a la derecha: sin esto el siguiente no tiene ancho.
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 5, _limpiar(
        f"Corridas = {total_corridas}: las veces que los flujos se ejecutaron y "
        f"tuvieron trabajo que hacer. Las ejecuciones que no encontraron casos "
        f"pendientes no se cuentan."))

    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Horarios de las corridas programadas (Lun a Vie)", ln=True)
    pdf.set_font("Helvetica", "", 10)
    for hora, desc in AGENDA:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(20, 6, hora, border=0)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, _limpiar(desc), ln=True)

    _firma(pdf)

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


def main() -> int:
    ap = argparse.ArgumentParser(description="Reporte mensual del proyecto (mes anterior por defecto).")
    ap.add_argument("--mes", help="Mes a reportar en formato YYYY-MM (default: mes anterior).")
    ap.add_argument("--dry-run", action="store_true",
                    help="genera el PDF pero NO lo manda por Telegram")
    ap.add_argument("--si-falta", action="store_true",
                    help="no hace nada si el reporte de ese mes ya se mando "
                         "(es como corre la tarea programada, todos los dias)")
    args = ap.parse_args()

    mes_obj = _parse_mes(args.mes) if args.mes else _mes_anterior(date.today())
    nombre_mes = f"{MESES_ES[mes_obj[1] - 1]} {mes_obj[0]}"
    periodo = f"{mes_obj[0]}-{mes_obj[1]:02d}"

    # Antes de recolectar: juntar los historiales de los 3 proyectos y dibujar
    # los graficos para despues no mandar nada es trabajo al pedo casi todos los
    # dias del mes.
    if args.si_falta and ya_enviado and ya_enviado("mensual", periodo):
        print(f"El reporte mensual de {nombre_mes} ya se envio - no hago nada.")
        return 0

    m = recolectar(mes_obj)
    with tempfile.TemporaryDirectory() as td:
        out = generar_pdf(m, mes_obj, Path(td))
    print(f"Reporte mensual ({nombre_mes}) generado: {out}")
    corridas_mes = sum(v for v in m["por_flujo_corridas"].values() if v > 0)
    print(f"  Corridas del mes: {corridas_mes}")
    for k in sorted(m["por_flujo_ok"]):
        print(f"  {k:28s} OK={m['por_flujo_ok'][k]:4d} "
              f"casos_err={m['por_flujo_err'].get(k,0):3d} "
              f"(intentos={m['por_flujo_intentos_err'].get(k,0):3d}) "
              f"corridas={m['por_flujo_corridas'].get(k,0)}")
    ok_t = sum(m["por_flujo_ok"].values())
    err_t = sum(m["por_flujo_err"].values())
    print(f"  {'TOTAL':28s} OK={ok_t:4d} casos_err={err_t:3d}")
    print(f"  En el PDF: {ok_t} incidencias procesadas (solo lo verificado en SAP).")
    print(f"  Los {err_t} casos que no cargaron NO van al PDF; se ven aca y en el "
          f"reporte semanal de Guido.")

    if args.dry_run:
        print("DRY-RUN: no se manda por Telegram.")
        return 0
    if enviar_documento is None:
        print("NO se pudo enviar: el modulo de Telegram no cargo.")
        return 1

    caption = (f"\U0001F4CA <b>Reporte mensual</b> - {nombre_mes}\n"
               f"{ok_t} incidencia(s) procesada(s) en {corridas_mes} corrida(s).")
    ok = enviar_documento(out, caption=caption)
    print("Enviado por Telegram." if ok else "NO se pudo enviar (ver telegram.log).")
    if ok and marcar_enviado:
        # Solo si Telegram confirmo. Si fallo, el periodo queda sin marcar y el
        # reintento de maniana lo manda solo.
        marcar_enviado("mensual", periodo)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
