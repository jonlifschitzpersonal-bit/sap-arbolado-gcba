"""Post-corrida: revisa el log del último ciclo de un flujo (puntuales,
plantaciones, eevv) y deja una alerta visible en el Escritorio si algo falló.
Si todo OK, escribe un STATUS verde por flujo.

Uso:
    py _alertar.py                                              # default flujo "arbolado" / scheduler.log (puntuales, legacy)
    py _alertar.py --log scheduler_plantaciones.log --flujo plantaciones
    py _alertar.py --log scheduler_eevv.log --flujo eevv
    py _alertar.py --log scheduler.log --flujo puntuales

Output:
    ALERTA_<flujo>_<fecha-hora>.txt    en Escritorio (si hubo error)
    ESTADO_<flujo>.txt                  en Escritorio (si todo OK)

Cada flujo escribe en su propio archivo — no se pisan entre sí.
"""
import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path

DESKTOP = Path(os.path.expanduser("~/Desktop"))

# --- Alertas por Telegram (módulo compartido en claude\_alertas) -------------
# Import defensivo a propósito: si la carpeta no está o el módulo falla, esto
# NO puede romper la corrida — el aviso del Escritorio sigue funcionando igual.
_DIR_ALERTAS = Path(r"C:\Users\GCBA\Desktop\claude\_alertas")
try:
    if str(_DIR_ALERTAS) not in sys.path:
        sys.path.insert(0, str(_DIR_ALERTAS))
    from notificar import notificar_corrida
except Exception as _e:  # pragma: no cover
    notificar_corrida = None
    print(f"(Telegram no disponible: {_e})")


def leer_ultimo_bloque(scheduler_log: Path) -> str:
    """Devuelve el texto desde el último 'Inicio corrida programada' hasta el final."""
    if not scheduler_log.exists():
        return ""
    contenido = scheduler_log.read_text(encoding="utf-8", errors="replace")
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
    m = re.search(r"Errores \((\d+)\):", bloque)
    if m and int(m.group(1)) > 0:
        motivos.append(f"main reportó {m.group(1)} errores")
    # Extracciones: el main no emite "Errores (N):"; su señal es el exit code
    # que el wrapper deja en "main_extracciones.py exit=N" (0 = todas OK).
    m = re.search(r"main_extracciones\.py exit=(-?\d+)", bloque)
    if m and int(m.group(1)) != 0:
        motivos.append(f"main_extracciones terminó con exit={m.group(1)} (alguna fila falló o quedó incompleta)")
    # Puntuales sin aviso (run_puntuales_sin_aviso.bat, 14:30): su salida va a su propio
    # log, así que acá la única señal es el exit (2 = estructura, 3 = errores).
    m = re.search(r"main_puntuales_sin_aviso\.py exit=(-?\d+)", bloque)
    if m and int(m.group(1)) != 0:
        # Sin la palabra suelta en minúscula (ver RE_AVISO_INVALIDO en el CLAUDE.md raíz).
        motivos.append(f"main_puntuales_sin_aviso.py (fenómeno del Niño) terminó con "
                       f"exit={m.group(1)} — ver arbolado\\puntuales_sin_aviso.log")
    # Puntuales aceptados (run_puntuales_aceptados.bat, 14:45): misma idea que sin aviso.
    m = re.search(r"main_puntuales_aceptados\.py exit=(-?\d+)", bloque)
    if m and int(m.group(1)) != 0:
        motivos.append(f"main_puntuales_aceptados.py (puntuales aceptados) terminó con "
                       f"exit={m.group(1)} — ver arbolado\\puntuales_aceptados.log")
    if re.search(r"\[ERROR\]", bloque):
        if not any("reportó" in mo for mo in motivos):
            motivos.append("hubo entradas [ERROR] en el log")
    return (len(motivos) > 0, motivos)


