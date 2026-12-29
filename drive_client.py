"""
Lee la planilla de Drive, filtra filas a procesar y escribe resultados.
"""

import os
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional
import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# Índices de columna (base 0).
#
# 14/12/2026 (Guido, después de la videollamada): se INSERTÓ la col O "ESTADO",
# un desplegable (Aceptado / segunda posicion / tercer posicion / Cambiar
# prestacion y aceptado / Denegado), y todo lo que estaba de la O en adelante se
# corrió un lugar. La condición del relevamiento se lee ahora de ESTADO; el
# texto libre del inspector quedó en "Observaciones" (col P).
#
# OJO con los nombres: COL_Q / COL_R / COL_U / COL_V son nombres HISTÓRICOS
# (los importan varios módulos); hoy apuntan a las columnas R / S / V / W. Lo que
# manda es el header: TODAS las columnas que se leen están en HEADERS_ESPERADOS,
# y `..\_alertas\verificar_sheet.py` (primer paso de run_main.bat) frena la
# corrida con 🛑 si cualquiera se mueve — nunca se lee una columna corrida.
COL_A = 0   # Dirección (sólo para identificar el caso en logs y reportes)
COL_B = 1   # Número de aviso
COL_C = 2   # Número de orden ARRE
COL_D = 3   # Número de ARME
COL_E = 4   # Estado (INIC / PROG)
COL_O = 14  # ESTADO: condición del relevamiento (desplegable, desde el 14/12/2026)
COL_P = 15  # Observaciones: texto libre del inspector (antes era la condición)
COL_Q = 17  # Especie            (col R desde el 14/12/2026)
COL_R = 18  # Altura             (col S)
# Mes de liquidación (col U desde el 14/12/2026). La lee el reparto entre
# puntuales (`main.py`) y puntuales aceptados (`main_puntuales_aceptados.py`):
# ver `aviso_se_acepta`. Puntuales sin aviso la valida además por contenido.
COL_T = 20
HEADER_COL_T = "MES DE LIQUIDACION"
COL_U = 21  # Clave operación poda  (col V)
COL_V = 22  # Clave retiro de poda  (col W)

# Verificación de estructura: la hace `verificar_sheet.py` al arrancar cada
# corrida y `main.py` cuando da 0 pendientes. Headers en fila 2.
FILA_HEADER = 2
HEADERS_ESPERADOS = {
    COL_A: "Direccion",
    COL_B: "Aviso",
    # La col C entra acá porque de ella depende la guarda anti-duplicado
    # (`_avisos_que_ya_tienen_orden`): si se moviera, la guarda dejaría de ver la
    # orden ya cargada y el flujo podría crear una segunda. Ver sesión del 18/08/2026.
    COL_C: "ARRE",
    COL_D: "ARME",
    COL_E: "Estado SAP",
    COL_O: "ESTADO",
    COL_P: "Observaciones",
    COL_Q: "Especie",
    COL_R: "Altura",
    COL_T: HEADER_COL_T,
    COL_U: "Clave Modelo",
    COL_V: "Clave RP",
}


def letra(col_idx0: int) -> str:
    """La letra de la columna, para los mensajes que lee una persona."""
    import _estructura
    return _estructura.col_letra(col_idx0 + 1)


def verificar_estructura(sheet) -> list[str]:
    """Devuelve discrepancias de headers ([] = estructura OK). Ver _estructura."""
    import _estructura
    return _estructura.verificar_headers(sheet, HEADERS_ESPERADOS, FILA_HEADER)


# Las condiciones de la col O que SÍ se cargan (Guido, videollamada del
# 28/05/2026: "aceptado, o segunda posición, o tercera posición").
# `tercer posicion` —sin la "a"— no es un typo aislado: es como está escrito en
# el Sheet en varias filas (43, 51, 121 al 25/08/2026). Se compara normalizado
# (sin tildes/mayúsculas), pero la falta de la "a" no la arregla `_normalizar`,
# así que la variante va explícita. Cualquier OTRA redacción que aparezca NO se
# agrega a ciegas: la avisa `msg_condicion_no_reconocida` y la decide Guido.
#
# `2da posicion` / `3ra posicion` —con el número en vez de la palabra— son la
# misma condición escrita distinto (Jonathan, 31/08/2026). Al 31/08 hay 9 filas
# así en el Sheet; 4 de ellas (229, 230, 232 y 233: FITZ ROY y GASCON) estaban en
# blanco, con col E vacía y su orden ya creada, o sea posiciones que le faltaban
# a una orden que se estaba liquidando por menos árboles de los relevados. No se
# cargaban NI se reportaban, porque `detectar_posiciones_huerfanas` también
# filtra por este set: eran invisibles. Mismo modo de falla que las 11 posiciones
# perdidas del 25/08. Ver `docs/decisiones.md`.
#
# `Cambiar prestacion y aceptado` (opción del desplegable) es una 1ª posición a la
# que antes de crearle la orden se le cambia la prestación a poda (Guido,
# 14/12/2026; `sap_prestacion_puntual`). Sólo el texto exacto del listado: las
# redacciones libres viejas ("cambiar prestacion") siguen yendo al PDF.
CONDICION_PRIMERA_POSICION = "aceptado"
CONDICION_CAMBIAR_PRESTACION = "cambiar prestacion y aceptado"
# La bajada de reclamos anota esto en Observaciones cuando el reclamo pasó a otra
# prestación (29/12/2026, `bajada_reclamos_drive.nota_cambio`): ya no es de puntuales,
# así que no se le pide a Guido que complete ESTADO.
MARCA_CAMBIO_PRESTACION = "cambiado de prestacion a"
CONDICIONES_PRIMERA = {CONDICION_PRIMERA_POSICION, CONDICION_CAMBIAR_PRESTACION}
ESTADOS_VALIDOS = CONDICIONES_PRIMERA | {
    "segunda posicion", "tercera posicion", "tercer posicion",
    "2da posicion", "3ra posicion"}

# Claves vacías: en puntuales NO se completa ninguna, tampoco la U de la 1ª
# posición (Alexis, 18/12/2026: "prefiero que en caso de faltar la clave modelo sea
# un error de carga a que se genere una orden con una clave modelo que no
# corresponde"). El caso espera y va al PDF de Guido (`completar_claves` +
# `filtrar_claves_faltantes`). Del 26/11 al 18/12 la U de la 1ª se completaba con
# AR-PP01 ("poda primer árbol"); hoy eso lo hace SÓLO puntuales sin aviso, que lo
# pide con `completar_primera=True`.
DEFAULT_U = "AR-PP01"
# OJO: puntuales ya NO usa esta tabla. Queda sólo porque la importa
# `puntuales_sin_aviso_client` (otro flujo) — no volver a usarla en puntuales.
DEFAULT_V_POR_CONDICION = {
    "aceptado": "AR-RP01",
    "segunda posicion": "AR-RP02",
    "tercera posicion": "AR-RP03",
    "tercer posicion": "AR-RP03",
    "2da posicion": "AR-RP02",
    "3ra posicion": "AR-RP03",
}

# Las condiciones que NO se cargan acá a propósito: son terreno de
# `_cancelar_denegados.py`. No hace falta avisarlas — no son un dato mal cargado.
#
# Se comparan con `es_condicion_no_se_carga()`, que tolera un typo: la col O la
# escribe a mano el inspector. Ver el porqué y el riesgo medido allá abajo.
PREFIJOS_NO_SE_CARGAN = ("denegado", "cancelado")

# Los valores de la col E que significan "esta fila todavía no se cargó".
#
# `INIC` es el que pone Ale al ingresar el reclamo. La col E **vacía** es el otro
# caso, y no es un error: cuando un reclamo tiene varias posiciones, Ale marca
# INIC sólo en la fila principal ("… ex") y deja vacías las de 2ª/3ª posición.
# Esas filas son posiciones más de la MISMA orden y hay que cargarlas (Guido,
# videollamada; `Flujo_Completo_Arbolado_Puntuales.md`). Mientras el filtro pidió
# `INIC` literal, la orden nacía con una sola posición y la hermana no volvía
# nunca más al lote — 11 posiciones perdidas al 25/08/2026. Ver `docs/decisiones.md`.
#
# La col E vacía sola NO alcanza para abrir un reclamo: hace falta que otra fila
# del MISMO aviso esté en INIC, o que la fila vacía sea la 1ª posición (aceptado),
# en blanco y sin ARRE/ARME en ninguna fila del reclamo (Alexis, 21/12/2026: el
# reclamo que baja de SAP siempre está en INIC, así que pedirlo no aporta). Una
# 2ª/3ª posición suelta nunca hace nacer una orden por su cuenta.
ESTADO_INIC = "INIC"
ESTADO_ACOMPANA = ""
ESTADOS_SIN_PROCESAR = (ESTADO_INIC, ESTADO_ACOMPANA)


