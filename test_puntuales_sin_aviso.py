"""Agrupado de puntuales sin aviso (fenómeno del Niño). No toca Drive ni SAP.

    py test_puntuales_sin_aviso.py
"""
from puntuales_sin_aviso_client import agrupar
from drive_client import COL_O, COL_Q, COL_R, COL_T, COL_U, COL_V  # índices vigentes del Sheet
ANCHO_PUNTUALES = 24   # A..X (ESTADO insertado en la O el 14/12/2026)


# Claves completas por defecto: lo que prueba cada test es el agrupado. Las
# claves vacías las prueba `test_clave_vacia_frena_el_grupo`, pasando u="" / v="".
def fila(a="", b="", c="", e="INIC", o="", t="noviembre", u="AR-PP01", v="AR-RP01"):
    r = [""] * ANCHO_PUNTUALES
    r[0], r[1], r[2], r[4], r[COL_O], r[COL_T], r[COL_U], r[COL_V] = a, b, c, e, o, t, u, v
    return r


CABECERA = [[""] * ANCHO_PUNTUALES, [""] * ANCHO_PUNTUALES]


def test_aceptado_abre_y_suma_hasta_tres():
    rows = CABECERA + [
        fila("Calle 1", o="ACEPTADO"),
        fila("Calle 2", o="SEGUNDA POSICION"),
        fila("Calle 3", o="TERCER POSICION"),
        fila("Calle 4", o="segunda posicion"),          # sería la 4ª
        fila("Calle 5", o="aceptado"),
    ]
    grupos, avisos = agrupar(rows, "noviembre")
    assert [[f.row_index for f in g.filas] for g in grupos] == [[3, 4, 5], [7]]
    assert any("4ª posición" in a and "Fila 6" in a for a in avisos)


def test_segunda_sin_aceptado_no_abre_orden():
    rows = CABECERA + [
        fila("Con aviso", b="S01234567/26", o="ACEPTADO"),  # corta el bloque
        fila("Huérfana", o="SEGUNDA POSICION"),
    ]
    grupos, avisos = agrupar(rows, "noviembre")
    assert grupos == []
    assert any("Fila 4 (Huérfana)" in a for a in avisos)


def test_filtros_mes_orden_y_estado():
    rows = CABECERA + [
        fila("Otro mes", o="ACEPTADO", t="octubre"),
        fila("Ya cargada", o="ACEPTADO", c="408000001"),
        fila("Sin INIC", o="ACEPTADO", e=""),
        fila("Denegada", o="DENEGADO"),
        fila("Buena", o="aceptado. oficio"),
    ]
    grupos, avisos = agrupar(rows, "noviembre")
    assert [g.principal.direccion for g in grupos] == ["Buena"]
    assert any("Sin INIC" in a for a in avisos)


def test_claves_por_defecto_y_orden_de_posiciones():
    # Guido, 26/11/2026: sólo la U vacía de la 1ª se completa (AR-PP01). Una 2ª
    # posición sin U/V frena el grupo entero y va al informe.
    rows = CABECERA + [
        fila("Calle 1", o="ACEPTADO", u="", v="AR-RP01"),     # U vacía -> AR-PP01
        fila("Calle 2", o="SEGUNDA POSICION", u="AR-PP02", v="AR-RP02"),
    ]
    grupos, _ = agrupar(rows, "noviembre")
    aviso = grupos[0].como_aviso()
    assert [p.clave_poda for p in aviso.posiciones] == ["AR-PP01", "AR-PP02"]
    assert [p.clave_retiro for p in aviso.posiciones] == ["AR-RP01", "AR-RP02"]
    assert aviso.numero == ""


def test_clave_vacia_frena_el_grupo():
    rows = CABECERA + [
        fila("Calle 1", o="ACEPTADO", u="AR-PP01", v="AR-RP01"),
        fila("Calle 2", o="SEGUNDA POSICION", u="", v=""),   # U/V vacías
        fila("Calle 3", o="ACEPTADO", v=""),                 # V vacía en la 1ª
        fila("Otra", o="ACEPTADO", v="AR-RP03"),              # sana
    ]
    grupos, avisos = agrupar(rows, "noviembre")
    assert [g.principal.direccion for g in grupos] == ["Otra"]
    assert any("Calle 2" in a and "col U y col V" in a for a in avisos)
    assert any("Calle 3" in a and "col V" in a for a in avisos)


def test_mes_en_curso_y_anterior():
    # Jonathan, 04/12/2026: el 02/12 Ale marcó 204 filas de noviembre y el flujo,
    # que sólo miraba diciembre, dio "0 órdenes a crear" en silencio.
    from datetime import date
    from puntuales_sin_aviso_client import meses_a_cargar
    assert meses_a_cargar(date(2026, 12, 4)) == ["noviembre", "diciembre"]
    assert meses_a_cargar(date(2027, 1, 10)) == ["diciembre", "enero"]
    rows = CABECERA + [
        fila("De noviembre", o="ACEPTADO", t="noviembre"),
        fila("De diciembre", o="ACEPTADO", t="Diciembre"),
        fila("De octubre", o="ACEPTADO", t="octubre"),      # dos meses atrás: no
    ]
    grupos, _ = agrupar(rows, meses_a_cargar(date(2026, 12, 4)))
    assert [g.principal.direccion for g in grupos] == ["De noviembre", "De diciembre"]


