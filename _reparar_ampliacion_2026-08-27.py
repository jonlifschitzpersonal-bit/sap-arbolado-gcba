r"""
Reparación puntual: las 9 órdenes del 27/08/2026 que quedaron sin especie ni
altura de copa en la Ampliación.

Qué pasó: ese día el Sheet empezó a traer el nombre científico de la especie
('Platanus x acerifolia (Platano)', 31 chars; 'Fraxinus sp. (Fresno)', 21) en vez
de 'platano' / 'fresno'. El campo USR00 admite 20, así que SAP rechazó el `.Text`
con `invalid argument` (613) y —como USR05 se escribe después, en el mismo `try`—
la orden se quedó además sin la altura. `sap_client._completar_ampliacion` sólo
logueaba un WARNING y seguía: las 12 órdenes se crearon y la corrida informó
12/12 OK. Las 3 que no fallaron traían especies de 6-7 caracteres.

El motor ya recorta al `MaxLength` (`_escribir_campo_ampliacion`, misma solución
que `sap_aceptar_plantaciones` y `sap_reposiciones`), así que esto NO se repite.
Este script es sólo para las 9 que ya estaban creadas.

Uso:
    py _reparar_ampliacion_2026-08-27.py --dry-run     # lee y reporta, no toca nada
    py _reparar_ampliacion_2026-08-27.py               # repara

**Correrlo fuera de las ventanas de corrida** (la sesión de SAP es una sola) y
con el keep-alive sin corridas en curso. Es idempotente: una orden que ya tiene
la especie cargada se saltea.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time

import sap_client as sc
import drive_client as dc

logger = logging.getLogger(__name__)

# Las 9 órdenes con el WARNING de Ampliación en `arbolado.log` del 27/08/2026.
# Se listan explícitas a propósito: es una reparación de un lote conocido, no una
# barrida. Las 3 sanas de esa corrida (408366725, 408366728, 408366733) NO están.
ORDENES = [
    "408366735", "408366738", "408366780", "408366782", "408366786",
    "408366789", "408366793", "408366795", "408366797",
]


def _config_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler("arbolado.log", encoding="utf-8"),
                  logging.StreamHandler(sys.stdout)],
    )


def datos_por_orden() -> dict[str, dict]:
    """Especie, altura y datos del caso para cada orden, leídos del Sheet.

    Por nombre de header, nunca por posición fija: al Drive le reordenan columnas
    sin avisar y leer por posición falla en silencio.
    """
    sheet = dc._get_sheet()
    faltan = dc.verificar_estructura(sheet)
    if faltan:
        raise RuntimeError(f"la estructura del Sheet no coincide: {faltan}")

    porto = {}
    for i, fila in enumerate(sheet.get_all_values(), start=1):
        def col(c):
            return fila[c].strip() if c < len(fila) else ""
        orden = col(dc.COL_C)
        if orden in ORDENES:
            porto[orden] = {
                "row_index": i,
                "aviso": col(dc.COL_B),
                "direccion": col(dc.COL_A),
                "especie": col(dc.COL_Q),
                "altura": col(dc.COL_R),
            }
    return porto


def _abrir_en_iw32(session, orden: str) -> None:
    sc._ir_a_transaccion(session, "IW32")
    session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    session.findById("wnd[0]").sendVKey(sc.VKEY_ENTER)
    time.sleep(sc.PAUSA_L)
    sc._confirmar_advertencias(session)


def _leer_ampliacion(session) -> tuple[str, str]:
    """(especie, altura) como están hoy en la Ampliación abierta."""
    base = sc.AMPLIACION_BASE
    esp = session.findById(f"{base}/ctxtAFVGD-USR00").Text
    alt = session.findById(f"{base}/ctxtAFVGD-USR05").Text
    return esp.strip(), alt.strip()


def reparar(session, orden: str, datos: dict, dry_run: bool) -> str:
    """Devuelve qué se hizo: 'reparada', 'ya-estaba', 'pendiente' o 'error: …'."""
    ident = (f"orden {orden} (fila {datos['row_index']} · "
             f"{datos['direccion'] or 'sin direccion'} / {datos['aviso']})")
    _abrir_en_iw32(session, orden)
    sc._ir_a_pestana_oper(session)
    sc._seleccionar_fila_oper(session, 0)
    sc._abrir_ampliacion(session)

    try:
        esp_actual, alt_actual = _leer_ampliacion(session)
    except Exception as e:
        return f"error: no pude leer la Ampliación — {e}"

    if esp_actual:
        logger.info(f"  {ident}: ya tiene especie '{esp_actual}' — se saltea")
        sc._volver(session)
        return "ya-estaba"

    esperado = datos["especie"][:20]
    logger.info(f"  {ident}: especie vacía; el Sheet dice "
                f"'{datos['especie']}' ({len(datos['especie'])}) -> '{esperado}', "
                f"altura '{datos['altura']}'")
    if dry_run:
        sc._volver(session)
        return "pendiente"

    # `_completar_ampliacion` ya recorta al MaxLength y verifica releyendo.
    sc._completar_ampliacion(session, datos["especie"], datos["altura"])
    sc._volver(session)
    sc._confirmar_advertencias(session)
    sc._seleccionar_tab(session, "tabpIHKZ")
    sc._guardar(session)

    # Verificar releyendo, con la orden reabierta: el "OK" del log no es
    # evidencia, y acá el costo de equivocarse es una orden que se liquida mal.
    _abrir_en_iw32(session, orden)
    sc._ir_a_pestana_oper(session)
    sc._seleccionar_fila_oper(session, 0)
    sc._abrir_ampliacion(session)
    esp_final, alt_final = _leer_ampliacion(session)
    sc._volver(session)
    if esp_final.upper() != esperado.upper():
        return f"error: quedó '{esp_final}' y se esperaba '{esperado}'"
    logger.info(f"  {ident}: OK — especie='{esp_final}' altura='{alt_final}'")
    return "reparada"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dry-run", action="store_true",
                   help="sólo leer y reportar, sin tocar SAP")
    args = p.parse_args()
    _config_logging()

    logger.info("=" * 60)
    logger.info(f"Reparar Ampliación 27/08/2026 — {len(ORDENES)} orden/es"
                f"{' (DRY RUN)' if args.dry_run else ''}")
    logger.info("=" * 60)

    datos = datos_por_orden()
    faltantes = [o for o in ORDENES if o not in datos]
    if faltantes:
        logger.warning(f"No encontré en el Sheet: {faltantes}")

    session = sc._get_session()
    resultados = {}
    for orden in ORDENES:
        if orden not in datos:
            resultados[orden] = "error: no está en el Sheet"
            continue
        try:
            resultados[orden] = reparar(session, orden, datos[orden], args.dry_run)
        except Exception as e:
            logger.warning(f"  orden {orden}: falló — {e}")
            resultados[orden] = f"error: {e}"

    # Dejar SAP en el menú principal: si queda en IW32, la corrida siguiente
    # arranca sobre el estado residual de la última orden abierta.
    if not args.dry_run:
        try:
            sc._reset_a_menu_principal(session)
        except Exception as e:
            logger.warning(f"No pude volver al menú principal: {e} "
                           f"— correr `py _reset_sap.py` antes de la próxima corrida")

    logger.info("-" * 60)
    for orden, r in resultados.items():
        logger.info(f"  {orden}: {r}")
    hechas = sum(1 for r in resultados.values() if r == "reparada")
    errores = [o for o, r in resultados.items() if r.startswith("error")]
    logger.info(f"Resumen: {hechas} reparada(s), {len(errores)} con error")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