# --------------------------------------------------------------- color de fondo
#
# El Sheet lleva su propio código de colores, puesto a mano por Ale/Guido, y es
# MÁS confiable que las columnas para saber si una fila ya se resolvió:
#
#   blanco   -> nadie la tocó todavía   (es la única que hay que cargar)
#   naranja  -> cargada en SAP  (col E = PROG)
#   verde    -> ejecutada / planificada (col E = REOK)
#   azul     -> col E = OPER
#   rojo     -> denegada
#
# Regla de Guido (25/08/2026): *"siempre tenés que hacer las que veas que el Excel
# tiene toda la fila de fondo blanco y en observaciones diga segunda posición o
# tercera posición"*. Mirando sólo las columnas C/D daba **6 falsos positivos**:
# filas en verde, sin nº de orden en el Sheet, cuyo trabajo ya estaba hecho. El
# color lo dice y las columnas no.
BLANCO = (1.0, 1.0, 1.0)


def es_blanco(color: tuple[float, float, float] | None) -> bool:
    """Sin color de fondo = fila que nadie tocó. `None` (celda sin formato) es blanco."""
    if color is None:
        return True
    return all(abs(c - 1.0) < 0.02 for c in color)


def leer_filas_blancas(sheet, hasta_fila: int) -> set[int] | None:
    """
    Nº de las filas cuyo fondo (col A) está en blanco. `None` si no se pudo leer.

    `None` es distinto de `set()`: "no sé de qué color es" no es lo mismo que "no
    hay ninguna blanca", y quien llama lo trata distinto — ante la duda NO se suma
    una posición, porque cargar de más en SAP se liquida y se paga.
    """
    try:
        meta = sheet.spreadsheet.fetch_sheet_metadata({
            "includeGridData": True,
            "ranges": [f"{sheet.title}!A1:A{hasta_fila}"],
            "fields": "sheets.data.rowData.values.effectiveFormat.backgroundColor",
        })
        grid = meta["sheets"][0]["data"][0].get("rowData", [])
    except Exception as e:
        logger.warning(
            f"No se pudo leer el color de fondo de la solapa ({e}). Las filas de 2ª/3ª "
            f"posición NO se van a sumar en esta corrida — se informan para cargarlas "
            f"a mano. Es a propósito: sin el color no se distingue una fila pendiente "
            f"de una ya resuelta, y cargar de más en SAP se liquida y se paga.")
        return None

    blancas = set()
    for i, fila in enumerate(grid, start=1):
        vals = fila.get("values") or []
        if not vals:
            blancas.add(i)
            continue
        bg = (vals[0].get("effectiveFormat") or {}).get("backgroundColor") or {}
        color = (bg.get("red", 1.0), bg.get("green", 1.0), bg.get("blue", 1.0))
        if es_blanco(color):
            blancas.add(i)
    return blancas


def _normalizar(texto: str) -> str:
    """Quita tildes, pasa a minúsculas y colapsa espacios — para comparar contra
    los valores 'oficiales' del filtro sin que tildes/mayúsculas/espacios molesten."""
    if not texto:
        return ""
    # Quitar tildes/diacríticos
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def _distancia_osa(a: str, b: str) -> int:
    """Damerau-Levenshtein restringida (optimal string alignment).

    Cuenta inserción, borrado, sustitución y **transposición de dos letras
    contiguas** como un solo paso. Esa última es la que importa acá: `denegaod`
    está a distancia 1 de `denegado`, pero a 2 de la Levenshtein clásica.
    """
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:          # con un solo paso no se salva esa diferencia
        return 2
    prev2: list[int] = []
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            costo = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + costo)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + costo)
        prev2, prev = prev, cur
    return prev[lb]


def es_condicion_no_se_carga(condicion: str) -> bool:
    """¿La col O dice "denegado"/"cancelado", aunque esté mal escrito?

    Recibe la condición YA normalizada por `_normalizar`.

    La col O la escribe a mano el inspector y el typo se paga caro: `denegaod no
    hay motivos de poda` (ACUÑA DE FIGUEROA 1637 / S00930072/26) no matcheaba el
    prefijo, así que la fila no se cargaba **ni** se cancelaba — quedaba en un
    limbo, reapareciendo en el PDF de Guido corrida tras corrida sin que nadie
    pudiera hacer nada con ella. Regla de Jonathan (31/08/2026): si la primera
    palabra se parece a "denegado", lo más probable es que la hayan escrito mal.

    Se tolera **un** paso de edición sobre la primera palabra sola, no sobre la
    frase entera: el resto del texto es el motivo, y es libre.

    Riesgo medido antes de hacerlo, sobre las 357 filas del Sheet al 31/08: hay
    una sola condición a distancia ≤1 (`denegaod`) y ninguna palabra de las que
    SÍ se cargan se le acerca —`aceptado` está a 5, `2da`/`3ra`/`segunda`/
    `tercera` a más—, así que no puede robarle una fila al flujo de carga. El
    falso positivo concebible es una primera palabra ajena a distancia 1, tipo
    `delegado`; no aparece en el Sheet y, si apareciera, el caso hoy termina en
    el PDF igual. Cuando NO matchea nada, la fila no se pierde: la reporta
    `msg_condicion_no_reconocida`.
    """
    if not condicion:
        return False
    if condicion.startswith(PREFIJOS_NO_SE_CARGAN):
        return True
    # Sólo la primera palabra, sin la puntuación que la suele seguir
    # ("denegado. no hay ...", "denegado, no explica ...").
    primera = condicion.split()[0].strip(".,;:()-")
    if any(_distancia_osa(primera, p) <= 1 for p in PREFIJOS_NO_SE_CARGAN):
        return True
    # "denegado" en CUALQUIER parte del texto, también con un typo. Regla de
    # Jonathan (03/11/2026): "si tiene la palabra denegado hay que cargarlo [como
    # denegado]". `Reclamo por semaforo. denegado.` (BULLRICH 300 /
    # S01159434/26) no arrancaba con la palabra y llegó 9 veces al PDF de Guido
    # como condición no reconocida, sin cargarse ni cancelarse.
    # Riesgo medido sobre las 1054 filas del Sheet al 03/11/2026: cambia sólo
    # esa fila, no hay ninguna palabra a distancia 1 de "denegado" que no lo
    # sea, y ninguna celda dice "aceptado" y "denegado" a la vez.
    # "cancelado" sigue mirando sólo la primera palabra: no se pidió más.
    return any(_distancia_osa(w, "denegado") <= 1
               for w in re.findall(r"[a-z0-9]+", condicion))


def condicion_canonica(condicion: str) -> str:
    """La condición con la que se compara contra `ESTADOS_VALIDOS`.

    Recibe la condición YA normalizada por `_normalizar`.

    Regla de Jonathan (13/10/2026): si la col O arranca con "aceptado", la fila
    se carga, diga lo que diga después. El inspector agrega una nota al lado
    (`ACEPTADO.`, `ACEPTADO. EI Y BC`, `ACEPTADO. EI CON EDIFICIO`) y pidiendo
    el texto exacto esas filas no se cargaban: 5 avisos en el PDF de Guido,
    12-14 veces cada uno, la semana del 05/10.

    Se mira **sólo la primera palabra**: `denegado. ya esta aceptado con otro
    reclamo` (2 filas ese día) sigue siendo un denegado. Lo que no arranca con
    "aceptado" se devuelve igual que entró.
    """
    if not condicion or condicion in ESTADOS_VALIDOS:
        return condicion
    # Si además dice "denegado" (en cualquier lado), manda el denegado: la
    # cancela `_cancelar_denegados.py`, y si acá se volviera "aceptado" la misma
    # fila crearía una orden Y se cancelaría el aviso.
    if es_condicion_no_se_carga(condicion):
        return condicion
    # Regla de Jonathan (13/11/2026): si arranca con "aceptado", o mal escrito
    # (un paso de edición), se carga — no importa lo que venga después, ni que
    # venga pegado o con un carácter raro. `ACEPTADO.MISMO RECLAMO QUE
    # S00938196/26` (MATIENZO 1560 / S01158100/26) no se cargaba porque la
    # "primera palabra" por espacios era `aceptado.mismo`: por eso se toma el
    # primer tramo de letras. `no aceptado` sigue sin cargarse.
    # Riesgo medido sobre el Sheet al 13/11/2026: cambia sólo esa fila y no hay
    # ninguna palabra a distancia 1 de "aceptado".
    primera = re.match(r"[^a-z]*([a-z]+)", condicion)
    if primera and _distancia_osa(primera.group(1), "aceptado") <= 1:
        return "aceptado"
    return condicion


