"""
Genera y mantiene UN PDF POR DÍA con todas las corridas del agente de ese día.

Cada corrida se agrega a `reportes/historial_YYYY-MM-DD.json` (según la fecha de
inicio de la corrida) y se regenera `reportes/reporte_YYYY-MM-DD.pdf` completo
desde ese historial diario.
"""

import json
from datetime import datetime, date
from pathlib import Path

from fpdf import FPDF

REPORTES_DIR = Path("reportes")


def _historial_path(d: date) -> Path:
    return REPORTES_DIR / f"historial_{d.isoformat()}.json"


def _pdf_path(d: date) -> Path:
    return REPORTES_DIR / f"reporte_{d.isoformat()}.pdf"


def _limpiar(texto: str) -> str:
    """fpdf2 con fuente core soporta latin-1; reemplaza chars problemáticos."""
    if not isinstance(texto, str):
        texto = str(texto)
    return texto.encode("latin-1", errors="replace").decode("latin-1")


def _cargar_historial(d: date) -> list[dict]:
    p = _historial_path(d)
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def _guardar_historial(d: date, historial: list[dict]) -> None:
    REPORTES_DIR.mkdir(exist_ok=True)
    with open(_historial_path(d), "w", encoding="utf-8") as f:
        json.dump(historial, f, ensure_ascii=False, indent=2)


def registrar_corrida(
    exitosos: list[dict],
    errores: list[dict],
    inicio: datetime,
    fin: datetime,
    total_pendientes: int,
) -> str:
    """
    Registra una corrida en el historial del día (según la fecha de `inicio`)
    y regenera el PDF de ese día. Devuelve la ruta absoluta al PDF.
    """
    REPORTES_DIR.mkdir(exist_ok=True)
    dia = inicio.date()

    historial = _cargar_historial(dia)
    historial.append({
        "inicio": inicio.isoformat(),
        "fin": fin.isoformat(),
        "total_pendientes": total_pendientes,
        "exitosos": exitosos,
        "errores": errores,
    })
    _guardar_historial(dia, historial)
    _regenerar_pdf(dia, historial)
    return str(_pdf_path(dia).resolve())


