"""
Completa órdenes ARRE que quedaron con menos posiciones de las que el aviso tenía
(por el bug del filtro sin tildes en drive_client). NO crea órdenes nuevas: abre cada
orden en IW32, agrega las operaciones U/V faltantes y la Ampliación de cada una, y guarda.
Desde el 18/12/2026 hace lo mismo en el ARME, que es lo que se acepta y se liquida: antes
quedaba con menos posiciones que la orden (SALGUERO 1225).

Después escribe al Drive las filas INIC que correspondían a las posiciones agregadas
(las marca PROG con el MISMO número de orden + ARME que ya tenían sus hermanas).

Uso:
  py _completar_ordenes.py              # procesa TODAS las órdenes incompletas
  py _completar_ordenes.py --avisos N   # procesa las primeras N (para probar)
"""
import argparse
import json
import logging
import re
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import win32com.client

from drive_client import (
    _get_sheet, get_sheet_instance, _primer_aviso, _normalizar, condicion_canonica,
    detectar_posiciones_huerfanas, leer_filas_blancas,
    altura_valida, msg_altura_invalida, completar_claves, msg_claves_faltantes,
    COL_A, COL_B, COL_C, COL_D, COL_E, COL_O, COL_Q, COL_R, COL_U, COL_V,
)
from sap_client import (
    _ir_a_transaccion, _confirmar_advertencias, _seleccionar_tab,
    _ir_a_pestana_oper, _tabla_oper_disponible, _manejar_popup_texto_estandar,
    _abrir_ampliacion, _completar_ampliacion, _volver, _guardar,
    TABLA_OPER, COL_CLAVE, COL_DURACION,
    PAUSA, PAUSA_L, VKEY_ENTER,
)
# OJO: NO se usa `report_pdf.registrar_corrida`. Ese historial es el de puntuales
# y de él salen las "órdenes creadas" que ve el cliente; acá no se crea ninguna
# orden, se le agregan posiciones a órdenes que ya existen. Desde que esto corre
# todos los días (paso 4 de `run_main.bat`) mezclarlo inflaría la métrica, así que
# lleva historial propio.
HISTORIAL_PROPIO = Path("reportes") / "completar_historial_{fecha}.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("arbolado.log", encoding="utf-8")],
)
logger = logging.getLogger(__name__)

# El nº de fila que abre los mensajes de `detectar_posiciones_huerfanas`.
RE_FILA_MSG = re.compile(r"^Fila (\d+) ")


def _get_session():
    sap = win32com.client.GetObject("SAPGUI")
    return sap.GetScriptingEngine.Children(0).Children(0)


# ---------------------------------------------------------------------------
# Lectura del Drive: identificar avisos con filas faltantes
# ---------------------------------------------------------------------------

# Status de usuario de la orden en el que SÍ se le agregan posiciones.
# `EJEC` = en ejecución: el trabajo está en curso y completar la orden es lo correcto.
# `TFIN` (técnicamente finalizada) NO está: es un status de USUARIO del GCBA —a nivel
# sistema la orden sigue en `ABIE` y SAP dejaría grabar— pero agregarle trabajo a una
# orden que el circuito ya dio por terminada cambia lo que se liquida de algo cerrado.
# Esas se informan y las decide Guido. Ver `docs/decisiones.md`.
ESTADOS_ORDEN_REPARABLES = ("EJEC",)

_BASES_COIH = (
    "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107",
    "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100",
)
_KOPF = "subSUB_KOPF:SAPLCOIH:1102"


def _leer_campo_cabecera(session, campo: str) -> str | None:
    """Un campo de la cabecera de la orden, probando los dos niveles de SAPLCOIH."""
    for base in _BASES_COIH:
        try:
            return session.findById(f"{base}/{_KOPF}/{campo}").Text
        except Exception:
            continue
    return None


def status_usuario_orden(session) -> str:
    """Status de USUARIO de la orden abierta (EJEC / TFIN / ...). '' si no se pudo leer."""
    return (_leer_campo_cabecera(session, "txtCAUFVD-ASTTX") or "").strip()