_PATRON_AVISO = re.compile(r"S\d{6,}/\d{2,}", re.IGNORECASE)


def _parsear_avisos_col_b(texto: str) -> list[str]:
    """
    TODOS los avisos de la col B, en el orden en que aparecen.

    Una celda puede traer dos (a veces tres) avisos separados por espacio o por
    salto de línea. El primero es el PRINCIPAL —el que entra a IW22 y agrupa las
    posiciones— y el resto se VINCULAN en la pestaña Objetos de la orden
    (Guido 21/08/2026). Antes la celda entera se usaba como nº de aviso y SAP
    rechazaba el QMNUM.
    """
    if not texto:
        return []
    matches = _PATRON_AVISO.findall(texto)
    if matches:
        vistos, unicos = set(), []
        for m in matches:
            m = m.upper()
            if m not in vistos:
                vistos.add(m)
                unicos.append(m)
        return unicos
    crudo = texto.strip()
    return [crudo.split()[0]] if crudo else []


def _primer_aviso(valor_col_b: str) -> str:
    """La col B a veces trae más de un aviso ('S00.. S00..'); tomamos el primero
    como identificador de la fila."""
    avisos = _parsear_avisos_col_b(valor_col_b)
    return avisos[0] if avisos else ""


def localizar_filas_para_escribir(
    all_rows: list[list[str]], posiciones: list["Posicion"]
) -> tuple[list[int], bool]:
    """
    Defensa contra desfase de filas (sesión 18, 10/06/2026): si alguien edita el
    Sheet (inserta/borra filas) mientras corre el agente, los `row_index` que se
    leyeron al inicio quedan viejos y las escrituras por nº de fila caen en filas
    vecinas equivocadas — corrompiendo avisos que no se tocaron.

    Esta función recibe un snapshot FRESCO del Sheet (`all_rows`, base 0) y las
    posiciones a escribir (todas del mismo aviso) y devuelve `(filas, ok)`:
      - Camino rápido: si la col B de cada `row_index` cacheado sigue coincidiendo
        con el aviso esperado, devuelve esos mismos row_index.
      - Si hay desfase: reubica por (col B == aviso  AND  col E == INIC). Si el nº
        de filas reubicadas coincide con el nº de posiciones, las devuelve.
      - Si no se puede reubicar con seguridad (cantidad distinta / no encontrado),
        devuelve `([], False)` para que el caller NO escriba y lo reporte.
    """
    if not posiciones:
        return [], False
    aviso = posiciones[0].aviso

    # Camino rápido: validar que cada row_index cacheado siga apuntando al aviso.
    cacheadas: list[int] = []
    coincide = True
    for p in posiciones:
        idx = p.row_index - 1
        if 0 <= idx < len(all_rows) and COL_B < len(all_rows[idx]):
            b = _primer_aviso(all_rows[idx][COL_B])
        else:
            b = ""
        if b == p.aviso:
            cacheadas.append(p.row_index)
        else:
            coincide = False
            break
    if coincide:
        return cacheadas, True

    # Desfase detectado → reubicar por nº de aviso + estado sin procesar.
    # OJO: el estado sin procesar es INIC **o la col E vacía**, el mismo criterio
    # con el que `leer_avisos_pendientes` armó las posiciones. Si acá se pidiera
    # sólo INIC, un aviso con una fila de 2ª posición (col E vacía) reubicaría
    # menos filas de las que tiene, no cerraría la cuenta y abortaría la
    # escritura de una orden YA creada en SAP.
    logger.warning(
        f"Desfase de filas detectado para aviso {aviso}: la col B del row_index "
        f"cacheado no coincide. Reubicando por nº de aviso + estado sin procesar."
    )
    relocal: list[int] = []
    for i, r in enumerate(all_rows):
        b = _primer_aviso(r[COL_B]) if COL_B < len(r) else ""
        e = (r[COL_E].strip() if COL_E < len(r) else "")
        if b == aviso and e in ESTADOS_SIN_PROCESAR:
            relocal.append(i + 1)

    if relocal and len(relocal) == len(posiciones):
        logger.warning(f"Aviso {aviso}: reubicado a fila(s) {relocal}.")
        return relocal, True

    logger.error(
        f"Aviso {aviso}: NO se pudo reubicar con seguridad "
        f"(esperaba {len(posiciones)} fila(s) sin procesar, encontró {len(relocal)}). "
        f"NO se escribe en el Sheet para no corromper filas vecinas — revisar a mano."
    )
    return [], False


@dataclass
class Posicion:
    """Una fila del Drive que corresponde a una posición dentro de un aviso."""
    row_index: int      # fila en la hoja (base 1)
    aviso: str
    especie: str
    altura: str
    clave_poda: str     # col U
    clave_retiro: str   # col V
    condicion: str      # col O
    estado: str         # col E
    direccion: str = ""  # col A — para identificar el caso ante una persona
    mes_liquidacion: str = ""  # col T — decide si la orden se crea ya aceptada


@dataclass
class Aviso:
    """Agrupa todas las posiciones de un mismo número de aviso."""
    numero: str
    posiciones: list[Posicion] = field(default_factory=list)
    # Avisos extra que venían en la misma celda de col B: no entran a IW22, se
    # VINCULAN a la orden en la pestaña Objetos (Guido 21/08/2026).
    avisos_secundarios: list[str] = field(default_factory=list)

    @property
    def cambiar_prestacion(self) -> bool:
        """¿Hay que pasar el reclamo a poda en SAP antes de crearle la orden?"""
        return any(condicion_canonica(_normalizar(p.condicion)) == CONDICION_CAMBIAR_PRESTACION
                   for p in self.posiciones)


def _get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "seguimiento arbolado 2026")
    sheet_name = os.getenv("SHEET_NAME", "puntuales")

    client = gspread.service_account(filename=creds_file)
    spreadsheet = client.open(spreadsheet_name)
    return spreadsheet.worksheet(sheet_name)


def _get_spreadsheet():
    """Devuelve el objeto Spreadsheet completo (para acceder a varias solapas)."""
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "seguimiento arbolado 2026")
    client = gspread.service_account(filename=creds_file)
    return client.open(spreadsheet_name)


def _avisos_que_ya_tienen_orden(data_rows: list[list[str]]) -> dict[str, tuple[int, str, str]]:
    """
    Avisos que en alguna de sus filas ya traen orden en la col C.

    Existe por el caso del 18/08/2026: Ale creó la orden a mano en SAP y la
    escribió en la col C, pero dejó la col E en INIC. El filtro de pendientes
    mira sólo la col E, así que el flujo fue a IW22 a crearle una SEGUNDA orden
    al mismo aviso. Esa vez zafamos porque SAP no mostró el popup y la corrida
    se cortó sola; una orden de más se liquida y se paga.

    Se mira TODA la solapa, sin filtrar por estado ni por condición: un aviso a
    medio cargar (unas filas en PROG y otras en INIC) es exactamente el caso
    peligroso. Devuelve {aviso: (fila, dirección, orden)} con el primer hallazgo.
    """
    encontrados: dict[str, tuple[int, str, str]] = {}
    for i, row in enumerate(data_rows):
        aviso_num = _primer_aviso(row[COL_B] if COL_B < len(row) else "")
        if not aviso_num or aviso_num in encontrados:
            continue
        orden = (row[COL_C].strip() if COL_C < len(row) else "")
        if not orden:
            continue
        direccion = (row[COL_A].strip() if COL_A < len(row) else "")
        encontrados[aviso_num] = (i + 2, direccion, orden)
    return encontrados


