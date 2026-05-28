from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.colors import HexColor, white, black
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY

VERDE        = HexColor("#2D6A4F")
VERDE_OSCURO = HexColor("#1B4332")
VERDE_CLARO  = HexColor("#74C69D")
AZUL         = HexColor("#1A5276")
AZUL_CLARO   = HexColor("#EBF5FB")
GRIS_CLARO   = HexColor("#F8F9FA")
GRIS_TEXTO   = HexColor("#495057")
NARANJA      = HexColor("#E67E22")

styles = getSampleStyleSheet()

titulo_doc = ParagraphStyle(
    "TituloDoc", parent=styles["Normal"],
    fontSize=20, leading=26, fontName="Helvetica-Bold",
    textColor=white, alignment=TA_CENTER, spaceAfter=0,
)
subtitulo_doc = ParagraphStyle(
    "SubtituloDoc", parent=styles["Normal"],
    fontSize=12, fontName="Helvetica",
    textColor=HexColor("#B7E4C7"), alignment=TA_CENTER, spaceAfter=0,
)
seccion_titulo = ParagraphStyle(
    "SeccionTitulo", parent=styles["Normal"],
    fontSize=13, fontName="Helvetica-Bold",
    textColor=VERDE, spaceBefore=14, spaceAfter=6,
)
cuerpo = ParagraphStyle(
    "Cuerpo", parent=styles["Normal"],
    fontSize=10, fontName="Helvetica", textColor=GRIS_TEXTO,
    leading=15, spaceAfter=4, alignment=TA_JUSTIFY,
)
cuerpo_bold = ParagraphStyle(
    "CuerpoBold", parent=cuerpo,
    fontName="Helvetica-Bold", textColor=black,
)
bullet_style = ParagraphStyle(
    "Bullet", parent=cuerpo,
    leftIndent=14, bulletIndent=4, spaceAfter=3,
)
paso_num = ParagraphStyle(
    "PasoNum", parent=styles["Normal"],
    fontSize=10, fontName="Helvetica-Bold",
    textColor=white, alignment=TA_CENTER,
)
paso_txt = ParagraphStyle(
    "PasoTxt", parent=styles["Normal"],
    fontSize=10, fontName="Helvetica",
    textColor=GRIS_TEXTO, leading=14,
)
flujo_num_style = ParagraphStyle(
    "FlujoNum", parent=styles["Normal"],
    fontSize=9, fontName="Helvetica-Bold",
    textColor=white, alignment=TA_CENTER,
)
flujo_txt_style = ParagraphStyle(
    "FlujoTxt", parent=styles["Normal"],
    fontSize=9, fontName="Helvetica",
    textColor=GRIS_TEXTO, leading=13,
)
flujo_code_style = ParagraphStyle(
    "FlujoCode", parent=styles["Normal"],
    fontSize=8, fontName="Helvetica-Bold",
    textColor=AZUL, leading=12,
)


def build_header():
    t1 = Table([[Paragraph("Plan de Automatización", titulo_doc)]], colWidths=[17*cm])
    t1.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), VERDE),
        ("TOPPADDING", (0,0), (-1,-1), 20),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
        ("LEFTPADDING", (0,0), (-1,-1), 20),
        ("RIGHTPADDING", (0,0), (-1,-1), 20),
    ]))
    t2 = Table([[Paragraph("Gestión de Puntuales · Arbolado Público · Mayo 2026", subtitulo_doc)]], colWidths=[17*cm])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), VERDE),
        ("TOPPADDING", (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 20),
        ("LEFTPADDING", (0,0), (-1,-1), 20),
        ("RIGHTPADDING", (0,0), (-1,-1), 20),
    ]))
    return [t1, t2]


def bullet(text):
    return Paragraph(f"• &nbsp;{text}", bullet_style)


