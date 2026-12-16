"""
Tests del flujo "Rubro B arbolado".

    py test_rubro_b.py

No toca SAP ni el Sheet. Fija lo que mostró Alexis (videollamada 16/12/2026,
CERVIÑO AV. 4747, aviso S01338295/26): candidata = liquidación con mes y sin
orden; una operación (CLAVE MODELO x CANT); con aviso va por IW22, con título
' - RUBRO B', VERI y Riesgo Bajo SÓLO si la prestación es 6.11; lo que no se
puede cargar va al informe con aviso + dirección.
"""
from __future__ import annotations

import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import rubro_b_client as c

fallos: list[str] = []


def check(nombre, obtenido, esperado):
    ok = obtenido == esperado
    print(f"  {'OK ' if ok else 'MAL'} {nombre}" + ("" if ok else f": {obtenido!r} != {esperado!r}"))
    if not ok:
        fallos.append(nombre)


# Layout real de RUBRO B (fila 1, leído del Sheet el 16/12/2026), A..Y. La A no tiene título.
HDR = ["", "Aviso", "Comentario", "ARRE", "ARME", "Estado SAP", "Inspector", "FECHA", "Especie",
       "DAP", "ALTURA", "INTERVENCION", "CANT", "CLAVE MODELO", "m2", "m lineal",
       "Observaciones", "IMAGEN ANTES", "liquidacion", "IMAGEN DSP", "Resolucion", "Informe",
       "FOTO REALIZADO MANT", "FECHA", "ESTADO"]
IX = {h: i for i, h in enumerate(HDR) if h and h != "FECHA"}


def fila(dir_, aviso="S01338278/26", mes="Diciembre", arre="", arme="", estado="",
         cant="1", clave="AR-RS02", interv="Retiro sin remoción de cepa", m_lineal=""):
    r = [""] * len(HDR)
    r[0] = dir_
    r[IX["Aviso"]], r[IX["ARRE"]], r[IX["ARME"]], r[IX["Estado SAP"]] = aviso, arre, arme, estado
    r[IX["Especie"]], r[IX["DAP"]], r[IX["ALTURA"]] = "Morus sp. (Morus)", "10", "2"
    r[IX["INTERVENCION"]], r[IX["CANT"]], r[IX["CLAVE MODELO"]] = interv, cant, clave
    r[IX["m lineal"]], r[IX["liquidacion"]] = m_lineal, mes
    return r


def hoja(*filas, hdr=HDR):
    return [list(hdr)] + [list(f) for f in filas]


print("\n1. columnas por nombre (fila 1) y la dirección sin título")
cols = c.resolver_columnas(HDR)
check("dirección = la col A (a la izquierda de Aviso)", cols["direccion"], 0)
check("liquidación = S", cols["mes"], IX["liquidacion"])
check("si le ponen 'Dirección' a la A, sigue andando",
      c.resolver_columnas(["Dirección"] + HDR[1:])["direccion"], 0)
for roto, que in ((["Calle"] + HDR[1:], "la A con otro título"),
                  ([h for h in HDR if h != "CANT"], "falta CANT"),
                  ([h if h != "liquidacion" else "Mes" for h in HDR], "falta liquidacion")):
    try:
        c.resolver_columnas(roto)
        check(f"frena con {que}", "no frenó", "EstructuraCambiada")
    except c.EstructuraCambiada as e:
        check(f"frena con {que}", "EstructuraCambiada", "EstructuraCambiada")
        if que == "falta CANT":
            check("el aviso de estructura dice 'fila 1', no 'fila 2'", "fila 1" in str(e), True)


