"""
Verificacion de estructura del Excel.

Se usa SOLO cuando una corrida termina con 0 pendientes: en ese caso confirma que
el "0 pendientes" es real y no producto de que se hayan movido/renombrado las
columnas del Sheet (lo que haria que el filtro lea la columna equivocada y de un
"0 pendientes" falso, sin cargar nada pero pareciendo que esta todo al dia).

Cada flujo define su mapa {indice_columna_0based: nombre_de_header_esperado} y la
fila donde viven los headers, y llama a verificar_headers(). Si hay discrepancias,
el main NO declara "todo OK": loguea error, deja una alerta en el Escritorio y
sale con codigo != 0.
"""

import unicodedata
from datetime import datetime
from pathlib import Path


def _norm(s) -> str:
    """Normaliza un header para comparar: sin tildes, sin grados, MAYUS, colapsa
    espacios y saltos de linea (algunos headers traen '\\n')."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("°", "").replace("º", "")
    return " ".join(s.upper().split())


def col_letra(n_1based: int) -> str:
    """1 -> 'A', 19 -> 'S', 20 -> 'T', 28 -> 'AB'."""
    s, n = "", n_1based
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def verificar_headers(sheet, esperados: dict, fila_header: int = 1) -> list[str]:
    """
    esperados: {idx_0based: 'NOMBRE HEADER ESPERADO'}.
    Devuelve la lista de discrepancias (lista vacia = estructura OK).
    """
    fila = sheet.row_values(fila_header)
    problemas = []
    for idx0 in sorted(esperados):
        esperado = esperados[idx0]
        real = fila[idx0] if idx0 < len(fila) else ""
        if _norm(real) != _norm(esperado):
            problemas.append(
                f"Col {col_letra(idx0 + 1)} (fila {fila_header}): "
                f"esperaba '{esperado}', encontre '{real or '(vacio)'}'"
            )
    return problemas


def reportar_estructura(problemas: list[str], flujo: str, logger) -> bool:
    """
    Centraliza la reaccion ante el chequeo de estructura cuando hay 0 pendientes.
    Si NO hay problemas -> loguea OK y devuelve True.
    Si HAY problemas -> loguea error, deja alerta en el Escritorio y devuelve False
    (el main debe salir con codigo != 0, sin declarar 'todo al dia').
    """
    if not problemas:
        logger.info("0 pendientes confirmado: la estructura del Excel esta OK.")
        return True
    logger.error("0 pendientes PERO la estructura del Excel cambio "
                 "-> el '0 pendientes' NO es confiable (columnas movidas/renombradas):")
    for p in problemas:
        logger.error(f"  {p}")
    ruta = alertar_estructura(flujo, problemas)
    logger.error(f"ALERTA dejada en: {ruta}")
    return False


def alertar_estructura(flujo: str, problemas: list[str]) -> Path:
    """Deja un archivo de ALERTA en el Escritorio. Devuelve la ruta."""
    desktop = Path.home() / "Desktop"
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M")
    p = desktop / f"ALERTA_ESTRUCTURA_{flujo}_{ts}.txt"
    txt = (
        f"ALERTA DE ESTRUCTURA - flujo {flujo}\n"
        f"{datetime.now().strftime('%d/%m/%Y %H:%M')}\n"
        "============================================================\n\n"
        "La corrida dio 0 PENDIENTES, pero la estructura del Excel cambio.\n"
        "Ese '0 pendientes' NO es confiable: el filtro pudo estar leyendo la\n"
        "columna equivocada (columnas movidas o renombradas). Puede que en\n"
        "realidad SI haya filas para cargar.\n\n"
        "Discrepancias detectadas en los encabezados:\n"
        + "\n".join("  - " + x for x in problemas)
        + "\n\nQUE HACER: revisar los encabezados de la solapa en el Drive y, si\n"
        "se movieron columnas, dejarlos como estaban o avisar para actualizar\n"
        "los indices del flujo. NO asumir que esta todo al dia.\n"
    )
    try:
        p.write_text(txt, encoding="utf-8")
    except Exception:
        pass
    return p