def paso_row(num, titulo, detalle):
    celda_num = Table([[Paragraph(str(num), paso_num)]], colWidths=[1.1*cm], rowHeights=[1.1*cm])
    celda_num.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), VERDE),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 0),
    ]))
    celda_txt = Table(
        [[Paragraph(f"<b>{titulo}</b>", paso_txt)],
         [Paragraph(detalle, paso_txt)]],
        colWidths=[14.5*cm]
    )
    celda_txt.setStyle(TableStyle([
        ("TOPPADDING", (0,0), (-1,-1), 3),
        ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ("LEFTPADDING", (0,0), (-1,-1), 10),
    ]))
    row = Table([[celda_num, celda_txt]], colWidths=[1.4*cm, 15*cm])
    row.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), GRIS_CLARO),
        ("TOPPADDING", (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ("LEFTPADDING", (0,0), (-1,-1), 6),
        ("RIGHTPADDING", (0,0), (-1,-1), 8),
        ("BOX", (0,0), (-1,-1), 0.5, HexColor("#DEE2E6")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
    ]))
    return [row, Spacer(1, 5)]


def flujo_fase_header(letra, titulo):
    badge = Table(
        [[Paragraph(letra, ParagraphStyle("badge", parent=styles["Normal"], fontSize=11,
                    fontName="Helvetica-Bold", textColor=white, alignment=TA_CENTER))]],
        colWidths=[1.0*cm], rowHeights=[0.7*cm]
    )
    badge.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), VERDE_OSCURO),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 0),
    ]))
    txt = Table(
        [[Paragraph(titulo, ParagraphStyle("fh", parent=styles["Normal"], fontSize=11,
                    fontName="Helvetica-Bold", textColor=white, leading=14))]],
        colWidths=[15.6*cm]
    )
    txt.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), VERDE_OSCURO),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING", (0,0), (-1,-1), 10),
        ("TOPPADDING", (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 0),
    ]))
    row = Table([[badge, txt]], colWidths=[1.3*cm, 15.7*cm])
    row.setStyle(TableStyle([
        ("TOPPADDING", (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
        ("LEFTPADDING", (0,0), (-1,-1), 0),
        ("RIGHTPADDING", (0,0), (-1,-1), 0),
        ("BACKGROUND", (0,0), (-1,-1), VERDE_OSCURO),
    ]))
    return [row, Spacer(1, 3)]


def flujo_step(num, texto, nota=None):
    num_cell = Table(
        [[Paragraph(str(num), flujo_num_style)]],
        colWidths=[0.65*cm], rowHeights=[0.65*cm]
    )
    num_cell.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), VERDE_CLARO),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 0),
        ("LEFTPADDING", (0,0), (-1,-1), 0),
        ("RIGHTPADDING", (0,0), (-1,-1), 0),
    ]))
    rows = [[Paragraph(texto, flujo_txt_style)]]
    if nota:
        rows.append([Paragraph(nota, flujo_code_style)])
    txt_cell = Table(rows, colWidths=[15.5*cm])
    txt_cell.setStyle(TableStyle([
        ("TOPPADDING", (0,0), (-1,-1), 2),
        ("BOTTOMPADDING", (0,0), (-1,-1), 2),
        ("LEFTPADDING", (0,0), (-1,-1), 8),
        ("RIGHTPADDING", (0,0), (-1,-1), 4),
    ]))
    row = Table([[num_cell, txt_cell]], colWidths=[0.95*cm, 16.05*cm])
    row.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), white),
        ("TOPPADDING", (0,0), (-1,-1), 3),
        ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ("LEFTPADDING", (0,0), (-1,-1), 4),
        ("RIGHTPADDING", (0,0), (-1,-1), 4),
        ("LINEBELOW", (0,0), (-1,0), 0.3, HexColor("#DEE2E6")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
    ]))
    return row