def msg_orden_ya_cargada(
    fila: int, direccion: str, aviso: str, orden: str, filas_pendientes: list[int]
) -> str:
    """Texto del salteo por orden ya cargada. Va al PDF de Guido (motivo operativo):
    lo destraba él o Ale marcando la col E, no es una falla nuestra."""
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): la col C ya tiene la "
        f"orden {orden} — se OMITE el caso completo (filas {filas_pendientes}) para no "
        "duplicar la orden en SAP. Revisar con Guido/Ale si corresponde marcar la col E."
    )


def msg_estado_vacio(fila: int, direccion: str, aviso: str, observaciones: str) -> str:
    """ESTADO vacío con texto en Observaciones (14/12/2026). Va al PDF de Guido.

    Desde que la condición es el desplegable ESTADO, una fila que sólo trae texto
    en Observaciones no se carga. Antes ese texto era la condición y, si no se
    entendía, se avisaba (`msg_condicion_no_reconocida`): sin esto, esos casos
    quedaban en silencio. Mismo formato y mismas precauciones que ese mensaje.
    """
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): la col ESTADO está "
        f"vacía y Observaciones dice \"{observaciones}\" — la fila se OMITE hasta que "
        f"se elija el ESTADO en el desplegable."
    )


def msg_condicion_no_reconocida(
    fila: int, direccion: str, aviso: str, condicion: str
) -> str:
    r"""Texto del salteo por condición desconocida. Va al PDF de Guido: la col O la
    escribe el inspector, así que la corrige él o Ale — no es una falla nuestra.

    Se redacta con el formato `Fila N (dato del caso): motivo` porque es el que
    `..\_alertas\incidencias.py` ya sabe convertir en una incidencia con el caso
    identificado. Y sin `aviso ` en minúscula seguido de palabra: `RE_AVISO_INVALIDO`
    lo leería como campo mal cargado y el caso dejaría de alertar por Telegram.
    """
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): la col ESTADO dice "
        f"\"{condicion}\", que no es ninguna de las condiciones que el flujo carga "
        f"(aceptado, cambiar prestacion y aceptado, segunda posición, tercera posición) "
        f"— la fila se OMITE. "
        f"Revisar con Guido/Ale cómo corresponde tratarla."
    )


# Altura de copa (col R) que SAP acepta en USR05, que es un campo de cantidad. Vacía
# también pasa: la orden se graba igual (fila 499, 25/11/2026).
RE_ALTURA_VALIDA = re.compile(r"^\d+([.,]\d+)?$")


def altura_valida(altura: str) -> bool:
    """¿SAP va a aceptar esta altura en la Ampliación?

    USR05 es numérico. Con texto (`?`, `bc`) el `.Text` entra y hasta se relee bien,
    pero al salir con F3 SAP no deja abandonar la Ampliación: el flujo pierde las
    pestañas de la orden, no la graba y aborta con "nº de orden vacío" — que se lee
    como falla técnica aunque la causa sea el dato. Pasó el 10/06/2026 (`bc`) y el
    24-25/11/2026 (`?`, CABRERA, JOSE A. 5650), dos corridas seguidas cada vez.
    """
    a = (altura or "").strip()
    return not a or bool(RE_ALTURA_VALIDA.match(a))


def msg_altura_invalida(
    fila: int, direccion: str, aviso: str, altura: str, filas_caso: list[int]
) -> str:
    r"""Texto del salteo por altura no numérica. Va al PDF de Guido: la col R la carga
    el inspector, así que la corrige él o Ale — no es una falla nuestra.

    Mismo formato `Fila N (dato del caso): motivo` que `msg_condicion_no_reconocida`,
    sin `aviso ` en minúscula seguido de palabra (`RE_AVISO_INVALIDO`) y sin ningún
    token de `PATRONES_TECNICOS`: lo fija `..\_alertas\test_canal_altura_invalida.py`.
    """
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): la col {letra(COL_R)} "
        f"(altura de copa) dice \"{altura}\", que no es un número, y SAP no graba la "
        f"orden con eso — se OMITE el caso completo (filas {filas_caso}). Hay que poner "
        f"la altura en metros en la col {letra(COL_R)}."
    )


def filtrar_altura_invalida(avisos: list[Aviso]) -> list[Aviso]:
    """Saca los avisos con alguna posición de altura no numérica, ANTES de tocar SAP.

    Se saltea el aviso entero, no sólo la fila: la orden lleva todas las posiciones
    del reclamo y una sola Ampliación trabada la deja sin grabar.
    """
    quedan = []
    for av in avisos:
        malas = [p for p in av.posiciones if not altura_valida(p.altura)]
        if not malas:
            quedan.append(av)
            continue
        filas_caso = sorted(p.row_index for p in av.posiciones)
        for p in malas:
            logger.warning(msg_altura_invalida(
                p.row_index, p.direccion, av.numero, p.altura, filas_caso))
    return quedan


def msg_posicion_huerfana(
    fila: int, direccion: str, aviso: str, orden: str, condicion: str
) -> str:
    """Texto de la posición que quedó afuera de una orden ya creada.

    NO se intenta cargarla: crear una orden nueva para el mismo reclamo la
    duplicaría, y agregarle la posición a la orden existente es `_completar_ordenes.py`,
    que no corre en la carga diaria. Va al PDF de Guido para que la completen.
    """
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): quedó sin cargar "
        f"(col O = \"{condicion}\") y la orden {orden} del mismo reclamo ya existe en "
        f"SAP — es una posición que le falta a esa orden, que se está liquidando por "
        f"menos trabajo del relevado. Hay que agregársela a la {orden} en IW32."
    )


def detectar_posiciones_huerfanas(
    data_rows: list[list[str]], filas_blancas: set[int] | None = None
) -> list[str]:
    """
    Filas sin cargar cuyo aviso YA tiene orden: posiciones que le faltan a esa orden.

    Existe porque estos casos son invisibles para todo lo demás. La fila principal
    ya pasó a PROG, así que el aviso no vuelve a entrar al lote y
    `filtrar_ya_cargados` nunca lo ve; y `_audit_incompletas.py` miraba sólo las
    filas en INIC, con lo cual las de col E vacía tampoco aparecían. El resultado
    era una orden liquidándose por menos árboles de los relevados, en silencio.

    `filas_blancas` (de `leer_filas_blancas`) es lo que separa una posición que
    falta de una que ya se resolvió: sin ese filtro esto daba **6 falsos positivos**
    el 25/08/2026 —filas en verde, con el trabajo hecho, que en el Sheet no tienen
    nº de orden. `None` = no se aplica el criterio (tests).

    Se pide además col C **y** col D vacías: una fila con ARME pero sin ARRE ya se
    cargó (quedó a medio escribir en el Drive), no es una posición faltante.

    Devuelve los mensajes ya redactados, en orden de fila.
    """
    ordenes: dict[str, tuple[int, str]] = {}
    for i, row in enumerate(data_rows):
        aviso_num = _primer_aviso(row[COL_B] if COL_B < len(row) else "")
        orden = (row[COL_C].strip() if COL_C < len(row) else "")
        if aviso_num and orden and aviso_num not in ordenes:
            ordenes[aviso_num] = (i + 2, orden)

    mensajes: list[str] = []
    for i, row in enumerate(data_rows):
        def col(idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""

        aviso_num = _primer_aviso(col(COL_B))
        if not aviso_num or aviso_num not in ordenes:
            continue
        if col(COL_C) or col(COL_D):
            continue
        if condicion_canonica(_normalizar(col(COL_O))) not in ESTADOS_VALIDOS:
            continue
        if filas_blancas is not None and (i + 2) not in filas_blancas:
            continue
        mensajes.append(msg_posicion_huerfana(
            i + 2, col(COL_A), aviso_num, ordenes[aviso_num][1], col(COL_O)))
    return mensajes


CONDICIONES_SUMA = ESTADOS_VALIDOS - CONDICIONES_PRIMERA


def msg_posicion_sin_reclamo(
    fila: int, direccion: str, aviso: str, fila_reclamo: int, condicion: str
) -> str:
    """Texto de la fila de 2ª/3ª posición que vino sin nº de reclamo en la col B.

    Con `aviso`, el identificador lleva la dirección y el nº del reclamo de la
    fila de arriba: es lo que Ale reconoce, y el nº de fila solo se corre si editan
    el Sheet. Sin `aviso` (la fila es de OTRA dirección que la de arriba), no se
    sugiere ningún reclamo. El texto evita "aviso " en minúscula seguido de una
    palabra (`RE_AVISO_INVALIDO`).
    """
    if not aviso:
        return (
            f"Fila {fila} ({direccion}): es \"{condicion}\" pero la col {letra(COL_B)} "
            f"(Aviso) está vacía y la fila de arriba es de otra dirección — no se sabe "
            f"a qué reclamo pertenece, así que no se carga. Hay que completarle el nº "
            f"de reclamo en la col {letra(COL_B)} (o, si ya no va, marcarla cancelada)."
        )
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): es \"{condicion}\" "
        f"pero la col {letra(COL_B)} (Aviso) está vacía — la IA junta las posiciones "
        f"por nº de reclamo, así que esta fila no se carga. Está justo debajo del "
        f"reclamo {aviso} (fila {fila_reclamo}): si es parte de ese reclamo, hay que "
        f"completarle el {aviso} en la col {letra(COL_B)}."
    )


