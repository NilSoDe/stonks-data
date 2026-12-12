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
| H01 | Supervivencia: 2.306 de 11.941 candidatas (19,3 %, 896 tickers) no tienen precios en Yahoo. Por año: 40 % (2021), 29 %, 22 %, 16 %, 10 %, 6 % (2026). Matizado en F1-08: 609 son salidas a bolsa recientes. | `puntuadas.json` | demostrado (el sesgo); efecto sin medir | Fase 2 (veredicto probablemente INCONCLUSO: no hay precios gratuitos de deslistadas) |
| H02 | El filtro de float usa el float de hoy (810 descartadas por float < 50 %, 939 sin dato). | `simulate.score_all`, `meta.json` | demostrado; medido en F1-13 | Fase 2 |
| H03 | Capitalización = acciones de Yahoo × precio ajustado por splits: 238 fichas válidas superan 100.000 M USD y 16 superan 1 billón. 481 fichas válidas tienen un split posterior (325 inversos). | `puntuadas.json` | demostrado; confirmado en F1-12 | Fase 2 |
| H04 | Precio del insider frente a precio ajustado: 403 fichas con `importe_nd`; en la cartera, 52 operaciones con `importe_nd` y 48 con split posterior (-638 USD). | `operaciones_afinada_reproducidas.csv` (fase 1) | demostrado | Fase 2 |
| H05 | Más de 1.100 configuraciones probadas (no 300) y la final se eligió después de ver 2024-2026. La mejor por Calmar de entrenamiento era otra (★★★ 2 %, spy200, stop -15 %, BIL). | `afinado.json`, historial del hilo | demostrado | Fases 6 y 7 |
| H06 | Concentración: P&L cerrado 4.916 USD en 537 operaciones (47,7 % ganadoras; mediana -0,82 % neta de comisiones, -0,62 % bruta según fase 1). Sin las 5 mejores: 3.211; sin 10: 2.023; sin 20: 301; sin 50: -2.969. Las 20 abiertas al final: -347. | E0001 `operaciones.csv` reproduce 4.915,67, -347,04 y los recortes sin las mejores | demostrado | Fase 5 |
| H07 | Las señales aportan unos 4.570 USD de la ganancia de 10.474; el resto viene del efectivo aparcado en SPY/BIL. | fase 1 | pendiente de rehacer con el motor independiente | Fases 3 y 5 |
| H08 | Temporización del motor: compra en la apertura con un tamaño calculado con el patrimonio al cierre; el dinero de las ventas al cierre financia compras de esa misma apertura; el efectivo que se invierte en la apertura cobra además el rendimiento apertura-cierre de SPY/BIL. | `afinar.run()` | demostrado (por lectura de código) | Fase 3 (tests) |
| H09 | Posiciones de valores que dejan de cotizar durante el plazo: la ruta de precios se rellena con el último cierre, así que salen al último precio conocido. | `afinar.py` (`ffill`) | pendiente | Fase 2 |
| H10 | Costes: 0,10 % por lado y en USD, frente al modelo aprobado de 1 EUR por orden y divisa base EUR. | `afinar.py` (`FEE`) | demostrado | Fase 4 |
| H11 | Filtro de mercado y activos de aparcamiento (IWM, BIL) añadidos a mano a la caché. | F0-02 | demostrado | Fase 2 |

## Fase 1 (reconstrucción y validación de datos)

