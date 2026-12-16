"""
extracciones_drive.py — Arbolado Extracciones

Lee la planilla `Seguimiento Arbolado 2026`, solapa `EXTRACCIONES`, filtra las
filas a procesar y devuelve estructuras simples para que `main_extracciones.py`
arme las órdenes en SAP.

Filtro (Guido 10/06/2026):
  - col Z contiene el nombre del mes en curso (`junio`, `julio`, …)
  - col E (estado) ∈ {INIC, PROG}
  - col L NO contiene `denegado` ni `cancelado` (se aceptan vacío y `SOS`)
  - cols mínimas no vacías: N (especie), O (DAP), P (altura), Q (criticidad),
    AF (clave modelo de Oper). Si falta alguna, se saltea con motivo.
  - el nº de aviso de col B normalmente está cargado — si no, se cae al camino
    IW31 (raro, según Guido).

Cols `denegado` / `cancelado` se manejan en script aparte (clonar
`_cancelar_denegados.py`).
"""

import os
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Índices de columna (base 0). Mantener alineado con docs/flujo-extracciones.md
# ---------------------------------------------------------------------------
COL_A  = 0    # Dirección (sólo se usa en el camino sin aviso, raro)
COL_B  = 1    # Nº de aviso
COL_C  = 2    # ARRE (se escribe al terminar)
COL_D  = 3    # ARME (se escribe al terminar)
COL_E  = 4    # Estado: INIC / PROG → OPER
COL_L  = 11   # Marca 'denegado/cancelado/SOS/vacío'
COL_N  = 13   # Especie
COL_O  = 14   # DAP (cm)  — OJO: invertido vs corte-raíz
COL_P  = 15   # Altura (m) — OJO: invertido vs corte-raíz
COL_Q  = 16   # Criticidad (texto)
COL_Z  = 25   # "mes planificada" + nombre del mes
COL_AF = 31   # Clave modelo de Oper (única fila)

# Verificacion de estructura (SOLO cuando una corrida da 0 pendientes). Headers
# en fila 2. Si estas columnas clave no estan, el "0 pendientes" no es confiable.
FILA_HEADER = 2
HEADERS_ESPERADOS = {
    COL_B:  "Aviso",
    COL_E:  "Estado SAP",
    COL_L:  "Observaciones",
    COL_Z:  "Mes planificada",
    COL_AF: "Clave modelo ext",
}


def verificar_estructura(sheet) -> list[str]:
    """Devuelve discrepancias de headers ([] = estructura OK). Ver _estructura."""
    import _estructura
    return _estructura.verificar_headers(sheet, HEADERS_ESPERADOS, FILA_HEADER)

ESTADOS_VALIDOS = {"INIC", "PROG"}

# Valores de col L que excluyen la fila del flujo de carga (van por cancelación).
MARCAS_EXCLUIR_L = {"denegado", "cancelado"}

# Mapeo de criticidad: el Drive puede traer `muy X` y SAP sólo acepta `X`.
# Quitamos prefijo `muy ` y devolvemos uno de los valores conocidos.
CRITICIDAD_VALIDA = {"bajo", "medio", "alto", "extremo"}