def posiciones_sin_reclamo(
    data_rows: list[list[str]], filas_blancas: set[int] | None = None
) -> list[tuple[int, str, str, str, int, str]]:
    """
    Filas de 2ª/3ª posición sin nº de reclamo en la col B, debajo de un reclamo.

    Existe por HONDURAS 3846 y JUAN B. JUSTO 663 (16/12/2026): la fila de la 2ª
    posición vino con la col B vacía y la IA creó las dos órdenes con una sola
    posición, sin avisar — `_parsear_fila` descarta una fila sin aviso y
    `puntuales_sin_aviso` (fenómeno del Niño) sólo arma grupos que arrancan en
    una fila `Aceptado` SIN aviso. Lo avisó el cliente al día siguiente.

    Desde el 29/12/2026 (Jonathan) `completar_planilla.py` le copia el nº de arriba
    antes de cargar; lo que él no completa se avisa (`detectar_posiciones_sin_reclamo`)
    y no frena la orden del de arriba (Jonathan, 17/12/2026).

    Devuelve (fila, dirección propia, dirección de arriba, reclamo de arriba — "" si la
    dirección es otra —, fila de ese reclamo, ESTADO) de cada fila que:
      - dice 2ª/3ª posición en la col O, sin nada en B, C ni D;
      - sigue sin procesar (col E en INIC o vacía) y, si se pudo leer, en blanco;
      - tiene arriba —salteando otras 2ª/3ª sin reclamo— una fila CON reclamo.
    Si lo de arriba no tiene reclamo, es un bloque del Niño: lo mira
    `puntuales_sin_aviso`, que tiene sus propios avisos. Si la fila tiene una
    dirección distinta de la del reclamo de arriba, se avisa sin sugerirlo.
    """
    def col(row: list[str], idx: int) -> str:
        return row[idx].strip() if idx < len(row) else ""

    def es_suma_sin_reclamo(row: list[str]) -> bool:
        return (not _parsear_avisos_col_b(col(row, COL_B))
                and condicion_canonica(_normalizar(col(row, COL_O))) in CONDICIONES_SUMA)

    halladas = []
    for i, row in enumerate(data_rows):
        fila_n = i + 2
        if not es_suma_sin_reclamo(row):
            continue
        if col(row, COL_C) or col(row, COL_D):
            continue
        if col(row, COL_E) not in ESTADOS_SIN_PROCESAR:
            continue
        if filas_blancas is not None and fila_n not in filas_blancas:
            continue
        j = i - 1
        while j >= 0 and es_suma_sin_reclamo(data_rows[j]):
            j -= 1
        if j < 0:
            continue
        aviso = _primer_aviso(col(data_rows[j], COL_B))
        if not aviso:
            continue
        propia, de_arriba = col(row, COL_A), col(data_rows[j], COL_A)
        if propia and _direccion_base(propia) != _direccion_base(de_arriba):
            # Otra dirección: no es de ese reclamo (AGUADO 2871 debajo de
            # GASCON 1372, fila 32 al 17/12/2026). Se avisa sin sugerirlo.
            aviso = ""
        halladas.append((fila_n, propia, de_arriba, aviso, j + 2, col(row, COL_O)))
    return halladas


def detectar_posiciones_sin_reclamo(
    data_rows: list[list[str]], filas_blancas: set[int] | None = None
) -> list[str]:
    """Los mensajes para el PDF de Guido de `posiciones_sin_reclamo`."""
    return [msg_posicion_sin_reclamo(fila, propia or (de_arriba if aviso else ""),
                                     aviso, fila_reclamo, condicion)
            for fila, propia, de_arriba, aviso, fila_reclamo, condicion
            in posiciones_sin_reclamo(data_rows, filas_blancas)]


def _direccion_base(direccion: str) -> str:
    """Calle y altura, sin lo que va después del último número: `MALABIA 2222 LA1`
    y `MALABIA 2222 ex` son el mismo frente. Se toma el ÚLTIMO número para no
    cortar en `11 DE SEPTIEMBRE DE 1888 1061`."""
    tokens = _normalizar(direccion).split()
    numeros = [k for k, t in enumerate(tokens) if t.isdigit()]
    return " ".join(tokens[:numeros[-1] + 1]) if numeros else " ".join(tokens)


def filtrar_ya_cargados(avisos: list[Aviso], data_rows: list[list[str]]) -> list[Aviso]:
    """Saca los avisos que ya tienen orden en la col C. Frena, no avisa y sigue."""
    ya_cargados = _avisos_que_ya_tienen_orden(data_rows)
    quedan = []
    for av in avisos:
        if av.numero in ya_cargados:
            fila, direccion, orden = ya_cargados[av.numero]
            filas_pendientes = sorted(p.row_index for p in av.posiciones)
            logger.warning(msg_orden_ya_cargada(
                fila, direccion, av.numero, orden, filas_pendientes))
            continue
        quedan.append(av)
    return quedan


def _condicion_alertable(condicion: str) -> bool:
    """¿Vale la pena avisarle a Guido que esta condición no se pudo cargar?

    NO se avisa la col O vacía (137 filas al 25/08/2026: son reclamos que los
    inspectores todavía no relevaron, no hay nada que corregir) ni las denegadas
    o canceladas (las procesa `_cancelar_denegados.py`). Sin este recorte serían
    ~143 alertas por corrida y taparían las que sí importan.
    """
    return bool(condicion) and not es_condicion_no_se_carga(condicion)


def _parsear_fila(row: list[str], row_index: int) -> dict | None:
    """Los datos de una fila ya parseados, o None si no tiene nº de aviso."""
    def get_col(col_idx: int) -> str:
        return row[col_idx].strip() if col_idx < len(row) else ""

    # La col B puede traer 2 o 3 avisos en la misma celda. El primero es el
    # PRINCIPAL (entra a IW22 y agrupa las posiciones); los demás se vinculan
    # después en la pestaña Objetos de la orden (Guido 21/08/2026). Antes se
    # usaba la celda entera como nº de aviso y SAP rechazaba el QMNUM.
    avisos_celda = _parsear_avisos_col_b(get_col(COL_B))
    if not avisos_celda:
        return None
    condicion_raw = get_col(COL_O)
    return {
        "observaciones": get_col(COL_P),
        "row_index": row_index,
        "aviso": avisos_celda[0],
        "secundarios": avisos_celda[1:],
        "estado": get_col(COL_E),
        "condicion_raw": condicion_raw,
        "condicion": condicion_canonica(_normalizar(condicion_raw)),
        "direccion": get_col(COL_A),
        "especie": get_col(COL_Q),
        "altura": get_col(COL_R),
        "clave_poda": get_col(COL_U),
        "clave_retiro": get_col(COL_V),
        "mes_liquidacion": get_col(COL_T),
        "orden": get_col(COL_C),
        "arme": get_col(COL_D),
    }


