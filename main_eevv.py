"""
=============================================================================
FLUJO EEVV (Espacios Verdes ARBOLADO) — NO MEZCLAR CON OTROS FLUJOS
=============================================================================

Orquestador del flujo EEVV. Cuando el usuario pida "corrida de arbolado eevv"
se usa SOLO este script.

Flujo por fila:
    1. Leer pendientes de la solapa EEVV del sheet de arbolado (eevv_drive).
       Filtro: col P ∈ {"pendiente de ejecucion", "realizado"} + col T vacía + col L con PDF.
    2. Por cada fila pendiente:
       a) Descargar el PDF (file_id parseado del link en col L) a la carpeta
          de espacios verdes.
       b) Extraer claves modelo + cantidades (pdfplumber, formato RB-XXXX)
          reusando `extraer_claves` del proyecto espacios verdes.
       c) Generar `caso_input.txt` (en la carpeta espacios verdes) con título
          + path PDF + claves.
       d) Ejecutar `cargar_caso.vbs` (motor SAP de espacios verdes — IW31 +
          IW32 anexa PDF + IW36). Mismos valores fijos: EVRE/EVME/EC0/ECH/
          EVZ14C14/B-EV/COM.
       e) Leer `caso_output.txt`. Si OK, tomar el nº IW36.
       f) Escribir ese nº en col T del sheet (negrita).

Uso:
    py main_eevv.py                 # corrida normal (procesa todos los pendientes)
    py main_eevv.py --dry-run       # lista qué procesaría sin tocar SAP/Drive
    py main_eevv.py --limit 1       # lote acotado (probar primero con 1)
    py main_eevv.py --fila 24       # solo la fila N del sheet
    py main_eevv.py --continue-on-error
                                    # default: STOP al primer fallo (más seguro
                                    # para no llenar SAP de órdenes mal). Con
                                    # este flag sigue con los siguientes.

Skip list: `skip_eevv.txt` (uno por línea; soporta `row:N` o IDs futuros).

Requiere:
    - SAP GUI abierto + sesión logueada.
    - VPN FortiClient conectada.
    - Carpeta de espacios verdes accesible en EEVV_BASE_DIR.
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import requests

from eevv_drive import (
    FilaEEVV,
    fusionar_clusters_por_pdf,
    leer_pendientes,
    escribir_orden_sap,
    get_sheet_instance,
    registrar_orden,
    verificar_estructura,
)
import _estructura


class PDFNoAccesible(Exception):
    """El service account no tiene permiso de lectura sobre el PDF de Drive
    (403) o el archivo fue borrado / file_id inválido (404). Se reporta al
    final para que el usuario pida acceso a Guido, pero NO dispara el STOP
    del modo seguro — son falsos negativos, no fallas reales de carga SAP."""

# ---------------------------------------------------------------------------
# Motor SAP dedicado para EEVV + helpers reutilizados de espacios verdes
# ---------------------------------------------------------------------------
#
# El flujo SAP de EEVV se parece al de espacios verdes pero NO es idéntico:
# SAP exige el PDF anexo antes del Save de la IW31, entonces el VBS dedicado
# `cargar_caso_eevv.vbs` (en este mismo dir) embebe la adjunción dentro de
# IW31 — no usa la transacción IW32 separada como espacios verdes.
#
# Los helpers de Python (`descargar_pdf`, `extraer_claves`, `armar_titulo`)
# sí se reusan del proyecto vecino — son lógica neutra (PDF + URL Drive).

EEVV_HELPERS_DIR = Path(r"C:\Users\GCBA\Desktop\claude\espacios verdes")
EEVV_BASE_DIR = Path(r"C:\Users\GCBA\Desktop\claude\arbolado")

if str(EEVV_HELPERS_DIR) not in sys.path:
    sys.path.insert(0, str(EEVV_HELPERS_DIR))

sys.path.append(str(EEVV_BASE_DIR.parent / "_alertas"))
from pausas import frenar_si_pausado  # noqa: E402

from procesar_caso import (   # noqa: E402  (path manipulation arriba)
    descargar_pdf,
    extraer_claves,
    armar_titulo,
    cantidad_para_duracion,
    limpiar_cantidad,
)

import re  # noqa: E402

# El ID del espacio (ej. 'EV-14-076') vive DENTRO del PDF del presupuesto, en la
# linea 'ID: EV-14-076' (Guido 26/06/2026 — la solapa EEVV no tiene columna ID
# propia como sí la tiene Rubro B). Patron confirmado en los 17 PDFs locales.
_RE_ID_EEVV = re.compile(r"ID\s*:\s*([A-Za-z]{2}-\d{1,3}-\d{1,4})")


def _extraer_id_eevv(pdf_path) -> str:
    """Devuelve el ID del espacio leido del PDF ('EV-14-076'), o '' si no aparece."""
    import pdfplumber
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            texto = page.extract_text() or ""
            m = _RE_ID_EEVV.search(texto)
            if m:
                return m.group(1).upper()
    return ""

# Fallback para PDFs donde pdfplumber no separa los datos por columna y mete
# toda la fila en la primera celda como string. Visto en PDF de la fila 24:
#   "22.4.75 RB-0718 1 UN 2.817.082,00 2.817.082,00"
# El extractor de espacios verdes busca por columnas estructuradas y ahí no
# encuentra nada; el fallback parsea texto plano buscando "RB-XXXX <cant>".
_RE_CLAVE_LINEA = re.compile(r"\b(RB-\d{3,5})\s+(\d+(?:[.,]\d+)?)")


def _extraer_claves_eevv(pdf_path) -> list[tuple[str, str]]:
    """Extracción robusta: primero el método por tablas (espacios verdes);
    si devuelve vacío, fallback con regex sobre el texto plano."""
    claves = extraer_claves(pdf_path)
    if claves:
        return claves

    import pdfplumber
    fallback: list[tuple[str, str]] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            texto = page.extract_text() or ""
            for m in _RE_CLAVE_LINEA.finditer(texto):
                clave = m.group(1)
                cant = limpiar_cantidad(m.group(2))
                fallback.append((clave, cant))
    if fallback:
        logger.info(
            f"  Claves extraídas por fallback de texto plano "
            f"({len(fallback)} encontradas — el método de tablas no encontró nada)"
        )
    return fallback

# IO con el VBS de EEVV — paths bajo arbolado/, distintos del motor de
# espacios verdes para evitar pisarse si ambos flujos corren en simultáneo.
EEVV_INPUT_FILE  = EEVV_BASE_DIR / "caso_eevv_input.txt"
EEVV_OUTPUT_FILE = EEVV_BASE_DIR / "caso_eevv_output.txt"
EEVV_VBS_SCRIPT  = EEVV_BASE_DIR / "cargar_caso_eevv.vbs"
EEVV_CSCRIPT_EXE = r"C:\Windows\System32\cscript.exe"


def _escribir_input_eevv(pseudo_n_ppto: str, titulo: str,
                          pdf_path: Path, claves: list[tuple[str, str]]) -> None:
    """Escribe el `caso_eevv_input.txt` en el formato que espera el VBS.
    Mismo layout que `caso_input.txt` de espacios verdes (clave_N / cantidad_N /
    duracion_N), encoding cp1252 para que el VBS pueda parsear tildes."""
    lineas = [
        f"n_presupuesto={pseudo_n_ppto}",
        f"titulo={titulo}",
        f"pdf_path={pdf_path}",
    ]
    for i, (c, q) in enumerate(claves):
        lineas.append(f"clave_{i}={c}")
        lineas.append(f"cantidad_{i}={q}")
        lineas.append(f"duracion_{i}={cantidad_para_duracion(q)}")
    EEVV_INPUT_FILE.write_text("\n".join(lineas) + "\n", encoding="cp1252")


def _leer_output_eevv() -> dict:
    if not EEVV_OUTPUT_FILE.exists():
        return {"status": "ERROR", "error_msg": "no se creo caso_eevv_output.txt"}
    data: dict = {}
    for linea in EEVV_OUTPUT_FILE.read_text(encoding="cp1252", errors="replace").splitlines():
        if "=" in linea:
            k, v = linea.split("=", 1)
            data[k.strip()] = v.strip()
    return data


SKIP_FILE = Path("skip_eevv.txt")
LOG_FILE = "arbolado.log"


# ---------------------------------------------------------------------------
# Skip list
# ---------------------------------------------------------------------------

def _cargar_skip() -> set[str]:
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        items.add(linea)
    return items


def _es_salteada(fila: FilaEEVV, skip: set[str]) -> bool:
    return f"row:{fila.row_index}" in skip


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    handlers = [
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Procesamiento de una fila
# ---------------------------------------------------------------------------

def _procesar_una_fila(fila: FilaEEVV) -> tuple[str, str]:
    """
    Descarga el PDF, extrae claves, arma input, corre el VBS y devuelve
    (numero_iw31, numero_iw36). Lanza excepción con mensaje claro si algo falla.
    """
    file_id = fila.file_id()
    if not file_id:
        raise RuntimeError(
            f"fila {fila.row_index}: no pude extraer file_id de col L "
            f"('{fila.link_pdf[:120]}')"
        )

    # PDF local — naming único por fila. Lo bajamos a la carpeta de espacios
    # verdes (no a arbolado/) porque la regla de seguridad SAP de "permitir
    # leer archivos" YA está configurada para `C:\...\espacios verdes\*`.
    # Si lo bajamos a otro lado, SAP dispara un popup nativo de Windows
    # ("¿Permitir acceso?") la primera vez y, como no es un popup SAP, el
    # script queda colgado esperándolo via SAP Scripting API. Visto en la
    # primera prueba real con fila 26 (10 min de silencio en el log).
    pdf_local = EEVV_HELPERS_DIR / f"preciario_eevv_fila_{fila.row_index}.pdf"
    if pdf_local.exists():
        logger.info(f"  PDF ya estaba en local: {pdf_local}")
    else:
        logger.info(f"  Descargando PDF (file_id={file_id})...")
        try:
            descargar_pdf(file_id, pdf_local)
        except requests.HTTPError as e:
            status = getattr(e.response, "status_code", None)
            if status in (403, 404):
                raise PDFNoAccesible(
                    f"HTTP {status} bajando file_id={file_id} "
                    f"(probable falta de permiso del service account)"
                ) from e
            raise
        logger.info(f"  -> {pdf_local}")

    # Claves modelo (con fallback a regex sobre texto plano si el método por
    # tablas de pdfplumber no encuentra nada — caso fila 24).
    logger.info("  Extrayendo claves del PDF...")
    claves = _extraer_claves_eevv(pdf_local)
    if not claves:
        raise RuntimeError(
            f"fila {fila.row_index}: no encontré claves modelo (RB-XXXX) en el PDF"
        )
    for c, q in claves:
        logger.info(f"    - {c} x {q}")

    # Título — Guido (26/06/2026): ID + N° de presupuesto + nombre del espacio,
    # igual que Rubro B. Particularidad de EEVV: el ID NO está en el sheet, vive
    # DENTRO del PDF del presupuesto (línea 'ID: EV-14-076'); el nº de presupuesto
    # sale de col K (fila.presupuesto) y el nombre del espacio de col B.
    id_ev = _extraer_id_eevv(pdf_local)
    if not id_ev:
        logger.warning(
            f"  No encontré 'ID: EV-...' en el PDF de la fila {fila.row_index}; "
            "armo el título sin ID."
        )
    espacio = fila.espacio or f"fila_{fila.row_index}"
    titulo = armar_titulo(id_ev, fila.presupuesto, espacio)
    logger.info(f"  Titulo ({len(titulo)} chars) [ID={id_ev or '-'}]: {titulo!r}")

    # Identificador para el motor — el VBS sólo lo usa para logging interno.
    pseudo_n_ppto = f"EEVV-{fila.row_index}"
    _escribir_input_eevv(pseudo_n_ppto, titulo, pdf_local, claves)

    # Ejecutar el VBS dedicado de EEVV (paths hardcodeados a arbolado/).
    logger.info(f"  Corriendo cargar_caso_eevv.vbs ...")
    proc = subprocess.run(
        [EEVV_CSCRIPT_EXE, "//nologo", str(EEVV_VBS_SCRIPT)],
        cwd=str(EEVV_BASE_DIR),
        capture_output=True,
        text=True,
    )
    if proc.stdout:
        logger.info(proc.stdout.strip())
    if proc.stderr:
        logger.warning(f"VBS STDERR: {proc.stderr.strip()}")

    out = _leer_output_eevv()
    status = out.get("status", "?")
    nro_iw31 = out.get("nro_iw31", "")
    nro_iw36 = out.get("nro_iw36", "")
    logger.info(f"  status={status}  IW31={nro_iw31}  IW36={nro_iw36}")
    if status != "OK":
        raise RuntimeError(
            f"VBS falló en paso={out.get('error_step','?')} "
            f"msg={out.get('error_msg','')}"
        )
    if not nro_iw36:
        raise RuntimeError("VBS devolvió status OK pero IW36 vacío")
    return nro_iw31, nro_iw36


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Agente ARBOLADO EEVV — GCBA")
    parser.add_argument("--dry-run", action="store_true",
                        help="Lista las filas que procesaría sin tocar SAP/Drive")
    parser.add_argument("--fila", type=int, default=None,
                        help="Procesar solo la fila N del sheet")
    parser.add_argument("--limit", type=int, default=None,
                        help="Procesar como máximo N filas (lote de prueba)")
    parser.add_argument("--continue-on-error", action="store_true",
                        help="Default: STOP al primer fallo. Con este flag continúa.")
    args = parser.parse_args()

    # Pausa pedida por el cliente (..\_alertas\pausas.py): tampoco a mano.
    if not args.dry_run and frenar_si_pausado("Arbolado en espacios verdes"):
        return 0

    configurar_logging()
    inicio = datetime.now()

    logger.info("=" * 60)
    logger.info(f"ARBOLADO EN ESPACIOS VERDES (EEVV) — inicio {inicio.strftime('%Y-%m-%d %H:%M:%S')}")
    if args.dry_run:
        logger.info("MODO DRY-RUN — no se modificará nada")
    logger.info("=" * 60)

    # 1. Leer pendientes
    try:
        filas = leer_pendientes(dry_run=args.dry_run)
    except Exception as e:
        logger.error(f"Error leyendo Drive (EEVV): {e}", exc_info=True)
        return 2

    if not filas:
        # 0 pendientes: antes de declarar "todo al dia", confirmar que el Excel no
        # tiene las columnas movidas/renombradas (eso daria un "0 pendientes" falso).
        try:
            problemas = verificar_estructura(get_sheet_instance())
        except Exception as e:
            logger.error(f"No se pudo verificar la estructura del Excel: {e}")
            problemas = [f"no se pudo leer los encabezados: {e}"]
        if problemas:
            logger.error("0 pendientes PERO la estructura del Excel cambio "
                         "-> el '0 pendientes' NO es confiable:")
            for p in problemas:
                logger.error(f"  {p}")
            ruta = _estructura.alertar_estructura("EEVV", problemas)
            logger.error(f"ALERTA dejada en: {ruta}")
            return 2
        logger.info("0 pendientes confirmado: la estructura del Excel esta OK. Fin.")
        return 0

    # Filtro --fila
    if args.fila is not None:
        filas = [f for f in filas if f.row_index == args.fila]
        if not filas:
            logger.warning(f"No hay fila pendiente con row_index={args.fila}.")
            return 0

    # Skip list
    skip = _cargar_skip()
    if skip:
        salteadas = [f for f in filas if _es_salteada(f, skip)]
        filas = [f for f in filas if not _es_salteada(f, skip)]
        if salteadas:
            ids = ", ".join(f"row:{f.row_index}" for f in salteadas)
            logger.info(f"Salteando {len(salteadas)} por skip_eevv.txt: {ids}")

    # Agrupar por presupuesto: filas con el mismo nº de presupuesto (o, en su
    # defecto, el mismo PDF) son UNA sola orden. Se procesa una fila representante
    # del grupo y el nº de orden resultante se escribe en TODAS las filas del grupo.
    # (Guido 11/06/2026: antes se creaba una orden por fila → órdenes duplicadas
    #  para el mismo presupuesto, ej. filas 25/26/27 = presupuesto 20.013.)
    from collections import OrderedDict
    clusters: "OrderedDict[str, list[FilaEEVV]]" = OrderedDict()
    for f in filas:
        clusters.setdefault(f.cluster_key(), []).append(f)

    clusters = fusionar_clusters_por_pdf(clusters)

    # --limit aplica a CLUSTERS (= cantidad de órdenes), no a filas sueltas.
    if args.limit is not None and args.limit > 0 and len(clusters) > args.limit:
        total_orig = len(clusters)
        recortado: "OrderedDict[str, list[FilaEEVV]]" = OrderedDict()
        for i, (k, v) in enumerate(clusters.items()):
            if i >= args.limit:
                break
            recortado[k] = v
        clusters = recortado
        logger.info(f"--limit {args.limit}: procesando {len(clusters)} de {total_orig} presupuesto(s)")

    logger.info(
        f"Presupuestos (órdenes) a procesar: {len(clusters)} "
        f"(en {sum(len(v) for v in clusters.values())} fila(s))"
    )
    for key, grupo in clusters.items():
        logger.info(
            f"  {key} -> filas {[f.row_index for f in grupo]} | "
            f"espacio='{grupo[0].espacio[:50]}'"
        )

    if args.dry_run:
        logger.info("Dry-run completado. Fin.")
        return 0

    # 2. Conexión Drive (sheet)
    try:
        sheet = get_sheet_instance()
    except Exception as e:
        logger.error(f"Error conectando al Drive: {e}", exc_info=True)
        return 2

    # 3. Procesar fila por fila
    exitosos: list[dict] = []
    errores: list[dict] = []
    sin_acceso: list[dict] = []

    from pausa_entre_casos import entre_casos
    for key, grupo in entre_casos(clusters.items()):
        rep = grupo[0]
        filas_g = [f.row_index for f in grupo]
        logger.info(
            f"--- Presupuesto {key} | filas {filas_g} | espacio='{rep.espacio[:50]}' ---"
        )
        # Defensa: si el grupo apunta a PDFs distintos es una anomalía de datos.
        fids = {f.file_id() for f in grupo}
        if len(fids) > 1:
            logger.warning(
                f"Presupuesto {key}: las filas {filas_g} apuntan a PDFs distintos "
                f"({fids}). Uso el PDF de la fila {rep.row_index}; revisar el Drive."
            )
        try:
            nro_iw31, nro_iw36 = _procesar_una_fila(rep)
            # Registrar la orden en la memoria local ANTES de tocar el Drive: si
            # el Sheet no responde, o si más adelante alguien borra la fila donde
            # quedó el nº, esta anotación es lo único que impide volver a cargar
            # el mismo PDF mañana. (Duplicado del 07/08/2026, IW36 4709802.)
            registrar_orden(rep.file_id(), nro_iw31, nro_iw36, filas_g)
            # Escribir el MISMO nº de orden en todas las filas del presupuesto.
            for f in grupo:
                escribir_orden_sap(sheet, f, nro_iw36, dry_run=False)
            exitosos.append({
                "fila": rep.row_index, "filas": filas_g, "espacio": rep.espacio,
                "iw31": nro_iw31, "iw36": nro_iw36,
            })
            logger.info(
                f"Presupuesto {key}: OK — IW31={nro_iw31} IW36={nro_iw36} "
                f"escrito en filas {filas_g}"
            )
        except PDFNoAccesible as e:
            # No es un error real de carga SAP — es un permiso de Drive.
            # Lo reportamos al final y SEGUIMOS con el próximo presupuesto incluso
            # en modo seguro.
            logger.warning(
                f"Presupuesto {key} (filas {filas_g}): PDF sin acceso — saltea ({e}). "
                "Pedir acceso a Guido para el service account."
            )
            sin_acceso.append({
                "fila": rep.row_index, "espacio": rep.espacio,
                "link": rep.link_pdf, "file_id": rep.file_id() or "?",
            })
            continue
        except Exception as e:
            logger.error(f"Presupuesto {key} (filas {filas_g}): ERROR — {e}", exc_info=True)
            errores.append({
                "fila": rep.row_index, "filas": filas_g,
                "espacio": rep.espacio, "error": str(e),
            })
            if not args.continue_on_error:
                logger.warning(
                    "STOP al primer error (modo seguro). Pasar --continue-on-error para seguir."
                )
                break

    # 4. Resumen
    fin = datetime.now()
    logger.info("=" * 60)
    logger.info(
        f"Resumen EEVV: {len(exitosos)} OK, {len(errores)} con error, "
        f"{len(sin_acceso)} sin acceso al PDF ({fin - inicio} en total)"
    )
    for ok in exitosos:
        logger.info(f"  OK   filas {ok.get('filas', [ok['fila']])}: IW36={ok['iw36']}")
    for err in errores:
        logger.warning(f"  FAIL filas {err.get('filas', [err['fila']])}: {err['error']}")
    if sin_acceso:
        logger.warning("PDFs SIN ACCESO — pedir a Guido que comparta con el service account:")
        for s in sin_acceso:
            logger.warning(
                f"  fila {s['fila']} | file_id={s['file_id']} | "
                f"espacio='{s['espacio'][:60]}' | {s['link']}"
            )

    logger.info("=" * 60)

    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
