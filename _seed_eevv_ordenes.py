"""
Siembra (y mantiene) `eevv_ordenes_por_pdf.json`: la memoria local de qué
preciario ya generó qué orden en el flujo "Arbolado en espacios verdes".

POR QUÉ EXISTE
--------------
Hasta el 07/08/2026 la única memoria de "este PDF ya se cargó" era el nº de
orden escrito en la col T del Sheet. Ese Sheet es la hoja de respuestas de un
Form: se reordena solo, pierde filas y lo edita gente a diario. El 30/07 se
cargó IW36 4707449 y su nº quedó en las filas 83 y 85; el 04/08 vaciaron la col
T de la 85, el 07/08 ya no estaba la 83, y sin ancla el flujo volvió a cargar el
mismo preciario como IW36 4709802. Las dos órdenes siguen vivas en SAP
(verificado por IW33 el 08/08: la original en ACEP).

Este script reconstruye esa memoria mirando dos fuentes:
  1. el Sheet actual — filas con col T + file_id del PDF, y
  2. el histórico de `arbolado.log` — las líneas
     `Presupuesto <clave>: OK — IW31=… IW36=… escrito en filas [...]`,
     cruzadas con el `Descargando PDF (file_id=…)` de su bloque.

De paso lista los file_id que tienen MÁS DE UNA orden: ésos son duplicados
(reales o históricos) y hay que mirarlos con IW33.

Es read-only sobre SAP y sobre el Drive: sólo lee el Sheet y escribe el JSON local.

Uso:
    py _seed_eevv_ordenes.py --dry-run      # muestra qué haría, no escribe
    py _seed_eevv_ordenes.py                # escribe el JSON
    py _seed_eevv_ordenes.py --sin-sheet    # sólo desde el log (no toca el Drive)
    py _seed_eevv_ordenes.py --olvidar <file_id>
                                            # borra un PDF del registro, para
                                            # permitir que se vuelva a cargar
                                            # (p. ej. si la orden se anuló)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

from eevv_drive import (
    COL_L_LINK_PDF,
    COL_T_ORDEN_SAP,
    RUTA_REGISTRO_ORDENES,
    _leer_uris_col_L,
    cargar_registro_ordenes,
    extraer_file_id,
    get_sheet_instance,
)

BASE_DIR = Path(__file__).resolve().parent
LOG_ARBOLADO = BASE_DIR / "arbolado.log"

# Duplicados detectados: un PDF con más de una orden. Lo lee el PDF semanal de
# Guido (`_alertas\reporte_semanal.py`) para listarlos en su propia sección: no
# son "cargas pendientes" —no falta cargarlas, sobra una— pero necesitan que
# alguien decida la anulación en SAP, y esa decisión es de Guido.
RUTA_DUPLICADOS = BASE_DIR / "eevv_duplicados.json"

RE_FECHA = re.compile(r"^(\d{4}-\d{2}-\d{2})")
RE_BLOQUE = re.compile(r"--- Presupuesto (.+?) \| filas \[([^\]]*)\]")
RE_FILEID = re.compile(r"Descargando PDF \(file_id=([^)]+)\)")
# El guion es un — (em dash) en el log real; se acepta cualquiera por las dudas.
RE_OK = re.compile(
    r"Presupuesto (.+?): OK .{1,3} IW31=(\S+) IW36=(\S+) escrito en filas \[([^\]]*)\]"
)


def _filas(txt: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", txt or "")]


# --------------------------------------------------------------------- log

def cargas_desde_log(ruta: Path) -> list[dict]:
    """Devuelve las cargas OK del log, en orden cronológico.

    Cada una: {fecha, clave, file_id, iw31, iw36, filas}. `file_id` puede ser
    None si el bloque no lo dejó por escrito y la clave tampoco lo trae.
    """
    if not ruta.exists():
        print(f"OJO: no existe {ruta}, no puedo leer el histórico.")
        return []

    cargas: list[dict] = []
    # La clave del cluster se repite entre corridas; una vez que se vio su
    # file_id sirve para los bloques donde el PDF ya estaba en local y no se
    # loguea el "Descargando PDF".
    clave_a_fileid: dict[str, str] = {}
    fecha = None
    clave_actual = None
    fid_actual = None

    with ruta.open(encoding="utf-8", errors="replace") as fh:
        for linea in fh:
            m = RE_FECHA.match(linea)
            if m:
                fecha = m.group(1)

            m = RE_BLOQUE.search(linea)
            if m:
                clave_actual = m.group(1).strip()
                fid_actual = None
                if clave_actual.startswith("file:"):
                    fid_actual = clave_actual[len("file:"):].strip()
                    clave_a_fileid[clave_actual] = fid_actual
                continue

            m = RE_FILEID.search(linea)
            if m:
                fid_actual = m.group(1).strip()
                if clave_actual:
                    clave_a_fileid[clave_actual] = fid_actual
                continue

            m = RE_OK.search(linea)
            if m:
                clave, iw31, iw36, filas_txt = (g.strip() for g in m.groups())
                fid = fid_actual
                if not fid:
                    fid = clave_a_fileid.get(clave)
                if not fid and clave.startswith("file:"):
                    fid = clave[len("file:"):].strip()
                cargas.append({
                    "fecha": fecha,
                    "clave": clave,
                    "file_id": fid,
                    "iw31": iw31,
                    "iw36": iw36,
                    "filas": _filas(filas_txt),
                })
                clave_actual = None
                fid_actual = None
    return cargas


# ------------------------------------------------------------------- sheet

def cargas_desde_sheet() -> dict[str, dict]:
    """{file_id: {"iw36", "filas"}} de las filas del Sheet que hoy tienen col T."""
    sheet = get_sheet_instance()
    all_rows = sheet.get_all_values()

    por_fila: dict[int, tuple[str, str]] = {}     # row -> (link, orden)
    for i, row in enumerate(all_rows[1:]):
        row_index = i + 2

        def col(idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""

        orden = col(COL_T_ORDEN_SAP)
        if orden:
            por_fila[row_index] = (col(COL_L_LINK_PDF), orden)

    # Smart-chips: la URL real vive en la metadata de la celda, no en el texto.
    sin_id = [r for r, (link, _) in por_fila.items() if not extraer_file_id(link)]
    if sin_id:
        try:
            uris = _leer_uris_col_L(sheet)
            for r in sin_id:
                if uris.get(r):
                    por_fila[r] = (uris[r], por_fila[r][1])
        except Exception as e:
            print(f"OJO: no pude leer los smart-chips de col L: {e}")

    out: dict[str, dict] = {}
    for r, (link, orden) in sorted(por_fila.items()):
        fid = extraer_file_id(link)
        if not fid:
            continue
        entrada = out.setdefault(fid, {"iw36": orden, "filas": []})
        entrada["filas"].append(r)
        entrada["iw36"] = entrada["iw36"] or orden
    return out


# ------------------------------------------------------------------ armado

def construir(cargas: list[dict], del_sheet: dict[str, dict]) -> tuple[dict, list]:
    """Devuelve (registro, duplicados).

    El registro se queda con la orden MÁS ANTIGUA de cada PDF: es la legítima, y
    es la que la guarda tiene que citar cuando frene una recarga. Las posteriores
    del mismo PDF se reportan como duplicados.
    """
    por_pdf: "OrderedDict[str, list[dict]]" = OrderedDict()
    for c in cargas:
        if not c["file_id"]:
            continue
        por_pdf.setdefault(c["file_id"], []).append(c)

    registro: dict = {}
    duplicados: list[dict] = []

    for fid, lista in por_pdf.items():
        ordenes = {c["iw36"] for c in lista}
        primera = lista[0]
        registro[fid] = {
            "iw31": primera["iw31"],
            "iw36": primera["iw36"],
            "fecha": primera["fecha"] or "",
            "filas": sorted({f for c in lista if c["iw36"] == primera["iw36"]
                             for f in c["filas"]}),
        }
        if len(ordenes) > 1:
            duplicados.append({"file_id": fid, "cargas": lista})

    # Lo que el Sheet dice hoy y el log no tenía (p. ej. cargas hechas a mano).
    for fid, datos in del_sheet.items():
        if fid in registro:
            continue
        registro[fid] = {
            "iw31": "",
            "iw36": datos["iw36"],
            "fecha": "",
            "filas": sorted(datos["filas"]),
        }
    return registro, duplicados


def cargar_duplicados() -> dict:
    try:
        if RUTA_DUPLICADOS.exists():
            d = json.loads(RUTA_DUPLICADOS.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
    except Exception as e:
        print(f"OJO: no pude leer {RUTA_DUPLICADOS.name}: {e}")
    return {}


def guardar_duplicados(duplicados: list) -> int:
    """Registra los duplicados detectados, preservando los ya marcados resueltos.

    Devuelve cuántos quedan pendientes. Un duplicado que ya se resolvió (Guido
    anuló una de las dos órdenes) NO se vuelve a levantar aunque el log siga
    teniendo las dos cargas: el log es histórico y no cambia.
    """
    previo = cargar_duplicados()
    salida = dict(previo)
    for d in duplicados:
        fid = d["file_id"]
        anterior = previo.get(fid, {})
        salida[fid] = {
            "ordenes": [
                {"fecha": c["fecha"], "iw31": c["iw31"], "iw36": c["iw36"],
                 "filas": c["filas"]}
                for c in d["cargas"]
            ],
            "resuelto": bool(anterior.get("resuelto", False)),
            "nota": anterior.get("nota", ""),
        }
    RUTA_DUPLICADOS.write_text(
        json.dumps(salida, indent=2, ensure_ascii=False), encoding="utf-8")
    return sum(1 for v in salida.values() if not v.get("resuelto"))


def main() -> int:
    p = argparse.ArgumentParser(
        description="Siembra la memoria local de órdenes por PDF de EEVV")
    p.add_argument("--dry-run", action="store_true",
                   help="muestra lo que haría, sin escribir el JSON")
    p.add_argument("--sin-sheet", action="store_true",
                   help="no consulta el Drive; reconstruye sólo desde arbolado.log")
    p.add_argument("--olvidar", metavar="FILE_ID",
                   help="borra ese PDF del registro para permitir recargarlo")
    p.add_argument("--resuelto", metavar="FILE_ID",
                   help="marca un duplicado como resuelto: deja de salir en el "
                        "PDF semanal de Guido")
    p.add_argument("--nota", default="",
                   help="texto a guardar junto con --resuelto (ej. qué se anuló)")
    args = p.parse_args()

    # --- marcar un duplicado como resuelto ---
    if args.resuelto:
        dups = cargar_duplicados()
        entrada = dups.get(args.resuelto)
        if entrada is None:
            print(f"El PDF {args.resuelto} no figura en {RUTA_DUPLICADOS.name}.")
            return 1
        entrada["resuelto"] = True
        if args.nota:
            entrada["nota"] = args.nota
        ordenes = ", ".join(o["iw36"] for o in entrada.get("ordenes", []))
        print(f"Marcado como resuelto: {args.resuelto} (órdenes {ordenes})")
        if args.dry_run:
            print("DRY-RUN: no se escribió nada.")
            return 0
        RUTA_DUPLICADOS.write_text(
            json.dumps(dups, indent=2, ensure_ascii=False), encoding="utf-8")
        print("Deja de salir en el PDF semanal.")
        return 0

    # --- modo olvidar ---
    if args.olvidar:
        registro = cargar_registro_ordenes()
        entrada = registro.pop(args.olvidar, None)
        if entrada is None:
            print(f"El PDF {args.olvidar} no está en el registro. Nada que hacer.")
            return 1
        print(f"Se va a olvidar: {args.olvidar} -> IW36={entrada.get('iw36')} "
              f"({entrada.get('fecha')})")
        if args.dry_run:
            print("DRY-RUN: no se escribió nada.")
            return 0
        RUTA_REGISTRO_ORDENES.write_text(
            json.dumps(registro, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Listo. El próximo run de main_eevv.py va a poder cargar ese PDF "
              f"de nuevo. Registro: {RUTA_REGISTRO_ORDENES}")
        return 0

    # --- reconstrucción ---
    print(f"Leyendo histórico: {LOG_ARBOLADO}")
    cargas = cargas_desde_log(LOG_ARBOLADO)
    con_fid = [c for c in cargas if c["file_id"]]
    print(f"  {len(cargas)} carga(s) OK en el log, {len(con_fid)} con file_id resuelto")
    sin_fid = [c for c in cargas if not c["file_id"]]
    if sin_fid:
        print(f"  OJO: {len(sin_fid)} carga(s) sin file_id (no entran al registro):")
        for c in sin_fid[:10]:
            print(f"     {c['fecha']} {c['clave']} IW36={c['iw36']} filas={c['filas']}")

    del_sheet: dict[str, dict] = {}
    if args.sin_sheet:
        print("Sheet: omitido (--sin-sheet)")
    else:
        print("Leyendo el Sheet de EEVV...")
        try:
            del_sheet = cargas_desde_sheet()
            print(f"  {len(del_sheet)} PDF(s) con orden en col T")
        except Exception as e:
            print(f"  ERROR leyendo el Sheet: {e}")
            print("  Seguí con --sin-sheet si querés sembrar sólo desde el log.")
            return 2

    registro, duplicados = construir(cargas, del_sheet)

    print(f"\nRegistro reconstruido: {len(registro)} PDF(s)")

    if duplicados:
        print(f"\n{'=' * 70}")
        print(f"ATENCIÓN: {len(duplicados)} PDF(s) con MÁS DE UNA orden — revisar con IW33")
        print("=" * 70)
        for d in duplicados:
            print(f"\n  PDF {d['file_id']}")
            for c in d["cargas"]:
                print(f"    {c['fecha']}  IW31={c['iw31']}  IW36={c['iw36']}  "
                      f"filas={c['filas']}  ({c['clave']})")
    else:
        print("\nNingún PDF con más de una orden en el histórico.")

    # Contraste con el Sheet: un PDF cuyo nº de orden ya no figura en ninguna
    # fila es exactamente la situación que produjo el duplicado del 07/08.
    huerfanos = [fid for fid in registro if fid not in del_sheet]
    if huerfanos and not args.sin_sheet:
        print(f"\n{len(huerfanos)} PDF(s) cargados que HOY no tienen ninguna fila "
              f"con su nº en col T (el Sheet ya no los recuerda):")
        for fid in huerfanos[:20]:
            e = registro[fid]
            print(f"    {fid} -> IW36={e['iw36']} ({e['fecha']}) filas orig={e['filas']}")

    if args.dry_run:
        print(f"\nDRY-RUN: no se escribió {RUTA_REGISTRO_ORDENES.name} "
              f"ni {RUTA_DUPLICADOS.name}.")
        return 0

    RUTA_REGISTRO_ORDENES.write_text(
        json.dumps(registro, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nEscrito: {RUTA_REGISTRO_ORDENES}  ({len(registro)} PDF(s))")

    if duplicados:
        pendientes = guardar_duplicados(duplicados)
        print(f"Escrito: {RUTA_DUPLICADOS}  ({pendientes} sin resolver)")
        print("  -> van a salir en el PDF semanal de Guido, en su propia sección.")
        print("  -> cuando se resuelva uno: "
              "py _seed_eevv_ordenes.py --resuelto <file_id> --nota \"...\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
