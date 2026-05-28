from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.colors import HexColor, white, black
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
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
ROJO         = HexColor("#C0392B")

styles = getSampleStyleSheet()

titulo_doc = ParagraphStyle("TituloDoc", parent=styles["Normal"],
    fontSize=18, leading=24, fontName="Helvetica-Bold",
    textColor=white, alignment=TA_CENTER, spaceAfter=0)
subtitulo_doc = ParagraphStyle("SubtituloDoc", parent=styles["Normal"],
    fontSize=11, fontName="Helvetica",
    textColor=HexColor("#B7E4C7"), alignment=TA_CENTER, spaceAfter=0)
seccion_titulo = ParagraphStyle("SeccionTitulo", parent=styles["Normal"],
    fontSize=12, fontName="Helvetica-Bold",
    textColor=white, spaceBefore=0, spaceAfter=0)
subseccion = ParagraphStyle("Subseccion", parent=styles["Normal"],
    fontSize=10, fontName="Helvetica-Bold",
    textColor=VERDE, spaceBefore=10, spaceAfter=4)
cuerpo = ParagraphStyle("Cuerpo", parent=styles["Normal"],
    fontSize=9.5, fontName="Helvetica", textColor=GRIS_TEXTO,
    leading=14, spaceAfter=3, alignment=TA_JUSTIFY)
cuerpo_bold = ParagraphStyle("CuerpoBold", parent=cuerpo,
    fontName="Helvetica-Bold", textColor=black)
bullet_style = ParagraphStyle("Bullet", parent=cuerpo,
    leftIndent=12, bulletIndent=4, spaceAfter=2)
step_num_style = ParagraphStyle("StepNum", parent=styles["Normal"],
    fontSize=8, fontName="Helvetica-Bold", textColor=white, alignment=TA_CENTER)
step_txt_style = ParagraphStyle("StepTxt", parent=styles["Normal"],
    fontSize=9.5, fontName="Helvetica", textColor=GRIS_TEXTO, leading=13)
code_style = ParagraphStyle("Code", parent=styles["Normal"],
    fontSize=9, fontName="Helvetica-Bold", textColor=AZUL, leading=12)
nota_style = ParagraphStyle("Nota", parent=styles["Normal"],
    fontSize=8.5, fontName="Helvetica-Oblique",
    textColor=HexColor("#6C757D"), leading=12, leftIndent=10)


def header():
    t1 = Table([[Paragraph("Flujo Completo — Arbolado Puntuales", titulo_doc)]], colWidths=[17*cm])
    t1.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),VERDE),
        ("TOPPADDING",(0,0),(-1,-1),18),("BOTTOMPADDING",(0,0),(-1,-1),4),
        ("LEFTPADDING",(0,0),(-1,-1),20),("RIGHTPADDING",(0,0),(-1,-1),20)]))
    t2 = Table([[Paragraph("Carga diaria de órdenes SAP desde Google Drive", subtitulo_doc)]], colWidths=[17*cm])
    t2.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),VERDE),
        ("TOPPADDING",(0,0),(-1,-1),0),("BOTTOMPADDING",(0,0),(-1,-1),16),
        ("LEFTPADDING",(0,0),(-1,-1),20),("RIGHTPADDING",(0,0),(-1,-1),20)]))
    return [t1, t2]


def seccion_header(texto, color=VERDE_OSCURO):
    t = Table([[Paragraph(texto, seccion_titulo)]], colWidths=[17*cm])
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),color),
        ("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7),
        ("LEFTPADDING",(0,0),(-1,-1),12),("RIGHTPADDING",(0,0),(-1,-1),12)]))
    return [t, Spacer(1,6)]


def bullet(text):
    return Paragraph(f"• &nbsp;{text}", bullet_style)