def _leer_casos_incompletos():
    """
    Devuelve [{aviso, orden, arme, faltantes: [{row, especie, altura, U, V, estado}]}].

    Comparte la detección con el flujo (`drive_client.detectar_posiciones_huerfanas`):
    una posición faltante es una fila sin ARRE **y** sin ARME, con condición válida,
    cuyo aviso ya tiene orden en otra fila. El criterio viejo —fila en `PROG` +
    hermana en `INIC`, con la col B entera como nº de aviso— no veía ninguno de los
    11 casos del 25/08/2026: las hermanas de 2ª/3ª posición vienen con la col E
    **vacía** o ya en `REOK`.

    Las claves U/V vacías siguen la misma regla que la carga normal
    (`drive_client.completar_claves`, Alexis 18/12/2026): no se completa ninguna. Una posición que sigue sin U o sin V NO se agrega —
    `completar_orden` saltearía la fila de Oper y la posición quedaría a medio
    agregar—: el caso espera y va al PDF de Guido.
    """
    sheet = _get_sheet()
    todas = sheet.get_all_values()
    rows = todas[1:]

    # El fondo blanco es lo que separa una posición que falta de una ya resuelta
    # (Guido, 25/08/2026). Sin él esto daba 6 falsos positivos. Si no se pudo leer
    # el color, NO se repara nada: agregar una posición de más se liquida y se paga.
    blancas = leer_filas_blancas(sheet, len(todas))
    if blancas is None:
        logger.error("No se pudo leer el color de fondo — no se repara nada.")
        return []

    filas_huerfanas = {int(m.group(1))
                       for m in (RE_FILA_MSG.match(x)
                                 for x in detectar_posiciones_huerfanas(rows, blancas))
                       if m}
    if not filas_huerfanas:
        return []

    # Nº de orden y ARME por aviso, del primer hallazgo con orden cargada.
    datos_orden: dict[str, tuple[str, str]] = {}
    for row in rows:
        def col(c):
            return row[c].strip() if c < len(row) else ""
        av = _primer_aviso(col(COL_B))
        if av and col(COL_C) and av not in datos_orden:
            datos_orden[av] = (col(COL_C), col(COL_D))

    por_aviso = defaultdict(list)
    for i, row in enumerate(rows):
        idx = i + 2
        if idx not in filas_huerfanas:
            continue
        def col(c):
            return row[c].strip() if c < len(row) else ""
        av = _primer_aviso(col(COL_B))
        condicion = condicion_canonica(_normalizar(col(COL_O)))
        u, v, faltan = completar_claves(condicion, col(COL_U), col(COL_V))
        por_aviso[av].append({
            "row": idx,
            "estado": col(COL_E),
            "condicion": col(COL_O),
            "direccion": col(COL_A),
            "especie": col(COL_Q),
            "altura": col(COL_R),
            "U": u,
            "V": v,
            "faltan": faltan,
        })

    casos = []
    for av, faltantes in por_aviso.items():
        orden, arme = datos_orden.get(av, ("", ""))
        if not orden:
            logger.warning(f"Aviso {av}: sin nº de orden en el Sheet — skip")
            continue
        # Altura no numérica: SAP traba la Ampliación sobre una orden que YA existe.
        # Mismo criterio y mismo mensaje (al PDF de Guido) que la carga normal.
        malas = [f for f in faltantes if not altura_valida(f["altura"])]
        if malas:
            filas_caso = sorted(f["row"] for f in faltantes)
            for f in malas:
                logger.warning(msg_altura_invalida(
                    f["row"], f["direccion"], av, f["altura"], filas_caso))
            continue
        # Clave U/V vacía que la regla no completa: no se inventa (Guido, 26/11/2026).
        sin_clave = [f for f in faltantes if f["faltan"]]
        if sin_clave:
            filas_caso = sorted(f["row"] for f in faltantes)
            for f in sin_clave:
                logger.warning(msg_claves_faltantes(
                    f["row"], f["direccion"], av, f["condicion"], f["faltan"], filas_caso))
            continue
        casos.append({"aviso": av, "orden": orden, "arme": arme,
                      "faltantes": sorted(faltantes, key=lambda f: f["row"])})
    return sorted(casos, key=lambda c: c["faltantes"][0]["row"])


