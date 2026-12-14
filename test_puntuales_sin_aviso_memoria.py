"""Puntuales sin aviso: la memoria anti-duplicado ante cortes. No toca SAP ni Drive.

Sin aviso no hay nada en SAP que frene una segunda orden para las mismas filas:
lo único que la frena es `puntuales_sin_aviso_ordenes.json`. Estos casos son los
cortes posibles (04/12/2026: la VPN se cayó en el Grabar de un ARME).

    py test_puntuales_sin_aviso_memoria.py
"""
import json
import sys
import tempfile
import types
from pathlib import Path

import main_puntuales_sin_aviso as m
from drive_client import COL_O, COL_Q, COL_R, COL_T, COL_U, COL_V  # índices vigentes del Sheet
ANCHO_PUNTUALES = 24   # A..X (ESTADO insertado en la O el 14/12/2026)
from puntuales_sin_aviso_client import agrupar

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))
from incidencias import extraer  # noqa: E402

FALLAS = []


def check(nombre, cond, detalle=""):
    print(f"[{'OK ' if cond else 'MAL'}] {nombre}" + (f"  ({detalle})" if detalle and not cond else ""))
    if not cond:
        FALLAS.append(nombre)


def fila(a, o, c=""):
    r = [""] * ANCHO_PUNTUALES
    r[0], r[2], r[4], r[COL_O], r[COL_T], r[COL_U], r[COL_V] = a, c, "INIC", o, "noviembre", "AR-PP01", "AR-RP01"
    return r


def grupo(direccion="Calle Falsa 123"):
    rows = [[""] * ANCHO_PUNTUALES, [""] * ANCHO_PUNTUALES, fila(direccion, "ACEPTADO")]
    return agrupar(rows, "noviembre")[0][0]


class SapFalso(types.ModuleType):
    """El motor SAP del flujo, con cortes a pedido."""
    SUFIJO_TITULO = " PPU"

    class OrdenNoCreada(Exception):
        pass

    class OrdenIncierta(Exception):
        pass

    def __init__(self):
        super().__init__("sap_puntuales_sin_aviso")
        self.creadas_arre, self.creados_arme = [], []
        self.falla_arre = self.falla_arme = None

    def crear_arre(self, aviso, titulo_base, periodo):
        if self.falla_arre:
            raise self.falla_arre
        n = str(408500000 + len(self.creadas_arre))
        self.creadas_arre.append(n)
        return n, f"{titulo_base} PPU"

    def crear_arme_aceptado(self, arre, titulo, periodo):
        if self.falla_arme:
            raise self.falla_arme
        n = str(int(arre) + 1)
        self.creados_arme.append(n)
        return n

    def verificar_arre(self, arre, aviso):
        return []

    def verificar_arme(self, arme):
        return []


def preparar(falla_drive=False):
    sap = SapFalso()
    sys.modules["sap_puntuales_sin_aviso"] = sap
    m.REGISTRO = Path(tempfile.mkdtemp()) / "registro.json"
    escrito = []

    def escribir(sheet, g, orden, arme, estado):
        if falla_drive and arme is None:
            raise RuntimeError("APIError 503 de Google")
        escrito.append((orden, arme, estado))
        return []
    m.escribir = escribir
    return sap, escrito


def test_corte_grabando_la_arre_no_duplica():
    sap, _ = preparar()
    g, reg = grupo(), {}
    sap.falla_arre = sap.OrdenIncierta("IW31 se cortó grabando la ARRE: desconectado de sus clientes")
    try:
        m.procesar_grupo(g, None, reg)
    except sap.OrdenIncierta:
        pass
    guardado = json.loads(m.REGISTRO.read_text(encoding="utf-8"))
    check("la memoria guarda el grupo aunque no haya número", g.clave_registro() in guardado)
    sap.falla_arre = None
    try:
        m.procesar_grupo(g, None, guardado)
        check("la corrida siguiente NO crea otra ARRE", False)
    except m.GrupoTrabado as e:
        check("la corrida siguiente NO crea otra ARRE", sap.creadas_arre == [], sap.creadas_arre)
        check("y dice qué buscar en SAP", "IW39" in str(e) and str(e).startswith(g.ident()), str(e))


def test_falla_antes_de_grabar_no_deja_marca():
    sap, _ = preparar()
    g, reg = grupo(), {}
    sap.falla_arre = sap.OrdenNoCreada("IW31 no llegó a grabar: control could not be found")
    try:
        m.procesar_grupo(g, None, reg)
    except sap.OrdenNoCreada:
        pass
    check("si no llegó a grabar, no queda en la memoria", g.clave_registro() not in reg)
    sap.falla_arre = None
    r = m.procesar_grupo(g, None, reg)
    check("y la corrida siguiente la carga normal", r["arre"] == sap.creadas_arre[0])


