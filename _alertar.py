"""Post-corrida: revisa scheduler.log del último ciclo y deja una alerta visible
en el Escritorio si algo falló. Si todo OK, escribe un STATUS con resumen verde.

Se llama al final de run_main.bat. Sin parámetros.
"""
import os
import re
from datetime import datetime
from pathlib import Path

SCHEDULER_LOG = Path("scheduler.log")
DESKTOP = Path(os.path.expanduser("~/Desktop"))


def leer_ultimo_bloque() -> str:
    """Devuelve el texto desde el último 'Inicio corrida programada' hasta el final."""
    if not SCHEDULER_LOG.exists():
        return ""
    contenido = SCHEDULER_LOG.read_text(encoding="utf-8", errors="replace")
    marker = "Inicio corrida programada"
    idx = contenido.rfind(marker)
    if idx < 0:
        return contenido
    return contenido[idx:]


def analizar(bloque: str) -> tuple[bool, list[str]]:
    """Devuelve (hubo_error, lista_de_motivos)."""
    motivos = []
    if "PREFLIGHT FAIL" in bloque:
        motivos.append("preflight falló: SAP no estaba listo (revisar VPN/SAP GUI/login)")
    if "ABORTADO" in bloque:
        motivos.append("corrida abortada antes de procesar")
    # main.py logea "Errores (N):" cuando N>0
    m = re.search(r"Errores \((\d+)\):", bloque)
    if m and int(m.group(1)) > 0:
        motivos.append(f"main.py reportó {m.group(1)} errores")
    # _cancelar_denegados.py también acumula errores — buscar resumen
    m2 = re.search(r"Resumen.*(\d+)/(\d+).*", bloque)
    # ERROR genérico en logs Python
    if re.search(r"\[ERROR\]", bloque):
        if "main.py reportó" not in " ".join(motivos):
            motivos.append("hubo entradas [ERROR] en el log")
    return (len(motivos) > 0, motivos)


def extraer_resumenes(bloque: str) -> dict:
    """Extrae los exit codes y resúmenes legibles para mostrar."""
    r = {}
    m = re.search(r"main\.py exit=(-?\d+)", bloque)
    if m:
        r["main_exit"] = m.group(1)
    m = re.search(r"_cancelar_denegados\.py exit=(-?\d+)", bloque)
    if m:
        r["canc_exit"] = m.group(1)
    # Avisos a procesar y resultados
    m = re.search(r"Avisos a procesar: (\d+)", bloque)
    if m:
        r["main_total"] = m.group(1)
    m = re.search(r"Resumen: (\d+)/(\d+) avisos procesados correctamente", bloque)
    if m:
        r["main_resumen"] = f"{m.group(1)}/{m.group(2)}"
    return r


def main():
    bloque = leer_ultimo_bloque()
    if not bloque:
        print("ALERTAR: no se encontró scheduler.log")
        return

    hubo_error, motivos = analizar(bloque)
    info = extraer_resumenes(bloque)
    fecha = datetime.now().strftime("%Y-%m-%d_%H-%M")

    if hubo_error:
        archivo = DESKTOP / f"ALERTA_arbolado_{fecha}.txt"
        contenido = [
            "=" * 60,
            "ALERTA — La corrida automática de Arbolado tuvo problemas.",
            "=" * 60,
            f"Hora: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "Motivos detectados:",
        ]
        for m in motivos:
            contenido.append(f"  - {m}")
        contenido.extend([
            "",
            "Resúmenes:",
            f"  - main.py exit: {info.get('main_exit', '?')}",
            f"  - main.py resumen: {info.get('main_resumen', 'no encontrado')}",
            f"  - _cancelar_denegados.py exit: {info.get('canc_exit', '?')}",
            "",
            "Ver detalle completo en:",
            f"  {SCHEDULER_LOG.resolve()}",
            f"  {Path('arbolado.log').resolve()}",
            "",
            "Si la falla fue preflight: verificar VPN + SAP GUI + login antes de las 13:00 del próximo día hábil.",
            "Si fue otro motivo: revisar el log y ejecutar manualmente 'py main.py' tras corregir.",
            "=" * 60,
        ])
        archivo.write_text("\n".join(contenido), encoding="utf-8")
        print(f"ALERTA creada: {archivo}")

        # Intentar popup con PowerShell (no bloqueante)
        try:
            import subprocess
            mensaje = "Corrida Arbolado GCBA con errores. Ver Escritorio."
            cmd = [
                "powershell", "-NoProfile", "-Command",
                f"Add-Type -AssemblyName PresentationFramework; "
                f"[System.Windows.MessageBox]::Show('{mensaje}','Arbolado GCBA - ALERTA','OK','Warning') | Out-Null"
            ]
            subprocess.Popen(cmd, creationflags=0x00000008)  # DETACHED_PROCESS
        except Exception as e:
            print(f"(no se pudo popup: {e})")
    else:
        # Todo OK: dejamos un STATUS minimalista (sobreescribiendo el del día anterior)
        archivo = DESKTOP / "ESTADO_arbolado.txt"
        contenido = [
            f"OK — última corrida: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"  main.py: {info.get('main_resumen', 'sin avisos')}",
            f"  cancelados exit: {info.get('canc_exit', '?')}",
            f"  log: {SCHEDULER_LOG.resolve()}",
        ]
        archivo.write_text("\n".join(contenido), encoding="utf-8")
        print(f"ESTADO OK actualizado: {archivo}")

        # Si había alertas de días anteriores, las dejamos donde están — el usuario decide cuándo borrarlas


if __name__ == "__main__":
    main()
