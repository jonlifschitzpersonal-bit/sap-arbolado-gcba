# Flujo completo — Arbolado Puntuales
## Carga diaria de órdenes SAP desde Google Drive

---

## Acceso a sistemas

### 1. Conectar VPN
- Abrir **FortiClient VPN**
- Usuario: `27420766403`
- Contraseña: `cORONELDIAZ40+`

### 2. Ingresar a SAP
- Abrir **SAP GUI**, seleccionar **GCBA (ERP - PRD) HA**
- Usuario: `20441579889`
- Contraseña: `Comuna2215/`
- Si aparece pantalla de sesiones → seleccionar **"Continuar con esta entrada al sistema sin finalizar las entradas existentes"**
- Volver al menú principal

---

## Drive — Planilla de referencia

**Archivo:** `seguimiento arbolado 2026` → solapa `puntuales`

| Columna | Contenido |
|---------|-----------|
| B | Número de aviso (se usa en IW22) |
| C | Número de orden ARRE (se llena después de IW22) |
| D | Número de ARME (se llena después de IW36) |
| E | Estado (`INIC` = procesar / `PROG` = terminado) |
| O | Condición del relevamiento |
| Q | Especie del árbol |
| R | Altura |
| U | Clave de operación poda |
| V | Clave de retiro de poda |

---

## Reglas antes de empezar

1. **Filtrar** filas donde col E = `INIC` **y** col O = `aceptado`, `segunda posición` o `tercera posición`.
   Desde el 21/12/2026 (Alexis) la col E **vacía** cuenta igual que `INIC` en la 1ª posición (`aceptado`),
   si la fila está en fondo blanco y el reclamo no tiene ARRE ni ARME en ninguna fila
2. **No cargar** si col O dice `denegado` o `cancelado`
3. Si el **mismo número de aviso** aparece en varias filas → es **una sola orden** y **un solo ARME**. Se escriben los mismos números en todas esas filas
4. **Fechas de la orden:** primer día del mes en curso hasta último día del mes en curso

---

## PARTE A — Crear orden en SAP (transacción IW22)

**Repetir por cada número de aviso único con estado INIC:**

### Paso 1 — Abrir el aviso
1. En el campo de transacción SAP, escribir **`IW22`** → Enter
2. Hacer clic en el campo del número de aviso
3. Pegar el número de aviso (columna B del Drive)
4. Presionar **Enter → Enter**

### Paso 2 — Modificar título y estado
5. Al final del campo título, agregar **` PPU`** → el título queda: `[título original] PPU`
6. Hacer clic en el botón **Estatus** (ícono de información, arriba a la derecha)
7. Doble clic en **INIC** → confirmar

### Paso 3 — Guardar y re-abrir
8. Volver atrás (flecha ←)
9. **Guardar** (Ctrl+S o botón guardar)
10. Volver a escribir **`IW22`** → Enter
11. Hacer clic en el campo del número de aviso → pegar el mismo número → Enter → Enter

### Paso 4 — Crear la orden desde el aviso
12. Ir al menú **Orden → Crear**
13. Ingresar:
    - Clase de orden: **`ARRE`**
    - Puesto de trabajo responsable: **`C14-0001`**
14. Hacer clic en **Continuar** → Enter → Enter

### Paso 5 — Completar datos de la orden
15. Campo **Cl. actv. PM** (Clase de Actividad PM) = **`PPU`**
16. Fecha de inicio = **primer día del mes** (ej: `01.05.2026`)
17. Fecha de fin = **último día del mes** (ej: `31.05.2026`)

### Paso 6 — Cargar operaciones (pestaña Oper)
18. Ir a la pestaña **Oper**
19. **Primero**, por cada posición del aviso, agregar una fila:
    - Clave: valor de columna **U** de esa posición
    - Duración: **1**
20. **Después**, por cada posición del aviso, agregar una fila:
    - Clave: valor de columna **V** de esa posición
    - Duración: **1**

> **Ejemplo con 2 posiciones:** fila U-pos1 · fila U-pos2 · fila V-pos1 · fila V-pos2

### Paso 7 — Ampliación (por cada fila U)
21. Seleccionar la primera fila U con el botón de selección → la fila queda resaltada en naranja
22. Ir a **Ampliación**
23. En **Clave de campo**: escribir **`ARB-DG`** → Enter
24. Completar:
    - **Especie**: valor de columna Q de esa posición
    - **Altura de poda**: valor de columna R de esa posición