print("\n2. filtro (fila 97 real + bordes)")
filas, avisos = c.filtrar(hoja(
    fila("ELIZALDE, RUFINO DE 2820", m_lineal="3"),
    fila("CERVIÑO AV. 4747", aviso="S01338295/26", arre="408407815", arme="408407816",
         estado="REOK"),
    fila("PARQUE LAS HERAS", aviso="", mes="Mayo", clave=""),
    fila("SIN MES", aviso="S01000001/26", mes=""),
    fila("CANCELADA", aviso="S01000002/26", estado="CANC"),
    fila("A MEDIAS", aviso="S01000003/26", arre="408400000"),
    fila("SIN REOK", aviso="S01000004/26", arre="408400001", arme="408400002", estado="OPER"),
    fila("A MANO", aviso="S01000005/26", estado="PROG"),
    fila("CLAVE NA", aviso="S01000006/26", clave="#N/A"),
    fila("CANT TEXTO", aviso="S01000007/26", cant="uno"),
    fila("MES RARO", aviso="S01000008/26", mes="dic"),
    fila("RECLAMO RARO", aviso="1338278"),
    fila("OLLEROS 2270 A", aviso="S00782733/26"),
    fila("OLLEROS 2270 B", aviso="S00782733/26"),
    fila("minuscula", aviso="s00965059/25", cant="2.5", clave="ar-ss46"),
))
check("se cargan", [f.direccion for f in filas], ["ELIZALDE, RUFINO DE 2820", "minuscula"])
eli = filas[0]
check("ELIZALDE: una operación AR-RS02 x 1 (la m lineal no se usa)",
      (eli.operaciones(), eli.duracion()), (["AR-RS02"], "1"))
check("ELIZALDE: período diciembre", eli.periodo()[2][:2], "12")
check("ELIZALDE: identifica con dirección + reclamo",
      eli.ident(), "Fila 2 (ELIZALDE, RUFINO DE 2820 / S01338278/26)")
mi = filas[1]
check("reclamo y clave en minúscula se normalizan; CANT con coma",
      (mi.aviso, mi.clave, mi.duracion()), ("S00965059/25", "AR-SS46", "2,5"))
check("ya aceptada / cancelada / sin mes: no avisan",
      any(x in a for a in avisos for x in ("CERVIÑO", "CANCELADA", "SIN MES")), False)
for dato, texto in {"PARQUE LAS HERAS": "IW31", "A MEDIAS": "no el ARME",
                    "SIN REOK": "quedó aceptado", "A MANO": "cargada a mano",
                    "CLAVE NA": "CLAVE MODELO", "CANT TEXTO": "no es un número",
                    "MES RARO": "no es un mes", "RECLAMO RARO": "S00000000/26"}.items():
    check(f"al informe: {dato}", any(dato in a and texto in a for a in avisos), True)
check("dos filas con el mismo reclamo: ninguna se carga, las dos al informe",
      sum("OLLEROS 2270" in a and "una sola orden" in a for a in avisos), 2)
check("ningún texto del informe tiene 'aviso ' en minúscula (RE_AVISO_INVALIDO)",
      [a for a in avisos if " aviso " in a], [])
check("anti-duplicado: la clave de registro es mes + reclamo + clave",
      eli.clave_registro(), "diciembre :: S01338278/26 :: AR-RS02")


print("\n3. verificación de la orden releída")
import sap_rubro_b as s

ok_arre = {"aufnr": "408407815", "clase": "ARRE", "titulo": "ELIZALDE, RUFINO DE 2820 - RUBRO B",
           "status": "PROG", "ingpr": "AR1", "vaplz": "C14-0001", "ilart": "MT1",
           "gstrp": "01.12.2026", "gltrp": "31.12.2026", "stort": "0022", "beber": "C14",
           "eqfnr": "12/2026", "operaciones": [("AR-RS02", "1")]}
check("ARRE como la del video: sin problemas", s.problemas_orden(ok_arre, eli, "ARRE", "AR1",
                                                                  "C14-0001"), [])
mal = dict(ok_arre, ilart="EME", titulo="ELIZALDE 2820", operaciones=[("AR-RS02", "2")])
check("detecta Cl.actv. EME, título sin sufijo y duración distinta",
      len(s.problemas_orden(mal, eli, "ARRE", "AR1", "C14-0001")), 3)
check("1 = 1,0 en la duración", s.problemas_orden(dict(ok_arre, operaciones=[("AR-RS02", "1,0")]),
                                                  eli, "ARRE", "AR1", "C14-0001"), [])


print("\n4. el aviso en IW22 (SAP simulado: qué se toca y qué no)")


class Sesion:
    def __init__(self):
        self.grabado = False

    def findById(self, cid):
        if cid == s.ext.ID_IW22_MENU_GRABAR:
            return self
        if cid == "wnd[0]":
            return self
        raise Exception(cid)

    def Select(self):
        self.grabado = True

    def sendVKey(self, k):
        self.grabado = self.grabado or k == s.VKEY_SAVE