def test_una_orden_no_mezcla_meses():
    rows = CABECERA + [
        fila("Calle 1", o="ACEPTADO", t="noviembre"),
        fila("Calle 2", o="SEGUNDA POSICION", t="diciembre"),   # otro mes: no se suma
    ]
    grupos, avisos = agrupar(rows, ["noviembre", "diciembre"])
    assert [[f.row_index for f in g.filas] for g in grupos] == [[3]]
    assert any("Fila 4 (Calle 2)" in a for a in avisos)


def test_la_orden_lleva_el_mes_de_la_fila():
    from datetime import date
    from puntuales_sin_aviso_client import periodo_de
    hoy = date(2026, 12, 4)
    assert periodo_de("noviembre", hoy) == ("01.11.2026", "30.11.2026", "11/2026")
    assert periodo_de("Diciembre", hoy) == ("01.12.2026", "31.12.2026", "12/2026")
    # En enero, "diciembre" es el del año anterior; febrero bisiesto
    assert periodo_de("diciembre", date(2027, 1, 5)) == ("01.12.2026", "31.12.2026", "12/2026")
    assert periodo_de("febrero", date(2028, 3, 1)) == ("01.02.2028", "29.02.2028", "02/2028")
    try:
        periodo_de("nov", hoy)
        assert False, "un mes que no se reconoce no se adivina"
    except ValueError:
        pass
    grupos, _ = agrupar(CABECERA + [fila("Calle 1", o="ACEPTADO", t="noviembre")], "noviembre")
    assert grupos[0].periodo()[2].startswith("11/")


def test_col_o_vacia_se_avisa():
    # Jonathan, 04/12/2026: las filas 667-670 (col O vacía) se salteaban sin que
    # nadie se enterara. Un dato que falta va al informe de Guido.
    rows = CABECERA + [
        fila("Sin condición", o=""),
        fila("Calle 2", o="SEGUNDA POSICION"),     # el bloque se cortó: huérfana
    ]
    grupos, avisos = agrupar(rows, "noviembre")
    assert grupos == []
    assert any("Fila 3 (Sin condición)" in a and "col O (condición) está vacía" in a
               for a in avisos)
    assert any("Fila 4 (Calle 2)" in a for a in avisos)


class _Hoja:
    """Sheet simulado: sólo lo que usa `verificar_estructura`."""
    def __init__(self, rows):
        self.rows = rows

    def row_values(self, n):
        return self.rows[n - 1]


def _estructura_con(titulo_t, valores_t):
    from puntuales_sin_aviso_client import HEADERS_ESPERADOS, verificar_estructura
    headers = [""] * ANCHO_PUNTUALES
    for i, nombre in HEADERS_ESPERADOS.items():
        headers[i] = nombre
    headers[COL_T] = titulo_t
    rows = [[""] * ANCHO_PUNTUALES, headers] + [fila(f"Calle {i}", t=v) for i, v in enumerate(valores_t)]
    return verificar_estructura(_Hoja(rows), rows)


def test_cancelados_no_son_columna_movida():
    # 11/12/2026 14:09: Ale archivó noviembre y quedaron 67 'diciembre' y 18
    # 'Cancelado' -> "sólo 67 de 85 valores son nombres de mes" y 🔴 falso.
    real = ["diciembre"] * 67 + ["Cancelado"] * 18
    assert _estructura_con("MES DE LIQUIDACION", real) == []
    assert _estructura_con("", real) == []                       # y sin título también
    assert _estructura_con("MES DE LIQUIDACION", [""] * 5) == []  # mes recién archivado


def test_columna_movida_sigue_frenando():
    assert _estructura_con("INTERVENCION", ["diciembre"] * 10)          # otro título
    assert _estructura_con("", ["Refaldado"] * 10)                      # sin título, otra cosa
    assert _estructura_con("", ["diciembre"] * 5 + ["Refaldado"] * 5)
    assert _estructura_con("", ["Cancelado"] * 10)                      # ningún mes
    assert _estructura_con("", [""] * 10)


def test_mes_faltante_se_avisa():
    rows = CABECERA + [
        fila("Sin mes", o="ACEPTADO. oficio", t=""),
        fila("Sin mes LD1", o="SEGUNDA POSICION", t=""),
        fila("Mal escrito", o="aceptado", t="dicimbre"),
        fila("Cancelada", o="aceptado", t="Cancelado"),
        fila("Otro mes", o="aceptado", t="octubre"),
        fila("Con número", b="S01234567/26", o="aceptado", t=""),
        fila("Ya cargada", c="408000001", o="aceptado", t=""),
        fila("Sin INIC", e="", o="tercer posicion", t=""),
        fila("Sin condición", o="", t=""),
    ]
    grupos, avisos = agrupar(rows, ["noviembre", "diciembre"])
    assert grupos == []
    assert [a.split(":")[0] for a in avisos] == [
        "Fila 3 (Sin mes)", "Fila 4 (Sin mes LD1)", "Fila 5 (Mal escrito)"]
    assert "está vacía" in avisos[0] and '"dicimbre"' in avisos[2]


def test_mes_faltante_va_al_pdf_de_guido():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))
    from incidencias import extraer, separar_por_canal
    _, avisos = agrupar(CABECERA + [
        fila("11 DE SEPTIEMBRE DE 1888 1306 EXACTA", o="ACEPTADO. oficio", t="")], "diciembre")
    incs = extraer(f"2026-12-11 15:02:00,000 [WARNING] {avisos[0]}")
    tecnicas, operativas = separar_por_canal(incs, "puntuales_sin_aviso")
    assert tecnicas == [] and len(operativas) == 1
    assert "1888 1306" in operativas[0].ident, operativas[0]


if __name__ == "__main__":
    for nombre, fn in list(globals().items()):
        if nombre.startswith("test_"):
            fn()
            print(f"OK  {nombre}")
