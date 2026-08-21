"""
Parseo de celdas con VARIOS avisos — los cuatro flujos que crean orden.

Guido enseñó el 21/08/2026 que una fila con dos (o tres) avisos no es un error:
se vinculan en la pestaña Objetos de la orden. Antes de eso, extracciones y corte
de raíz salteaban esas filas y puntuales y agrandar plantera mandaban la celda
entera como QMNUM, que SAP rechaza.

Los cuatro flujos tienen su propio parser a propósito (no se comparte código
entre flujos ni entre proyectos), así que este test los recorre a los cuatro con
los MISMOS casos, para que no se separen con el tiempo.

Los casos de entrada son reales, sacados del Drive el 21/08/2026.

Uso:  py test_multi_aviso.py     (no toca SAP ni Drive)
"""
import importlib.util
import pathlib
import sys


def _cargar_corte_raiz():
    """Carga el parser del proyecto hermano corte-raiz sin tocar el sys.path.

    Los dos proyectos tienen un modulo `drive_client`: se carga por ruta y con
    nombre propio para que no se pisen entre si.
    """
    ruta = pathlib.Path(__file__).resolve().parent.parent / "corte-raiz" / "drive_client.py"
    spec = importlib.util.spec_from_file_location("corte_raiz_drive_client", ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["corte_raiz_drive_client"] = mod
    spec.loader.exec_module(mod)
    return mod._parsear_avisos_col_b

_ok = _fail = 0


def check(nombre: str, obtenido, esperado) -> None:
    global _ok, _fail
    if obtenido == esperado:
        _ok += 1
        print(f"[OK ] {nombre}")
    else:
        _fail += 1
        print(f"[MAL] {nombre}\n       esperado={esperado!r}\n       obtenido={obtenido!r}")


# Cada caso: (descripcion, celda, avisos esperados)
CASOS = [
    # El caso real de extracciones (fila 63): los dos avisos separados por \n.
    ("dos avisos separados por salto de linea",
     "S00608660/26\nS00739866/26",
     ["S00608660/26", "S00739866/26"]),
    # El caso real de agrandar plantera (GOROSTIAGA 1635).
    ("dos avisos separados por espacio",
     "S00581029/26 S00534806/26",
     ["S00581029/26", "S00534806/26"]),
    # El caso real de puntuales (SANTA FE AV. 5302): tres avisos.
    ("tres avisos",
     "S00511964/26 S00606958/26 S00628453/26",
     ["S00511964/26", "S00606958/26", "S00628453/26"]),
    # Real en plantaciones (BERUTI 4557): doble espacio entre los dos.
    ("dos avisos con doble espacio",
     "S00088043/25  S00088048/25",
     ["S00088043/25", "S00088048/25"]),
    # Real en plantaciones (CESPEDES 2293): cuatro avisos, dos de otro año.
    ("cuatro avisos, años mezclados",
     "S00248691/26 S00260212/26 S01226812/25 S01226811/25",
     ["S00248691/26", "S00260212/26", "S01226812/25", "S01226811/25"]),
    ("un solo aviso", "S00608660/26", ["S00608660/26"]),
    ("celda vacia", "", []),
    ("solo espacios", "   ", []),
    ("minuscula se normaliza a mayuscula", "s00608660/26", ["S00608660/26"]),
    # Pegar dos veces el mismo aviso crearía una fila duplicada en Objetos.
    ("aviso repetido se colapsa", "S00608660/26 S00608660/26", ["S00608660/26"]),
]

# Un caso aparte: texto libre en vez de un nº de aviso. NO se inventa nada — el
# texto pasa como está y falla más adelante con un motivo legible, que es lo que
# le llega a Guido para que lo corrija en el Drive ('Aperturas Sharon' es real).
CASO_TEXTO = ("Aperturas Sharon", ["Aperturas Sharon"])


def probar(nombre_flujo: str, parser) -> None:
    print(f"\n--- {nombre_flujo} ---")
    for desc, celda, esperado in CASOS:
        check(f"{nombre_flujo}: {desc}", parser(celda), esperado)


if __name__ == "__main__":
    import extracciones_drive
    import drive_client
    import plantaciones_client

    probar("extracciones", extracciones_drive._parsear_avisos_col_b)
    probar("puntuales", drive_client._parsear_avisos_col_b)
    probar("agrandar plantera", plantaciones_client._parsear_avisos)
    parser_corte_raiz = _cargar_corte_raiz()
    probar("corte de raiz", parser_corte_raiz)

    print("\n--- texto libre (no se inventa un numero de aviso) ---")
    celda, esperado = CASO_TEXTO
    for nombre, parser in (
        ("extracciones", extracciones_drive._parsear_avisos_col_b),
        ("agrandar plantera", plantaciones_client._parsear_avisos),
        ("corte de raiz", parser_corte_raiz),
    ):
        check(f"{nombre}: el texto pasa tal cual", parser(celda), esperado)
    # Puntuales corta por espacios (su col B nunca trajo texto con espacios).
    check("puntuales: toma el primer token",
          drive_client._parsear_avisos_col_b(celda), ["Aperturas"])

    print("\n" + "=" * 70)
    print(f"{_ok}/{_ok + _fail} OK")
    sys.exit(1 if _fail else 0)
