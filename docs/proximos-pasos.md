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

## 6. Testing end-to-end ← PRÓXIMO PASO
**Responsable: Jonathan + Cliente**

Aviso de prueba: **fila 19 — `S00449390/26`** (platano, altura 20, una sola posición, U=AR-PP01, V=AR-RP02)

### Antes de correr el test
- [ ] Esperar respuesta de Guido sobre avisos con múltiples números en col B
  (no bloquea este test, que tiene un solo número)

### Correr el test paso a paso
- [ ] Abrir SAP con VPN conectada, en el menú principal
- [ ] Correr: `python main.py --aviso S00449390/26`
- [ ] El script loguea cada paso; cuando aparezca un warning "calibrar ID", pausar y mapear ese campo
- [ ] Verificar en SAP (IW22): todos los campos de la orden correctos
- [ ] Verificar en SAP (IW36): ARME bien vinculado y liberado
- [ ] Verificar en Drive: cols C, D, E actualizadas correctamente

### Después del test unitario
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
