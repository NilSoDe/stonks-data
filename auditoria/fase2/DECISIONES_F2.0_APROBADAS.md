# Decisiones F2.0 aprobadas (12/12/2026, 19:05 UTC)

Registro de las 16 decisiones de `F2.0_DIAGNOSTICO_Y_ESPECIFICACION.md` tal como quedaron aprobadas, con las modificaciones introducidas en la revisión. Donde una decisión aprobada difiere de la propuesta de F2.0, manda este documento.

Etiquetas obligatorias en todos los resultados:

- **Stonks Original**: el sistema tal como está en `1ccd517` (reglas, datos y contabilidad originales).
- **Stonks Reconstruido**: el motor independiente con las reglas aprobadas aquí.
- **Stonks Sensibilidad**: cualquier variante que cambie un dato o una regla para medir su efecto. La versión sin filtro de float es una desviación declarada y no se presenta como validación completa.

| ID | Decisión aprobada | Cambio respecto a la propuesta |
| --- | --- | --- |
| D1 | La confirmación de 3 cierres del filtro IWM es la versión operativa principal. La versión sin confirmación se usa para reproducir el original. | Aprobada |
| D2 | La deduplicación conservadora es la principal. Los vínculos ambiguos no se agrupan automáticamente: se conservan como inciertos y aparecen en las sensibilidades. | Modificada: nada ambiguo se agrupa en la versión principal |
| D3 | Solo acciones ordinarias de la clase cotizada. | Aprobada |
| D4 | Propiedad directa e indirecta agrupadas correctamente; las compras conjuntas cuentan una vez cuando representan la misma compra económica. Se mantiene el criterio original de directivo o consejero. | Aprobada |
| D5 | La sustitución de un Form 4 por su 4/A se hace por línea y por información modificada. Una enmienda no sustituye automáticamente todas las líneas del original. Se conservan ambas versiones y su trazabilidad temporal. | Modificada: nivel de línea y campo |
| D6 | Los analistas son un análisis separado. Se distingue el histórico archivado en su momento de las descargas posteriores con fechas antiguas, que no son verificables point-in-time. El resultado principal no puede depender de este filtro. | Modificada |
| D7 | BIL se mantiene como referencia histórica en EE. UU. y se añade un comparador UCITS. Se distingue el benchmark teórico de la alternativa invertible. | Modificada: se añade UCITS |
| D8 | Cuenta multidivisa, saldo en USD y valoración diaria en EUR (tipo BCE). | Aprobada |
| D9 | Sin filtro de float en la versión reconstruida principal, como desviación declarada. El float actual y la estimación XBRL solo se usan en sensibilidades. | Aprobada con aclaración |
| D10 | Derecho al dividendo en la fecha ex; el efectivo llega en la fecha de pago efectiva. No se adelanta la disponibilidad del efectivo. | Modificada |
| D11 | El placebo controla capitalización, liquidez, drawdown, fecha y universo de selección, y documenta su propio sesgo de supervivencia. | Modificada |
| D12 | Permisos mínimos; los workflows de fuentes externas van separados del workflow de la SEC; no se introducen datos privados en el repositorio público. | Modificada |
| D13 | Acciones enteras en el escenario principal; fraccionarias como sensibilidad. | Aprobada |
| D14 | Octubre de 2017 a septiembre de 2021 queda sellado hasta que el motor, la configuración y los criterios de evaluación estén congelados. Se abre una sola vez. | Aprobada |
| D15 | Informe al final de cada bloque y espera de aprobación antes del siguiente. | Aprobada |
| D16 | El motor independiente debe reproducir el 100 % de las operaciones del original y reconciliar el patrimonio hasta el céntimo. Cualquier diferencia se explica individualmente. No se acepta una tolerancia del 1 %. | Modificada: sin tolerancia |

## Condiciones adicionales

1. **Supervivencia.** Los escenarios B y C son sensibilidades hipotéticas, no backtests. Se acompañan de un análisis de punto de equilibrio: qué rentabilidad tendrían que tener las operaciones ausentes para eliminar la ventaja frente al comparador principal.
2. **Etiquetado.** Todo resultado se presenta como Stonks Original, Stonks Reconstruido o Stonks Sensibilidad.

## Autorización vigente

F2.1 (deduplicación y clasificación) autorizado. Sin backtest y sin optimizar parámetros. Al terminar F2.1 se presenta el informe de cierre y se espera aprobación antes de F2.2.