| ID | Hallazgo | Evidencia | Estado | Se trata en |
| --- | --- | --- | --- | --- |
| F1-01 | Las 16.380 compras de `candidatas.json` están en los Form 4 de la SEC con el mismo importe, precio, fechas, declarante y símbolo. La extracción original es fiel. | `fase1/comparacion/` | demostrado | — |
| F1-02 | La agregación por formulario y declarante oculta diferencias: 530 compras mezclan propiedad directa e indirecta, 811 son de una clase no ordinaria y 145 de varias clases. | `compras_fichas_vs_form4.csv` | demostrado | Fase 3 (regla explícita) |
| F1-03 | Enmiendas: 281 compras de las fichas vienen de un 4/A y en 117 el original también está en las fichas (posible doble conteo). En todo el universo, 2.580 enmiendas repiten compras de su original. | `form345/enmiendas_formularios_P.csv` | demostrado | Fase 3 |
| F1-04 | Duplicidades: 768 compras están repetidas en otro formulario de la misma ficha (cadenas fondo-gestora-persona y formularios conjuntos); `dedupe_rows` no las elimina porque compara también las acciones tras la operación. Inflan el importe y el número de insiders del cluster. | `form345/duplicidades_entre_formularios.csv` | demostrado | Fase 3 |
| F1-05 | Publicación: ninguna compra se usó antes de existir. Todas se aceptaron en EDGAR antes de las 03:00 UTC del día del mail. | `fase1/coherencia/` | demostrado (sin problema) | — |
| F1-06 | Ticker reutilizado: 40 fichas (18 válidas) usaron la serie de Yahoo de otra empresa que hoy tiene ese ticker (STRR, HZN, B, OSG, USAC, DOC, CWBC, PARA, VIVO, ARIS, NA). Detectado cruzando el CIK actual del ticker con el precio del Form 4. | `identidad/fichas_ticker_de_otro_cik_hoy.csv`, `coherencia/fichas_coherencia_precio.csv` | demostrado | Fase 2 |
| F1-07 | Precio del Form 4 incoherente con el cierre nominal de Yahoo (fuera de 0,67 a 1,5) en todas las compras de 324 fichas, 88 de ellas válidas: ticker reutilizado, otra clase, divisa local o splits mal recogidos. | `coherencia/` | demostrado | Fase 2 |
| F1-08 | H01 matizado: de las 2.306 fichas sin precios, 1.697 son de valores que Yahoo no sirve (deslistados en su mayoría) y 609 de valores con menos de 22 sesiones de historia (salidas a bolsa recientes), que no son sesgo de supervivencia. **Corregido por F2-01:** la parte de las 609 es incorrecta. | `identidad/fichas_sin_precios_motivo_yahoo.csv` | corregido (ver F2-01) | Fase 2 |
| F1-09 | 512 emisores de las fichas están deslistados o dados de baja (509 entre 2021 y 2026), según EDGAR y la tabla ticker-CIK actual de la SEC. | `identidad/identidad_por_cik.csv` | demostrado | Fase 2 |
| F1-10 | Símbolos mal formados en 127 compras (25 tickers), entre ellos «NA», que agrupa 4 emisores distintos en la misma ficha. | `comparacion/resumen_comparacion_fichas.json` | demostrado | Fase 3 |
| F1-06b | La banda de coherencia no detecta todos los tickers reutilizados: 3 fichas de B y 1 de CWBC caen dentro aunque son de otra empresa. Total: al menos 44 fichas, 22 válidas. | `identidad/`, `coherencia/` | demostrado | Fase 2 |
| F1-11 | En la estrategia afinada (E0001), 83 de 557 operaciones tienen alguna alerta de datos, con un P&L registrado de -300,67 USD (las 474 sin alerta suman 4.869,29 de 4.568,63). 43 tienen la capitalización fuera de x2 de la estimada con XBRL y 7 no pasarían el mínimo de 50 M$. | `alertas/` | demostrado (P&L sin recalcular) | Fases 2 y 3 |
| F1-12 | H03 confirmado con datos publicados: en 592 fichas la capitalización original difiere más de x2 de la estimada con acciones XBRL; en 393 las acciones coinciden y el error es el precio ajustado por splits posteriores. 137 fichas (60 válidas) pasaron el mínimo de 50 M$ y con la estimación no lo pasarían. | `xbrl/fichas_acciones_float_pit.csv` | demostrado (estimación marcada) | Fase 2 |
| F1-13 | H02 medido: con el float publicado en su fecha (estimación en %), 262 fichas con float de hoy >= 50 % estarían por debajo de 50 % y 207 al revés. El float en acciones point-in-time no existe en fuentes gratuitas: solo el float en USD anual de XBRL. | `xbrl/` | demostrado (estimación marcada) | Fase 2 |
| F1-14 | XBRL point-in-time: en 745 fichas ya existía un número de acciones con fecha de referencia anterior al mail pero aún no publicado; un cruce por fecha de referencia habría usado dato futuro. | `xbrl/` | demostrado | Fase 2 (regla de disponibilidad) |

## Fase 2