def test_corte_anotando_el_drive_se_retoma_solo():
    sap, escrito = preparar(falla_drive=True)
    g, reg = grupo(), {}
    try:
        m.procesar_grupo(g, None, reg)
    except RuntimeError:
        pass
    check("la ARRE quedó en la memoria", reg[g.clave_registro()]["arre"] == "408500000")
    sap2, escrito = preparar()
    sap2.creadas_arre = list(sap.creadas_arre)
    r = m.procesar_grupo(g, None, reg)
    check("se retoma: no crea otra ARRE", sap2.creadas_arre == ["408500000"], sap2.creadas_arre)
    check("y completa el ARME y el Drive", r["arme"] == "408500001"
          and escrito[-1] == ("408500000", "408500001", m.ESTADO_FINAL), escrito)


def test_memoria_completa_y_drive_vacio_se_reanota():
    sap, escrito = preparar()
    g = grupo()
    reg = {g.clave_registro(): {"arre": "408400001", "arme": "408400002", "fecha": "2026-12-04T10:00:00"}}
    r = m.procesar_grupo(g, None, reg)
    check("no crea nada", sap.creadas_arre == [] and sap.creados_arme == [])
    check("re-anota C, D y E", r.get("reanotada") and escrito == [("408400001", "408400002", m.ESTADO_FINAL)], escrito)


def test_arre_sin_arme_se_recuerda_en_cada_corrida():
    sap, _ = preparar()
    g, reg = grupo("Vuelta de Obligado 1118 LD1"), {}
    sap.falla_arme = RuntimeError("El objeto invocado ha desconectado de sus clientes")
    try:
        m.procesar_grupo(g, None, reg)
    except RuntimeError:
        pass
    dato = reg[g.clave_registro()]
    check("la memoria dice que el ARME quedó incierto", dato["arme"] == "" and "ARME incierto" in dato["estado"], dato)
    rows = [[""] * ANCHO_PUNTUALES, [""] * ANCHO_PUNTUALES, fila("Vuelta de Obligado 1118 LD1", "ACEPTADO", c=dato["arre"])]
    msgs = m.ordenes_sin_arme(reg, rows)
    check("se avisa con la dirección", len(msgs) == 1 and msgs[0].startswith(
        "Fila 3 (Vuelta de Obligado 1118 LD1)"), msgs)
    inc = extraer(f"2026-12-04 15:00:00,000 [ERROR] {msgs[0]}")[0]
    check("y va a Telegram, no al PDF de Guido", inc.es_tecnico, inc)
    rows[2][3] = "408400999"                    # alguien lo completó a mano
    check("completado a mano en el Drive: no avisa más", m.ordenes_sin_arme(reg, rows) == [])
    check("y la memoria toma el ARME del Drive", reg[g.clave_registro()]["arme"] == "408400999")


def test_un_grupo_trabado_no_frena_a_los_demas():
    sap, escrito = preparar()
    rows = [[""] * ANCHO_PUNTUALES, [""] * ANCHO_PUNTUALES, fila("Trabada 1", "ACEPTADO"), fila("", ""), fila("Sana 2", "ACEPTADO")]
    grupos, _ = agrupar(rows, "noviembre")
    reg = {grupos[0].clave_registro(): {"arre": "", "arme": "", "fecha": "2026-12-04T13:18:00",
                                        "estado": "ARRE incierta: corte"}}
    m.REGISTRO.write_text(json.dumps(reg), encoding="utf-8")
    fake_client = types.ModuleType("sap_client")
    fake_client._get_session = lambda: None
    fake_client._reset_a_menu_principal = lambda s: None
    sys.modules["sap_client"] = fake_client      # que el reset final no toque el SAP real
    originales = (m.leer_grupos, m.get_sheet, m.configurar_logging, m._guardar_historial, sys.argv)
    m.leer_grupos = lambda mes=None: (grupos, [], [])
    m.get_sheet = lambda: types.SimpleNamespace(get_all_values=lambda: rows)
    m.configurar_logging = lambda: None          # sin escribir el log real
    historial = []
    m._guardar_historial = lambda ini, ok, err: historial.append((ok, err))
    sys.argv = ["main_puntuales_sin_aviso.py"]
    try:
        code = m.main()
    finally:
        m.leer_grupos, m.get_sheet, m.configurar_logging, m._guardar_historial, sys.argv = originales
    ok, err = historial[0]
    check("la trabada va a errores y la sana se carga igual",
          [e["direccion"] for e in err] == ["Trabada 1"] and [o["direccion"] for o in ok] == ["Sana 2"],
          historial)
    check("exit 3 (hubo un error)", code == 3, code)


def _sap_con_numeracion(ordenes: dict):
    """SapFalso con IW33: `ordenes` = {nº: (clase, título)}; lo demás no existe."""
    sap, escrito = preparar()
    sap.CLASE_ORDEN_ARRE = "ARRE"
    sap.leidas = []

    def leer_orden(n):
        sap.leidas.append(n)
        if n not in ordenes:
            return {"aufnr": "", "clase": "", "titulo": ""}
        clase, titulo = ordenes[n]
        return {"aufnr": n, "clase": clase, "titulo": titulo}
    sap.leer_orden = leer_orden
    return sap, escrito


