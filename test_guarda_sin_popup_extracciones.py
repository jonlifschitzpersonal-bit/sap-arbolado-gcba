"""Verifica el incidente del 08/09/2026 en extracciones (fila 98, S01312752/13,
HUMBOLDT 1420) con una sesion SAP simulada. NO abre SAP.

Ese dia el aviso ya estaba en VERI con la criticidad puesta —lo habia dejado asi
la corrida fallida del 04/09—, asi que `_setear_criticidad` salio por el camino
idempotente sin tocar nada. Al presionar el icono 'Crear orden' SAP NO abrio
ningun popup: rechazo la operacion dejando el motivo en la BARRA ('Antes de
crear la orden debe guardar el Aviso').

La guarda que se agrego el 04/09 solo cubria "SAP abrio OTRO popup": con
`wnd[1]` inexistente el titulo quedaba vacio, la guarda no cortaba y el flujo
escribia a ciegas en los campos del popup que no existe. La fila moria con un
`control could not be found by id` que ademas viajaba entero al motivo, donde
—por `sapfront` y `control could not be found` en PATRONES_TECNICOS— le ganaba
siempre a lo que SAP habia dicho en castellano.

Lo que se verifica:
  1. Sin popup, la funcion corta con lo que dice la BARRA y no escribe a ciegas.
  2. El motivo no lleva el `repr` del error COM.
  3. `..\_alertas\incidencias.py` identifica el caso por su aviso: si queda
     "sin identificar" Guido no sabe de que caso le hablan, y cada linea anonima
     cuenta como un caso mas (el "5 caso/s tecnico/s" de dos casos reales).
  4. El conflicto de criticidad read-only (fila 57, S00870152/26) tambien
     nombra su aviso: ese dia llego al PDF como "sin identificar".
  5. Ninguno de los motivos nuevos dispara RE_AVISO_INVALIDO.
  6. Sin popup Y sin barra, corta igual en vez de seguir de largo.
"""
import re
import sys

sys.path.insert(0, r"C:\Users\GCBA\Desktop\claude\arbolado")
sys.path.insert(0, r"C:\Users\GCBA\Desktop\claude\_alertas")

import sap_extracciones
import incidencias

AVISO = "S01312752/13"
BARRA_REAL = "Antes de crear la orden debe guardar el Aviso"


class Campo:
    def __init__(self, text="", key=""):
        self.Text = text
        self.Key = key

    def __getattr__(self, name):
        return lambda *a, **k: None


def correr(barra="", criticidad_en_sap="Riesgo Bajo", criticidad_drive="bajo",
           tipo_barra=""):
    """Sesion sin `wnd[1]` en NINGUN momento: es el escenario del 08/09."""
    tocados = []

    class Sbar:
        Text = barra
        MessageType = tipo_barra

        def __getattr__(self, name):
            return lambda *a, **k: None

    class Session:
        def findById(self, ident, *a):
            tocados.append(ident)
            if ident.endswith("/sbar"):
                return Sbar()
            if ident in ("wnd[1]", "wnd[2]"):
                raise Exception("no hay popup")
            if ident == sap_extracciones.ID_IW22_ESTADO:
                return Campo("VERI")
            if ident == sap_extracciones.ID_CRITICIDAD_CAMPO:
                return Campo(criticidad_en_sap, key=criticidad_en_sap)
            return Campo()

        def __getattr__(self, name):
            return lambda *a, **k: None

    sap_extracciones._pausa = lambda *a, **k: None
    resultado = sap_extracciones._entrar_orden_via_aviso(
        Session(), AVISO, criticidad_drive)
    return resultado, sap_extracciones.ultimo_error(), tocados


def ident_de(motivo, nivel="ERROR"):
    """Como ve ese motivo el armador de incidencias que alimenta PDF y Telegram."""
    linea = f"10:00:19 {nivel}   sap_extracciones | {motivo}"
    incs = incidencias.extraer(linea)
    return incs[0].ident if incs else None


print()
fallos = 0


def chequear(ok, titulo, extra=""):
    global fallos
    print(f"[{'OK ' if ok else 'FAIL'}] {titulo}")
    if extra:
        print(f"        {extra}")
    fallos += 0 if ok else 1