| ID | Hallazgo | Evidencia | Estado | Se trata en |
| --- | --- | --- | --- | --- |
| F2-01 | Corrige F1-08. De las 609 fichas con menos de 22 sesiones de historia, 401 (116 tickers, por ejemplo TCBI con 74, SIX, CAMP, UUU, WBD) son series de Yahoo truncadas: el emisor presentaba 10-K/10-Q/20-F/40-F en EDGAR al menos 90 días antes del mail. Solo 207 (165 tickers) son probables salidas a bolsa recientes y 1 no tiene CIK único. Las fichas sin precios utilizables por un problema de datos son 2.098 (1.697 + 401). | `fase2/f20/fichas_historia_corta_clasificadas.csv` | demostrado | F2.2 |
| F2-02 | Reconciliación 3.1: las 2.336 compras sin precio de Yahoo son exactamente las compras (declarante y formulario) de las 1.697 fichas sin serie; las 609 fichas de historia corta tienen 1.147 compras con serie. 16.380 compras = 9.668 ok + 3.229 descartadas + 2.336 + 1.147. | `fase2/f20/reconciliacion_fichas_compras.csv`, `resumen_f20.json` | demostrado | — |
| F2-03 | Contabilidad original (`afinar.py`): el tamaño de una entrada en la apertura usa el patrimonio del cierre de ese día, incluido el dinero de las ventas de ese cierre (H08), y el efectivo aparcado gana el rendimiento completo del día de SPY o BIL aunque se gaste en la apertura. Los cambios de activo de reserva no generan órdenes ni comisiones. | código en `1ccd517` | demostrado (efecto sin medir) | F2.4 |
| F2-04 | La afinada (20.495 USD) aplica el filtro IWM sin confirmación de 3 cierres; la versión con confirmación (19.938 USD) se calculó aparte y no está en el código. | código en `1ccd517` | demostrado | F2.0, decisión D1 |
| F2-05 | `dedupe_rows` conserva primero la fila de la entidad en compras conjuntas; si esa entidad solo es titular del 10 %, `classify_row` la descarta y se pierde la compra del consejero que firmaba con ella. | código en `1ccd517` | demostrado y medido en F2-06 | F2.1 |
| F2-06 | Mide F2-05 (caso E). `dedupe_rows` quitó 3.884 filas de consejeros o directivos cuya compra no sobrevivió en su mail; en 3.118 la fila conservada era de un titular del 10 % que no califica. Afecta a 1.930 pares de mail y ticker: 596 fichas habrían pasado en la versión reconstruida principal (v3) y 534 fichas de un insider serían clusters. | `fase2/f21/caso_E_compras_perdidas_por_el_original.csv`, `fichas_por_version.csv.gz`, `impacto_clusters.csv` | demostrado | F2.2 en adelante (usar v3) |
| F2-07 | Enmiendas contadas como compras nuevas: 84 fichas originales existen solo porque un 4/A repetía una compra ya publicada (entre ellas LOVE y PLAY, operadas en E0001). Concreta F1-03. | `fase2/f21/fichas_por_version.csv.gz` (causa caso C), `enmiendas_resueltas.csv` | demostrado | F2.2 en adelante |
| F2-08 | Clase del valor: 344 fichas originales dependían de preferentes, unidades, otra clase o una clase no resoluble sin precios; entre las operadas, SOUN y MSTR (preferentes), BHR (mixta) y STRZ (ordinaria sin letra en emisor con varias clases). 6 operadas más (EVER, TDUP, STEP, GLIBK) tienen clase incierta. Concreta F1-02. | `fase2/f21/lineas_P_clasificadas.csv.gz`, `fichas_por_version.csv.gz` | demostrado (inciertas pendientes) | F2.2 (verificar clase con precios) |
| F2-09 | `dedupe_rows` agrupa filas idénticas de declarantes distintos sin evidencia de que sean la misma compra (por ejemplo MYCB). En la reconstrucción esos vínculos son ambiguos y solo se agrupan en la sensibilidad v4. | `fase2/f21/vinculos.csv.gz` (B_amb) | demostrado | F2.1, decisión D2 |
| F2-10 | Importes inverosímiles (1.000 M USD o más por compra) en 56-95 compras de la ventana según versión y 23-26 fichas (ISPO, SEVN, MYCB...), por errores del Form 4. Se señalan y se excluyen solo de los importes agregados; no se corrigen. | `fase2/f21/resumen_versiones.csv` | demostrado | F2.2 (coherencia con precios) |
| F2-11 | Limitación de S0001: los formularios cuya única compra P está en la tabla de derivados no se descargaron. | `datos_fase1/S0001/` | demostrado (efecto sin medir) | F2.2 si procede |
