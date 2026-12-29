"""
=============================================================================
FLUJO PROBLEMAS DE INTERVENCIÓN DE ARBOLADO — NO MEZCLAR CON OTROS FLUJOS
=============================================================================

Resuelve los reclamos de la solapa 'Problemas de intervención de arbolado'
(prestación 6.13, SLA de 2 días) según lo que el inspector marcó en la col
`Estado`: los deriva (cambia la prestación y copia aviso + dirección a la solapa
destino) o los cancela. Reglas: `intervencion_drive.DESTINOS`. Spec:
`docs/flujo-intervencion.md`.

Uso:
    py main_intervencion.py --dry-run               # lista los casos; no toca nada
    py main_intervencion.py --dry-run --leer-sap    # + foto de cada aviso en IW23
    py main_intervencion.py --aviso S01326124/26    # sólo ese (repetible)
    py main_intervencion.py --limit 1
    py main_intervencion.py --aviso S01325921/26 --reprocesar   # el Sheet ya dice DERIVADO/CANC
                                                               # pero en SAP no se hizo

Por caso, en este orden (si se corta, la corrida siguiente lo retoma sin duplicar):
    1. SAP: derivar o cancelar, y releer en IW23
    2. Drive: copiar aviso + dirección a la solapa destino (si no estaba)
    3. Drive: col 'estado en sap' = DERIVADO / CANC (por contenido, releyendo)

Un caso que necesita una decisión de Guido/Alexis se saltea y sigue el resto.
Una falla de SAP que no entendemos corta la corrida (salvo --seguir-en-error):
es un flujo nuevo.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import _estructura
import intervencion_drive as drive
from intervencion_drive import FLUJO

LOG_FILE = "intervencion.log"
SKIP_FILE = Path("skip_intervencion.txt")

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ])


def _cargar_skip() -> set[str]:
    """Avisos a saltear (uno por línea, `#` comenta)."""
    if not SKIP_FILE.exists():
        return set()
    items = set()
    for linea in SKIP_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip().upper()
        if linea:
            items.add(linea)
    return items


def _guardar_historial(inicio: datetime, ok: list, para_guido: list, errores: list) -> None:
    ruta = Path("..") / "reportes" / f"intervencion_historial_{inicio:%Y-%m-%d}.json"
    datos = []
    if ruta.exists():
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos.append({"inicio": inicio.isoformat(timespec="seconds"),
                  "fin": datetime.now().isoformat(timespec="seconds"),
                  "exitosos": ok, "para_guido": para_guido, "errores": errores})
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def procesar(caso: drive.Caso, ss, ws_origen) -> dict:
    import sap_intervencion as sap
    d = caso.destino
    if d.accion == "derivar":
        hecho_sap = sap.derivar(caso.aviso, d.prestacion, d.grupo_planif, ident=caso.ident())
        hecho_drive = drive.copiar_a_destino(ss, d.solapa, caso.aviso, caso.direccion)
    else:
        hecho_sap = sap.cancelar(caso.aviso, d.texto, ident=caso.ident())
        hecho_drive = ""
    fila = drive.escribir_estado_sap(ws_origen, caso.aviso, d.estado_final)
    return {"aviso": caso.aviso, "direccion": caso.direccion, "estado": caso.estado_raw,
            "fila": fila, "sap": hecho_sap, "drive": hecho_drive, "resultado": d.estado_final}


def main() -> int:
    p = argparse.ArgumentParser(description="Problemas de intervención de arbolado")
    p.add_argument("--dry-run", action="store_true", help="lista los casos; no toca SAP ni Drive")
    p.add_argument("--leer-sap", action="store_true",
                   help="con --dry-run: lee cada aviso en IW23 (visualización)")
    p.add_argument("--aviso", action="append", default=[], help="sólo ese aviso (repetible)")
    p.add_argument("--reprocesar", action="store_true",
                   help="con --aviso: lo toma aunque 'estado en sap' ya tenga valor "
                        "(el Sheet dice que se hizo pero en SAP no)")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--seguir-en-error", action="store_true")
    args = p.parse_args()
    if args.reprocesar and not args.aviso:
        p.error("--reprocesar sólo va con --aviso")

    configurar_logging()
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"{FLUJO} — inicio {inicio:%Y-%m-%d %H:%M:%S}{' (DRY-RUN)' if args.dry_run else ''}")

    try:
        from dotenv import load_dotenv
        load_dotenv()
        ss = drive.get_spreadsheet()
        ws = drive.hoja_origen(ss)
        filas = ws.get_all_values()
        reprocesar = frozenset(a.strip().upper() for a in args.aviso) if args.reprocesar else frozenset()
        lectura = drive.leer_casos(filas, reprocesar)
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive: {e}", exc_info=True)
        return 1
    if lectura.problemas:
        _estructura.reportar_estructura(lectura.problemas, FLUJO, logger)
        return 2

    try:
        idx, _ = drive._idx_headers(filas[0], (drive.H_ESTADO,))
        nuevas = drive.opciones_nuevas(drive.leer_opciones_estado(ss, ws, idx[drive.H_ESTADO]))
        if nuevas:
            logger.warning(f"{FLUJO}: el desplegable de la columna Estado tiene opciones que el "
                           f"robot no sabe resolver: {nuevas}. Las filas que las usen no se tocan.")
    except Exception as e:
        logger.warning(f"{FLUJO}: no pude leer el desplegable de la columna Estado: {e}")

    for m in lectura.incidencias:
        logger.warning(m)

    casos = lectura.casos
    skip = _cargar_skip()
    for c in [c for c in casos if c.aviso in skip]:
        logger.info(f"{c.ident()}: salteado por {SKIP_FILE}")
    casos = [c for c in casos if c.aviso not in skip]
    if args.aviso:
        pedidos = {a.strip().upper() for a in args.aviso}
        casos = [c for c in casos if c.aviso in pedidos]
    if args.limit:
        casos = casos[:args.limit]

    logger.info(f"{FLUJO}: {len(casos)} caso(s) a resolver")
    for c in casos:
        d = c.destino
        que = (f"derivar a {d.prestacion}" + (f" + grupo {d.grupo_planif}" if d.grupo_planif else "")
               + f" y copiar a {d.solapa}") if d.accion == "derivar" else \
              ("cancelar" + (f" con texto '{d.texto}'" if d.texto else ""))
        logger.info(f"  {c.ident()} [{c.estado_raw}] → {que}")

    if args.dry_run:
        if args.leer_sap and casos:
            import sap_intervencion as sap
            for c in casos:
                try:
                    logger.info(f"  {c.aviso} en SAP: {sap.leer_aviso(c.aviso).resumen()}")
                except Exception as e:
                    logger.warning(f"  {c.aviso}: no se pudo leer en IW23: {e}")
        logger.info(f"{FLUJO}: fin (dry-run, no se tocó nada)")
        return 0
    if not casos:
        logger.info(f"{FLUJO}: fin, nada para resolver")
        return 0

    import sap_intervencion as sap
    ok, para_guido, errores = [], [], []
    from pausa_entre_casos import entre_casos
    for c in entre_casos(casos):
        logger.info(f"--- {c.ident()} [{c.estado_raw}]")
        try:
            r = procesar(c, ss, ws)
            ok.append(r)
            logger.info(f"{c.ident()}: OK — {r['sap']}"
                        + (f", {r['drive']}" if r['drive'] else "") + f", estado en sap = {r['resultado']}")
        except sap.CasoParaGuido as e:
            logger.warning(str(e))
            para_guido.append({"aviso": c.aviso, "direccion": c.direccion, "motivo": str(e)})
        except Exception as e:
            msg = str(e) if str(e).startswith(c.aviso) else f"{c.ident()}: falla en la corrida — {e}"
            logger.error(msg, exc_info=True)
            errores.append({"aviso": c.aviso, "direccion": c.direccion, "error": msg})
            if not args.seguir_en_error:
                logger.error(f"{FLUJO}: se corta la corrida en el primer error")
                break

    try:
        from sap_client import _get_session, _reset_a_menu_principal
        _reset_a_menu_principal(_get_session())
    except Exception:
        pass
    _guardar_historial(inicio, ok, para_guido, errores)
    logger.info(f"Resumen {FLUJO}: {len(ok)}/{len(casos)} OK, {len(para_guido)} para Guido, "
                f"{len(errores)} con error")
    return 0 if not errores else 3


if __name__ == "__main__":
    sys.exit(main())