# --- 1/2/3: sin popup, con la barra que puso SAP el 08/09 -------------------
resultado, motivo, tocados = correr(barra=BARRA_REAL)

chequear(resultado == "error", f"sin popup devuelve 'error' (obtenido: {resultado!r})")
chequear(sap_extracciones.ID_POPUP_CO_AUART not in tocados,
         "no escribe a ciegas en el popup que no existe")
chequear(BARRA_REAL.lower() in motivo.lower(),
         "el motivo trae lo que dijo SAP en la barra", motivo)
chequear("control could not be found" not in motivo.lower()
         and "sapfront" not in motivo.lower()
         and "-2147352567" not in motivo,
         "el motivo NO lleva el repr del error COM")

ident = ident_de(motivo)
chequear(ident is not None and AVISO in ident,
         f"incidencias.py lo identifica por su aviso (ident={ident!r})")
chequear(ident != incidencias.IDENT_SIN_IDENT,
         "no queda 'sin identificar'")

# --- 4: el conflicto de criticidad de la fila 57 ----------------------------
# SAP tiene 'RIESGO MEDIO' y el Drive pide 'extremo': el combo esta read-only,
# asi que _setear_criticidad falla y el flujo aborta antes del Grabar.
class CampoReadOnly(Campo):
    def __setattr__(self, name, value):
        # `__dict__` y no getattr: el `__getattr__` de Campo devuelve una
        # lambda para todo, y una lambda es truthy.
        if name == "Key" and self.__dict__.get("_listo", False):
            raise Exception("The property is readonly")
        object.__setattr__(self, name, value)


mensajes = []


class LogSpy:
    def __init__(self, real):
        self._real = real

    def error(self, msg, *a, **k):
        mensajes.append(msg)
        self._real.error(msg, *a, **k)

    def __getattr__(self, name):
        return getattr(self._real, name)


real_logger = sap_extracciones.logger
sap_extracciones.logger = LogSpy(real_logger)
try:
    campo = CampoReadOnly("RIESGO MEDIO", key="RIESGO MEDIO")
    campo._listo = True

    class SesionCrit:
        def findById(self, ident, *a):
            if ident.endswith("/sbar"):
                class S:
                    Text = ""
                    MessageType = ""

                    def __getattr__(self, n):
                        return lambda *a, **k: None
                return S()
            if ident in ("wnd[1]", "wnd[2]"):
                raise Exception("no hay popup")
            if ident == sap_extracciones.ID_CRITICIDAD_CAMPO:
                return campo
            return Campo()

        def __getattr__(self, name):
            return lambda *a, **k: None

    sap_extracciones._setear_criticidad(SesionCrit(), "extremo", "S00870152/26")
finally:
    sap_extracciones.logger = real_logger

msg_crit = next((m for m in mensajes if "read-only" in m), "")
chequear(bool(msg_crit), "el conflicto de criticidad se loguea", msg_crit)
chequear("Aviso S00870152/26:" in msg_crit,
         "el conflicto de criticidad nombra su aviso con los dos puntos pegados")
ident_crit = ident_de(msg_crit)
chequear(ident_crit is not None and "S00870152/26" in ident_crit,
         f"y llega identificado al reporte (ident={ident_crit!r})")

# --- 5: la regla del 'aviso ' en minuscula ---------------------------------
RE_MIN = re.compile(r"\baviso ([A-Za-zÁÉÍÓÚÑáéíóúñ][\wÁÉÍÓÚÑáéíóúñ]{2,})\b")
for etiqueta, texto in (("sin popup", motivo), ("criticidad", msg_crit)):
    hit = RE_MIN.search(texto)
    chequear(hit is None,
             f"el motivo de '{etiqueta}' no dispara RE_AVISO_INVALIDO"
             + (f" (encontrado: {hit.group(0)!r})" if hit else ""))

# --- 6: sin popup y sin barra ----------------------------------------------
resultado_sb, motivo_sb, tocados_sb = correr(barra="")
chequear(resultado_sb == "error"
         and sap_extracciones.ID_POPUP_CO_AUART not in tocados_sb,
         "sin popup y sin barra corta igual, no sigue de largo", motivo_sb)
chequear(AVISO in motivo_sb, "y ese motivo tambien nombra el aviso")