def step(num, texto, nota=None, color=VERDE_CLARO):
    badge = Table([[Paragraph(str(num), step_num_style)]],
        colWidths=[0.6*cm], rowHeights=[0.6*cm])
    badge.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),color),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
        ("TOPPADDING",(0,0),(-1,-1),0),("BOTTOMPADDING",(0,0),(-1,-1),0),
        ("LEFTPADDING",(0,0),(-1,-1),0),("RIGHTPADDING",(0,0),(-1,-1),0)]))
    rows = [[Paragraph(texto, step_txt_style)]]
    if nota:
        rows.append([Paragraph(nota, nota_style)])
    txt = Table(rows, colWidths=[15.6*cm])
    txt.setStyle(TableStyle([
        ("TOPPADDING",(0,0),(-1,-1),2),("BOTTOMPADDING",(0,0),(-1,-1),2),
        ("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),4)]))
    row = Table([[badge, txt]], colWidths=[0.9*cm, 16.1*cm])
    row.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),white),
        ("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3),
        ("LEFTPADDING",(0,0),(-1,-1),4),("RIGHTPADDING",(0,0),(-1,-1),4),
        ("LINEBELOW",(0,0),(-1,0),0.3,HexColor("#DEE2E6")),
        ("VALIGN",(0,0),(-1,-1),"TOP")]))
    return row


def steps_block(pasos, color=VERDE_CLARO):
    rows = [step(i+1, txt, nota, color) for i, (txt, nota) in enumerate(pasos)]
    t = Table([[r] for r in rows], colWidths=[17*cm])
    t.setStyle(TableStyle([("BOX",(0,0),(-1,-1),0.5,HexColor("#DEE2E6")),
        ("TOPPADDING",(0,0),(-1,-1),0),("BOTTOMPADDING",(0,0),(-1,-1),0),
        ("LEFTPADDING",(0,0),(-1,-1),0),("RIGHTPADDING",(0,0),(-1,-1),0)]))
    return [t, Spacer(1,8)]


def kv_table(filas, col_w1=5*cm):
    data = [[Paragraph(f"<b>{k}</b>", cuerpo_bold), Paragraph(v, code_style)] for k,v in filas]
    t = Table(data, colWidths=[col_w1, 17*cm - col_w1])
    t.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,-1),GRIS_CLARO),
        ("BACKGROUND",(0,0),(0,-1),HexColor("#E9ECEF")),
        ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
        ("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),8),
        ("LINEBELOW",(0,0),(-1,-2),0.3,HexColor("#DEE2E6")),
        ("BOX",(0,0),(-1,-1),0.5,HexColor("#DEE2E6")),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
    ]))
    return [t, Spacer(1,8)]