def completar_claves(condicion: str, u: str, v: str,
                     completar_primera: bool = False) -> tuple[str, str, list[str]]:
    """(U, V, columnas que siguen vacías). Lo vacío frena el caso.

    `condicion` es la canónica (`condicion_canonica`). Puntuales no completa nada
    (Alexis, 18/12/2026). `completar_primera=True` es la regla anterior (Guido,
    26/11/2026: la U de la 1ª posición se completa con AR-PP01) y la pide sólo
    `puntuales_sin_aviso_client`. Lo usan `main.py` (vía `agrupar_pendientes`) y
    `_completar_ordenes.py`, para que no puedan volver a divergir.
    """
    u, v = (u or "").strip(), (v or "").strip()
    if completar_primera and not u and condicion == CONDICION_PRIMERA_POSICION:
        u = DEFAULT_U
    return u, v, [col for col, val in (("U", u), ("V", v)) if not val]


def msg_claves_faltantes(
    fila: int, direccion: str, aviso: str, condicion: str, faltan: list[str],
    filas_caso: list[int],
) -> str:
    r"""Texto del salteo por clave U/V vacía. Va al PDF de Guido: las claves las
    carga Ale y la IA no las completa por su cuenta.

    Mismo formato y mismas precauciones que `msg_altura_invalida`; lo fija
    `..\_alertas\test_canal_claves_faltantes.py`.
    """
    # `faltan` trae los nombres históricos U/V (`completar_claves`): al mensaje va
    # la letra real (desde el 14/12/2026 son la V y la W).
    real = {"U": letra(COL_U), "V": letra(COL_V)}
    cols = " y ".join(f"col {real.get(c, c)}" for c in faltan)
    varias = len(faltan) > 1
    que = "las claves" if varias else "la clave"
    vacia = "están vacías" if varias else "está vacía"
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): {que} de la {cols} "
        f"{vacia} ({condicion or 'sin condición'}) — se OMITE el caso completo "
        f"(filas {filas_caso}) hasta que se cargue. Hay que completar {que} en el Drive."
    )


def filtrar_claves_faltantes(avisos: list[Aviso]) -> list[Aviso]:
    """Saca los avisos con alguna posición sin U o sin V, ANTES de tocar SAP.

    El aviso entero: la orden lleva todas las posiciones del reclamo, y cargarla
    sin una dejaría una posición faltante que después hay que agregar a mano.
    """
    quedan = []
    for av in avisos:
        malas = [p for p in av.posiciones if not p.clave_poda or not p.clave_retiro]
        if not malas:
            quedan.append(av)
            continue
        filas_caso = sorted(p.row_index for p in av.posiciones)
        for p in malas:
            faltan = [c for c, val in (("U", p.clave_poda), ("V", p.clave_retiro)) if not val]
            logger.warning(msg_claves_faltantes(
                p.row_index, p.direccion, av.numero, p.condicion, faltan, filas_caso))
    return quedan


def _construir_posicion(f: dict) -> Posicion:
    """Posicion con las claves tal cual están en el Sheet: si falta alguna, el caso
    lo frena `filtrar_claves_faltantes`."""
    return Posicion(
        row_index=f["row_index"],
        aviso=f["aviso"],
        direccion=f["direccion"],
        especie=f["especie"],
        altura=f["altura"],
        clave_poda=f["clave_poda"],
        clave_retiro=f["clave_retiro"],
        condicion=f["condicion_raw"],
        estado=f["estado"],
        mes_liquidacion=f.get("mes_liquidacion", ""),
    )


def agrupar_pendientes(
    data_rows: list[list[str]], filas_blancas: set[int] | None = None
) -> list[Aviso]:
    """
    Agrupa las filas sin procesar en avisos, en DOS pasadas.

    1ª pasada — las filas en `INIC` con condición válida. Son las que hacen que un
       aviso entre al lote, igual que siempre. Y desde el 21/12/2026 (Alexis: *"el
       estado sap al figurar un reclamo que se descarga desde el sap SIEMPRE VA A
       ESTAR EN INIC, por ende no deberia ser condicion necesaria"*) también la fila
       con la **col E vacía** que es 1ª posición (`aceptado` / `cambiar prestacion y
       aceptado`), en **fondo blanco**, sin ARRE ni ARME en NINGUNA fila del reclamo.
       MAURE 2258 y otros tres esperaron del 16 al 21/12 por la E vacía.
    2ª pasada — las filas con la **col E vacía**, condición válida y **fondo blanco**,
       pero SÓLO si su aviso ya entró en la 1ª pasada. Son las posiciones 2ª/3ª del
       mismo reclamo: Ale marca INIC nomás en la fila principal. Pidiendo `INIC`
       literal la orden nacía con una sola posición.

    El **fondo blanco** es la regla que dio Guido el 25/08/2026 y es la que manda:
    una fila de 2ª posición en verde/naranja/azul ya se resolvió, aunque en el Sheet
    no tenga nº de orden. `filas_blancas=None` no aplica el criterio (tests); si el
    color no se pudo leer, quien llama pasa `set()` y la 2ª pasada no suma nada —
    ante la duda, mejor una orden incompleta con alerta que una posición de más.

    El orden importa dos veces: una 2ª/3ª posición con col E vacía nunca puede abrir
    un aviso por su cuenta (si no, una fila a medio llenar dispararía una orden), y las
    posiciones quedan ordenadas por nº de fila, que es el orden en que Guido las
    espera en la pestaña Oper.

    Sin separar de `leer_avisos_pendientes` para poder testearla sin tocar el Drive.
    """
    filas = [f for f in (_parsear_fila(r, i + 2) for i, r in enumerate(data_rows)) if f]
    avisos: dict[str, Aviso] = {}

    def sumar(f: dict) -> None:
        av = avisos.setdefault(f["aviso"], Aviso(numero=f["aviso"]))
        av.posiciones.append(_construir_posicion(f))
        # Varias filas pueden compartir el aviso principal: los secundarios se
        # acumulan sin repetir, porque se vinculan UNA vez a la orden del aviso.
        for extra in f["secundarios"]:
            if extra not in av.avisos_secundarios:
                av.avisos_secundarios.append(extra)
                logger.info(
                    f"Fila {f['row_index']} ({f['direccion'] or 'sin direccion'}, aviso "
                    f"{f['aviso']}): la col B trae además el aviso {extra} — se va a "
                    f"vincular en la pestaña Objetos de la orden"
                )

    # Reclamos con ARRE o ARME en alguna fila: una E vacía no los abre (lo que les
    # falta lo informa `detectar_posiciones_huerfanas`; abrirlos duplicaría la orden).
    con_orden = {f["aviso"] for f in filas if f["orden"] or f["arme"]}

    def abre_con_e_vacia(f: dict) -> bool:
        if f["estado"] != ESTADO_ACOMPANA or f["aviso"] in con_orden:
            return False
        if f["condicion"] not in CONDICIONES_PRIMERA:
            return False
        return filas_blancas is None or f["row_index"] in filas_blancas

    # 1ª pasada: las filas en INIC, y la 1ª posición con la E vacía (21/12/2026).
    sumadas: set[int] = set()
    for f in filas:
        if abre_con_e_vacia(f):
            logger.info(
                f"Fila {f['row_index']} ({f['direccion'] or 'sin direccion'} / {f['aviso']}): "
                f"col E vacía y col O = '{f['condicion_raw']}', en blanco y sin orden — "
                f"se carga igual que si dijera INIC")
            sumar(f)
            sumadas.add(f["row_index"])
            continue
        if f["estado"] != ESTADO_INIC:
            continue
        if f["condicion"] not in ESTADOS_VALIDOS:
            if _condicion_alertable(f["condicion"]):
                logger.warning(msg_condicion_no_reconocida(
                    f["row_index"], f["direccion"], f["aviso"], f["condicion_raw"]))
            elif (not f["condicion"] and f.get("observaciones")
                  and MARCA_CAMBIO_PRESTACION not in _normalizar(f["observaciones"])
                  and _condicion_alertable(_normalizar(f["observaciones"]))):
                logger.warning(msg_estado_vacio(
                    f["row_index"], f["direccion"], f["aviso"], f["observaciones"]))
            else:
                logger.debug(
                    f"Fila {f['row_index']}: aviso {f['aviso']} omitido "
                    f"(condición '{f['condicion_raw']}')")
            continue
        sumar(f)

    # 2ª pasada: las posiciones que acompañan (col E vacía) a un aviso ya abierto.
    for f in filas:
        if f["estado"] != ESTADO_ACOMPANA or f["aviso"] not in avisos:
            continue
        if f["row_index"] in sumadas:
            continue
        if f["condicion"] not in ESTADOS_VALIDOS:
            continue
        if filas_blancas is not None and f["row_index"] not in filas_blancas:
            logger.info(
                f"Fila {f['row_index']} ({f['direccion'] or 'sin direccion'} / "
                f"{f['aviso']}): col O = '{f['condicion_raw']}' pero la fila NO está en "
                f"blanco — ya se resolvió, no se suma")
            continue
        logger.info(
            f"Fila {f['row_index']} ({f['direccion'] or 'sin direccion'} / {f['aviso']}): "
            f"col E vacía y col O = '{f['condicion_raw']}' — se suma como posición del "
            f"mismo reclamo, que ya tiene otra fila en INIC"
        )
        sumar(f)

    # Ordenar por nº de fila: la 2ª pasada las agregó al final de cada aviso.
    for av in avisos.values():
        av.posiciones.sort(key=lambda p: p.row_index)
    return list(avisos.values())