# --- 7: cada caso a SU canal ------------------------------------------------
# Al sacar el `repr` del COM del motivo se fueron con el los tokens que lo
# hacian tecnico de rebote ('sapfront', 'control could not be found'), y el caso
# se iba al PDF de Guido — que no tiene nada que corregir: que el aviso no este
# grabado es problema nuestro. Lo sostiene el token 'el popup de crear orden'.
def canal_de(motivo):
    incs = incidencias.extraer(f"10:00:19 ERROR   sap_extracciones | {motivo}")
    return "tecnico" if incs and incs[0].es_tecnico else "operativo"


def texto_pdf(motivo):
    """El renglon tal como lo lee Guido en el informe."""
    incs = incidencias.extraer(f"10:00:19 ERROR   sap_extracciones | {motivo}")
    return incs[0].texto_operativo if incs else None


# Decision de Jonathan (08/09/2026): lo que NO podemos resolver nosotros va al
# PDF semanal, con el motivo explicado. 'Antes de crear la orden debe guardar el
# Aviso' es de esos: lo que hay que arreglar esta en el aviso, no en el robot.
chequear(canal_de(motivo) == "operativo",
         "el caso sin popup va al PDF de Guido, no a Telegram")
texto = texto_pdf(motivo)
chequear(texto is not None and "guardarlo" in texto and "en SAP" in texto,
         "y le llega explicado, no con la frase cruda de SAP", texto)

# Los scheduler*.log traen los acentos mutilados: el regex no puede depender de
# ellos ('no abrio' llega como 'no abri?').
chequear(canal_de(motivo.replace("abrió", "abri?")) == "operativo",
         "sigue clasificando bien con los acentos rotos del scheduler.log")

# Pero lo DESCONOCIDO sigue viniendo a nosotros: sin saber que dijo SAP no se
# puede afirmar que sea del area, y alguien tiene que ir a mirar el log.
desconocida = (f"Aviso {AVISO}: SAP no abrió el popup de crear orden. "
               f"Dice: Error interno del programa RIWO0001")
chequear(canal_de(desconocida) == "tecnico",
         "una barra desconocida sigue yendo a Telegram, no al PDF")
chequear(canal_de(motivo_sb) == "tecnico",
         "y tambien cuando no hay barra ninguna")

# Si SAP dice que lo prohibe un STATUS, tambien es de Guido.
por_status = (f"Aviso {AVISO}: SAP no abrió el popup de crear orden. "
              f"Dice: Asignar orden no se permite (AQU {AVISO})")
chequear(canal_de(por_status) == "operativo",
         "y si la barra nombra un status que lo prohibe, tambien al PDF")

# El conflicto de criticidad es un dato: siempre de Guido.
chequear(canal_de(msg_crit) == "operativo",
         "el conflicto de criticidad va al PDF de Guido")

# La guarda del 04/09 (SAP abre OTRO popup) no cambia de canal.
otro_popup = ("Aviso S00702747/26: SAP no deja crear la orden y abre "
              "'Defecto en insp.status'. Dice: La función que el usuario quiere "
              "ejecutar no puede efectuarse")
chequear(canal_de(otro_popup) == "operativo",
         "la guarda del 04/09 sigue yendo al PDF de Guido")

# --- 8: el Grabar rechazado, que es la causa de todo esto -------------------
# Portado de corte de raiz (05/08/2026, S00838158/26): si SAP rechaza el grabado
# el aviso queda sin persistir, y reciEn por eso 'Crear orden' pide guardarlo.
# Cortando aca el renglOn dice QUE falta, en vez del sintoma.
res_gr, motivo_gr, tocados_gr = correr(
    barra="El campo Riesgo de la solapa Criticidad es obligatorio", tipo_barra="E")
chequear(res_gr == "error", "un Grabar rechazado corta ahi mismo")
chequear("El campo Riesgo" in motivo_gr,
         "y el motivo trae el texto literal de SAP", motivo_gr)
chequear(sap_extracciones.ID_IW22_BTN_ORDEN not in tocados_gr,
         "sin llegar siquiera a apretar 'Crear orden'")
chequear(canal_de(motivo_gr) == "operativo",
         "y va al PDF de Guido: es un dato del aviso que carga el area")

total = 24
print()
print("=" * 70)
print(f"{total - fallos}/{total} OK")
sys.exit(1 if fallos else 0)
