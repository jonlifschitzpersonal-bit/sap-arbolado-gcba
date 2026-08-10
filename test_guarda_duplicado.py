"""
Simulacro del duplicado del 07/08/2026 sobre la guarda anti-duplicado.

    py test_guarda_duplicado.py

No toca SAP, ni el Drive, ni el registro real: arma las filas y el registro a
mano y ejercita `eevv_drive.filtrar_ya_cargados`.

Reconstruye el escenario tal como estaba ese día: el PDF 1ApDyEA_… ya tenía la
orden IW36 4707449 (cargada el 30/07, anotada en las filas 83 y 85), pero para
el 07/08 esas dos filas ya no estaban en el Sheet, así que la fila 78 apareció
como pendiente y se cargó de nuevo -> IW31 4709801 / IW36 4709802. Las dos
órdenes siguen vivas en SAP (IW33, 08/08: la original en ACEP).

Con la guarda puesta, esa fila NO se procesa.
"""
from __future__ import annotations

import sys

from collections import OrderedDict

from eevv_drive import FilaEEVV, filtrar_ya_cargados, fusionar_clusters_por_pdf

FID = "1ApDyEA_BR8R9ptxANq-dp7AB3MV08otK"
LINK = f"https://drive.google.com/file/d/{FID}/view?usp=drivesdk"
OTRO_FID = "1sZbeXqIycOPd6rStJQDQotq6UkXVw_9f"

REGISTRO = {
    FID: {"iw31": "4707448", "iw36": "4707449",
          "fecha": "2026-07-30", "filas": [83, 85]},
}


def fila(row_index: int, ppto: str, link: str = LINK) -> FilaEEVV:
    return FilaEEVV(
        row_index=row_index,
        espacio="PARQUE TRES DE FEBRERO - MARIA MARGARITA RAVIOLI",
        estado="REALIZADO",
        presupuesto=ppto,
        link_pdf=link,
        orden_sap="",
    )


def correr(nombre: str, filas, orden_por_file_id, registro, esperado_filas):
    print("=" * 72)
    print(nombre)
    quedan = filtrar_ya_cargados(filas, orden_por_file_id, registro)
    obtenido = [f.row_index for f in quedan]
    ok = obtenido == esperado_filas
    print(f"  procesables esperadas={esperado_filas}  obtenidas={obtenido}")
    print(f"  => {'OK' if ok else '*** FAIL ***'}\n")
    return 0 if ok else 1


def main() -> int:
    fallos = 0

    # 1. El escenario exacto del 07/08: el Sheet ya no tiene NINGUNA fila con el
    #    nº de la orden, y la fila 78 vuelve como pendiente. Antes se cargaba.
    fallos += correr(
        "07/08: el Sheet se olvidó del nº -> la guarda tiene que FRENAR",
        [fila(78, "20,041")],
        {},                       # el Sheet no aporta nada: las filas 83/85 no están
        REGISTRO,
        [],                       # no se procesa ninguna
    )

    # 2. El caso del 30/07 al 06/08: el Sheet todavía lo cubre. Ya andaba.
    fallos += correr(
        "30/07: el Sheet todavía tiene el nº en otra fila -> también frena",
        [fila(4, "PRESUPUESTANDO")],
        {FID: ("4707449", [83, 85])},
        {},
        [],
    )

    # 3. Un PDF que nunca se cargó tiene que pasar. Si esto falla, la guarda
    #    estaría frenando trabajo legítimo, que es peor que el bug original.
    fallos += correr(
        "PDF nuevo -> se procesa normalmente",
        [fila(200, "20,099", link=f"https://drive.google.com/file/d/{OTRO_FID}/view")],
        {},
        REGISTRO,
        [200],
    )

    # 4. Destrabe: tras `--olvidar`, el PDF sale del registro y se puede recargar
    #    (el caso legítimo de una orden anulada en SAP).
    fallos += correr(
        "tras --olvidar el PDF -> vuelve a ser procesable",
        [fila(78, "20,041")],
        {},
        {},                       # registro sin la entrada
        [78],
    )

    # 5. Clustering: la corrida del 07/08 tal cual fue. Las filas 4 y 78
    #    comparten PDF pero caen en claves distintas (la col K de la 4 dice
    #    'PRESUPUESTANDO', sin dígitos). Sin fusionar son DOS órdenes en la
    #    misma corrida; ese día salió una sola de casualidad, porque la primera
    #    falló por un timeout de SAP.
    print("=" * 72)
    print("07/08: filas 4 y 78, mismo PDF, dos claves -> un solo cluster")
    f4, f78 = fila(4, "PRESUPUESTANDO"), fila(78, "20,041")
    crudos = OrderedDict()
    for f in (f4, f78):
        crudos.setdefault(f.cluster_key(), []).append(f)
    print(f"  claves crudas: {list(crudos)}")
    fusion = fusionar_clusters_por_pdf(crudos)
    filas_por_cluster = [[x.row_index for x in g] for g in fusion.values()]
    ok = len(fusion) == 1 and sorted(filas_por_cluster[0]) == [4, 78]
    print(f"  clusters tras fusionar: {len(fusion)} -> {filas_por_cluster}")
    print(f"  => {'OK' if ok else '*** FAIL ***'}\n")
    fallos += 0 if ok else 1

    # 6. Dos PDFs distintos NO se fusionan: cada uno es su propia orden.
    print("=" * 72)
    print("dos PDFs distintos -> siguen siendo dos clusters")
    otros = OrderedDict()
    for f in (fila(10, "20,050"),
              fila(11, "20,051",
                   link=f"https://drive.google.com/file/d/{OTRO_FID}/view")):
        otros.setdefault(f.cluster_key(), []).append(f)
    fusion2 = fusionar_clusters_por_pdf(otros)
    ok2 = len(fusion2) == 2
    print(f"  clusters tras fusionar: {len(fusion2)} "
          f"-> {[[x.row_index for x in g] for g in fusion2.values()]}")
    print(f"  => {'OK' if ok2 else '*** FAIL ***'}\n")
    fallos += 0 if ok2 else 1

    print("=" * 72)
    print("TODO OK" if not fallos else f"{fallos} caso(s) fallaron")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