def simular(orden="", estado="INIC", prestaciones=(("6", "6.11", "ARBOL: SOLICITUD DE EXTR"),),
            titulo="ELIZALDE, RUFINO DE 2820", barra_grabado=("S", "Aviso S01338278/26 grabado"),
            guardar=True, riesgo_ok=True):
    """Corre preparar_aviso con todo lo de SAP reemplazado. Devuelve (resultado, hechos)."""
    hechos = {"titulo": None, "status": [], "riesgo": False, "salir": 0}
    campos = {s.ID_AVISO_ORDEN: orden, s.ID_AVISO_ESTADO: estado, s.ID_AVISO_TITULO: titulo}
    ses = Sesion()

    def escribir_titulo(session, id_, base, suf):
        hechos["titulo"] = base + suf
        campos[s.ID_AVISO_TITULO] = base + suf
        return base + suf

    def status(session, codigo):
        hechos["status"].append(codigo)
        campos[s.ID_AVISO_ESTADO] = codigo
        return True

    def riesgo(session, crit, aviso):
        hechos["riesgo"] = crit
        return riesgo_ok

    s._abrir_aviso = lambda session, f: None
    s._leer_campo = lambda session, id_: campos.get(id_, "")
    s._leer_prestaciones = lambda session: list(prestaciones)
    s._escribir_titulo_con_sufijo = escribir_titulo
    s.ext._fijar_status_aviso = status
    s.ext._setear_criticidad = riesgo
    s.ext.ultimo_error = lambda: "Aviso S01338278/26: el combo Riesgo está en read-only y ..."
    s._salir = lambda session: hechos.__setitem__("salir", hechos["salir"] + 1)
    s._barra_estado = lambda session: barra_grabado[1]
    s._tipo_barra = lambda session: barra_grabado[0]
    s._enter = lambda *a, **k: None
    s._confirmar_advertencias = lambda *a, **k: None
    s._pausa = lambda *a, **k: None
    try:
        res = s.preparar_aviso(ses, eli, guardar=guardar)
    except Exception as e:
        res = e
    hechos["grabo"] = ses.grabado
    return res, hechos


res, h = simular()
check("6.11 en INIC: título ' - RUBRO B', PLAN -> VERI, Riesgo Bajo y graba",
      (res, h["status"], h["riesgo"], h["grabo"]),
      ("ELIZALDE, RUFINO DE 2820 - RUBRO B", ["PLAN", "VERI"], "bajo", True))
res, h = simular(prestaciones=(("6", "6.13", "PROBLEMA DE INTERVENCION"),))
check("otra prestación: NO se pone criticidad (viene del aviso)", (h["riesgo"], h["grabo"]),
      (False, True))
res, h = simular(estado="VERI", titulo="ELIZALDE, RUFINO DE 2820 - RUBRO B")
check("ya en VERI y con sufijo (corrida anterior cortada): no repite título ni status",
      (h["titulo"], h["status"], h["grabo"]), (None, [], True))
res, h = simular(orden="408407999")
check("el reclamo YA tiene orden: no se toca y va al informe",
      (type(res).__name__, "408407999" in str(res), h["titulo"], h["status"], h["grabo"]),
      ("NoSeCarga", True, None, [], False))
res, h = simular(estado="CANC")
check("reclamo cancelado: no se toca y va al informe",
      (type(res).__name__, h["titulo"], h["grabo"]), ("NoSeCarga", None, False))
res, h = simular(guardar=False)
check("--no-guardar-sap: prepara todo en pantalla y sale SIN grabar",
      (res, h["grabo"], h["salir"]), ("ELIZALDE, RUFINO DE 2820 - RUBRO B", False, 1))
res, h = simular(barra_grabado=("E", "El campo Riesgo de la solapa Criticidad es obligatorio"),
                 prestaciones=(("6", "6.02", "OTRA"),))
check("SAP rechaza el grabado: al informe con el texto de SAP, y sale sin grabar",
      (type(res).__name__, "Riesgo" in str(res), h["salir"] >= 1), ("NoSeCarga", True, True))
check("…con 'Aviso S…:' pegado (lo identifica incidencias.py)",
      str(res).startswith("Aviso S01338278/26:"), True)
res, h = simular(riesgo_ok=False)
check("criticidad read-only con otro valor: dato, al informe", type(res).__name__, "NoSeCarga")


print()
if fallos:
    print(f"FALLARON {len(fallos)}: {fallos}")
    sys.exit(1)
print("Todos los tests OK")
