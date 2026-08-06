# Contexto del Proyecto — GCBA Arbolado Público

> **Histórico. No refleja el estado actual.** Describe el proyecto como era en mayo de 2026, con
> un solo flujo (puntuales) y corrida a las 8:30. Hoy son 7 flujos con otros horarios: ver el
> `CLAUDE.md` y [`estado.md`](estado.md). Sirve para entender el problema original y el negocio.

## El cliente
Gobierno de la Ciudad de Buenos Aires (GCBA), área de arbolado público de la Comuna. El equipo gestiona todas las prestaciones relacionadas con árboles en la vía pública: podas, extracciones, plantaciones, cortes de raíz y emergencias. Trabajan con una empresa contratista (Roblox) a quien le emiten órdenes de servicio y verifican los trabajos realizados.

## El problema
El equipo tiene un proceso diario manual: cada mañana a las 8:30 AM, un operador (Ale u otro integrante) revisa la planilla del Drive, identifica los reclamos de vecinos nuevos (estado INIC), y crea manualmente una a una las órdenes de trabajo en SAP (transacciones IW22 e IW36). El proceso es repetitivo, lleva tiempo y está sujeto a errores de tipeo u omisión.

## Lo que automatiza este agente

**Prestación automatizada:** Puntuales (reclamos de poda de vecinos)

**Flujo:**
1. Conectar VPN FortiClient → login SAP GUI
2. Leer planilla Drive `seguimiento arbolado 2026`, solapa `puntuales`
3. Filtrar filas con col E = `INIC` y col O ∈ `aceptado / segunda posición / tercera posición`
4. Por cada aviso único: crear orden en SAP (IW22) con todos los campos
5. Crear ARME vinculado (IW36)
6. Actualizar Drive: número de orden (col C), número de ARME (col D), estado PROG (col E)

**Regla clave:** Si el mismo número de aviso se repite en col B → una sola orden + un solo ARME para todas esas filas.

## Sistemas involucrados
| Sistema | Acceso |
|---|---|
| Google Drive | Cuenta Gmail de Jonathan (acceso de edición) |
| SAP GUI (desktop) | Computadora del cliente con VPN FortiClient |
| VPN FortiClient | Usuario 27420766403 |

## Acuerdos económicos
| Concepto | Monto |
|---|---|
| Setup | — (a confirmar) |
| Mensual | — (a confirmar) |

## Primer contacto
- Fecha: 28/05/2026
- Participantes: Jonathan Lifschitz, Guido (equipo GCBA)
- Formato: Videollamada de relevamiento del proceso
