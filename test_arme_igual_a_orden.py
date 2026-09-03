"""
Simulacro del falso positivo de IW36 del 03/09/2026 (puntuales, aviso S00964153/26).

    py test_arme_igual_a_orden.py

No toca SAP ni el Drive: reemplaza la sesión por una falsa que se comporta como
la de ese día.

Qué pasó. La orden ARRE 408369962 se creó bien. Después IW36 abrió la pantalla de
acceso pero NUNCA llegó a la cabecera del ARME: fallaron los cuatro campos (KTEXT,
ILART, INGPR, VAPLZ), la pestaña tabpIHKZ, el botón de status y la liberación, todos
con "The control could not be found by id". Como la barra de estado NO se limpia
sola, al final quedaba ahí el mensaje de la orden ARRE, y `_extraer_numero_orden`
devolvió el nº de la MADRE como si fuera el del ARME.

Resultado: la fila 274 quedó con C=D=408369962 y la corrida cerró con
"3/3 avisos procesados correctamente". Un error reportado como éxito — y con la
col E en PROG el caso no vuelve a aparecer como pendiente, así que la orden se
queda sin su ARME para siempre y nadie se entera.

La regla ya estaba escrita en CLAUDE.md ("si el número de la orden hija es igual al
de la madre, NO es OK") y ya estaba implementada en los otros tres flujos
(sap_reposiciones, sap_plantaciones, sap_aceptar_plantaciones, sesión 12). Faltaba
sólo acá. Este test la fija.

Es el reverso del caso que fija ..\_alertas\test_canal_sbar_tapada.py: allá la sbar
tapada daba un falso NEGATIVO; acá la sbar rancia da un falso POSITIVO.
"""
from __future__ import annotations

import sys

import sap_client as sc


class ControlInexistente(Exception):
    """Equivalente al error 619 de SAP GUI: 'The control could not be found by id.'"""


class CampoFalso:
    """Campo de texto cualquiera: acepta que le escriban y que lo lean."""

    def __init__(self, texto: str = ""):
        self.Text = texto

    def Press(self):
        pass

    def Select(self):
        pass

    def sendVKey(self, _vkey):
        pass


class VentanaFalsa(CampoFalso):
    def __init__(self, texto: str = "", save_habilitado: bool = False):
        super().__init__(texto)
        self._save_habilitado = save_habilitado

    def sendVKey(self, vkey):
        # Ese día Ctrl+S no estaba habilitado y se cayó al menú Grabar.
        if vkey == sc.VKEY_SAVE and not self._save_habilitado:
            raise ControlInexistente("The virtual key is not enabled.")


class SesionFalsa:
    """
    Sesión de SAP GUI en la que IW36 se quedó en la pantalla de acceso:
    todo lo que cuelga de SAPLCOIH (la cabecera del ARME) no existe.
    """

    def __init__(self, sbar: str):
        self.sbar = sbar
        self.transacciones = []

    def StartTransaction(self, tcode):
        self.transacciones.append(tcode)

    def findById(self, id_):
        if id_ == "wnd[0]":
            return VentanaFalsa()
        if id_ == "wnd[0]/sbar":
            return CampoFalso(self.sbar)
        # No hay popups abiertos.
        if id_.startswith("wnd[1]") or id_.startswith("wnd[2]"):
            raise ControlInexistente(id_)
        # La cabecera del ARME nunca cargó.
        if "SAPLCOIH" in id_:
            raise ControlInexistente(id_)
        # El menú Grabar sí anduvo; el de Liberar (menu[9]) no.
        if id_.startswith("wnd[0]/mbar"):
            if id_ == "wnd[0]/mbar/menu[0]/menu[7]":
                return CampoFalso()
            raise ControlInexistente(id_)
        # Pantalla de acceso de IW36 y demás campos sueltos.
        return CampoFalso()


def correr(nombre: str, sbar: str, orden: str, esperado: str) -> int:
    print("=" * 72)
    print(nombre)
    sc._get_session = lambda: SesionFalsa(sbar)
    obtenido = sc.procesar_iw36(orden, "DEL LIBERTADOR AV. 2677 PPU")
    ok = obtenido == esperado
    print(f"  sbar      : '{sbar}'")
    print(f"  orden     : {orden}")
    print(f"  esperado  : '{esperado}'   obtenido: '{obtenido}'")
    print(f"  => {'OK' if ok else '*** FAIL ***'}\n")
    return 0 if ok else 1


def main() -> int:
    # Los sleep no aportan nada acá y hacen lento el test.
    sc._pausa = lambda *a, **k: None

    fallos = 0

    # 1. El caso del 03/09: la sbar quedó con el mensaje de la orden ARRE.
    #    Sin la guarda esto devolvía '408369962' y se escribía al Drive como ARME.
    fallos += correr(
        "03/09: la sbar trae el nº de la orden madre -> NO es un ARME",
        sbar="Orden 408369962 grabada",
        orden="408369962",
        esperado="",
    )

    # 2. SAP no grabó nada y no dejó número: tampoco se toca el Drive.
    fallos += correr(
        "sbar sin número (SAP no grabó) -> string vacío",
        sbar="Campo clasificación (solapa emplazamiento) obligatorio.",
        orden="408369962",
        esperado="",
    )

    # 3. Control: un ARME de verdad tiene número propio y se devuelve igual.
    #    Si este caso falla, la guarda se comió una corrida buena.
    fallos += correr(
        "ARME legítimo (nº distinto del de la orden) -> se devuelve",
        sbar="Orden 408369963 grabada",
        orden="408369962",
        esperado="408369963",
    )

    print("=" * 72)
    print("TODO OK" if not fallos else f"*** {fallos} CASO/S FALLADO/S ***")
    return fallos


if __name__ == "__main__":
    sys.exit(main())