def build_pdf(output_path):
    doc = SimpleDocTemplate(output_path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm, topMargin=1.5*cm, bottomMargin=2*cm)
    story = []

    story += header()
    story.append(Spacer(1,14))

    # ACCESO
    story += seccion_header("ACCESO A SISTEMAS")
    story.append(Paragraph("VPN — FortiClient", subseccion))
    story += kv_table([("Usuario", "27420766403"), ("Contraseña", "cORONELDIAZ40+")])
    story.append(Paragraph("SAP GUI", subseccion))
    story += kv_table([
        ("Sistema", "GCBA (ERP - PRD) HA"),
        ("Usuario", "20441579889"),
        ("Contraseña", "Comuna2215/"),
        ("Si hay sesiones activas", "Continuar con esta entrada al sistema sin finalizar las entradas existentes"),
    ])

    # DRIVE
    story += seccion_header("DRIVE — COLUMNAS DE REFERENCIA")
    story.append(Paragraph("Archivo: seguimiento arbolado 2026 · solapa: puntuales", cuerpo))
    story.append(Spacer(1,4))
    story += kv_table([
        ("Col B", "Número de aviso → input para IW22"),
        ("Col C", "Número de orden ARRE → se llena después de IW22"),
        ("Col D", "Número de ARME → se llena después de IW36"),
        ("Col E", "Estado: INIC = pendiente / PROG = terminado"),
        ("Col O", "Condición: aceptado / segunda posición / tercera posición / denegado / cancelado"),
        ("Col Q", "Especie del árbol"),
        ("Col R", "Altura"),
        ("Col U", "Clave de operación poda (una por posición)"),
        ("Col V", "Clave de retiro de poda (una por posición)"),
    ], col_w1=3*cm)

    # REGLAS
    story += seccion_header("REGLAS")
    reglas = [
        "Procesar solo filas con col E = <b>INIC</b> y col O = <b>aceptado</b>, <b>segunda posición</b> o <b>tercera posición</b>.",
        "Si col O dice <b>denegado</b> o <b>cancelado</b>: NO cargar esa fila.",
        "Si el mismo número de aviso aparece en varias filas → <b>UNA sola orden + UN solo ARME</b>. Los mismos números van en todas esas filas.",
        "Fechas: inicio = <b>primer día del mes</b> · fin = <b>último día del mes</b>.",
        "En Oper: primero <b>todas las filas U</b> (una por posición), luego <b>todas las filas V</b> (una por posición).",
    ]
    for r in reglas:
        story.append(bullet(r))
    story.append(Spacer(1,10))

    # IW22
    story += seccion_header("PARTE A — CREAR ORDEN  (transacción IW22)", color=VERDE)
    story.append(Paragraph("Paso 1 — Abrir el aviso", subseccion))
    story += steps_block([
        ("Escribir <b>IW22</b> en el campo de transacción → Enter", None),
        ("Clic en el campo del número de aviso → pegar número (col B) → <b>Enter → Enter</b>", None),
    ])
    story.append(Paragraph("Paso 2 — Modificar título y estado inicial", subseccion))
    story += steps_block([
        ("Agregar <b>PPU</b> al final del título: <i>[título original] PPU</i>", None),
        ("Botón <b>Estatus</b> (ícono de información, arriba a la derecha) → doble clic en <b>INIC</b> → confirmar", None),
        ("Volver atrás → <b>Guardar</b>", None),
    ])
    story.append(Paragraph("Paso 3 — Re-abrir el aviso y crear la orden", subseccion))
    story += steps_block([
        ("Escribir <b>IW22</b> nuevamente → Enter · clic en campo → pegar número de aviso → Enter → Enter", None),
        ("Ir al menú <b>Orden → Crear</b>", None),
        ("Clase de orden: <b>ARRE</b> · Puesto de trabajo responsable: <b>C14-0001</b> → Continuar → Enter → Enter", None),
    ])
    story.append(Paragraph("Paso 4 — Completar datos de la orden", subseccion))
    story += steps_block([
        ("<b>Cl. actv. PM</b> (Clase de Actividad PM) = <b>PPU</b>", None),
        ("Fecha de inicio = primer día del mes (ej: <b>01.05.2026</b>)", None),
        ("Fecha de fin = último día del mes (ej: <b>31.05.2026</b>)", None),
    ])
    story.append(Paragraph("Paso 5 — Cargar operaciones (pestaña Oper)", subseccion))
    story += steps_block([
        ("Ir a la pestaña <b>Oper</b>", None),
        ("Por cada posición: agregar una fila con clave de <b>col U</b>, duración = <b>1</b>", "Primero todas las U (una por posición)"),
        ("Por cada posición: agregar una fila con clave de <b>col V</b>, duración = <b>1</b>", "Luego todas las V (una por posición). Ejemplo 2 posiciones: U1 · U2 · V1 · V2"),
    ])
    story.append(Paragraph("Paso 6 — Ampliación (repetir por cada fila U)", subseccion))
    story += steps_block([
        ("Seleccionar fila U con el botón de selección (queda resaltada en naranja)", None),
        ("Ir a <b>Ampliación</b>", None),
        ("Clave de campo: <b>ARB-DG</b> → Enter", None),
        ("Especie = col Q de esa posición · Altura de poda = col R de esa posición", None),
        ("Volver atrás (botón verde) · Repetir para cada fila U adicional", None),
    ])
    story.append(Paragraph("Paso 7 — Emplazamiento (repetir por cada fila U)", subseccion))
    story += steps_block([
        ("Seleccionar fila U → ir a <b>Emplazamiento</b>", None),
        ("Ya viene precargado: <b>0022</b>, área de empresas C14", None),
        ("Campo de clasificación: <b>MM/AAAA</b> (ej: <b>05/2026</b>)", None),
        ("Volver atrás · Repetir para cada fila U adicional", None),
    ])
    story.append(Paragraph("Paso 8 — Cambiar estados y guardar", subseccion))
    story += steps_block([
        ("Botón <b>Estatus</b> → doble clic en <b>VERI</b> → confirmar", None),
        ("Botón <b>Estatus</b> → doble clic en <b>PROG</b> → confirmar", None),
        ("Volver atrás → <b>Guardar</b>", None),
        ("Copiar el número de orden generado → pegarlo en <b>col C</b> del Drive (en todas las filas del mismo aviso)", None),
    ])

    # IW36
    story += seccion_header("PARTE B — CREAR ARME  (transacción IW36)", color=AZUL)
    story += steps_block([
        ("Escribir <b>IW36</b> en el campo de transacción → Enter", None),
        ("Clase de orden: <b>ARME</b> · Orden superior: número de orden · Orden: número de orden → Enter", None),
        ("Título: copiar el mismo título de la orden (con PPU al final)", None),
        ("Campo clave add: <b>PPU</b>", None),
        ("Grupo plan: <b>ARC</b>", None),
        ("Responsable puesto de trabajo: <b>AR-MA-14</b>", None),
        ("Botón <b>Estatus</b> → doble clic en <b>INIC</b> → confirmar", None),
        ("Botón <b>Estatus</b> → doble clic en <b>EJEC</b> → confirmar", None),
        ("Volver atrás → clic en <b>banderita</b> (liberar) → <b>Guardar</b>", None),
        ("El número de ARME aparece en la barra inferior → copiarlo → pegarlo en <b>col D</b> del Drive (todas las filas del mismo aviso)", None),
    ], color=AZUL)

    # DRIVE UPDATE
    story += seccion_header("PARTE C — ACTUALIZAR DRIVE")
    story.append(Paragraph(
        "En todas las filas del Drive que corresponden al aviso procesado:", cuerpo))
    story.append(Spacer(1,4))
    story += kv_table([
        ("Col C", "Número de orden"),
        ("Col D", "Número de ARME"),
        ("Col E", "Cambiar INIC → PROG"),
    ])

    # VALORES FIJOS
    story += seccion_header("REFERENCIA RÁPIDA — VALORES FIJOS EN SAP")
    story += kv_table([
        ("Clase de orden (IW22)", "ARRE"),
        ("Puesto responsable (IW22)", "C14-0001"),
        ("Cl. actv. PM", "PPU"),
        ("Clave de campo (Ampliación)", "ARB-DG"),
        ("Emplazamiento", "0022 — área de empresas C14"),
        ("Clase de orden (IW36)", "ARME"),
        ("Campo clave add (IW36)", "PPU"),
        ("Grupo plan (IW36)", "ARC"),
        ("Responsable (IW36)", "AR-MA-14"),
    ], col_w1=5.5*cm)

    # FOOTER
    footer_data = [[Paragraph(
        "Jonathan Lifschitz · jonlifschitz@gmail.com · Mayo 2026",
        ParagraphStyle("footer", parent=styles["Normal"], fontSize=8,
                       textColor=HexColor("#ADB5BD"), alignment=TA_CENTER))]]
    ft = Table(footer_data, colWidths=[17*cm])
    ft.setStyle(TableStyle([("TOPPADDING",(0,0),(-1,-1),10),
        ("LINEABOVE",(0,0),(-1,0),0.5,HexColor("#DEE2E6"))]))
    story.append(ft)

    doc.build(story)
    print(f"PDF generado: {output_path}")


if __name__ == "__main__":
    build_pdf("/Users/jonathanlifschitz/sap arbolado/Flujo_Completo_Arbolado_Puntuales.pdf")
