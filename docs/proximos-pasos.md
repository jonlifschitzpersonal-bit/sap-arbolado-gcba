# Próximos Pasos — GCBA Arbolado Público

Tareas concretas para dejar el proyecto operativo. En orden de prioridad.

---

## 1. ~~Cliente aprueba el PDF del plan~~ ✅
Completado el 29/05/2026.

---

## 2. ~~Confirmar acuerdos económicos~~ ⏳
**Responsable: Jonathan + Cliente**

- [ ] Setup: $ _____ USD
- [ ] Mensual: $ _____ USD/mes

---

## 3. ~~Setup del entorno en la compu con SAP~~ ✅
Completado el 29/05/2026.

- [x] Python 3.11.9 instalado (via winget)
- [x] Dependencias instaladas: `gspread`, `google-auth`, `pyautogui`, `python-dotenv`, `pywin32`

---

## 4. ~~Configurar acceso a Google Drive API~~ ✅
Completado el 29/05/2026.

- [x] `credentials.json` en la carpeta del proyecto
- [x] Planilla compartida con la cuenta de servicio (rol Editor)
- [x] Conexión verificada: dry-run detecta 141 avisos INIC correctamente

---

## 5. ~~Desarrollar script de automatización~~ ✅ (parcial)

- [x] `drive_client.py`: lee PUNTUALES, filtra INIC, agrupa por aviso, escribe resultados
- [x] `main.py`: orquestador con logging, modo `--dry-run` y `--aviso`
- [x] Bug corregido: `procesar_iw22` retorna tupla, `main.py` ya la desempaqueta correctamente
- [x] `sap_client.py`: reescrito con SAP Scripting API (win32com)
- [x] IDs SAP mapeados para pantalla principal de IW22
- [ ] IDs de popups internos (Crear orden, Oper, Ampliación, Emplazamiento) — calibrar en testing
- [ ] IDs de IW36 — calibrar en testing

---

## 6. Testing end-to-end ✅ (IW22) / ⚠️ (IW36)
**Responsable: Jonathan + Cliente**

- [x] **IW22 completo funciona** en avisos frescos: aviso→PLAN→VERI→crear orden→fechas→Oper(claves U/V)→Ampliación→Emplazamiento→VERI/PROG→guardar→Drive. Validado: S00460626 (orden 408327407/ARME 408327408), S00462133 (408327409/408327411).
- [x] Verificado en Drive: cols C/D/E se actualizan.
- [ ] **IW36/ARME flaky** — a veces "Complete campos obligatorios": el título queda vacío y Cl.actv.PM (`ILART`) queda en `'?'` porque SAP rechaza `PPU` para el ARME. **Bloqueado: confirmar con Guido qué Cl.actv.PM va en el ARME.**

### ⏳ Preguntas YA ENVIADAS a Guido (29/05/2026) — esperando respuesta
> La próxima sesión probablemente arranca con estas respuestas. Al recibirlas, aplicar y tildar.
- [ ] **Cl.actv.PM del ARME** (PPU es rechazado, queda en `?`) → setear `ILART` del ARME con el valor correcto
- [ ] **Popup "Tomar texto estándar"**: ¿Sí o No? (hoy "No") → ajustar `_manejar_popup_texto_estandar` si dice Sí
- [ ] **Emplazamiento**: confirmar campo `ILOA-EQFNR` y formato `MM/AAAA` → ajustar `_completar_emplazamiento` si cambia
- [ ] **Limpiar** órdenes/ARMEs de prueba en producción [Guido] — ver lista en `docs/sesiones/sesion-05_2026-05-29.md`
- [ ] **¿Entorno de prueba/QA?** Cada corrida crea orden real [Guido]

### Después de cerrar IW36
- [ ] Test con aviso de múltiples posiciones
- [ ] Test día completo (todos los INIC)

---

## 7. Configurar scheduler 8:30 AM
**Responsable: Jonathan**

- [ ] Crear tarea en Windows Task Scheduler
- [ ] Verificar que corra sin usuario logueado
- [ ] Definir comportamiento si VPN no está conectada

---

## 8. Validación en producción
**Responsable: Jonathan + Cliente**

- [ ] Monitorear logs durante 5 días hábiles
- [ ] Confirmar con el equipo que las órdenes en SAP son correctas
- [ ] Ajustar detalles que surjan
- [ ] Entrega formal y cierre