def _fmt_dt(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M:%S")


def _duracion(inicio_iso: str, fin_iso: str) -> str:
    d = datetime.fromisoformat(fin_iso) - datetime.fromisoformat(inicio_iso)
    m = int(d.total_seconds() // 60)
    s = int(d.total_seconds() % 60)
    return f"{m} min {s} s"


def _regenerar_pdf(dia: date, historial: list[dict]) -> None:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    # ----- Portada / resumen del día -----
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, _limpiar(f"Reporte diario - Arbolado GCBA"), ln=True, align="C")
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 9, _limpiar(f"Dia: {dia.strftime('%d/%m/%Y')}"), ln=True, align="C")
    pdf.ln(2)

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _limpiar(f"Generado: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"),
             ln=True, align="C")
    pdf.ln(6)

    total_corridas = len(historial)
    total_ok = sum(len(c["exitosos"]) for c in historial)
    total_err = sum(len(c["errores"]) for c in historial)

    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 9, _limpiar("Totales del dia"), ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 6, _limpiar(f"Corridas en el dia: {total_corridas}"), ln=True)
    pdf.set_text_color(0, 120, 0)
    pdf.cell(0, 6, _limpiar(f"   OK del dia:      {total_ok}"), ln=True)
    pdf.set_text_color(180, 0, 0)
    pdf.cell(0, 6, _limpiar(f"   Errores del dia: {total_err}"), ln=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(6)

    # Tabla resumen por corrida
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, _limpiar("Resumen por corrida"), ln=True)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(220, 220, 220)
    pdf.cell(10, 7, "#",        border=1, fill=True, align="C")
    pdf.cell(45, 7, "Inicio",   border=1, fill=True)
    pdf.cell(30, 7, "Duracion", border=1, fill=True)
    pdf.cell(25, 7, "INIC ini", border=1, fill=True, align="C")
    pdf.cell(25, 7, "OK",       border=1, fill=True, align="C")
    pdf.cell(25, 7, "Errores",  border=1, fill=True, align="C")
    pdf.ln()

    pdf.set_font("Helvetica", "", 10)
    for i, c in enumerate(historial, 1):
        pdf.cell(10, 6, str(i), border=1, align="C")
        pdf.cell(45, 6, _limpiar(_fmt_dt(c["inicio"])), border=1)
        pdf.cell(30, 6, _limpiar(_duracion(c["inicio"], c["fin"])), border=1)
        pdf.cell(25, 6, str(c["total_pendientes"]), border=1, align="C")
        pdf.cell(25, 6, str(len(c["exitosos"])), border=1, align="C")
        pdf.cell(25, 6, str(len(c["errores"])), border=1, align="C")
        pdf.ln()

    # ----- Una sección por corrida -----
    for i, c in enumerate(historial, 1):
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(0, 10, _limpiar(f"Corrida #{i} - {_fmt_dt(c['inicio'])}"), ln=True)

        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 5, _limpiar(f"Inicio: {_fmt_dt(c['inicio'])}"), ln=True)
        pdf.cell(0, 5, _limpiar(f"Fin:    {_fmt_dt(c['fin'])}"), ln=True)
        pdf.cell(0, 5, _limpiar(f"Duracion: {_duracion(c['inicio'], c['fin'])}"), ln=True)
        pdf.cell(0, 5, _limpiar(f"INIC pendientes al iniciar: {c['total_pendientes']}"), ln=True)
        pdf.cell(0, 5, _limpiar(
            f"Intentados: {len(c['exitosos']) + len(c['errores'])} "
            f"(OK: {len(c['exitosos'])}, errores: {len(c['errores'])})"
        ), ln=True)
        pdf.ln(3)

        # Exitosos
        if c["exitosos"]:
            pdf.set_font("Helvetica", "B", 12)
            pdf.set_text_color(0, 120, 0)
            pdf.cell(0, 7, _limpiar(f"Avisos cargados correctamente ({len(c['exitosos'])})"), ln=True)
            pdf.set_text_color(0, 0, 0)

            pdf.set_font("Helvetica", "B", 10)
            pdf.set_fill_color(220, 220, 220)
            pdf.cell(55, 7, "Aviso",       border=1, fill=True)
            pdf.cell(40, 7, "Orden ARRE",  border=1, fill=True)
            pdf.cell(40, 7, "ARME",        border=1, fill=True)
            pdf.cell(25, 7, "Posiciones",  border=1, fill=True, align="C")
            pdf.ln()
            pdf.set_font("Helvetica", "", 10)
            for e in c["exitosos"]:
                pdf.cell(55, 6, _limpiar(e.get("aviso", "")), border=1)
                pdf.cell(40, 6, _limpiar(e.get("orden", "")), border=1)
                pdf.cell(40, 6, _limpiar(e.get("arme", "")), border=1)
                pdf.cell(25, 6, _limpiar(str(e.get("posiciones", ""))), border=1, align="C")
                pdf.ln()
            pdf.ln(3)

        # Errores
        if c["errores"]:
            pdf.set_font("Helvetica", "B", 12)
            pdf.set_text_color(180, 0, 0)
            pdf.cell(0, 7, _limpiar(f"Avisos con error ({len(c['errores'])})"), ln=True)
            pdf.set_text_color(0, 0, 0)

            pdf.set_font("Helvetica", "B", 10)
            pdf.set_fill_color(220, 220, 220)
            pdf.cell(45, 7, "Aviso", border=1, fill=True)
            pdf.cell(0, 7, "Motivo del error", border=1, fill=True, ln=True)

            pdf.set_font("Helvetica", "", 9)
            ancho_motivo = pdf.w - pdf.l_margin - pdf.r_margin - 45
            for err in c["errores"]:
                aviso = _limpiar(err.get("aviso", ""))
                motivo = _limpiar(err.get("error", ""))
                y0 = pdf.get_y()
                x0 = pdf.get_x()
                pdf.set_xy(x0 + 45, y0)
                pdf.multi_cell(ancho_motivo, 5, motivo, border=1)
                y1 = pdf.get_y()
                pdf.set_xy(x0, y0)
                pdf.cell(45, y1 - y0, aviso, border=1)
                pdf.set_xy(x0, y1)

    pdf.output(str(_pdf_path(dia)))
