# Bitácora de sesiones

Un archivo por sesión de trabajo, en orden cronológico. Cada uno documenta **qué se hizo, qué se
descubrió y en qué estado quedó SAP y el código**.

Convención: `sesion-NN_AAAA-MM-DD.md`

> **No hace falta leer esto al empezar una sesión.** El estado vivo está en `../estado.md` y las
> reglas en el `CLAUDE.md`. Este índice sirve para **ir a buscar** una sesión puntual cuando hace
> falta saber *por qué* algo se hizo de determinada manera. Buscar por palabra clave antes de abrir
> archivos.

Las sesiones **1 a 33** (mayo–junio 2026) están en [`archivo/`](archivo/). Las de julio en adelante
quedan en esta carpeta.

## Índice

### Agosto 2026
- [Sesión 41 — 06/08](sesion-41_2026-08-06.md) — falso positivo de Telegram: **toda falla de Agrandar plantera se reportaba como Plantaciones** (ancla laxa en `HEADERS`) + flujo propio para el backup del Sheet
- [Sesión 40 — 03/08](sesion-40_2026-08-03.md) — recuperación de las corridas perdidas (máquina apagada) + **alertas por Telegram** para los 3 proyectos + incidente con `--help` en Rubro B

### Julio 2026
- [Sesión 39 — 30/07](sesion-39_2026-07-30.md) — **guarda anti-duplicado en EEVV** (file_id del PDF) + **guarda Q29 en extracciones** (avisos ya cerrados en SAP)
- [Sesión 38 — 27/07](sesion-38_2026-07-27.md) — aceptar plantaciones: **Caso D** (aceptar ARMEs ya creados) + fix del campo clasif. obligatorio
- *Sesión 37 — 24/07* — **multi-aviso en la col C** de aceptar plantaciones (sin archivo propio; documentada en [`../flujo-aceptar-plantaciones.md`](../flujo-aceptar-plantaciones.md))
- [Sesión 36 — 17/07](sesion-36_2026-07-17.md) — plantaciones: **fallo 24/24 por corrimiento de columnas** → resolución por header
- [Sesión 35 — 17/07](sesion-35_2026-07-17.md) — **cancelación de extracciones** (`_cancelar_denegados_extracciones.py`)
- [Sesión 34 — 07/07](sesion-34_2026-07-07.md) — revisión completa + **smart-chip que rompía la col L de EEVV**

### Junio 2026 — [`archivo/`](archivo/)
- [Sesión 33 — 30/06](archivo/sesion-33_2026-06-30.md) — revisión completa + corrida manual de todos los flujos
- [Sesión 32 — 29/06](archivo/sesion-32_2026-06-29.md) — revisión completa + corrida manual de puntuales
- [Sesión 31b — 29/06](archivo/sesion-31_2026-06-29.md) — corrida manual de puntuales (la de las 13:00 no corrió)
- [Sesión 31a — 26/06](archivo/sesion-31_2026-06-26.md) — pedido de Guido por WhatsApp
- [Sesión 30 — 25/06](archivo/sesion-30_2026-06-25.md) — revisión completa + **reporte mensual automático**
- [Sesión 29 — 25/06](archivo/sesion-29_2026-06-25.md) — fila 516: **aviso mal clasificado** → `_cambiar_prestacion.py`
- [Sesión 28 — 25/06](archivo/sesion-28_2026-06-25.md) — el "0 pendientes" de EEVV → filtro ampliado a `realizado`
- [Sesión 27 — 25/06](archivo/sesion-27_2026-06-25.md) — cargar las 17 filas de aceptar plantaciones salteadas en la sesión 25
- [Sesión 26 — 24/06](archivo/sesion-26_2026-06-24.md) — **reporte diario consolidado** + nomenclatura de cara al cliente + verificación de estructura con 0 pendientes
- [Sesión 25 — 24/06](archivo/sesion-25_2026-06-24.md) — **flujo ACEPTAR PLANTACIONES** completo, 3 casos calibrados en vivo
- [Sesión 24 — 23/06](archivo/sesion-24_2026-06-23.md) — revisión completa + corrida manual de puntuales
- [Sesión 23 — 19/06](archivo/sesion-23_2026-06-19.md) — revisión completa + corrida manual de puntuales
- [Sesión 22 — 16/06](archivo/sesion-22_2026-06-16.md) — verificación de la automática + **reset SAP robusto**
- [Sesión 21 — 11/06](archivo/sesion-21_2026-06-11.md) — **EEVV: agrupación por nº de presupuesto**
- [Sesión 20 — 11/06](archivo/sesion-20_2026-06-11.md) — **falso positivo en la cancelación de denegados** → verificación post-grabado
- [Sesión 19 — 11/06](archivo/sesion-19_2026-06-11.md) — corrida masiva de extracciones de junio (8/10)
- [Sesión 18 — 10/06](archivo/sesion-18_2026-06-10.md) — incidente de las 13:00 → **escritura al Drive defensiva** + backup del Sheet
- [Sesión 17 — 10–11/06](archivo/sesion-17_2026-06-10.md) — **flujo EXTRACCIONES** + calibración de Criticidad
- [Sesión 16 — 09/06](archivo/sesion-16_2026-06-09.md) — infra: scheduler, **keep-alive de SAP**, cronograma en el Sheet
- [Sesión 15 — 08/06](archivo/sesion-15_2026-06-08.md) — **flujo EEVV** end-to-end
- [Sesión 14 — 05/06](archivo/sesion-14_2026-06-05.md) — **flujo PLANTACIONES** end-to-end (sub-casos A/B/C)
- [Sesión 13 — 05/06](archivo/sesion-13_2026-06-05.md) — avisos que llegan de SUACI con `Grupo planif. = ARS` → parche a `ARP`
- [Sesión 12 — 04/06](archivo/sesion-12_2026-06-04.md) — bug: `procesar_iw36` devolvía el nº de la madre → **falso positivo de ARME**
- [Sesión 11 — 03/06](archivo/sesion-11_2026-06-03.md) — **regla U/V por defecto** + reset a menú principal entre avisos
- [Sesión 10 — 02/06](archivo/sesion-10_2026-06-02.md) — corrida diaria programada + incidente de las 13:00
- [Sesión 9 — 01/06](archivo/sesion-09_2026-06-01.md) — **flujo de cancelación de avisos denegados** (33/33 en producción)

### Mayo 2026 — [`archivo/`](archivo/)
- [Sesión 8 — 30/05](archivo/sesion-08_2026-05-30.md) — corrida masiva de 118 avisos + fix del filtro sin tildes + reparación de 35 órdenes incompletas
- [Sesión 7 — 29/05](archivo/sesion-07_2026-05-29.md) — primeras corridas masivas (2 lotes de 10) + reporte PDF por día + skip list
- [Sesión 6 — 29/05](archivo/sesion-06_2026-05-29.md) — respuestas de Guido + liberación del ARME → flujo 100% completo
- [Sesión 5 — 29/05](archivo/sesion-05_2026-05-29.md) — IW22 end-to-end + IW36 calibrado
- [Sesión 4 — 29/05](archivo/sesion-04_2026-05-29.md) — Ampliación / Emplazamiento / estados + primer end-to-end de IW22
- [Sesión 3 — 29/05](archivo/sesion-03_2026-05-29.md) — calibración en vivo de IW22 contra producción
- [Sesión 2 — 29/05](archivo/sesion-02_2026-05-29.md) — setup del entorno + código + dry-run
- [Sesión 1 — 28/05](archivo/sesion-01_2026-05-28.md) — relevamiento y documentación
