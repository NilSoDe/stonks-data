# Hallazgos de la auditoría

Estados: **demostrado** (con evidencia reproducible), **pendiente** (indicio que hay que medir en la fase indicada),
**refutado**. Los hallazgos H vienen de la auditoría forense de fase 1 (12/12/2026). Los F0 son de esta Fase 0.
Nada de esto cambia todavía la estrategia: es diagnóstico.

## Fase 0 (congelar y reproducir)

| ID | Hallazgo | Evidencia | Estado | Se trata en |
| --- | --- | --- | --- | --- |
| F0-01 | `afinar.stats()` normaliza por el patrimonio del primer día: el 20.495 publicado es en realidad 20.474,01 USD. Afecta a los 720 resultados de `afinado.json`. | `fase0/DISCREPANCIA_20495_vs_20474.md`, E0001 | demostrado | Fase 3 (motor independiente) |
| F0-02 | La caché de precios no está en Git ni la genera código versionado: script auxiliar suelto y BIL, SHY, IWM y SPY_LARGO añadidos a mano. Sin la copia congelada no se puede reproducir exactamente. | `fase0/manifest_entradas.csv`, `auxiliares/` de la copia congelada | demostrado | Fase 0 (copia congelada) y Fase 2 |
| F0-03 | Rangos y columnas de BIL, SHY, IWM y SPY_LARGO solo se pueden inferir de la forma de la caché (IWM y SPY_LARGO desde 2020-01-02 sin acciones corporativas; BIL y SHY desde 2020-09-01). | Inspección de `prices.pkl` | demostrado | Fase 2 |
| F0-04 | Versiones sin fijar: yfinance, pandas y numpy no estaban fijados en ningún sitio. Las del cálculo original no se registraron. | `fase0/entorno.json` | demostrado | Fase 0 (`requirements-auditoria.txt`) |
| F0-05 | Los zips trimestrales de la SEC no se guardaron: solo queda `candidatas.json`, derivado de ellos. | Workflow `backtest.yml`, `fase0/manifest_entradas.csv` | demostrado | Fase 1 (se vuelven a descargar y se congelan) |
| F0-06 | `afinado_elegidas.json` lo generó un script suelto no versionado. Sus números sí se reproducen con `afinar.run()`. | E0001 `comprobaciones` | demostrado | Fase 3 |
| F0-07 | `meta.json` contiene `shortPercentOfFloat`, pero el backtest pone `short_float_pct` siempre vacío. Es correcto que no lo use (sería un dato de hoy), pero la puntuación del backtest no es la del mail real. | `meta.json`, `simulate.py` | demostrado | Fase 5 |
| F0-08 | Deriva de la descarga nueva de Yahoo frente a la congelada. | `comparaciones/C001_E0002_vs_E0001/` | ver informe de cierre | Fase 2 |

## Fase 1 forense (heredados, pendientes de medir con datos independientes)

| ID | Hallazgo | Evidencia de fase 1 | Estado | Se trata en |
| --- | --- | --- | --- | --- |
| H01 | Supervivencia: 2.306 de 11.941 candidatas (19,3 %, 896 tickers) no tienen precios en Yahoo. Por año: 40 % (2021), 29 %, 22 %, 16 %, 10 %, 6 % (2026). | `puntuadas.json` | demostrado (el sesgo); efecto sin medir | Fase 2 (veredicto probablemente INCONCLUSO: no hay precios gratuitos de deslistadas) |
| H02 | El filtro de float usa el float de hoy (810 descartadas por float < 50 %, 939 sin dato). | `simulate.score_all`, `meta.json` | demostrado | Fase 1 (XBRL `EntityPublicFloat` con fecha de publicación) |
| H03 | Capitalización = acciones de Yahoo × precio ajustado por splits: 238 fichas válidas superan 100.000 M USD y 16 superan 1 billón. 481 fichas válidas tienen un split posterior (325 inversos). | `puntuadas.json` | demostrado | Fase 1 y 2 |
| H04 | Precio del insider frente a precio ajustado: 403 fichas con `importe_nd`; en la cartera, 52 operaciones con `importe_nd` y 48 con split posterior (-638 USD). | `operaciones_afinada_reproducidas.csv` (fase 1) | demostrado | Fase 2 |
| H05 | Más de 1.100 configuraciones probadas (no 300) y la final se eligió después de ver 2024-2026. La mejor por Calmar de entrenamiento era otra (★★★ 2 %, spy200, stop -15 %, BIL). | `afinado.json`, historial del hilo | demostrado | Fases 6 y 7 |
| H06 | Concentración: P&L cerrado 4.916 USD en 537 operaciones (47,7 % ganadoras; mediana -0,82 % neta de comisiones, -0,62 % bruta según fase 1). Sin las 5 mejores: 3.211; sin 10: 2.023; sin 20: 301; sin 50: -2.969. Las 20 abiertas al final: -347. | E0001 `operaciones.csv` reproduce 4.915,67, -347,04 y los recortes sin las mejores | demostrado | Fase 5 |
| H07 | Las señales aportan unos 4.570 USD de la ganancia de 10.474; el resto viene del efectivo aparcado en SPY/BIL. | fase 1 | pendiente de rehacer con el motor independiente | Fases 3 y 5 |
| H08 | Temporización del motor: compra en la apertura con un tamaño calculado con el patrimonio al cierre; el dinero de las ventas al cierre financia compras de esa misma apertura; el efectivo que se invierte en la apertura cobra además el rendimiento apertura-cierre de SPY/BIL. | `afinar.run()` | demostrado (por lectura de código) | Fase 3 (tests) |
| H09 | Posiciones de valores que dejan de cotizar durante el plazo: la ruta de precios se rellena con el último cierre, así que salen al último precio conocido. | `afinar.py` (`ffill`) | pendiente | Fase 2 |
| H10 | Costes: 0,10 % por lado y en USD, frente al modelo aprobado de 1 EUR por orden y divisa base EUR. | `afinar.py` (`FEE`) | demostrado | Fase 4 |
| H11 | Filtro de mercado y activos de aparcamiento (IWM, BIL) añadidos a mano a la caché. | F0-02 | demostrado | Fase 2 |
