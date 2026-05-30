"""
Completa órdenes ARRE que quedaron con menos posiciones de las que el aviso tenía
(por el bug del filtro sin tildes en drive_client). NO crea órdenes nuevas, NO toca
los ARMEs ya existentes — solo abre cada orden en IW32, agrega las operaciones U/V
faltantes y la Ampliación de cada una, y guarda.

Después escribe al Drive las filas INIC que correspondían a las posiciones agregadas
(las marca PROG con el MISMO número de orden + ARME que ya tenían sus hermanas).

Uso:
  py _completar_ordenes.py              # procesa TODAS las órdenes incompletas
  py _completar_ordenes.py --avisos N   # procesa las primeras N (para probar)
"""
import argparse
import logging
import time
from collections import defaultdict
from datetime import datetime

import win32com.client

from drive_client import (
    _get_sheet, get_sheet_instance, COL_B, COL_C, COL_D, COL_E,
    COL_O, COL_Q, COL_R, COL_U, COL_V,
)
from sap_client import (
    _ir_a_transaccion, _confirmar_advertencias, _seleccionar_tab,
    _ir_a_pestana_oper, _tabla_oper_disponible, _manejar_popup_texto_estandar,
    _abrir_ampliacion, _completar_ampliacion, _volver, _guardar,
    TABLA_OPER, COL_CLAVE, COL_DURACION,
    PAUSA, PAUSA_L, VKEY_ENTER,
)
from report_pdf import registrar_corrida

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("arbolado.log", encoding="utf-8")],
)
logger = logging.getLogger(__name__)


def _get_session():
    sap = win32com.client.GetObject("SAPGUI")
    return sap.GetScriptingEngine.Children(0).Children(0)


# ---------------------------------------------------------------------------
# Lectura del Drive: identificar avisos con filas faltantes
# ---------------------------------------------------------------------------

def _leer_casos_incompletos():
    """Devuelve lista de dicts:
       { aviso, orden, arme, faltantes: [{row, especie, altura, U, V}], filas_inic: [rows] }
    """
    sheet = _get_sheet()
    rows = sheet.get_all_values()[1:]
    by_aviso = defaultdict(list)
    for i, row in enumerate(rows):
        idx = i + 2
        def col(c): return row[c].strip() if c < len(row) else ""
        av = col(COL_B)
        if not av:
            continue
        by_aviso[av].append({
            "row": idx,
            "estado": col(COL_E),
            "condicion": col(COL_O),
            "orden": col(COL_C),
            "arme":  col(COL_D),
            "especie": col(COL_Q),
            "altura":  col(COL_R),
            "U": col(COL_U),
            "V": col(COL_V),
        })

    casos = []
    for av, posiciones in by_aviso.items():
        if len(posiciones) < 2:
            continue
        progs = [p for p in posiciones if p["estado"] == "PROG"]
        inics = [p for p in posiciones if p["estado"] == "INIC"]
        if not (progs and inics):
            continue
        ordenes = {p["orden"] for p in progs if p["orden"]}
        armes   = {p["arme"]  for p in progs if p["arme"]}
        if len(ordenes) != 1:
            logger.warning(f"Aviso {av}: {len(ordenes)} ordenes distintas en filas PROG — skip")
            continue
        casos.append({
            "aviso": av,
            "orden": next(iter(ordenes)),
            "arme":  next(iter(armes)) if armes else "",
            "faltantes": inics,
        })
    return casos


# ---------------------------------------------------------------------------
# SAP: abrir orden, agregar posiciones faltantes, guardar
# ---------------------------------------------------------------------------

def _contar_filas_oper(session) -> int:
    """
    Cuenta cuántas filas de Oper. ya tienen clave (KTSCH) cargada.
    En IW32 (modificar orden existente) la tabla puede tardar en dibujar las celdas;
    se reintenta hasta que la celda [0,0] sea legible, y se ignoran fallos puntuales
    sin abortar el conteo (no usar break ante except).
    """
    # Esperar a que la primera celda sea legible (la tabla puede tardar en dibujarse)
    for intento in range(10):
        try:
            session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=0)}").Text
            break
        except Exception:
            time.sleep(0.3)
    else:
        logger.warning("_contar_filas_oper: la celda [0,0] de Oper. no se hizo legible")
        return 0

    tabla = session.findById(TABLA_OPER)
    n = 0
    fallos_consecutivos = 0
    for i in range(max(tabla.RowCount, 30)):
        try:
            v = session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=i)}").Text.strip()
            fallos_consecutivos = 0
        except Exception:
            fallos_consecutivos += 1
            # 3 fallos seguidos asumimos fin de tabla (filas no dibujadas / fuera de scroll)
            if fallos_consecutivos >= 3:
                break
            continue
        if v:
            n = i + 1   # max índice con clave + 1
        # NO hacer break si v está vacío: puede haber celdas vacías intermedias
    return n


def _escribir_fila_oper(session, fila: int, clave: str, duracion: str = "1") -> bool:
    """Escribe clave + duracion en la fila. Si la clave está vacía, no escribe
    y devuelve False (para no crear filas fantasma en SAP)."""
    if not clave or not clave.strip():
        return False
    session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=fila)}").Text = clave
    time.sleep(0.2)
    session.findById(f"{TABLA_OPER}/{COL_DURACION.format(fila=fila)}").Text = duracion
    time.sleep(0.2)
    return True