# ------------------------------------------------- puntuales aceptados (14/12)
#
# Guido, 14/12/2026: el puntual que entra a SAP con aviso y con mes de
# liquidación en la col T se acepta en el mismo paso en que se crea la orden.
# Jonathan, 14/12/2026: es un flujo PROPIO (`main_puntuales_aceptados.py`), y
# cuenta el mes en curso, el anterior o el siguiente (Alexis, 29/12/2026).
#
# El reparto entre ese flujo y `main.py` vive en UNA sola función, que usan los
# dos: así una fila no la pueden tomar ambos ni quedar sin que la tome ninguno.

def _mes_normalizado(texto: str) -> str:
    return _normalizar(texto)


def _primero_del_mes_siguiente(hoy=None):
    from datetime import date
    hoy = hoy or date.today()
    return date(hoy.year + hoy.month // 12, hoy.month % 12 + 1, 1)


def meses_de_aceptacion(hoy=None) -> list[str]:
    """[anterior, en curso, siguiente]: los meses de liquidación con los que un puntual
    con aviso se acepta (Alexis, 29/12/2026: a fin de mes ya cargan el siguiente).
    Sólo puntuales aceptados: sin aviso sigue con `meses_a_cargar`."""
    from puntuales_sin_aviso_client import meses_a_cargar, MESES_ES
    return meses_a_cargar(hoy) + [MESES_ES[_primero_del_mes_siguiente(hoy).month]]


def periodo_de_aceptacion(mes: str, hoy=None) -> tuple[str, str, str]:
    """`periodo_de`, con el mes siguiente bien fechado: en diciembre, 'Enero' es el del
    año que viene (`periodo_de` lo toma como el enero que ya pasó)."""
    from puntuales_sin_aviso_client import periodo_de
    if _mes_normalizado(mes) == meses_de_aceptacion(hoy)[-1]:
        return periodo_de(mes, _primero_del_mes_siguiente(hoy))
    return periodo_de(mes, hoy)


def clasificar_aceptacion(aviso: Aviso, hoy=None) -> tuple[bool, str]:
    """(se acepta, detalle si la col T es inconsistente — "" si no lo es).

    Se acepta si TODAS las posiciones traen en la col T el mismo mes y es el mes
    en curso, el anterior o el siguiente (`meses_de_aceptacion`). Si ninguna trae mes, no se acepta y no hay nada que
    avisar (es lo normal hasta que Ale lo completa). Si unas sí y otras no, o
    traen meses distintos, o algo que no es un mes, no se acepta y se devuelve
    el detalle para avisarlo: no se adivina cuál vale.
    """
    # Import diferido: puntuales_sin_aviso_client importa este módulo.
    from puntuales_sin_aviso_client import MESES_ES

    meses = [_mes_normalizado(p.mes_liquidacion) for p in aviso.posiciones]
    if not any(meses):
        return False, ""
    distintos = sorted(set(meses))
    if len(distintos) == 1 and distintos[0] in meses_de_aceptacion(hoy):
        return True, ""
    if len(distintos) == 1 and distintos[0] in MESES_ES[1:]:
        # Un mes de liquidación lejano (ni en curso, ni anterior, ni siguiente): la orden
        # se crea como siempre, en PROG. No es un dato mal cargado.
        return False, ""
    detalle = ", ".join(
        f"fila {p.row_index} = '{p.mes_liquidacion or 'vacía'}'" for p in aviso.posiciones)
    return False, detalle


def aviso_se_acepta(aviso: Aviso, hoy=None) -> bool:
    """¿Lo carga puntuales aceptados (True) o puntuales (`main.py`, False)?"""
    return clasificar_aceptacion(aviso, hoy)[0]


def msg_mes_liquidacion_inconsistente(aviso: Aviso, detalle: str) -> str:
    """Va al PDF de Guido: el mes lo carga Ale, y el robot no elige cuál vale."""
    p = aviso.posiciones[0]
    return (
        f"Fila {p.row_index} ({p.direccion or 'sin direccion'} / {aviso.numero}): el mes "
        f"de liquidación de la col {letra(COL_T)} no es el mismo en todas las filas del reclamo "
        f"({detalle}) — la orden se carga sin aceptar (queda en PROG). Para que salga "
        f"aceptada, poner el mismo mes en todas sus filas antes de la carga."
    )


def col_t_es_mes_de_liquidacion(all_rows: list[list[str]]) -> bool:
    """¿La col T sigue siendo 'MES DE LIQUIDACION' (fila 2)? Si la movieron, el
    reparto no se hace: todo va a `main.py` como siempre, y puntuales aceptados
    frena con alerta de estructura."""
    if len(all_rows) < FILA_HEADER:
        return False
    fila = all_rows[FILA_HEADER - 1]
    titulo = fila[COL_T] if COL_T < len(fila) else ""
    return _normalizar(titulo) == _normalizar(HEADER_COL_T)


def repartir_aceptados(avisos: list[Aviso], aceptados: bool, col_t_ok: bool,
                       hoy=None, avisar: bool = False) -> list[Aviso]:
    """Los avisos que le tocan a cada flujo.

    `aceptados=True` -> los de puntuales aceptados; `False` -> los de `main.py`.
    Con la col T fuera de lugar (`col_t_ok=False`) todo es de `main.py`.
    `avisar`: loguea las col T inconsistentes (sólo `main.py`, para que el aviso
    salga una vez y por el log de puntuales).
    """
    if not col_t_ok:
        return [] if aceptados else list(avisos)
    quedan = []
    for av in avisos:
        se_acepta, detalle = clasificar_aceptacion(av, hoy)
        if detalle and avisar:
            logger.warning(msg_mes_liquidacion_inconsistente(av, detalle))
        if se_acepta == aceptados:
            quedan.append(av)
    return quedan


# Logger propio para lo que SÓLO avisa puntuales aceptados: su main silencia
# `drive_client` (para no duplicar lo que ya dejó `main.py`), y un hijo con nivel
# explícito no hereda ese silencio.
logger_aceptados = logging.getLogger("drive_client.aceptados")
logger_aceptados.setLevel(logging.INFO)


def hermanas_sin_listo(aviso: Aviso, data_rows: list[list[str]],
                       filas_blancas: set[int] | None = None) -> list[int]:
    """Filas del MISMO reclamo, sin orden, que todavía no se pueden cargar.

    Por qué (14/12/2026, primera corrida): COSTA 3055, CASTILLA 2971 y MARCHI 227
    salieron aceptados con 1 posición, porque a las 13:11 sus filas de 2ª/3ª
    posición todavía no tenían el ESTADO elegido; a las 13:28 ya estaban. En
    `main.py` eso lo arregla `_completar_ordenes` (la orden queda en EJEC), pero
    una orden ACEP ya no admite posiciones: el caso tiene que esperar.

    Cuentan las filas con el mismo aviso principal, col C y D vacías, que no
    están en el lote y que siguen sin procesar con el mismo criterio de
    `agrupar_pendientes` (INIC, o col E vacía con fondo blanco). Las
    denegadas/canceladas no frenan: esas posiciones no se cargan nunca.
    """
    en_lote = {p.row_index for p in aviso.posiciones}
    faltan = []
    for i, row in enumerate(data_rows):
        fila_n = i + 2
        def col(idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""
        if fila_n in en_lote or _primer_aviso(col(COL_B)) != aviso.numero:
            continue
        if col(COL_C) or col(COL_D):
            continue
        estado = col(COL_E)
        if estado not in ESTADOS_SIN_PROCESAR:
            continue
        if (estado == ESTADO_ACOMPANA and filas_blancas is not None
                and fila_n not in filas_blancas):
            continue
        if es_condicion_no_se_carga(_normalizar(col(COL_O))):
            continue
        faltan.append(fila_n)
    return faltan


def msg_hermanas_sin_listo(aviso: Aviso, faltan: list[int]) -> str:
    """Va al PDF de Guido si el caso no se destraba solo: el ESTADO lo elige Ale."""
    p = aviso.posiciones[0]
    filas = f"la fila {faltan[0]}" if len(faltan) == 1 else f"las filas {faltan}"
    return (
        f"Fila {p.row_index} ({p.direccion or 'sin direccion'} / {aviso.numero}): el reclamo "
        f"tiene además {filas} sin cargar y todavía sin un ESTADO que se cargue — como la "
        f"orden se crea ya aceptada y después no se le pueden sumar posiciones, el caso "
        f"ESPERA hasta que se elija el ESTADO de esas filas (o se marquen canceladas)."
    )


def filtrar_hermanas_sin_listo(avisos: list[Aviso], data_rows: list[list[str]],
                               filas_blancas: set[int] | None = None) -> list[Aviso]:
    """Saca (y avisa) los avisos con alguna fila hermana sin terminar. Sólo
    puntuales aceptados: ver `hermanas_sin_listo`."""
    quedan = []
    for av in avisos:
        faltan = hermanas_sin_listo(av, data_rows, filas_blancas)
        if faltan:
            logger_aceptados.warning(msg_hermanas_sin_listo(av, faltan))
            continue
        quedan.append(av)
    return quedan


def leer_avisos_pendientes(dry_run: bool = False,
                           aceptados: Optional[bool] = None) -> list[Aviso]:
    """
    Lee la planilla y devuelve una lista de Aviso con sus posiciones,
    filtrando las filas sin procesar con condición válida (ver `agrupar_pendientes`).

    `aceptados`: None = todos (como siempre); False = sólo los que carga `main.py`
    (sin mes de liquidación aceptable); True = sólo los de puntuales aceptados.
    Ver `aviso_se_acepta`.
    """
    sheet = _get_sheet()
    all_rows = sheet.get_all_values()

    # Detectar fila de encabezado: buscar la primera fila donde col E tenga 'Estado' o similar,
    # o simplemente saltar la primera fila si tiene encabezados.
    # Por seguridad, empezamos desde fila 2 (índice 1).
    data_rows = all_rows[1:]  # skip header

    # El color de fondo es lo que distingue una fila pendiente de una ya resuelta
    # (regla de Guido, 25/08/2026). Si no se pudo leer, `set()`: la 2ª pasada no
    # suma nada y las huérfanas no se informan, pero la carga normal sigue igual.
    blancas = leer_filas_blancas(sheet, len(all_rows))
    if blancas is None:
        blancas = set()

    avisos = agrupar_pendientes(data_rows, blancas)

    # Guarda anti-duplicado: un aviso que ya tiene orden NO se vuelve a cargar,
    # aunque su col E siga en INIC.
    result = filtrar_ya_cargados(avisos, data_rows)

    # Altura no numérica: SAP traba la Ampliación y la orden no se graba. Al PDF
    # de Guido en vez de un intento fallido por corrida.
    result = filtrar_altura_invalida(result)

    # Clave U/V vacía: no se inventa, el caso espera (Alexis, 18/12/2026).
    result = filtrar_claves_faltantes(result)

    # Posiciones que le faltan a una orden ya creada: no las carga nadie y son
    # invisibles para el resto del flujo. Se informan para que las completen.
    for mensaje in detectar_posiciones_huerfanas(data_rows, blancas):
        logger.warning(mensaje)

    # 2ª/3ª posición sin nº de reclamo en la col B: no la ve ningún flujo
    # (Honduras 3846 y Juan B. Justo 663, 16/12/2026). Al PDF de Guido.
    for mensaje in detectar_posiciones_sin_reclamo(data_rows, blancas):
        logger.warning(mensaje)

    # Reparto con puntuales aceptados (14/12/2026). Lo de arriba (huérfanas,
    # altura, claves) ya se avisó: puntuales aceptados no lo repite.
    if aceptados is not None:
        col_t_ok = col_t_es_mes_de_liquidacion(all_rows)
        if not col_t_ok and aceptados:
            logger.error(
                f"La col T de PUNTUALES no dice '{HEADER_COL_T}' — puntuales aceptados no "
                f"carga nada hasta que se revise la estructura del Sheet")
        result = repartir_aceptados(result, aceptados, col_t_ok,
                                    avisar=(aceptados is False))
        if aceptados:
            # Lo que se frena acá no lo toma tampoco `main.py` (el reparto ya se lo
            # asignó a aceptados): espera completo a la corrida siguiente.
            result = filtrar_hermanas_sin_listo(result, data_rows, blancas)
        cuales = "a aceptar al crear" if aceptados else "a cargar sin aceptar"
        logger.info(f"De esos, {cuales}: {len(result)}")

    logger.info(f"Avisos pendientes encontrados: {len(result)}")
    if dry_run:
        for av in result:
            logger.info(f"  Aviso {av.numero}: {len(av.posiciones)} posición/es")
            for p in av.posiciones:
                logger.info(f"    fila {p.row_index} | especie={p.especie} | altura={p.altura} | U={p.clave_poda} | V={p.clave_retiro}")
    return result


def escribir_resultados(
    sheet: Optional[gspread.Worksheet],
    posiciones: list[Posicion],
    numero_orden: str,
    numero_arme: str,
    dry_run: bool = False,
    estado: str = "PROG",
) -> None:
    """
    Actualiza col C (orden), col D (ARME) y col E (`estado`) para todas las posiciones
    del aviso. `PROG` en puntuales; `REOK` en puntuales aceptados, sólo con el ARME
    releído en ACEP.
    """
    if dry_run:
        for p in posiciones:
            logger.info(f"[DRY-RUN] fila {p.row_index}: C={numero_orden} | D={numero_arme} | E={estado}")
        return

    if not posiciones:
        return

    if sheet is None:
        sheet = _get_sheet()

    # Defensa contra desfase de filas: releer el Sheet y verificar/reubicar antes
    # de escribir (ver localizar_filas_para_escribir).
    all_rows = sheet.get_all_values()
    filas, ok = localizar_filas_para_escribir(all_rows, posiciones)
    if not ok:
        raise RuntimeError(
            f"Aviso {posiciones[0].aviso}: la orden {numero_orden} (+ARME {numero_arme}) "
            f"se creó en SAP pero NO se pudo ubicar la fila en el Sheet sin riesgo de "
            f"corromper filas vecinas. Cargar a mano: C={numero_orden} D={numero_arme} E={estado}."
        )

    updates = []
    bold_ranges = []
    for row in filas:
        updates.append({"range": f"C{row}", "values": [[numero_orden]]})
        updates.append({"range": f"D{row}", "values": [[numero_arme]]})
        updates.append({"range": f"E{row}", "values": [[estado]]})
        bold_ranges.append(f"C{row}:D{row}")

    sheet.batch_update(updates)

    # Aplicar negrita en cols C y D para que los números destaquen
    fmt_bold = {"textFormat": {"bold": True}}
    for rng in bold_ranges:
        sheet.format(rng, fmt_bold)

    logger.info(f"Drive actualizado: orden={numero_orden} ARME={numero_arme} E={estado} en fila(s) {filas}")


def get_sheet_instance() -> gspread.Worksheet:
    return _get_sheet()
