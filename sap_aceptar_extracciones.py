"""
=============================================================================
FLUJO ACEPTACIÓN DE EXTRACCIONES — NO MEZCLAR CON LA CARGA DE EXTRACCIONES
=============================================================================

Motor SAP del flujo. No crea órdenes: abre en IW32 el ARME que dejó la carga de
extracciones y lo acepta con lo EJECUTADO. Paso a paso de Alexis (videollamada
15/12/2026, ARME 408372036 de ZABALA 1900 en pantalla):

  1. IW32 sobre el ARME: grupo plan -> AR3 ("en ARC lo vas a cambiar a AR3; el
     resto lo dejás igual").
  2. Oper: la orden queda IGUAL a la ejecución. Clave que está -> la cantidad
     ejecutada (Dur.); clave que no está -> se agrega; posición que la ejecución
     no trae -> SE BORRA ("se borra la fila en SAP", Guido por WhatsApp,
     15/12/2026), también si la ejecución no trae nada de vereda ("no tendría que
     ir nada en la orden"). La clave de extracción ('Clave modelo ext') ya está y
     no se toca ("en este caso la clave es la correcta, así que no se modifica").
  3. Emplaz.: campo clasif. = MM/AAAA del mes de liquidación ("si tiene otro
     mes, modificárselo: este es el 9, al 12").
  4. Status -> TFIN -> ACEP, grabar (ya está liberado, como el Caso D de
     "Plantaciones").
  5. Releer en IW33: ACEP, AR3, campo clasif. y cada cantidad.

ANTES de tocar nada se compara la orden con la ejecución (`plan_cambios`). Si la
orden tiene una clave repetida o no tiene la clave de extracción del Drive, NO se
acepta: se sale sin grabar y el caso va al informe de Guido. La de extracción no
se borra ni se reemplaza sola: lleva la ampliación ARB-DG (especie, DAP, altura)
y sin ella SAP no deja pasar el ARME a ACEP. Una orden mal aceptada se liquida y
se paga.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from aceptar_extracciones_client import FilaAceptarExtraccion, cantidad_float
from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _enter, _guardar,
    _pausa, _barra_estado, _tipo_barra, _confirmar_advertencias,
    _manejar_popup_texto_estandar, _seleccionar_tab, _ir_a_pestana_oper,
    TABLA_OPER, PAUSA, PAUSA_L, VKEY_ENTER,
)
from sap_aceptar_plantaciones import (
    _fijar_status_orden_scroll, _buscar_control, _leer_status_usuario, _abrir_orden_iw32,
)
from sap_poda_lineal import salir_sin_grabar, _texto_sap, _llevar_a_la_vista, _norm

logger = logging.getLogger(__name__)

GRUPO_PLAN_ARME = "AR3"
RESPONSABLE_ARME = "AR-MA-14"
STATUS_ACEPTAR = ["TFIN", "ACEP"]
# Status de usuario desde los que se acepta (lo que deja la carga: EJEC).
STATUS_ACEPTABLES = ("EJEC", "TFIN")

COL_TITULO_CLAVE = "clv.mod"
COL_TITULO_DURACION = "dur."

# Botón "borrar operación" de la pestaña Oper en IW32. SIN CALIBRAR (15/12/2026):
# ningún flujo borraba operaciones hasta ahora. Mientras sea None, una orden que
# necesite borrar NO se acepta (falla técnica, Telegram) en vez de adivinar el ID.
BTN_BORRAR_OPERACION: str | None = None


class NoSeAcepta(Exception):
    """La orden no coincide con la ejecución o no está en un status aceptable.
    Es un dato para Guido (va al PDF), no una falla del robot. SAP no se tocó."""


# ---------------------------------------------------------------------------
# Comparación orden vs ejecución (sin SAP: se testea)
# ---------------------------------------------------------------------------

@dataclass
class Plan:
    actualizar: list[tuple[int, str, str, str]] = field(default_factory=list)  # (fila, clave, de, a)
    agregar: list[tuple[str, str]] = field(default_factory=list)               # (clave, cantidad)
    borrar: list[tuple[int, str, str]] = field(default_factory=list)           # (fila, clave, dur)
    problemas: list[str] = field(default_factory=list)

    def vacio(self) -> bool:
        return not self.actualizar and not self.agregar and not self.borrar


def _misma_cantidad(a: str, b: str) -> bool:
    try:
        return abs(cantidad_float(a) - cantidad_float(b)) < 1e-9
    except ValueError:
        return False


def plan_cambios(ops_orden: list[tuple[int, str, str]], f: FilaAceptarExtraccion) -> Plan:
    """ops_orden: [(fila absoluta en Oper, clave, duración)] como está en SAP.

    Devuelve qué actualizar / agregar / borrar para que la orden quede igual a
    la ejecución y, si no se puede sin adivinar, los problemas (con problemas NO
    se toca nada)."""
    plan = Plan()
    claves = [c for _, c, _ in ops_orden]
    repetidas = sorted({c for c in claves if claves.count(c) > 1})
    if repetidas:
        plan.problemas.append(f"la orden tiene posiciones repetidas ({', '.join(repetidas)})")
    if f.clave_ext not in claves:
        plan.problemas.append(f"la orden no tiene la clave de extracción del Drive "
                              f"({f.clave_ext}); tiene {', '.join(claves) or 'ninguna'} — "
                              f"no se cambia sola porque lleva los datos del árbol")
    if plan.problemas:
        return plan
    ejecutadas = {c for c, _ in f.operaciones}
    plan.borrar = [(fila, c, dur) for fila, c, dur in ops_orden
                   if c != f.clave_ext and c not in ejecutadas]
    por_clave = {c: (fila, dur) for fila, c, dur in ops_orden}
    for clave, cant in f.operaciones:
        if clave in por_clave:
            fila, dur = por_clave[clave]
            if not _misma_cantidad(dur, cant):
                plan.actualizar.append((fila, clave, dur, cant))
        else:
            plan.agregar.append((clave, cant))
    return plan


def diferencias_aceptada(ops_orden: list[tuple[int, str, str]],
                         f: FilaAceptarExtraccion) -> list[str]:
    """Para un ARME que YA está en ACEP: qué no coincide con la ejecución."""
    plan = plan_cambios(ops_orden, f)
    difs = list(plan.problemas)
    difs += [f"{c} tiene {de} y la ejecución dice {a}" for _, c, de, a in plan.actualizar]
    difs += [f"falta {c} = {cant}" for c, cant in plan.agregar]
    difs += [f"tiene {c} = {dur} y la ejecución no lo trae" for _, c, dur in plan.borrar]
    return difs


# ---------------------------------------------------------------------------
# Tabla Oper (clave + duración, con scroll)
# ---------------------------------------------------------------------------

def _tabla(session):
    return session.findById(TABLA_OPER)


def _columnas(tabla) -> dict[str, int]:
    titulos = {}
    for i in range(tabla.Columns.Count):
        try:
            titulos.setdefault(_norm(tabla.Columns.ElementAt(i).Title), i)
        except Exception:
            continue
    faltan = [t for t in (COL_TITULO_CLAVE, COL_TITULO_DURACION) if t not in titulos]
    if faltan:
        raise RuntimeError(f"tabla Oper: no encuentro las columnas {faltan}")
    return {"clave": titulos[COL_TITULO_CLAVE], "duracion": titulos[COL_TITULO_DURACION]}


def leer_operaciones(session) -> tuple[list[tuple[int, str, str]], int]:
    """([(fila absoluta, clave, duración)], primera fila vacía) de toda la tabla Oper."""
    _ir_a_pestana_oper(session)
    t = _tabla(session)
    cols = _columnas(t)
    filas: dict[int, tuple[str, str]] = {}
    vacias: list[int] = []
    t.VerticalScrollbar.Position = 0
    _pausa(PAUSA)
    for _ in range(20):
        t = _tabla(session)
        base, vis = t.VerticalScrollbar.Position, t.VisibleRowCount
        for r in range(vis):
            try:
                clave = t.GetCell(r, cols["clave"]).Text.strip()
                dur = t.GetCell(r, cols["duracion"]).Text.strip()
            except Exception:
                continue
            if clave and not clave.startswith("_"):
                filas[base + r] = (clave.upper(), dur)
            else:
                vacias.append(base + r)
        maximo = t.VerticalScrollbar.Maximum
        if base >= maximo:
            break
        t.VerticalScrollbar.Position = min(base + vis, maximo)
        _pausa(PAUSA)
    ultima = max(filas) if filas else -1
    primera_vacia = min((v for v in vacias if v > ultima), default=ultima + 1)
    return [(k, *filas[k]) for k in sorted(filas)], primera_vacia


def _validar(session, n_popups: int) -> None:
    session.findById("wnd[0]").sendVKey(VKEY_ENTER)
    _pausa(PAUSA_L)
    _manejar_popup_texto_estandar(session, max_popups=n_popups)
    _confirmar_advertencias(session)
    if _tipo_barra(session) in ("E", "A"):
        raise RuntimeError(f"SAP rechazó las operaciones: {_texto_sap(session)}")


def _borrar_operacion(session, clave: str) -> None:
    """Borra la posición `clave` (la busca releyendo: las filas se corren al borrar).
    Verifica releyendo que ya no esté."""
    if BTN_BORRAR_OPERACION is None:
        raise RuntimeError(f"hay que borrar la posición {clave} y el botón de borrar "
                           f"operación de IW32 todavía no está calibrado")
    ops, _ = leer_operaciones(session)
    filas = [fila for fila, c, _ in ops if c == clave]
    if len(filas) != 1:
        raise RuntimeError(f"Oper: para borrar {clave} esperaba una fila y hay {len(filas)}")
    t, rel = _llevar_a_la_vista(session, filas[0])
    t.GetAbsoluteRow(filas[0]).Selected = True
    _pausa(PAUSA)
    session.findById(BTN_BORRAR_OPERACION).press()
    _pausa(PAUSA_L)
    try:
        wnd = session.findById("wnd[1]")
    except Exception:
        wnd = None
    if wnd is not None:
        texto = _norm(wnd.Text)
        if "borr" not in texto and "elimin" not in texto:
            wnd.sendVKey(12)
            raise RuntimeError(f"Oper: al borrar {clave} SAP preguntó '{wnd.Text}' — cancelé")
        wnd.sendVKey(0)                       # confirmar el borrado
        _pausa(PAUSA)
    _confirmar_advertencias(session)
    if any(c == clave for _, c, _ in leer_operaciones(session)[0]):
        raise RuntimeError(f"Oper: {clave} sigue en la orden después de borrarla")
    logger.info(f"Oper: borrada {clave}")


def _aplicar(session, plan: Plan) -> None:
    """Deja la Oper igual a la ejecución: cantidades, borrados y agregados, en
    ese orden (borrar corre las filas; agregar va al final). Levanta si SAP rechaza."""
    _ir_a_pestana_oper(session)
    cols = _columnas(_tabla(session))
    for fila, clave, de, a in plan.actualizar:
        t, rel = _llevar_a_la_vista(session, fila)
        celda_clave = t.GetCell(rel, cols["clave"]).Text.strip().upper()
        if celda_clave != clave:
            raise RuntimeError(f"Oper: en la fila {fila} esperaba {clave} y hay '{celda_clave}'")
        t.GetCell(rel, cols["duracion"]).Text = a
        logger.info(f"Oper: {clave} {de} -> {a}")
    if plan.actualizar:
        _validar(session, 2)
    for _, clave, _ in plan.borrar:
        _borrar_operacion(session, clave)
    if plan.agregar:
        _, primera_vacia = leer_operaciones(session)
        cols = _columnas(_tabla(session))
        for i, (clave, cant) in enumerate(plan.agregar):
            t, rel = _llevar_a_la_vista(session, primera_vacia + i)
            t.GetCell(rel, cols["clave"]).Text = clave
            t.GetCell(rel, cols["duracion"]).Text = cant
            logger.info(f"Oper: agregada {clave} = {cant}")
        _validar(session, len(plan.agregar) + 2)


def _escribir_campo_clasif(session, periodo: str) -> str:
    """Campo clasif. de Emplaz. = periodo (si tiene otro mes, se corrige). Devuelve el anterior."""
    if not _seleccionar_tab(session, "tabpILOA"):
        raise RuntimeError("no se pudo abrir la pestaña Emplaz.")
    _confirmar_advertencias(session)
    campo = _buscar_control(session, "txtILOA-EQFNR")
    if campo is None:
        raise RuntimeError("Emplaz.: no se encontró el campo clasif. (ILOA-EQFNR)")
    anterior = campo.Text.strip()
    if anterior != periodo:
        campo.Text = periodo
        _pausa(0.2)
        logger.info(f"Emplaz.: campo clasif. '{anterior}' -> '{periodo}'")
    return anterior


def _escribir_grupo_plan(session) -> str:
    _seleccionar_tab(session, "tabpIHKZ")
    _confirmar_advertencias(session)
    ctrl = _buscar_control(session, "ctxtCAUFVD-INGPR")
    if ctrl is None:
        raise RuntimeError("no se encontró el campo Grupo plan (INGPR)")
    anterior = ctrl.Text.strip()
    if anterior.upper() != GRUPO_PLAN_ARME:
        ctrl.Text = GRUPO_PLAN_ARME
        _pausa(0.2)
        _enter(session, 1)
        _confirmar_advertencias(session)
        logger.info(f"Grupo plan '{anterior}' -> '{GRUPO_PLAN_ARME}'")
    return anterior


# ---------------------------------------------------------------------------
# Lectura (IW33) y verificación
# ---------------------------------------------------------------------------

def leer_arme(numero: str) -> dict:
    """IW33: cabecera, campo clasif. y operaciones con su duración."""
    session = _get_session()
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW33")
    for cid in ("wnd[0]/usr/ctxtCAUFVD-AUFNR", "wnd[0]/usr/txtCAUFVD-AUFNR"):
        try:
            session.findById(cid).Text = numero
            break
        except Exception:
            continue
    _enter(session, 1)
    _pausa(PAUSA_L)

    def txt(nombre: str) -> str:
        c = _buscar_control(session, nombre)
        try:
            return c.Text.strip() if c is not None else ""
        except Exception:
            return ""

    d = {"aufnr": txt("txtCAUFVD-AUFNR").lstrip("0"), "clase": txt("ctxtCAUFVD-AUART"),
         "titulo": txt("txtCAUFVD-KTEXT"), "status": _leer_status_usuario(session),
         "ingpr": txt("ctxtCAUFVD-INGPR"), "vaplz": txt("ctxtCAUFVD-VAPLZ"),
         "ilart": txt("ctxtCAUFVD-ILART"), "operaciones": []}
    if d["aufnr"] and _seleccionar_tab(session, "tabpILOA"):
        _pausa(PAUSA)
        d["eqfnr"] = txt("txtILOA-EQFNR")
    if d["aufnr"]:
        try:
            d["operaciones"], _ = leer_operaciones(session)
        except Exception as e:
            logger.warning(f"IW33 {numero}: no se pudo leer la tabla Oper: {e}")
    _reset_a_menu_principal(session)
    return d


def problemas_aceptada(d: dict, f: FilaAceptarExtraccion) -> list[str]:
    """Lo que no quedó como se aceptó ([] = OK). Sin SAP: se testea."""
    periodo = f.periodo()[2]
    problemas = []
    if d.get("clase") != "ARME":
        problemas.append(f"clase '{d.get('clase')}' en vez de ARME")
    if "ACEP" not in d.get("status", "").upper():
        problemas.append(f"status '{d.get('status')}', no ACEP")
    if d.get("ingpr") != GRUPO_PLAN_ARME:
        problemas.append(f"grupo plan '{d.get('ingpr')}' en vez de {GRUPO_PLAN_ARME}")
    if d.get("eqfnr") != periodo:
        problemas.append(f"campo clasif. '{d.get('eqfnr')}' en vez de {periodo}")
    problemas += diferencias_aceptada(d.get("operaciones", []), f)
    return problemas


# ---------------------------------------------------------------------------
# Aceptar
# ---------------------------------------------------------------------------

def aceptar(f: FilaAceptarExtraccion) -> str:
    """Acepta el ARME de la fila. Devuelve "aceptado" o "ya_aceptado".

    Levanta `NoSeAcepta` (dato para Guido, SAP sin tocar) o cualquier otra
    excepción (falla del robot). Antes de devolver, verifica releyendo en IW33.
    """
    session = _get_session()
    periodo = f.periodo()[2]
    if not _abrir_orden_iw32(session, f.arme):
        raise RuntimeError(f"IW32 no abrió el ARME {f.arme}. SAP dice: {_texto_sap(session)}")
    try:
        clase = _buscar_control(session, "ctxtCAUFVD-AUART")
        clase = clase.Text.strip() if clase is not None else ""
        status = _leer_status_usuario(session).upper()
        ops, _ = leer_operaciones(session)
        logger.info(f"ARME {f.arme}: clase {clase}, status '{status}', Oper {ops}")
        if clase != "ARME":
            raise NoSeAcepta(f"la orden {f.arme} de la col ARME es clase '{clase}', no ARME")
        if "ACEP" in status:
            salir_sin_grabar(session)
            difs = problemas_aceptada(leer_arme(f.arme), f)
            if difs:
                raise NoSeAcepta(f"el ARME {f.arme} ya está aceptado en SAP pero no coincide "
                                 f"con la ejecución: {'; '.join(difs)}")
            return "ya_aceptado"
        if not any(s in status for s in STATUS_ACEPTABLES):
            raise NoSeAcepta(f"el ARME {f.arme} está en status '{status}' (se acepta desde "
                             f"EJEC) — revisar antes de aceptar")
        plan = plan_cambios(ops, f)
        if plan.problemas:
            raise NoSeAcepta(f"el ARME {f.arme} no coincide con la ejecución: "
                             f"{'; '.join(plan.problemas)} — no se acepta")
        if plan.borrar and BTN_BORRAR_OPERACION is None:
            raise RuntimeError(f"el ARME {f.arme} necesita borrar "
                               f"{', '.join(c for _, c, _ in plan.borrar)} y el botón de borrar "
                               f"operación de IW32 todavía no está calibrado — no se toca")
        logger.info(f"ARME {f.arme}: plan — actualizar {plan.actualizar}, borrar "
                    f"{plan.borrar}, agregar {plan.agregar}")
    except Exception:
        try:
            salir_sin_grabar(session)
        except Exception as e2:
            logger.error(f"ARME {f.arme}: no pude salir limpio sin grabar: {e2}")
        raise

    try:
        _escribir_grupo_plan(session)
        if not plan.vacio():
            _aplicar(session, plan)
        _escribir_campo_clasif(session, periodo)
        _seleccionar_tab(session, "tabpIHKZ")
        for codigo in STATUS_ACEPTAR:
            if not _fijar_status_orden_scroll(session, codigo):
                raise RuntimeError(f"no se pudo fijar el status {codigo}")
    except Exception:
        try:
            salir_sin_grabar(session)
        except Exception as e2:
            logger.error(f"ARME {f.arme}: no pude salir limpio sin grabar: {e2}")
        raise

    _guardar(session)
    _confirmar_advertencias(session)
    barra = _texto_sap(session)
    logger.info(f"ARME {f.arme}: tras grabar -> {barra}")
    if _tipo_barra(session) in ("E", "A"):
        _reset_a_menu_principal(session)
        raise RuntimeError(f"SAP rechazó el grabado del ARME {f.arme}: {barra}")

    problemas = problemas_aceptada(leer_arme(f.arme), f)
    if problemas:
        raise RuntimeError(f"el ARME {f.arme} se grabó pero al releerlo "
                           f"{'; '.join(problemas)} — revisar a mano")
    return "aceptado"