def completar_orden(session, orden: str, faltantes: list[dict]) -> None:
    """Abre la orden en IW32 y agrega las posiciones faltantes."""
    logger.info(f"IW32: abriendo orden {orden} (faltan {len(faltantes)} posicion/es)")
    _ir_a_transaccion(session, "IW32")
    session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    time.sleep(PAUSA_L)
    _confirmar_advertencias(session)

    # Ir a Oper.
    _ir_a_pestana_oper(session)
    if not _tabla_oper_disponible(session):
        raise RuntimeError(f"orden {orden}: no se pudo activar pestana Oper.")

    existentes = _contar_filas_oper(session)
    logger.info(f"  orden {orden}: ya tiene {existentes} fila(s) en Oper.")

    # Cargar primero todas las claves U faltantes, después todas las V (mismo
    # orden que crear orden nueva, pero a partir de la fila existente).
    # Si U o V de una posición están vacíos en el Drive, los salteamos para no
    # crear filas fantasma en SAP.
    fila = existentes
    indices_u_creadas = []  # idx de tabla por cada U efectivamente escrita
    for f in faltantes:
        if _escribir_fila_oper(session, fila, f["U"], "1"):
            indices_u_creadas.append((fila, f))
            fila += 1
        else:
            logger.info(f"  U vacía en Drive para esta posición — se saltea fila de U")
    for f in faltantes:
        if _escribir_fila_oper(session, fila, f["V"], "1"):
            fila += 1
        else:
            logger.info(f"  V vacía en Drive para esta posición — se saltea fila de V")

    # Validar con Enter (puede disparar popup texto estándar)
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    time.sleep(PAUSA_L)
    _manejar_popup_texto_estandar(session)
    _confirmar_advertencias(session)

    # Ampliación: solo de las filas U que efectivamente se escribieron
    for idx, f in indices_u_creadas:
        _seleccionar_fila_oper_local(session, idx)
        _abrir_ampliacion(session)
        _completar_ampliacion(session, f["especie"], f["altura"])
        _volver(session)
        _confirmar_advertencias(session)

    # Volver a Datos cab. y guardar
    _seleccionar_tab(session, "tabpIHKZ")
    _guardar(session)
    logger.info(f"  orden {orden}: guardada con posiciones agregadas")


def _seleccionar_fila_oper_local(session, idx: int):
    tabla = session.findById(TABLA_OPER)
    try:
        tabla.getAbsoluteRow(idx).Selected = True
    except Exception:
        pass
    try:
        session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=idx)}").setFocus()
    except Exception:
        pass
    time.sleep(0.2)


# ---------------------------------------------------------------------------
# Drive: marcar PROG las filas INIC con los mismos numeros de orden + ARME
# ---------------------------------------------------------------------------

def _marcar_filas_prog(sheet, filas: list[dict], orden: str, arme: str) -> None:
    updates = []
    bold = []
    for f in filas:
        r = f["row"]
        updates.append({"range": f"C{r}", "values": [[orden]]})
        updates.append({"range": f"D{r}", "values": [[arme]]})
        updates.append({"range": f"E{r}", "values": [["PROG"]]})
        bold.append(f"C{r}:D{r}")
    sheet.batch_update(updates)
    fmt = {"textFormat": {"bold": True}}
    for r in bold:
        sheet.format(r, fmt)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--avisos", type=int, default=None,
                        help="Procesar como mucho N casos (para probar)")
    args = parser.parse_args()

    casos = _leer_casos_incompletos()
    logger.info(f"Casos incompletos detectados: {len(casos)}")
    if args.avisos:
        casos = casos[: args.avisos]
        logger.info(f"--avisos {args.avisos}: procesando {len(casos)}")

    if not casos:
        logger.info("Nada que completar.")
        return

    sheet = get_sheet_instance()
    session = _get_session()

    inicio = datetime.now()
    exitosos = []
    errores = []
    for c in casos:
        try:
            logger.info(f"--- {c['aviso']}: orden {c['orden']} + {len(c['faltantes'])} posicion(es) faltante(s) ---")
            completar_orden(session, c["orden"], c["faltantes"])
            _marcar_filas_prog(sheet, c["faltantes"], c["orden"], c["arme"])
            exitosos.append({
                "aviso": c["aviso"],
                "orden": c["orden"],
                "arme":  c["arme"],
                "posiciones": len(c["faltantes"]),  # las agregadas
            })
            logger.info(f"OK {c['aviso']}: agregadas {len(c['faltantes'])} posicion(es)")
        except Exception as e:
            logger.error(f"ERROR {c['aviso']}: {e}", exc_info=True)
            errores.append({"aviso": c["aviso"], "error": str(e)})

    fin = datetime.now()
    try:
        registrar_corrida(exitosos, errores, inicio, fin, total_pendientes=len(casos))
    except Exception as e:
        logger.error(f"No se pudo actualizar el PDF: {e}", exc_info=True)

    logger.info(f"Completar ordenes fin: {len(exitosos)} OK, {len(errores)} errores")


if __name__ == "__main__":
    main()