def test_buscar_arme_el_caso_real_del_04_12():
    # ARRE 408403914; 915 y 916 de otra comuna; el ARME nuestro quedó en 930.
    t = "Vuelta de Obligado 1118 LD1 PPU"
    ordenes = {str(n): ("ARRE", f"otra {n}") for n in range(408403915, 408403940)}
    ordenes["408403915"] = ("ARRE", "ROCA, AV. 3959-TROCEO RUBRO B")
    ordenes["408403916"] = ("ARME", "ROCA, AV. 3959-TROCEO RUBRO B")
    ordenes["408403930"] = ("ARME", t)
    sap, _ = _sap_con_numeracion(ordenes)
    check("encuentra el ARME grabado aunque haya otros en el medio",
          m.buscar_arme_grabado("408403914", t, sap.leer_orden) == ("408403930", 16))
    del ordenes["408403930"]
    arme, mirados = m.buscar_arme_grabado("408403914", t, sap.leer_orden)
    check("si no está, mira los 40 siguientes (sin cortar en huecos) y dice que no",
          arme == "" and mirados == m.ARME_BUSCAR_SIGUIENTES, (arme, mirados))


def test_completa_sola_la_orden_a_medias():
    t = "Vuelta de Obligado 1118 LD1 PPU"
    sap, escrito = _sap_con_numeracion({"408403914": ("ARRE", t), "408403915": ("ARRE", "otra")})
    rows = [[""] * ANCHO_PUNTUALES, [""] * ANCHO_PUNTUALES, fila("Vuelta de Obligado 1118 LD1", "ACEPTADO", c="408403914")]
    reg = {"k": {"arre": "408403914", "arme": "", "fecha": "2026-12-04T13:16:08",
                 "estado": "ARME incierto: desconectado de sus clientes"}}
    resueltas = m.completar_ordenes_sin_arme(reg, None, rows)
    check("no estaba grabado: lo crea", sap.creados_arme == ["408403915"] and resueltas == ["408403914"],
          (sap.creados_arme, resueltas))
    check("y anota D y E", escrito == [("408403914", "408403915", m.ESTADO_FINAL)], escrito)
    check("y la memoria ya no lo avisa", m.ordenes_sin_arme(reg, rows) == [])

    # Con números salteados en el medio (915-919 no existen): igual lo encuentra.
    sap, escrito = _sap_con_numeracion({"408403914": ("ARRE", t), "408403920": ("ARME", t)})
    reg = {"k": {"arre": "408403914", "arme": "", "fecha": "2026-12-04T13:16:08"}}
    m.completar_ordenes_sin_arme(reg, None, rows)
    check("si ya estaba grabado (aunque haya huecos) NO crea otro: lo anota", sap.creados_arme == []
          and escrito == [("408403914", "408403920", m.ESTADO_FINAL)], (sap.creados_arme, escrito))

    # IW33 deja de responder a mitad de la búsqueda: no se crea nada.
    sap, escrito = _sap_con_numeracion({"408403914": ("ARRE", t)})
    lecturas = {"n": 0}
    original = sap.leer_orden

    def leer_que_se_cae(n):
        lecturas["n"] += 1
        return original(n) if lecturas["n"] == 1 else {"aufnr": "", "clase": "", "titulo": ""}
    sap.leer_orden = leer_que_se_cae
    reg = {"k": {"arre": "408403914", "arme": "", "fecha": "2026-12-04T13:16:08"}}
    m.completar_ordenes_sin_arme(reg, None, rows)
    check("si IW33 se cae buscando, NO crea el ARME (podría duplicar)",
          sap.creados_arme == [] and escrito == [], (sap.creados_arme, escrito))

    sap, escrito = _sap_con_numeracion({})          # IW33 no encuentra la ARRE
    reg = {"k": {"arre": "408403914", "arme": "", "fecha": "2026-12-04T13:16:08"}}
    m.completar_ordenes_sin_arme(reg, None, rows)
    check("si la ARRE no se puede releer, no toca nada y queda avisada",
          sap.creados_arme == [] and escrito == [] and len(m.ordenes_sin_arme(reg, rows)) == 1)


def test_mensajes_de_falla_van_a_telegram():
    for msg in ("Fila 5 (X): falla al cargar en SAP — IW31 no llegó a grabar: algo",
                "Fila 5 (X): según la memoria del flujo la corrida del 2026-12-04 se cortó grabando"):
        inc = extraer(f"2026-12-04 15:00:00,000 [ERROR] {msg}")[0]
        check(f"técnico: {msg[12:60]}", inc.es_tecnico and inc.ident.startswith("fila 5"), inc)


if __name__ == "__main__":
    import logging
    logging.disable(logging.CRITICAL)
    for nombre, fn in list(globals().items()):
        if nombre.startswith("test_"):
            fn()
    print("=" * 70)
    print("TODO OK" if not FALLAS else f"FALLAS: {FALLAS}")
    sys.exit(1 if FALLAS else 0)
