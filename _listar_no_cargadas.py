"""Lista las filas de junio de ACEPTAR PLANTACIONES que quedaron SIN cargar, con motivo."""
import aceptar_plantaciones_client as c

SKIP_RIESGO = {"S00630286/26"}      # exige campo Riesgo (Criticidad)
SKIP_CABECERA = {713, 750}          # IW31 cae en "Cabecera central"

def main():
    sheet = c.get_sheet_instance()
    rows = sheet.get_all_values()
    mes = c._mes_actual_nombre()
    data = rows[c.FILA_PRIMER_DATO - 1:]
    no_cargadas = []
    for i, row in enumerate(data):
        ridx = c.FILA_PRIMER_DATO + i
        def col(idx): return row[idx].strip() if idx < len(row) else ""
        estado = c._normalizar(col(c.COL_F_ESTADO))
        if estado not in c.ESTADOS_PROCESABLES:          # ya cargada (REOK/OPER) o cancelada
            continue
        if not c._es_mes_liquidacion_actual(col(c.COL_K_MES_LIQUIDACION), mes):
            continue
        direccion = col(c.COL_B_DIRECCION)
        if not direccion:
            continue
        aviso = col(c.COL_C_AVISO)
        clave_v = col(c.COL_V_CLAVE_1)
        # Motivo
        if not c._clave_valida(clave_v):
            motivo = f"datos incompletos: col V = '{clave_v or '(vacia)'}'"
        elif ridx in SKIP_CABECERA:
            motivo = 'IW31 "Cabecera central: complete campos obligatorios"'
        elif aviso in SKIP_RIESGO:
            motivo = 'exige campo Riesgo (Criticidad) para guardar'
        else:
            motivo = 'no procesada (revisar)'
        no_cargadas.append((ridx, direccion, aviso, clave_v, motivo))

    print(f"\nTOTAL no cargadas (junio): {len(no_cargadas)}\n")
    print(f"{'FILA':>5}  {'COL V':<10}  {'AVISO':<14}  DIRECCION / MOTIVO")
    print("-" * 100)
    for ridx, dire, aviso, clave, motivo in no_cargadas:
        print(f"{ridx:>5}  {clave:<10}  {aviso:<14}  {dire}")
        print(f"{'':>5}  {'':<10}  {'':<14}  -> {motivo}")

if __name__ == "__main__":
    main()
