"""
=============================================================================
BAJADA DIARIA DE RECLAMOS — NO MEZCLAR CON LOS FLUJOS DE CARGA
=============================================================================

Copia al Drive los reclamos nuevos de arbolado que entraron a SAP, como la
bajada manual de Alexis (videollamada del 14/12/2026). SAP sólo se LEE (IW67 +
IW23); en el Drive sólo se AGREGAN filas al final de cada solapa.

Por reclamo nuevo: dirección, aviso, fecha, comentario del vecino y, donde Alexis
lo pone, Estado SAP = INIC. Reglas: `bajada_reclamos_drive.py`; SAP:
`sap_bajada_reclamos.py`.

Nuevo = su fecha (en corte de raíz, "Modificado el") cae desde la última bajada
que terminó bien (menos un día de margen) Y el aviso no aparece en ninguna
solapa del Sheet NI en la memoria propia (`bajada_reclamos_cargados.json`). Así
correrla de más no duplica nada.

Uso:
    py main_bajada_reclamos.py --dry-run          # lista lo que copiaría; no escribe
    py main_bajada_reclamos.py --dry-run --sin-comentarios   # más rápido
    py main_bajada_reclamos.py --desde 11/12/2026 # ventana a mano
    py main_bajada_reclamos.py --limit 3

Programada 09:00, 12:00 y 19:00 L-V (`ArboladoGCBA_BajadaReclamos_Diaria`).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import bajada_reclamos_drive as drive

LOG_FILE = "bajada_reclamos.log"
FLUJO = "BAJADA DE RECLAMOS"

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ])


def _guardar_historial(inicio: datetime, ok: list, errores: list) -> None:
    ruta = Path("..") / "reportes" / f"bajada_reclamos_historial_{inicio:%Y-%m-%d}.json"
    datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else []
    datos.append({"inicio": inicio.isoformat(timespec="seconds"),
                  "fin": datetime.now().isoformat(timespec="seconds"),
                  "exitosos": ok, "errores": errores})
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


MAX_RECLAMOS_EN_MENSAJE = 20


def mensaje_fin(inicio: datetime, ok: list, errores: list, n_medidas: int,
                ya_en_drive: int, parcial: bool = False) -> str:
    """Aviso de fin de corrida para Telegram (Jonathan, 15/12/2026).

    Sale en cada corrida que llegó al final, también con 0 reclamos nuevos: el
    silencio no distingue "no había nada" de "no corrió". Lo que NO llegó al final
    (VPN, SAP, Drive) lo avisan el watchdog y las alertas de siempre. Arranca con
    📥 y no con un ícono de problema: no tiene que ir al diagnosticador."""
    from html import escape
    titulo = f"📥 <b>Bajada de reclamos — {inicio:%d/%m %H:%M}</b>"
    if parcial:
        titulo += " <i>(corrida a mano, parcial)</i>"
    lineas = [titulo, ""]
    if not ok and not errores:
        lineas.append(f"Sin reclamos nuevos: de las {n_medidas} medidas abiertas en SAP, "
                      f"{ya_en_drive} ya estaban en el Drive.")
        return "\n".join(lineas)
    if ok:
        lineas.append(f"<b>{len(ok)} reclamo{'s' if len(ok) != 1 else ''} nuevo"
                      f"{'s' if len(ok) != 1 else ''} copiado{'s' if len(ok) != 1 else ''} al Drive</b>")
        for solapa, n in sorted(Counter(r["solapa"] for r in ok).items()):
            lineas.append(f"• {escape(solapa)}: {n}")
        lineas.append("")
        for r in ok[:MAX_RECLAMOS_EN_MENSAJE]:
            lineas.append(f"{escape(r['aviso'])} · {escape(r['direccion'] or 's/dirección')} "
                          f"→ {escape(r['solapa'])} (fila {r['fila']})")
        if len(ok) > MAX_RECLAMOS_EN_MENSAJE:
            lineas.append(f"… y {len(ok) - MAX_RECLAMOS_EN_MENSAJE} más")
    if errores:
        if ok:
            lineas.append("")
        lineas.append(f"<b>{len(errores)} no se pudo copiar</b> (quedan para la próxima corrida):")
        for e in errores[:MAX_RECLAMOS_EN_MENSAJE]:
            lineas.append(f"{escape(e['aviso'])} · {escape(e['direccion'] or 's/dirección')}: "
                          f"{escape(str(e['error'])[:150])}")
    return "\n".join(lineas)


def _avisar_telegram(texto: str) -> None:
    """Nunca corta la corrida: el Drive ya quedó escrito."""
    try:
        alertas = str(Path(__file__).resolve().parent.parent / "_alertas")
        if alertas not in sys.path:
            sys.path.insert(0, alertas)
        from telegram import enviar
        if enviar(texto):
            logger.info(f"{FLUJO}: resumen enviado por Telegram")
        else:
            logger.warning(f"{FLUJO}: el resumen no salió por Telegram (ver _alertas\\telegram.log)")
    except Exception as e:
        logger.warning(f"{FLUJO}: el resumen no salió por Telegram: {type(e).__name__}: {e}")


def main() -> int:
    p = argparse.ArgumentParser(description="Bajada diaria de reclamos")
    p.add_argument("--dry-run", action="store_true", help="lista lo que copiaría; no escribe")
    p.add_argument("--sin-comentarios", action="store_true",
                   help="no lee el comentario del vecino en IW23 (sólo con --dry-run)")
    p.add_argument("--desde", type=str, default=None, help="inicio de la ventana, DD/MM/AAAA")
    p.add_argument("--limit", type=int, default=None, help="máximo de reclamos a copiar")
    p.add_argument("--aviso", action="append", default=None,
                   help="sólo ese aviso (se puede repetir)")
    args = p.parse_args()
    if args.sin_comentarios and not args.dry_run:
        p.error("--sin-comentarios sólo con --dry-run: el comentario es parte de la bajada")

    configurar_logging()
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"{FLUJO} — inicio {inicio:%Y-%m-%d %H:%M:%S}{' (DRY-RUN)' if args.dry_run else ''}")

    estado = drive.leer_json(drive.ESTADO)
    memoria = drive.leer_json(drive.MEMORIA)
    hoy = date.today()
    desde = (datetime.strptime(args.desde, "%d/%m/%Y").date() if args.desde
             else drive.inicio_ventana(estado, hoy))
    logger.info(f"{FLUJO}: reclamos desde el {desde:%d/%m/%Y}"
                f" (última bajada OK: {estado.get('ultima_ok', 'nunca')})")

    # 1. Drive primero: si no se puede leer, no tiene sentido entrar a SAP.
    try:
        ss = drive.get_spreadsheet()
        problemas = drive.verificar_estructura(ss)
        if problemas:
            import _estructura
            _estructura.reportar_estructura(problemas, FLUJO, logger)
            return 2
        conocidos = drive.avisos_en_drive(ss) | set(memoria)
    except Exception as e:
        logger.error(f"{FLUJO}: error leyendo el Drive: {e}", exc_info=True)
        return 1
    logger.info(f"{FLUJO}: {len(conocidos)} avisos ya están en el Drive o en la memoria")

    # 2. SAP: la lista de medidas abiertas (sólo lectura).
    import sap_bajada_reclamos as sap
    try:
        medidas = sap.leer_recientes(desde)
    except Exception as e:
        logger.error(f"{FLUJO}: falla al leer la lista de SAP (IW67): {e}", exc_info=True)
        return 1

    sel = drive.seleccionar(medidas, desde, conocidos)
    for texto, n in sorted(sel.sin_solapa.items()):
        logger.info(f"  sin solapa en el mapeo de Alexis (no se baja): '{texto}' x{n}")
    logger.info(f"{FLUJO}: {len(medidas)} medidas abiertas -> {len(sel.nuevos)} reclamos nuevos "
                f"({sel.ya_en_drive} ya en el Drive, {sel.con_orden} con orden, "
                f"{sel.viejos} anteriores al {desde:%d/%m/%Y})")
    nuevos = sel.nuevos
    if args.aviso:
        pedidos = {a.strip().upper() for a in args.aviso}
        nuevos = [r for r in nuevos if r.aviso in pedidos]
        for a in sorted(pedidos - {r.aviso for r in nuevos}):
            logger.info(f"  --aviso {a}: no está entre los nuevos")
    if args.limit:
        nuevos = nuevos[:args.limit]
    # Una corrida parcial no mueve la ventana: lo que quedó afuera tiene que
    # seguir entrando en la próxima (si no, un --limit perdía los reclamos viejos).
    parcial = bool(args.aviso or args.limit or args.desde)
    for solapa, n in Counter(r.solapa for r in nuevos).items():
        logger.info(f"  {solapa}: {n}")

    # 3. Comentario del vecino (IW23, sólo lectura).
    errores, ok = [], []
    if not args.sin_comentarios:
        for r in nuevos:
            try:
                r.comentario = sap.leer_comentario(r.aviso)
                if not r.comentario:
                    logger.info(f"Aviso {r.aviso} ({r.direccion}): sin comentario en SAP")
            except Exception as e:
                # El reclamo se copia igual: perderlo es peor que copiarlo sin comentario.
                logger.error(f"Aviso {r.aviso} ({r.direccion}): no pude leer el comentario "
                             f"del vecino en IW23 — se copia sin comentario: {e}")

    for r in nuevos:
        fecha = r.fecha.strftime("%d/%m/%Y") if r.fecha else "sin fecha"
        logger.info(f"  -> {r.solapa}: {r.aviso} | {r.direccion} | {fecha} | {r.clase} | "
                    f"{(r.comentario or '')[:80]}")

    if args.dry_run:
        logger.info(f"{FLUJO}: fin (dry-run, no se escribió nada)")
        return 0

    # 4. Drive: una fila por reclamo, releída. La memoria se guarda en cada uno.
    for r in nuevos:
        try:
            fila = drive.escribir_reclamo(ss, r)
            memoria[r.aviso] = {"solapa": r.solapa, "fila": fila,
                                "fecha": datetime.now().isoformat(timespec="seconds")}
            drive.guardar_json(drive.MEMORIA, memoria)
            ok.append({"aviso": r.aviso, "direccion": r.direccion, "solapa": r.solapa, "fila": fila})
            logger.info(f"Aviso {r.aviso} ({r.direccion}): copiado a {r.solapa} fila {fila}")
        except Exception as e:
            logger.error(f"Aviso {r.aviso} ({r.direccion}): no se pudo copiar a {r.solapa}: {e}",
                         exc_info=True)
            errores.append({"aviso": r.aviso, "direccion": r.direccion, "error": str(e)})

    if not errores and not parcial:
        estado["ultima_ok"] = inicio.isoformat(timespec="seconds")
        drive.guardar_json(drive.ESTADO, estado)
    _guardar_historial(inicio, ok, errores)
    logger.info(f"Resumen {FLUJO}: {len(ok)}/{len(nuevos)} reclamos copiados, {len(errores)} con error")
    _avisar_telegram(mensaje_fin(inicio, ok, errores, len(medidas), sel.ya_en_drive, parcial))
    return 0 if not errores else 3


if __name__ == "__main__":
    sys.exit(main())