25. Volver atrás (botón verde)
26. Repetir pasos 21–25 para cada fila U adicional

### Paso 8 — Emplazamiento (por cada fila U)
27. Seleccionar la primera fila U → ir a **Emplazamiento**
28. El emplazamiento ya viene precargado (`0022`, área de empresas C14)
29. En **Campo de clasificación**: escribir `MM/AAAA` (ej: **`05/2026`**)
30. Volver atrás
31. Repetir pasos 27–30 para cada fila U adicional

### Paso 9 — Cambiar estados y guardar
32. Botón **Estatus** → doble clic en **VERI** → confirmar
33. Botón **Estatus** → doble clic en **PROG** → confirmar
34. Volver atrás → **Guardar**
35. Copiar el número de orden generado
36. En el Drive: pegar ese número en la **columna C** de todas las filas que tienen el mismo número de aviso

---

## PARTE B — Crear ARME en SAP (transacción IW36)

### Paso 1 — Abrir IW36
1. En el campo de transacción SAP, escribir **`IW36`** → Enter

### Paso 2 — Vincular a la orden
2. Completar:
    - **Clase de orden**: `ARME`
    - **Orden superior**: número de orden (el que se copió en col C)
    - **Orden**: número de orden (el mismo)
3. Presionar **Enter**

### Paso 3 — Completar datos del ARME
4. **Título**: copiar el mismo título de la orden (con PPU al final)
5. **Campo clave add**: `PPU`
6. **Grupo plan**: `ARC`
7. **Responsable puesto de trabajo**: `AR-MA-14`

### Paso 4 — Cambiar estado
8. Botón **Estatus** → doble clic en **INIC** → confirmar
9. Botón **Estatus** → doble clic en **EJEC** → confirmar

### Paso 5 — Liberar y guardar
10. Volver atrás
11. Hacer clic en la **banderita** (botón de liberación)
12. **Guardar**
13. El número de ARME aparece en la barra inferior
14. Copiarlo y pegarlo en la **columna D** del Drive, en todas las filas del mismo aviso

---

## PARTE C — Actualizar Drive

Para todas las filas del Drive que corresponden al aviso procesado:

| Columna | Acción |
|---------|--------|
| C | Pegar número de orden |
| D | Pegar número de ARME |
| E | Cambiar `INIC` por `PROG` |

---

## Resumen de valores fijos en SAP

| Campo | Valor |
|-------|-------|
| Clase de orden (IW22) | `ARRE` |
| Puesto responsable (IW22) | `C14-0001` |
| Cl. actv. PM | `PPU` |
| Clave de campo (Ampliación) | `ARB-DG` |
| Emplazamiento | `0022` — área empresas C14 |
| Clase de orden (IW36) | `ARME` |
| Campo clave add (IW36) | `PPU` |
| Grupo plan (IW36) | `ARC` |
| Responsable (IW36) | `AR-MA-14` |

---

*Documento generado el 28/05/2026*

---

### Varios avisos en la celda — se VINCULAN (Guido 21/08/2026)

Una celda puede traer **dos o tres** avisos (separados por espacio o por salto de línea). **No es un
error y no se saltea:**

1. Todos los avisos tienen que estar en **VERI**. Al principal lo lleva el flujo de siempre; a los
   demás los lleva `_preparar_aviso_secundario` (sólo el status — no les crea orden ni les toca el
   título).
2. La orden se crea desde el **primer** aviso, como siempre.
3. Con la orden ya armada y **antes** de los status VERI/PROG, los demás avisos se pegan en la
   columna *Aviso* de la pestaña **Objetos** (`_vincular_avisos`). SAP autocompleta ubicación técnica
   y descripción.
4. Después de grabar, `verificar_vinculacion` reabre la orden en **IW33** y confirma que quedaron.

**Al aviso secundario no se le inventa la criticidad.** Si SAP la exige para grabarlo, ese aviso no
se vincula y el caso va al PDF de Guido. Lo mismo si ya tiene orden propia o está cancelado: la orden
se crea igual con los avisos que sí llegaron a VERI, y el que quedó afuera se informa.

IDs de la pestaña: `docs/ids-sap-calibrados.md`. Evidencia: `docs/decisiones.md` (raíz).