def flujo_block(letra, titulo, pasos):
    elements = flujo_fase_header(letra, titulo)
    rows = [flujo_step(i+1, txt, nota) for i, (txt, nota) in enumerate(pasos)]
    tabla = Table([[r] for r in rows], colWidths=[17*cm])
    tabla.setStyle(TableStyle([
        ("BOX", (0,0), (-1,-1), 0.5, HexColor("#DEE2E6")),
        ("TOPPADDING", (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 0),
        ("LEFTPADDING", (0,0), (-1,-1), 0),
        ("RIGHTPADDING", (0,0), (-1,-1), 0),
    ]))
    elements += [tabla, Spacer(1, 10)]
    return elements


def pregunta_box(num, pregunta, detalle):
    header = Table(
        [[Paragraph(f"Pregunta {num}", ParagraphStyle(
            "pq", parent=styles["Normal"], fontSize=9,
            fontName="Helvetica-Bold", textColor=white))]],
        colWidths=[16.4*cm]
    )
    header.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), NARANJA),
        ("TOPPADDING", (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ("LEFTPADDING", (0,0), (-1,-1), 10),
    ]))
    body = Table(
        [[Paragraph(f"<b>{pregunta}</b>", cuerpo_bold)],
         [Paragraph(detalle, cuerpo)]],
        colWidths=[16.4*cm]
    )
    body.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), HexColor("#FFF3E0")),
        ("TOPPADDING", (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("LEFTPADDING", (0,0), (-1,-1), 10),
        ("RIGHTPADDING", (0,0), (-1,-1), 10),
    ]))
    box = Table([[header], [body]], colWidths=[16.4*cm])
    box.setStyle(TableStyle([
        ("BOX", (0,0), (-1,-1), 0.5, NARANJA),
        ("TOPPADDING", (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 0),
        ("LEFTPADDING", (0,0), (-1,-1), 0),
        ("RIGHTPADDING", (0,0), (-1,-1), 0),
    ]))
    return [box, Spacer(1, 8)]


def build_pdf(output_path):
    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=1.5*cm, bottomMargin=2*cm,
    )
    story = []

    story += build_header()
    story.append(Spacer(1, 16))

    # SECCION 1: Contexto
    story.append(Paragraph("¿Qué hace el equipo hoy?", seccion_titulo))
    story.append(HRFlowable(width="100%", thickness=1, color=VERDE_CLARO, spaceAfter=8))
    story.append(Paragraph(
        "El equipo de arbolado recibe diariamente reclamos de poda de vecinos (prestación <b>puntuales</b>). "
        "Cada mañana un operador revisa manualmente la planilla del Drive, identifica los reclamos nuevos con "
        "estado <b>INIC</b>, y crea una a una las órdenes de trabajo en SAP (transacciones IW22 e IW36). "
        "Luego actualiza la planilla con los números de orden generados.",
        cuerpo
    ))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "Este proceso consume tiempo valioso del equipo y está sujeto a errores humanos de tipeo o de omisión.",
        cuerpo
    ))
    story.append(Spacer(1, 10))

    # SECCION 2: Propuesta
    story.append(Paragraph("¿Qué haría la automatización?", seccion_titulo))
    story.append(HRFlowable(width="100%", thickness=1, color=VERDE_CLARO, spaceAfter=8))
    story.append(Paragraph(
        "Todos los días a las <b>8:30 AM</b>, el sistema realizará automáticamente las siguientes acciones "
        "sin intervención del equipo:",
        cuerpo
    ))
    story.append(Spacer(1, 6))

    pasos = [
        ("Conectar a la VPN corporativa", "Accede de forma segura a la red interna del organismo."),
        ("Leer la planilla del Drive", "Abre «seguimiento arbolado 2026», solapa puntuales, y busca todas las filas con estado INIC."),
        ("Filtrar los reclamos válidos", "Solo procesa filas cuya condición (columna O) sea aceptado, segunda posición o tercera posición. Si dice denegado o cancelado, las omite."),
        ("Crear la orden de trabajo en SAP (IW22)", "Por cada aviso (agrupando filas con el mismo número si hay múltiples posiciones): ingresa el número de aviso, completa todos los campos (Cl. actv. PM = PPU, fechas del mes, operaciones de poda con Ampliación por posición, retiro de poda, emplazamiento) y guarda. Registra el número de orden generado."),
        ("Crear el ARME en SAP (IW36)", "Asocia un ARME a la orden recién creada, completa el grupo de planificación (ARC), el puesto responsable (AR-MA-14), libera la orden y la graba. Registra el número de ARME generado."),
        ("Actualizar la planilla del Drive", "Escribe el número de orden en la columna C, el número de ARME en la columna D, y cambia el estado de la columna E de INIC a PROG."),
    ]
    for i, (t, d) in enumerate(pasos, 1):
        story += paso_row(i, t, d)
    story.append(Spacer(1, 10))

    # SECCION 3: Reglas
    story.append(Paragraph("Reglas de negocio aplicadas", seccion_titulo))
    story.append(HRFlowable(width="100%", thickness=1, color=VERDE_CLARO, spaceAfter=8))
    condiciones = [
        "<b>Condición para crear la orden</b>: columna O debe decir <i>aceptado</i>, <i>segunda posición</i> o <i>tercera posición</i>.",
        "<b>NO se crea orden</b> si la columna O dice <i>denegado</i> o <i>cancelado</i> (esos reclamos van a otro sistema).",
        "<b>Fechas de la orden</b>: inicio = primer día del mes en curso · fin = último día del mes en curso.",
        "<b>Múltiples posiciones</b>: si el mismo número de aviso aparece más de una vez en la columna B, todas esas filas corresponden a UNA sola orden y UN solo ARME. Por cada posición se agrega una clave de poda (col U) con su Ampliación y Emplazamiento, más su clave de retiro de poda (col V). El número de orden y el número de ARME se escriben en todas las filas del Drive que comparten ese aviso.",
        "<b>El sistema solo procesa filas nuevas</b> (estado INIC). Las que ya tienen PROG u otro estado las ignora.",
    ]
    for c in condiciones:
        story.append(bullet(c))
    story.append(Spacer(1, 10))

    # SECCION 4: Flujo detallado
    story.append(Paragraph("Flujo detallado de carga en SAP (por cada reclamo)", seccion_titulo))
    story.append(HRFlowable(width="100%", thickness=1, color=VERDE_CLARO, spaceAfter=8))
    story.append(Paragraph(
        "A continuación se describe paso a paso exactamente cómo el sistema ejecutará cada operación en SAP. "
        "Por favor revisar y confirmar que el proceso esté completo y correcto.",
        cuerpo
    ))
    story.append(Spacer(1, 8))

    pasos_iw22 = [
        ("Ir a la transacción <b>IW22</b> en SAP.", None),
        ("Hacer clic en el campo del número de aviso, pegar el número (columna B del Drive) → Enter → Enter.", None),
        ("Agregar <b>PPU</b> al final del título de la orden: [título original] PPU.", None),
        ("Botón <b>Estatus</b> (ícono de información, arriba a la derecha) → doble clic en <b>INIC</b> → confirmar.", None),
        ("Volver atrás y <b>guardar</b>.", None),
        ("Volver a ingresar el número de aviso (IW22 nuevamente).", None),
        ("En <b>Orden → Crear</b>: clase de orden = <b>ARRE</b> · puesto de trabajo responsable = <b>C14-0001</b>. Continuar → Enter → Enter.", None),
        ("Campo <b>Cl. actv. PM</b> (Clase de Actividad PM) = <b>PPU</b>. Fecha de inicio = primer día del mes · Fecha de fin = último día del mes.", None),
        ("Pestaña <b>Oper</b>: primero agregar una fila por cada posición con la clave de poda (col U, duración = 1). Luego agregar una fila por cada posición con la clave de retiro de poda (col V, duración = 1). Las claves pueden variar entre posiciones.", None),
        ("Por cada fila de columna U → <b>Ampliación</b>: clave de campo = <b>ARB-DG</b> → Enter. Especie = columna Q · Altura de poda = columna R de esa posición. Volver.", None),
        ("Por cada fila de columna U → <b>Emplazamiento</b>: ya viene precargado (0022, área de empresas C14). Campo de clasificación: <b>05/2026</b> (mes/año del mes en curso). Volver.", None),
        ("Botón <b>Estatus</b> → doble clic en <b>VERI</b> → confirmar. Botón <b>Estatus</b> → doble clic en <b>PROG</b> → confirmar.", None),
        ("Volver atrás y <b>guardar</b>. Copiar el número de orden generado → pegar en <b>columna C</b> del Drive (en todas las filas que comparten el mismo número de aviso).", None),
    ]

    pasos_iw36 = [
        ("Ir a la transacción <b>IW36</b> en SAP.", None),
        ("Clase de orden = <b>ARME</b> · Orden superior = número de orden · Orden = número de orden. Enter.", None),
        ("Copiar el mismo título de la orden anterior.", None),
        ("Campo <b>clave add</b> = <b>PPU</b>.", None),
        ("Grupo plan = <b>ARC</b>.", None),
        ("Responsable puesto de trabajo = <b>AR-MA-14</b>.", None),
        ("Cambiar estado: INIC → <b>EJEC</b>.", None),
        ("Volver atrás → Liberar (botón banderita).", None),
        ("Guardar. Copiar el número de ARME generado (aparece abajo) → pegar en <b>columna D</b> del Drive.", None),
    ]

    pasos_drive = [
        ("En todas las filas del Drive que comparten el mismo número de aviso: escribir el número de orden en <b>col C</b>, el número de ARME en <b>col D</b>, y cambiar el estado de <b>col E</b> de INIC a <b>PROG</b>.", None),
    ]

    story += flujo_block("A", "Crear la orden de trabajo en SAP — Transacción IW22", pasos_iw22)
    story += flujo_block("B", "Crear el ARME en SAP — Transacción IW36", pasos_iw36)
    story += flujo_block("C", "Actualizar la planilla del Drive", pasos_drive)

    story.append(Spacer(1, 10))

    # SECCION 5: Beneficios
    story.append(Paragraph("Beneficios esperados", seccion_titulo))
    story.append(HRFlowable(width="100%", thickness=1, color=VERDE_CLARO, spaceAfter=8))
    beneficios = [
        "<b>Ahorro de tiempo diario</b>: el equipo deja de ingresar órdenes manualmente una a una en SAP.",
        "<b>Cero omisiones</b>: todos los reclamos Init son procesados sin excepción.",
        "<b>Consistencia</b>: siempre se completan los mismos campos con la misma lógica.",
        "<b>Trazabilidad inmediata</b>: el Drive queda actualizado automáticamente con los números de orden.",
        "<b>Ejecución sin presencia del equipo</b>: el proceso corre a las 8:30 AM todos los días hábiles.",
    ]
    for b in beneficios:
        story.append(bullet(b))

    story.append(Spacer(1, 16))

    footer_data = [[Paragraph(
        "Este documento fue preparado por Jonathan Lifschitz · jonlifschitz@gmail.com · Mayo 2026",
        ParagraphStyle("footer", parent=styles["Normal"], fontSize=8,
                       textColor=HexColor("#ADB5BD"), alignment=TA_CENTER)
    )]]
    footer_table = Table(footer_data, colWidths=[17*cm])
    footer_table.setStyle(TableStyle([
        ("TOPPADDING", (0,0), (-1,-1), 10),
        ("LINEABOVE", (0,0), (-1,0), 0.5, HexColor("#DEE2E6")),
    ]))
    story.append(footer_table)

    doc.build(story)
    print(f"PDF generado: {output_path}")


if __name__ == "__main__":
    build_pdf("/Users/jonathanlifschitz/sap arbolado/Plan_Automatizacion_Arbolado_Puntuales.pdf")