def extraer_resumenes(bloque: str) -> dict:
    """Extrae los exit codes y resúmenes legibles para mostrar."""
    r = {}
    m = re.search(r"main\.py exit=(-?\d+)", bloque)
    if m:
        r["main_exit"] = m.group(1)
    m = re.search(r"main_plantaciones\.py exit=(-?\d+)", bloque)
    if m:
        r["main_exit"] = m.group(1)
    m = re.search(r"main_eevv\.py exit=(-?\d+)", bloque)
    if m:
        r["main_exit"] = m.group(1)
    m = re.search(r"main_extracciones\.py exit=(-?\d+)", bloque)
    if m:
        r["main_exit"] = m.group(1)
    m = re.search(r"_cancelar_denegados\.py exit=(-?\d+)", bloque)
    if m:
        r["canc_exit"] = m.group(1)
    m = re.search(r"Avisos a procesar: (\d+)", bloque)
    if m:
        r["main_total"] = m.group(1)
    m = re.search(r"Filas a procesar: (\d+)", bloque)
    if m:
        r["main_total"] = m.group(1)
    m = re.search(r"Resumen: (\d+)/(\d+) avisos procesados correctamente", bloque)
    if m:
        r["main_resumen"] = f"{m.group(1)}/{m.group(2)} avisos"
    m = re.search(r"Resumen PLANTACIONES: (\d+)/(\d+) filas OK", bloque)
    if m:
        r["main_resumen"] = f"{m.group(1)}/{m.group(2)} filas"
    m = re.search(r"Resumen EEVV: (\d+) OK, (\d+) con error", bloque)
    if m:
        r["main_resumen"] = f"{m.group(1)} OK / {m.group(2)} error"
    m = re.search(r"OK: (\d+)/(\d+)", bloque)
    if m:
        r["main_resumen"] = f"{m.group(1)}/{m.group(2)} filas OK"
    return r


def main():
    p = argparse.ArgumentParser(description="Alerta/STATUS post-corrida")
    p.add_argument("--log", default="scheduler.log",
                   help="archivo de log a analizar (default: scheduler.log)")
    p.add_argument("--flujo", default="arbolado",
                   help="nombre del flujo para los archivos de salida (default: arbolado)")
    args = p.parse_args()

    scheduler_log = Path(args.log)
    flujo = args.flujo

    bloque = leer_ultimo_bloque(scheduler_log)
    if not bloque:
        print(f"ALERTAR: no se encontró {scheduler_log}")
        return

    hubo_error, motivos = analizar(bloque)
    info = extraer_resumenes(bloque)
    fecha = datetime.now().strftime("%Y-%m-%d_%H-%M")

    if hubo_error:
        archivo = DESKTOP / f"ALERTA_{flujo}_{fecha}.txt"
        contenido = [
            "=" * 60,
            f"ALERTA — La corrida automática de '{flujo}' tuvo problemas.",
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
            f"  - main exit: {info.get('main_exit', '?')}",
            f"  - main resumen: {info.get('main_resumen', 'no encontrado')}",
        ])
        if "canc_exit" in info:
            contenido.append(f"  - _cancelar_denegados.py exit: {info['canc_exit']}")
        contenido.extend([
            "",
            "Ver detalle completo en:",
            f"  {scheduler_log.resolve()}",
            f"  {Path('arbolado.log').resolve()}",
            "",
            "Si la falla fue preflight: verificar VPN + SAP GUI + login antes de la próxima corrida.",
            "Si fue otro motivo: revisar el log y ejecutar manualmente el script tras corregir.",
            "=" * 60,
        ])
        archivo.write_text("\n".join(contenido), encoding="utf-8")
        print(f"ALERTA creada: {archivo}")

        # Intentar popup con PowerShell (no bloqueante)
        try:
            import subprocess
            mensaje = f"Corrida '{flujo}' con errores. Ver Escritorio."
            cmd = [
                "powershell", "-NoProfile", "-Command",
                f"Add-Type -AssemblyName PresentationFramework; "
                f"[System.Windows.MessageBox]::Show('{mensaje}','GCBA {flujo} - ALERTA','OK','Warning') | Out-Null"
            ]
            subprocess.Popen(cmd, creationflags=0x00000008)
        except Exception as e:
            print(f"(no se pudo popup: {e})")
    else:
        archivo = DESKTOP / f"ESTADO_{flujo}.txt"
        contenido = [
            f"OK — última corrida {flujo}: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"  main: {info.get('main_resumen', 'sin pendientes')}",
        ]
        if "canc_exit" in info:
            contenido.append(f"  cancelados exit: {info['canc_exit']}")
        contenido.append(f"  log: {scheduler_log.resolve()}")
        archivo.write_text("\n".join(contenido), encoding="utf-8")
        print(f"ESTADO OK actualizado: {archivo}")

    # Telegram: manda solo si hay casos que no se pudieron cargar. Incluye los
    # salteados (ej. presupuesto duplicado), que no cuentan como error pero
    # necesitan que alguien los destrabe.
    if notificar_corrida is not None:
        if notificar_corrida(flujo, bloque, scheduler_log):
            print("Telegram: alerta enviada")


if __name__ == "__main__":
    main()