def verificar_posiciones_agregadas(session, orden: str, esperadas: int) -> list[str]:
    """
    Reabre la orden en IW32 y devuelve las claves de Oper que quedaron grabadas.

    El "OK" del log no es evidencia: con la sesión degradada ("Memoria escasa") las
    escrituras dejan de persistir EN SILENCIO. Se relee ANTES de escribir al Drive,
    porque marcar la fila como cargada sin que la posición esté en SAP es peor que
    no haber reparado nada — la fila deja de aparecer como faltante.
    """
    _ir_a_transaccion(session, "IW32")
    session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    time.sleep(PAUSA_L)
    _confirmar_advertencias(session)
    _ir_a_pestana_oper(session)
    if not _tabla_oper_disponible(session):
        raise RuntimeError(f"orden {orden}: no se pudo releer la pestaña Oper.")

    claves = []
    tabla = session.findById(TABLA_OPER)
    fallos = 0
    for i in range(max(tabla.RowCount, 30)):
        try:
            v = session.findById(f"{TABLA_OPER}/{COL_CLAVE.format(fila=i)}").Text.strip()
            fallos = 0
        except Exception:
            fallos += 1
            if fallos >= 3:
                break
            continue
        if v:
            claves.append(v)

    if len(claves) < esperadas:
        raise RuntimeError(
            f"orden {orden}: la relectura ve {len(claves)} operacion/es y se esperaban "
            f"{esperadas} — la grabación NO persistió. NO se escribe al Drive.")
    return claves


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


def completar_orden(session, orden: str, faltantes: list[dict], aviso: str = "") -> None:
    """Abre la orden en IW32 y agrega las posiciones faltantes.

    `aviso` sólo se usa para identificar el caso si falla la Ampliación: sin él el
    mensaje sale sin el dato con el que una persona encuentra la fila.
    """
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
        _completar_ampliacion(session, f["especie"], f["altura"],
                              SimpleNamespace(row_index=f["row"], aviso=aviso,
                                              direccion=f.get("direccion", "")))
        _volver(session)
        _confirmar_advertencias(session)

    # Volver a Datos cab. y guardar
    _seleccionar_tab(session, "tabpIHKZ")
    _guardar(session)
    logger.info(f"  orden {orden}: guardada con posiciones agregadas")


def claves_nuevas(faltantes: list[dict]) -> Counter:
    return Counter(f[c].strip().upper() for f in faltantes for c in ("U", "V"))


def plan_arme(arre: dict, arme: dict, numero_arme: str, faltantes: list[dict]) -> tuple[str, str]:
    """Qué hacer con el ARME, leídos los dos en IW33 ANTES de agregar nada.

    ("agregar", "")   le faltan las mismas posiciones que a la orden;
    ("nada", "")      ya las tiene (se las cargaron a mano);
    ("cerrado", st)   no está en EJEC: no se le agrega trabajo, ni a él ni a la orden;
    ("distinto", m)   no tiene lo mismo que la orden: no se adivina, lo mira una persona.
    """
    if arme.get("aufnr") != numero_arme.lstrip("0") or not arme.get("operaciones"):
        raise RuntimeError(f"no se pudo leer el ARME {numero_arme} en IW33 — no se agrega nada")
    if not arre.get("operaciones"):
        raise RuntimeError("no se pudieron leer las operaciones de la orden en IW33 — "
                           "no se agrega nada")
    status = arme.get("status", "").strip()
    if arme.get("clase") != "ARME":
        return "distinto", f"la orden {numero_arme} de la col D es clase '{arme.get('clase')}'"
    if status not in ESTADOS_ORDEN_REPARABLES:
        return "cerrado", status
    en_arre = Counter(c.upper() for _, c, _ in arre["operaciones"])
    en_arme = Counter(c.upper() for _, c, _ in arme["operaciones"])
    if en_arme == en_arre:
        return "agregar", ""
    if en_arme == en_arre + claves_nuevas(faltantes):
        return "nada", ""
    return "distinto", (f"el ARME {numero_arme} tiene {sorted(en_arme.elements())} y la orden "
                        f"tenía {sorted(en_arre.elements())}")


def completar_arme(session, arme: str, antes: dict, faltantes: list[dict], aviso: str) -> None:
    """Agrega al ARME las mismas posiciones que a la orden y lo verifica en IW33."""
    import sap_aceptar_extracciones as s
    try:
        completar_orden(session, arme, faltantes, aviso)
    except Exception:
        s.salir_sin_grabar(session)
        raise
    esperadas = Counter(c.upper() for _, c, _ in antes["operaciones"]) + claves_nuevas(faltantes)
    quedo = Counter(c.upper() for _, c, _ in s.leer_arme(arme)["operaciones"])
    if quedo != esperadas:
        raise RuntimeError(f"al releer el ARME {arme} tiene {sorted(quedo.elements())} en vez de "
                           f"{sorted(esperadas.elements())}")
    logger.info(f"  ARME {arme}: relectura OK — {sum(quedo.values())} operacion/es")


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

