# Incidentes — registro y scripts de corrección puntual

Scripts de una sola vez que corrigieron datos en el Sheet tras un incidente. Se
conservan como registro; **no** forman parte de la corrida diaria.

| Script | Fecha | Qué corrigió | Doc |
|---|---|---|---|
| `fix_sheet_sesion18.py` | 10/06/2026 | Desfase de filas: la cancelación de denegados marcó `CANC` sobre aceptados (alguien editó el Sheet durante la corrida 13:00). Realineó col E de 9 filas con la realidad de SAP. | `../sesiones/archivo/sesion-18_2026-06-10.md` |

## Safeguard permanente (para que no vuelva a pasar)

El que evita la recurrencia **no** es un script de esta carpeta, es el código:

- `drive_client.localizar_filas_para_escribir(all_rows, posiciones)` — antes de
  escribir al Sheet por nº de fila, verifica que la col B siga siendo el aviso
  esperado; si hubo desfase, reubica por (aviso + estado INIC); si no puede
  reubicar con seguridad, no escribe y reporta.
- Usado en `drive_client.escribir_resultados` (puntuales) y
  `_cancelar_denegados.escribir_cancelado` (cancelados).
- Si se agregan nuevos flujos que escriben al Sheet por nº de fila, aplicar el
  mismo patrón.