MESES_ES = [
    "",
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


@dataclass
class FilaExtracciones:
    """Una fila del Drive lista para convertirse en una orden ARRE de extracciones."""
    row_index: int
    direccion: str            # col A (puede estar vacío si hay aviso)
    aviso: str                # col B — aviso PRINCIPAL (por el que se entra a IW22)
    especie: str              # col N
    dap: str                  # col O — Ampliación USR04
    altura: str               # col P — Ampliación USR05
    criticidad_raw: str       # col Q crudo (para logging)
    criticidad: str           # col Q normalizado (bajo/medio/alto/extremo)
    clave_modelo: str         # col AF — clave única de Oper
    estado: str               # col E
    col_z: str                # col Z (para logging)
    # Col B puede traer 2 o 3 avisos (Guido 21/08/2026): el primero es el
    # principal —el que se lleva a VERI y desde el que se crea la orden— y el
    # resto se VINCULAN pegándolos en la pestaña Objetos de la orden ya creada.
    avisos_secundarios: list[str] = field(default_factory=list)


def _normalizar(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def _mes_actual_nombre() -> str:
    return MESES_ES[date.today().month]


def _es_mes_planificada_actual(col_z_valor: str) -> bool:
    norm = _normalizar(col_z_valor)
    if not norm:
        return False
    return _mes_actual_nombre() in norm


# Cuántos meses hacia atrás cuenta una planificación como VENCIDA (los
# posteriores al actual son planificación a futuro y no se avisan). Mismo
# criterio que `..\corte-raiz\drive_client.py`, de donde es gemelo este archivo.
MESES_VENCIDOS = 6


def mes_vencido(col_z_valor: str) -> str:
    """El mes de la celda si es uno de los MESES_VENCIDOS anteriores al actual
    ('' si no). El actual sale de `_mes_actual_nombre`, como el filtro."""
    norm = _normalizar(col_z_valor)
    if not norm:
        return ""
    actual = MESES_ES.index(_mes_actual_nombre())
    for k in range(1, MESES_VENCIDOS + 1):
        mes = MESES_ES[(actual - k - 1) % 12 + 1]
        if mes in norm:
            return mes
    return ""


def msg_mes_vencido(row_index: int, direccion: str, aviso: str, mes: str, estado: str) -> str:
    """Renglón del PDF de Guido: planificada para un mes que ya pasó y nunca cargada.
    Antes se descartaba callada (`fuera_de_mes`) y quedaba afuera para siempre.
    Jonathan, 16/12/2026: lo que no se carga por un dato va siempre al PDF."""
    return (f"{_ref_fila(row_index, direccion, aviso)}: estaba planificada para {mes} y "
            f"nunca se cargó (Estado SAP '{estado}') — el robot sólo carga las del mes en "
            f"curso. Si todavía va, poner {_mes_actual_nombre()} en 'Mes planificada'; si "
            f"ya no va, marcarla denegada o cancelada")


def _normalizar_criticidad(col_q: str) -> str:
    """
    Quita prefijo `muy ` (case-insensitive, con/sin acento) y devuelve uno de
    {bajo, medio, alto, extremo} o "" si no se reconoce.
    """
    norm = _normalizar(col_q)
    if not norm:
        return ""
    # Quitar prefijo "muy "
    if norm.startswith("muy "):
        norm = norm[4:].strip()
    return norm if norm in CRITICIDAD_VALIDA else ""


_PATRON_AVISO = re.compile(r"S\d{6,}/\d{2,}", re.IGNORECASE)


def _parsear_avisos_col_b(texto: str) -> list[str]:
    """
    TODOS los avisos de la col B, en el orden en que aparecen.

    Una celda puede traer dos (a veces tres) avisos separados por espacio o por
    salto de línea — el caso real de la fila 63 los trae con '
'. Hasta el
    21/08/2026 esas filas se salteaban; desde que Guido explicó cómo se vinculan,
    se procesan: el primero es el principal y el resto van a la pestaña Objetos.
    """
    if not texto:
        return []
    matches = _PATRON_AVISO.findall(texto)
    if matches:
        # Sin duplicados, conservando el orden: la misma celda a veces repite un
        # aviso y pegarlo dos veces en Objetos crearía una fila duplicada.
        vistos, unicos = set(), []
        for m in matches:
            m = m.upper()
            if m not in vistos:
                vistos.add(m)
                unicos.append(m)
        return unicos
    crudo = texto.strip()
    return [crudo] if crudo else []


def _parsear_aviso_col_b(texto: str) -> tuple[str, int]:
    if not texto:
        return ("", 0)
    matches = _PATRON_AVISO.findall(texto)
    if matches:
        return (matches[0].upper(), len(matches))
    crudo = texto.strip()
    return (crudo, 1) if crudo else ("", 0)


def _ref_fila(row_index: int, direccion: str, aviso: str) -> str:
    """
    Cómo se nombra una fila en los WARNING que terminan en el PDF de Guido.

    El número de fila solo NO sirve: al Sheet le insertan y le reordenan filas,
    así que para cuando Ale abre el informe apunta a otra cosa. Caso real: el
    07/08/2026 a las 10:00 la fila 75 era LAFINUR 3291 / S00863443/26, y a las
    13:00 del mismo día ya estaba vacía (se ve comparando dos backups
    operativos consecutivos — sesión 43).

    La dirección va primero porque es la que siempre está: el camino IW31 no
    lleva aviso (`sap_extracciones.py:700`) y en el Sheet hay filas elegibles
    sin col B. El nº de fila se conserva para ubicarla el mismo día.
    """
    partes = [p for p in (direccion.strip(), f"aviso {aviso}" if aviso else "") if p]
    detalle = ", ".join(partes) if partes else "sin dirección ni aviso"
    return f"Fila {row_index} ({detalle})"


def _get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "Seguimiento Arbolado 2026")
    sheet_name = os.getenv("SHEET_NAME_EXTRACCIONES", "EXTRACCIONES")
    client = gspread.service_account(filename=creds_file)
    return client.open(spreadsheet_name).worksheet(sheet_name)


def get_sheet_instance() -> gspread.Worksheet:
    return _get_sheet()


def leer_filas_pendientes(dry_run: bool = False) -> list[FilaExtracciones]:
    """
    Devuelve las filas elegibles para procesar este mes en EXTRACCIONES.
    """
    sheet = _get_sheet()
    all_rows = sheet.get_all_values()
    data_rows = all_rows[1:]  # encabezado fila 1

    resultado: list[FilaExtracciones] = []
    salteadas = {
        "fuera_de_mes": 0,
        "estado_no_valido": 0,
        "marca_excluida_L": 0,
        "sin_clave_modelo": 0,
        "criticidad_no_reconocida": 0,
        "sin_datos_arbol": 0,
    }

    mes_curr = _mes_actual_nombre()
    logger.info(f"Filtrando EXTRACCIONES planificadas para {mes_curr}")

    for i, row in enumerate(data_rows):
        row_index = i + 2

        def get(col_idx: int) -> str:
            return row[col_idx].strip() if col_idx < len(row) else ""

        col_z_val = get(COL_Z)
        estado = get(COL_E)
        direccion = get(COL_A)
        aviso_crudo = get(COL_B)
        todos_los_avisos = _parsear_avisos_col_b(aviso_crudo)
        aviso = todos_los_avisos[0] if todos_los_avisos else ""
        marca_l = _normalizar(get(COL_L))
        especie = get(COL_N)
        dap = get(COL_O)
        altura = get(COL_P)
        criticidad_raw = get(COL_Q)
        criticidad = _normalizar_criticidad(criticidad_raw)
        clave_modelo = get(COL_AF).upper()

        # 1. mes planificada actual
        if not _es_mes_planificada_actual(col_z_val):
            salteadas["fuera_de_mes"] += 1
            vencido = mes_vencido(col_z_val)
            if (vencido and estado in ESTADOS_VALIDOS and (direccion or aviso)
                    and not any(marca in marca_l for marca in MARCAS_EXCLUIR_L)):
                logger.warning(msg_mes_vencido(row_index, direccion, aviso, vencido, estado))
            continue

        # 2. estado válido
        if estado not in ESTADOS_VALIDOS:
            salteadas["estado_no_valido"] += 1
            continue

        # 3. col L no excluida (denegado/cancelado)
        if any(marca in marca_l for marca in MARCAS_EXCLUIR_L):
            salteadas["marca_excluida_L"] += 1
            logger.debug(f"Fila {row_index}: col L = '{marca_l}' → se saltea (va por cancelación)")
            continue

        # 4. clave modelo (col AF) — requisito mínimo para Oper
        if not clave_modelo:
            salteadas["sin_clave_modelo"] += 1
            logger.warning(
                f"{_ref_fila(row_index, direccion, aviso)}: col AF (clave modelo) "
                f"vacía — se saltea hasta que Ale la complete"
            )
            continue

        # 5. criticidad reconocida
        if not criticidad:
            salteadas["criticidad_no_reconocida"] += 1
            logger.warning(
                f"{_ref_fila(row_index, direccion, aviso)}: criticidad "
                f"'{criticidad_raw}' no reconocida "
                f"(esperado bajo/medio/alto/extremo, eventualmente con prefijo 'muy ') — se saltea"
            )
            continue

        # 6. datos del árbol
        if not especie or not dap or not altura:
            salteadas["sin_datos_arbol"] += 1
            logger.warning(
                f"{_ref_fila(row_index, direccion, aviso)}: faltan datos del árbol "
                f"(especie='{especie}', DAP='{dap}', altura='{altura}') — se saltea"
            )
            continue

        # 7. múltiples avisos en col B → se VINCULAN, ya no se saltean
        # (Guido 21/08/2026). El primero es el principal: se le crea la orden
        # como siempre. Los demás se pegan en la pestaña Objetos de esa orden.
        secundarios = todos_los_avisos[1:]
        if secundarios:
            logger.info(
                f"{_ref_fila(row_index, direccion, aviso)}: col B trae "
                f"{len(todos_los_avisos)} avisos ({aviso_crudo!r}) — principal "
                f"{aviso}, a vincular en Objetos: {', '.join(secundarios)}"
            )

        resultado.append(FilaExtracciones(
            row_index=row_index,
            direccion=direccion,
            aviso=aviso,
            especie=especie,
            dap=dap,
            altura=altura,
            criticidad_raw=criticidad_raw,
            criticidad=criticidad,
            clave_modelo=clave_modelo,
            estado=estado,
            col_z=col_z_val,
            avisos_secundarios=secundarios,
        ))

    logger.info(
        f"Filas elegibles: {len(resultado)} | "
        f"salteadas: {sum(salteadas.values())} "
        f"({', '.join(f'{k}={v}' for k, v in salteadas.items() if v)})"
    )

    if dry_run:
        for f in resultado:
            logger.info(
                f"  fila {f.row_index:>4} | aviso={f.aviso!r:<20} | "
                f"estado={f.estado} | clave={f.clave_modelo} | "
                f"crit={f.criticidad} (raw={f.criticidad_raw!r}) | "
                f"esp={f.especie!r} DAP={f.dap} altura={f.altura}"
            )

    return resultado


def _primer_aviso(valor_col_b: str) -> str:
    """Identificador de fila a partir de la col B (toma el primer aviso si hay
    varios), normalizado igual que el `aviso` de FilaExtracciones."""
    return _parsear_aviso_col_b(valor_col_b)[0]


def _localizar_fila_para_escribir(
    sheet: gspread.Worksheet, fila: FilaExtracciones
) -> Optional[int]:
    """
    Defensa contra desfase de filas (sesión 18, 10/06/2026): si alguien edita el
    Sheet (inserta/borra filas) mientras corre el agente, el `row_index` leído al
    inicio queda viejo y la escritura por nº de fila cae en una fila vecina
    equivocada — corrompiendo una fila que no se tocó (fue lo que pasó en PUNTUALES
    el 10/06).

    Relee un snapshot FRESCO del Sheet y confirma a qué fila escribir:
      - Camino rápido: si la col B del `row_index` cacheado sigue coincidiendo con
        el aviso esperado, usa ese índice.
      - Desfase: reubica por (col B == aviso  AND  col E ∈ {INIC, PROG}). Si hay
        exactamente una candidata, la usa.
      - Sin aviso (camino IW31) o ambigüedad: devuelve None → el caller NO escribe
        y reporta (mejor dejar una fila sin marcar + alerta que pisar una vecina).
    """
    all_rows = sheet.get_all_values()
    idx0 = fila.row_index - 1
    aviso = fila.aviso

    # Sin aviso no se puede reubicar por nº de aviso; sólo validamos que la fila
    # cacheada siga sin procesar (evita doble escritura sobre una fila ya OPER).
    if not aviso:
        if 0 <= idx0 < len(all_rows):
            estado = all_rows[idx0][COL_E].strip() if COL_E < len(all_rows[idx0]) else ""
            if estado in ESTADOS_VALIDOS:
                return fila.row_index
        logger.error(
            f"Fila {fila.row_index} (sin aviso): estado cacheado ya no es INIC/PROG — "
            f"no se escribe para no pisar una fila equivocada."
        )
        return None

    # Camino rápido: la col B del row_index cacheado sigue siendo el aviso esperado.
    if 0 <= idx0 < len(all_rows) and COL_B < len(all_rows[idx0]):
        if _primer_aviso(all_rows[idx0][COL_B]) == aviso:
            return fila.row_index

    # Desfase detectado → reubicar por nº de aviso + estado aún sin procesar.
    logger.warning(
        f"Desfase de filas detectado para aviso {aviso}: la col B del row_index "
        f"cacheado ({fila.row_index}) no coincide. Reubicando por aviso + estado INIC/PROG."
    )
    candidatas = [
        i + 1
        for i, r in enumerate(all_rows)
        if (_primer_aviso(r[COL_B]) if COL_B < len(r) else "") == aviso
        and (r[COL_E].strip() if COL_E < len(r) else "") in ESTADOS_VALIDOS
    ]
    if len(candidatas) == 1:
        logger.warning(f"Aviso {aviso}: reubicado a fila {candidatas[0]}.")
        return candidatas[0]

    logger.error(
        f"Aviso {aviso}: NO se pudo reubicar con seguridad "
        f"(encontró {len(candidatas)} fila(s) INIC/PROG con ese aviso). "
        f"NO se escribe en el Sheet para no corromper filas vecinas — revisar a mano."
    )
    return None


def escribir_resultado(
    fila: FilaExtracciones,
    numero_arre: str,
    numero_arme: str,
    sheet: Optional[gspread.Worksheet] = None,
    dry_run: bool = False,
) -> None:
    """Para una fila procesada: pega ARRE en C, ARME en D y cambia E a 'OPER'.

    Antes de escribir, reubica la fila con `_localizar_fila_para_escribir` para no
    pisar una fila vecina si el Sheet se editó durante la corrida (sesión 18)."""
    if dry_run:
        logger.info(f"[DRY-RUN] fila {fila.row_index}: C={numero_arre} D={numero_arme} E=OPER")
        return

    if sheet is None:
        sheet = _get_sheet()

    row = _localizar_fila_para_escribir(sheet, fila)
    if row is None:
        raise RuntimeError(
            f"No se pudo ubicar con seguridad la fila del aviso {fila.aviso!r} "
            f"(row_index cacheado {fila.row_index}). ARRE={numero_arre} / ARME={numero_arme} "
            f"se crearon en SAP pero NO se anotaron en el Drive — escribir a mano."
        )

    updates = [
        {"range": f"C{row}", "values": [[numero_arre]]},
        {"range": f"D{row}", "values": [[numero_arme]]},
        {"range": f"E{row}", "values": [["OPER"]]},
    ]
    sheet.batch_update(updates)

    try:
        sheet.format(f"C{row}:D{row}", {"textFormat": {"bold": True}})
    except Exception as e:
        logger.warning(f"No se pudo aplicar formato bold en fila {row}: {e}")

    logger.info(f"Drive actualizado fila {row}: ARRE={numero_arre} ARME={numero_arme} E=OPER")