# Estados de la col E que se pueden pisar con PROG al reparar. Los demás
# (`REOK`, `OPER`, `CANC`…) son MÁS avanzados que PROG: escribirles PROG
# retrocedería el seguimiento de Ale sobre un trabajo que ya avanzó. La fila se
# completa igual con orden y ARME, que es lo que le faltaba.
ESTADOS_PISABLES = ("", "INIC")


def _marcar_filas_prog(sheet, filas: list[dict], orden: str, arme: str) -> None:
    updates = []
    bold = []
    for f in filas:
        r = f["row"]
        updates.append({"range": f"C{r}", "values": [[orden]]})
        updates.append({"range": f"D{r}", "values": [[arme]]})
        if (f.get("estado") or "").strip() in ESTADOS_PISABLES:
            updates.append({"range": f"E{r}", "values": [["PROG"]]})
        else:
            logger.info(f"  fila {r}: col E queda en '{f['estado']}' "
                        f"(mas avanzado que PROG, no se retrocede)")
        bold.append(f"C{r}:D{r}")
    sheet.batch_update(updates)
    fmt = {"textFormat": {"bold": True}}
    for r in bold:
        sheet.format(r, fmt)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _registrar(exitosos, errores, omitidos, inicio, fin, total) -> None:
    """Guarda la corrida en el historial propio. No fatal: si falla, sólo se loguea."""
    try:
        ruta = Path(str(HISTORIAL_PROPIO).format(fecha=inicio.date().isoformat()))
        ruta.parent.mkdir(exist_ok=True)
        historial = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else []
        historial.append({
            "inicio": inicio.isoformat(),
            "fin": fin.isoformat(),
            "total_casos": total,
            "posiciones_agregadas": sum(e["posiciones"] for e in exitosos),
            "exitosos": exitosos,
            "errores": errores,
            "omitidos_por_status": omitidos,
        })
        ruta.write_text(json.dumps(historial, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        logger.info(f"Historial actualizado: {ruta}")
    except Exception as e:
        logger.error(f"No se pudo escribir el historial: {e}", exc_info=True)


def main():
    parser = argparse.ArgumentParser(
        description="Agrega a una orden ya creada las posiciones que le faltan.")
    parser.add_argument("--avisos", type=int, default=None,
                        help="Procesar como mucho N casos (para probar)")
    parser.add_argument("--orden", action="append", default=None,
                        help="Procesar SÓLO estas órdenes (repetible)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Lista lo que haría, sin tocar SAP ni el Drive")
    parser.add_argument("--cualquier-estado", action="store_true",
                        help=f"Reparar aunque la orden no esté en "
                             f"{'/'.join(ESTADOS_ORDEN_REPARABLES)} (ej. TFIN). "
                             f"Decisión de negocio: confirmarla con Guido.")
    args = parser.parse_args()

    casos = _leer_casos_incompletos()
    logger.info(f"Casos con posiciones faltantes: {len(casos)}")
    if args.orden:
        pedidas = set(args.orden)
        casos = [c for c in casos if c["orden"] in pedidas]
        logger.info(f"--orden: quedan {len(casos)} caso(s)")
    if args.avisos:
        casos = casos[: args.avisos]
        logger.info(f"--avisos {args.avisos}: procesando {len(casos)}")

    if not casos:
        logger.info("Nada que completar.")
        return

    for c in casos:
        for f in c["faltantes"]:
            logger.info(f"  {c['orden']} <- fila {f['row']} ({f['direccion']}): "
                        f"{f['condicion']} | {f['especie']} {f['altura']} | "
                        f"U={f['U']} V={f['V']}")
    if args.dry_run:
        logger.info("DRY-RUN: no se tocó nada.")
        return

    sheet = get_sheet_instance()
    session = _get_session()

    inicio = datetime.now()
    exitosos, errores, omitidos = [], [], []
    for c in casos:
        try:
            logger.info(f"--- {c['aviso']}: orden {c['orden']} + "
                        f"{len(c['faltantes'])} posicion(es) faltante(s) ---")

            # Guarda de estado: no tocar una orden que el circuito dio por cerrada.
            _ir_a_transaccion(session, "IW32")
            session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = c["orden"]
            session.findById("wnd[0]").sendVKey(VKEY_ENTER)
            time.sleep(PAUSA_L)
            _confirmar_advertencias(session)
            status = status_usuario_orden(session)
            if status not in ESTADOS_ORDEN_REPARABLES and not args.cualquier_estado:
                logger.warning(
                    f"Fila {c['faltantes'][0]['row']} ({c['faltantes'][0]['direccion'] or 'sin direccion'} "
                    f"/ {c['aviso']}): la orden {c['orden']} está en status de usuario "
                    f"'{status}' y no en {'/'.join(ESTADOS_ORDEN_REPARABLES)} — NO se le "
                    f"agrega la posición faltante. Agregarle trabajo a una orden ya dada "
                    f"por terminada cambia lo que se liquida: lo decide Guido.")
                omitidos.append({"aviso": c["aviso"], "orden": c["orden"], "status": status})
                continue
            logger.info(f"  orden {c['orden']}: status de usuario '{status}' — se puede completar")

            # El ARME se mira ANTES de tocar la orden (18/12/2026).
            accion, detalle, arme_antes = "nada", "", {}
            if c["arme"]:
                import sap_aceptar_extracciones as s
                arme_antes = s.leer_arme(c["arme"])
                accion, detalle = plan_arme(s.leer_arme(c["orden"]), arme_antes,
                                            c["arme"], c["faltantes"])
                if accion == "cerrado":
                    logger.warning(
                        f"Fila {c['faltantes'][0]['row']} ({c['faltantes'][0]['direccion'] or 'sin direccion'} "
                        f"/ {c['aviso']}): el ARME {c['arme']} está en status de usuario "
                        f"'{detalle}' y no en {'/'.join(ESTADOS_ORDEN_REPARABLES)} — NO se le "
                        f"agrega la posición faltante. Agregarle trabajo a una orden ya dada "
                        f"por terminada cambia lo que se liquida: lo decide Guido.")
                    omitidos.append({"aviso": c["aviso"], "orden": c["orden"], "status": detalle})
                    continue
                _ir_a_transaccion(session, "IW32")
                session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = c["orden"]
                session.findById("wnd[0]").sendVKey(VKEY_ENTER)
                time.sleep(PAUSA_L)
                _confirmar_advertencias(session)

            antes = _contar_filas_oper_de_orden(session, c["orden"])
            completar_orden(session, c["orden"], c["faltantes"], c["aviso"])

            # Verificar releyendo ANTES de escribir al Drive (el OK del log no alcanza).
            esperadas = antes + 2 * len(c["faltantes"])
            claves = verificar_posiciones_agregadas(session, c["orden"], esperadas)
            logger.info(f"  orden {c['orden']}: relectura OK — {len(claves)} operacion/es "
                        f"({', '.join(claves)})")

            # Se anota ya: si fallara el ARME, la corrida siguiente no tiene que volver a
            # agregarle la posición a la orden.
            _marcar_filas_prog(sheet, c["faltantes"], c["orden"], c["arme"])
            try:
                if accion == "agregar":
                    completar_arme(session, c["arme"], arme_antes, c["faltantes"], c["aviso"])
                elif accion == "distinto":
                    raise RuntimeError(detalle)
            except Exception as e:
                raise RuntimeError(
                    f"la orden {c['orden']} quedó completa pero falla al cargar en SAP las "
                    f"posiciones del ARME {c['arme']}: {e} — agregarlas a mano antes de aceptarlo"
                ) from e
            exitosos.append({
                "aviso": c["aviso"],
                "orden": c["orden"],
                "arme": c["arme"],
                "posiciones": len(c["faltantes"]),
            })
            logger.info(f"OK {c['aviso']}: agregadas {len(c['faltantes'])} posicion(es)")
        except Exception as e:
            logger.error(f"ERROR {c['aviso']}: {e}", exc_info=True)
            errores.append({"aviso": c["aviso"], "error": str(e)})

    fin = datetime.now()
    _registrar(exitosos, errores, omitidos, inicio, fin, total=len(casos))

    logger.info(f"Completar ordenes fin: {len(exitosos)} OK, {len(errores)} errores, "
                f"{len(omitidos)} omitidas por status de la orden")


def _contar_filas_oper_de_orden(session, orden: str) -> int:
    """Operaciones que la orden ya tiene, con la orden YA abierta en IW32."""
    _ir_a_pestana_oper(session)
    if not _tabla_oper_disponible(session):
        raise RuntimeError(f"orden {orden}: no se pudo activar pestana Oper.")
    return _contar_filas_oper(session)


if __name__ == "__main__":
    main()
