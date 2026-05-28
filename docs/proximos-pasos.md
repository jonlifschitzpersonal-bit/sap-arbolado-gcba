# Próximos Pasos — GCBA Arbolado Público

Tareas concretas para dejar el proyecto operativo. En orden de prioridad.

---

## 1. Cliente aprueba el PDF del plan
**Responsable: Jonathan → Cliente**

Mandar el PDF `Plan_Automatizacion_Arbolado_Puntuales.pdf` al cliente (GCBA) para revisión y aprobación. El documento incluye el flujo completo, las reglas de negocio y los beneficios esperados.

- [ ] Enviar el PDF al cliente
- [ ] Recibir confirmación de que el flujo está correcto
- [ ] Acordar precio (setup + mensual)

---

## 2. Confirmar acuerdos económicos
**Responsable: Jonathan + Cliente**

Definir y documentar el pricing antes de arrancar el desarrollo.

- [ ] Setup: $ _____ USD
- [ ] Mensual: $ _____ USD/mes

---

## 3. Acceso a la computadora con SAP
**Responsable: Jonathan + Cliente**

La automatización corre en la computadora del cliente que tiene SAP instalado (diferente a la Mac de Jonathan). Coordinar acceso para instalar y configurar el script.

- [ ] Confirmar sistema operativo de la compu con SAP (Windows / Mac)
- [ ] Definir cómo Jonathan accede: sesión remota (TeamViewer, AnyDesk) o presencial

---

## 4. Setup del entorno en la compu con SAP
**Responsable: Jonathan**

Instalar todo lo necesario en la computadora con SAP:

```bash
# Instalar Python 3.x si no está instalado
# Instalar dependencias
pip install gspread google-auth pyautogui pillow pytesseract python-dotenv
```

- [ ] Python 3.x instalado
- [ ] Dependencias instaladas
- [ ] Archivo `Flujo_Completo_Arbolado_Puntuales.pdf` copiado como referencia

---

## 5. Configurar acceso a Google Drive API
**Responsable: Jonathan**

Para que el script pueda leer y escribir la planilla `seguimiento arbolado 2026`:

- [ ] Crear proyecto en Google Cloud Console
- [ ] Habilitar Google Sheets API y Google Drive API
- [ ] Generar service account y descargar JSON de credenciales
- [ ] Compartir la planilla del Drive con el email del service account
- [ ] Guardar el JSON en `.env` o como archivo de credenciales

---

## 6. Desarrollar el script de automatización
**Responsable: Jonathan**

Desarrollar los módulos en orden:

- [ ] `drive_client.py`: leer planilla, filtrar INIC, agrupar avisos con múltiples posiciones
- [ ] `sap_client.py`: automatizar IW22 completo (incluyendo Oper, Ampliación, Emplazamiento)
- [ ] `sap_client.py`: automatizar IW36 completo (ARME, estados, banderita)
- [ ] `drive_client.py`: escribir resultados en cols C, D, E
- [ ] `main.py`: orquestador con logging y manejo de errores

---

## 7. Testing end-to-end
**Responsable: Jonathan + Cliente**

Probar sobre datos reales con supervisión del cliente:

- [ ] **Dry-run**: correr el script con el flag `--dry-run` para verificar qué filas procesaría sin tocar SAP ni Drive
- [ ] **Test fila única**: procesar el aviso más antiguo con estado INIC y verificar resultado
  - [ ] Verificar en SAP (IW22): todos los campos de la orden son correctos
  - [ ] Verificar en SAP (IW36): el ARME está bien vinculado y liberado
  - [ ] Verificar en Drive: cols C, D, E actualizadas correctamente
- [ ] **Test múltiples posiciones**: procesar un aviso que tenga 2+ filas en el Drive
- [ ] **Test día completo**: procesar todas las filas INIC disponibles

---

## 8. Configurar scheduler 8:30 AM
**Responsable: Jonathan**

Configurar que el script se ejecute automáticamente todos los días a las 8:30 AM en la computadora con SAP.

- [ ] Crear tarea en Windows Task Scheduler (o cron en Mac)
- [ ] Verificar que la tarea corra aunque no haya usuario logueado
- [ ] Definir qué pasa si la VPN no está conectada (reintento o notificación)

---

## 9. Validación en producción
**Responsable: Jonathan + Cliente**

Primera semana de funcionamiento autónomo con supervisión:

- [ ] Monitorear los logs diarios durante 5 días hábiles
- [ ] Confirmar con el equipo que las órdenes en SAP son correctas
- [ ] Ajustar cualquier detalle que surja
- [ ] Entrega formal y cierre del proyecto
