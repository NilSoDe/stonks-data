# Fase 1 — Informe de cierre: reconstrucción y validación de datos

**Rama:** `auditoria` (repositorio público NilSoDe/stonks-data). **Commit de cierre:** ver el último commit de `auditoria` con este fichero. **Fecha:** 12/12/2026.
**Alcance aprobado por NSD (17:02 UTC):** reconstruir y validar datos. Sin reimplementar el motor y sin optimizar.
**Lectura elegida:** entendí «puedes preparar el inicio de la Fase 1» junto con «al terminar la Fase 1 quiero un
informe» como autorización para ejecutar la Fase 1 completa de datos y parar aquí. No he empezado la Fase 2.

## 0. Resumen

- **Form 4 reconstruidos desde la SEC:** 37 trimestres (2017q3 a 2026q3), 1.852.112 formularios indexados y 147.155
  formularios con compras (código P) guardados con todas sus líneas, declarantes, notas y firmas, sin agregar nada.
- **Las 16.380 compras de las fichas originales están en los Form 4** con el mismo importe, precio, fechas, declarante
  y símbolo. El problema no es la extracción, sino lo que la agregación esconde: enmiendas contadas junto a su original,
  compras repetidas entre formularios conjuntos, clases no ordinarias y operaciones directas e indirectas mezcladas.
- **Publicación:** las 16.380 compras se aceptaron en EDGAR antes de las 06:00 UTC del día del mail (la más tardía, a
  las 02:59 UTC). No hay dato futuro en la fecha de los Form 4.
- **Identidad por CIK:** 3.174 emisores en las fichas. 18 tickers corresponden a varios CIK y 117 fichas usan un
  ticker que hoy es de otro CIK. Cruzando con el precio del Form 4, al menos 44 fichas (22 válidas, «ok») usaron la
  serie de precios de **otra empresa** (por ejemplo STRR, HZN, B, OSG, USAC).
- **Precio del Form 4 frente a Yahoo:** en 324 fichas (88 válidas) ninguna compra cuadra con el cierre de Yahoo de ese
  día (razón fuera de 0,67 a 1,5): ticker reutilizado, otra clase de acción, divisa local o splits mal recogidos.
- **Deslistados:** 512 emisores de las fichas están dados de baja (509 entre 2021 y 2026). De las 2.306 fichas sin
  precios, 1.697 son de valores para los que Yahoo no devuelve nada y 609 de valores con menos de 22 sesiones de
  historia (salidas a bolsa recientes), no de deslistados.
  **Corrección F2.0 (12/12/2026, hallazgo F2-01):** esta afirmación es incorrecta. 401 de esas 609 fichas (116
  tickers) son series de Yahoo truncadas de emisores que ya presentaban informes periódicos al menos 90 días antes del
  mail; solo 207 (165 tickers) son probables salidas a bolsa recientes y 1 no tiene CIK único. Las fichas sin precios
  utilizables por un problema de datos son 2.098. Ver `fase2/F2.0_DIAGNOSTICO_Y_ESPECIFICACION.md`.
- **Acciones y float con fecha de publicación (XBRL):** 5.671 de 5.842 emisores tienen XBRL (570.169 hechos). Con la regla de publicación, 10.365 fichas
  tienen número de acciones y 10.920 float en USD disponibles el día del mail. La capitalización original difiere más de
  x2 de la estimada con XBRL en 592 fichas; en 393 las acciones coinciden y el fallo es el precio ajustado por splits
  posteriores (confirma H03). 137 fichas (60 válidas) pasaron el mínimo de 50 M$ y con la estimación no lo pasarían.
- **Lo que sigue sin poder recuperarse gratis:** precios de deslistadas, float en acciones point-in-time y objetivos de
  analistas históricos.
- **Producción intacta:** ninguna rama distinta de `auditoria` ha cambiado y los datos originales conservan su SHA-256.

## 1. Qué se ha hecho

1. **Discrepancia de E0002** (`fase0/DISCREPANCIA_E0002_20551_vs_20531.md`). Es el mismo error de normalización que
   en E0001: `stats()` divide por el patrimonio del primer día (9.989,88 USD en las dos ejecuciones), así que el factor
   1,001013 es idéntico. 20.531,01 x 1,001013 = 20.551,80. La deriva real entre E0002 y E0001 es +56,99 USD.
2. **Plan escrito antes de los cambios estructurales** (`fase1/PLAN_FASE1.md`).
3. **Workflow `.github/workflows/auditoria.yml`**, solo en `auditoria`, con las restricciones de la Fase 0 (sección 11).
4. **Tres solicitudes de datos públicos de la SEC**, ejecutadas por el workflow:

| Solicitud | Tarea | Ejecución de Actions | Peticiones | Resultado |
| --- | --- | --- | --- | --- |
| S0001 | Form 3/4/5 trimestrales, 2017q3 a 2026q3 | 49002011009, 90 s | 39 | 37/37 trimestres |
| S0002 | EDGAR submissions de 5.842 emisores | 49002287798, 20 min | 6.533 | 5.842/5.842, 0 fallos |
| S0003 | XBRL companyfacts de los mismos emisores | 49002314860, 31 min | 5.842 | 5.671 con XBRL, 171 sin XBRL (404), 0 errores |

5. **Análisis locales** en `auditoria/scripts/fase1/` (por orden: `analizar_form345.py S0001`,
   `comparar_candidatas.py S0001`, `identidad_eventos.py S0001 S0002`, `coherencia.py S0002`, `xbrl_pit.py S0002 S0003`,
   `alertas_operaciones.py`), que solo leen los datos nuevos y los originales y solo escriben
   en `auditoria/fase1/`: análisis de Form 4, comparación con las fichas, identidad y eventos por CIK, coherencia
   temporal y de precios, acciones y float point-in-time, y cruce de alertas con las operaciones de E0001.

## 2. Cobertura de datos recuperados

| Dato | Cobertura | Dónde |
| --- | --- | --- |
| Zips trimestrales Form 3/4/5 | 37 de 37 trimestres, con SHA-256 y URL | `datos_fase1/S0001/form345/*/zip.json` |
| Índice de todos los formularios | 1.852.112 formularios | `indice_formularios.csv.gz` |
| Formularios con compras P, completos | 147.155 (8 tablas, todas las columnas) | `S0001/form345/<trimestre>/` |
| Compras de las fichas localizadas en los Form 4 | 16.380 de 16.380 (100 %) | `fase1/comparacion/` |
| Hora de aceptación en EDGAR de esas compras | 16.380 de 16.380 | `fase1/coherencia/` |
| Historial EDGAR por CIK | 5.842 de 5.842 emisores; 383.956 presentaciones | `S0002/edgar/` |
| Nombres anteriores con fechas | 5.513 registros | `nombres_anteriores.csv.gz` |
| Formularios de baja (25, 25-NSE, 15) | 4.176 de cotización y 1.767 de registro | `presentaciones.csv.gz` |
| Tabla ticker-CIK actual de la SEC | 10.338 filas, con SHA-256 | `S0002/edgar/company_tickers*.json` |
| Acciones y float XBRL con fecha de publicación | 5.671 de 5.842 emisores; 570.169 hechos | `S0003/xbrl/hechos.csv.gz` |

## 3. Cobertura de datos ausentes

| Dato ausente | Alcance | ¿Se puede recuperar gratis? | Tratamiento |
| --- | --- | --- | --- |
| Precios de valores deslistados o que Yahoo ya no sirve | 1.697 fichas | No: ni la SEC ni Yahoo los dan; las fuentes con deslistadas son de pago | Se dejan marcados como ausentes |
| Precios previos a la salida a bolsa (menos de 22 sesiones) | 609 fichas | No aplica: no existían | Correcto excluirlas, pero no es supervivencia |
| Corrección F2.0: series de Yahoo truncadas dentro de esas 609 | 401 fichas | Quizá con el ticker histórico (se prueba en F2.2) | Ausentes, igual que las 1.697 |
| Float en acciones en la fecha del mail | todas las fichas | No: XBRL solo da el float en USD una vez al año | Se conserva el dato XBRL en USD con su fecha; el % es una estimación marcada |
| Acciones y float XBRL de emisores sin XBRL | 171 emisores (fondos, LP y otros sin XBRL); 514 fichas sin ningún dato XBRL, 101 de ellas válidas | No | Ausente |
| Objetivos de analistas point-in-time | todas las fichas | No (solo Yahoo, sin garantía de fecha) | Fuera del alcance de esta fase |
| Hora de la operación del insider | todas | No: el Form 4 solo trae la fecha | Ausente |
| Original de 282 enmiendas con compras | 282 formularios | Probablemente sí, ampliando a trimestres anteriores a 2017q3 | Marcadas como «original no encontrado» |

## 4. Formularios y líneas procesadas

- **Formularios indexados:** 1.852.112. **Con compras P:** 147.155 (Form 4: 142.587; 4/A: 3.374; 5: 1.153; 5/A: 41).
- **Líneas de transacciones no derivadas guardadas:** 304.364, de ellas 284.677 con código P.
  - Directas 161.876 e indirectas 122.801. Se conservan por separado.
  - Por clase (orientativo, por el título del valor): ordinaria 269.747, otra clase ordinaria 4.001, no ordinaria
    (preferentes, warrants, unidades, etc.) 8.332, sin clasificar 2.597.
  - 773 líneas P vienen marcadas como «disposed» (D), 7.268 sin precio o con precio 0, 1.323 sin acciones y 32 con
    equity swap.
- **Formularios:** 131.358 con un solo declarante y 15.797 conjuntos (hasta 10 o más declarantes). 5.789 mezclan
  propiedad directa e indirecta, 1.296 tienen varias clases y 8.548 combinan compras con otras operaciones.
- **Lectura:** 0 filas mal formadas. Los 617.765 campos que empiezan por comilla son campos que la SEC entrecomilla
  porque llevan comas (por ejemplo `"Common Stock, par value $0.001 per share"`): se conservan literales.
- **Plan 10b5-1** (`AFF10B5ONE`): solo existe desde 2023q1 y con valores mezclados (0/1/false/true); en 99.615
  formularios con compras no hay dato.

## 5. Enmiendas y duplicidades

- **Enmiendas con compras:** 3.415. Original localizado en 2.994; varios originales posibles en 139; sin localizar en
  282. En 2.580 el original también tiene compras, así que sumar los dos duplica la compra.
- **En las fichas:** 281 compras son enmiendas y en 117 de ellas el original también está en las fichas.
- **Compras repetidas entre formularios** (mismo emisor, fecha, precio y acciones): 13.375 grupos. 2.861 por
  enmienda, 521 con los mismos declarantes, 637 con declarantes que se solapan y 9.356 con declarantes distintos
  (cadenas de propiedad indirecta: fondo, gestora y persona declaran la misma compra).
- **En las fichas:** 768 compras están repetidas en otro formulario de la misma ficha, lo que infla el importe y el
  número de insiders del cluster, y 887 aparecen también en otra ficha. 576 compras salen de formularios conjuntos.
- **Dentro de un mismo formulario:** 2.624 líneas idénticas repetidas.
- La deduplicación original (`dedupe_rows`) compara ticker, fecha, precio, acciones y acciones tras la operación; como
  cada declarante de una cadena indirecta declara una tenencia final distinta, esas repeticiones no se eliminan.

## 6. CIK y tickers sin correspondencia

- **En el universo Form 4:** 11.440 emisores (CIK), 15.024 pares CIK-símbolo, 2.697 CIK con varios símbolos a lo largo
  del tiempo, 596 símbolos usados por varios CIK y 22.966 formularios con símbolo vacío o «NONE».
- **En las fichas:** 3.272 tickers y 3.174 CIK, todos con historial EDGAR.
  - 18 tickers corresponden a varios CIK (AESI, AKTS, APO, ASTR, BBBY, BHVN, CAMP, CWBC, DKNG, DOC, LIFE, NA con 4 CIK,
    NVRI, PNFP, RAIN, STRR, TGI, USAC) y una ficha mezcla dos CIK.
  - 25 tickers mal formados en 127 compras (`HEI, HEI.A`, `(NYSE:FBC)`, `[ NONE ]`, `NA`...). «NA» es un relleno que
    agrupa 4 emisores distintos.
  - 527 CIK de las fichas no tienen ticker en la tabla actual de la SEC y en 232 tickers el actual es distinto.
- **Ticker reutilizado.** 117 fichas usan un ticker que hoy pertenece a otro CIK; 78 tenían precios de Yahoo en la
  fecha del mail. El precio del Form 4 separa los dos casos:
  - 38 con precio coherente, casi todas reorganizaciones con sociedad holding nueva (APO, DKNG, PNFP, NVRI, XOM,
    CLMT, BLK...): la serie de Yahoo es la de la misma acción.
  - 40 con precio incoherente (18 válidas): la serie es de **otra empresa**. STRR (Star Equity antigua, precios de la
    actual: razón 0,03 a 0,13), HZN (Horizon Global, 0,03 a 0,11), B (Barnes Group, precios de Barrick), OSG
    (Overseas Shipholding, precios de Octave), USAC (US Alliance Corp, precios de USA Compression), DOC, CWBC, PARA,
    VIVO, ARIS y NA.
  - La banda de coherencia no lo detecta todo: 3 fichas de B (razón 1,28 a 1,45) y 1 de CWBC (0,82) quedan dentro
    aunque también son de otra empresa. En total, al menos 44 fichas, 22 de ellas válidas.

## 7. Acciones y float históricos recuperados

- **Descarga (S0003):** 5.842 emisores pedidos, 5.671 con XBRL y 171 sin él (respuesta 404: fondos, sociedades
  comanditarias y emisores sin XBRL). 570.169 hechos:
  - `dei:EntityCommonStockSharesOutstanding` (acciones en la portada del informe): 192.624 hechos de 4.704 emisores;
  - `dei:EntityPublicFloat` (valor en USD en manos de no afiliados): 58.350 hechos de 4.947 emisores;
  - `us-gaap:CommonStockSharesOutstanding` (acciones en el balance): 319.195 hechos de 4.399 emisores.
- **Cada hecho conserva** fecha de referencia (`fin`), fecha de presentación (`filed`), formulario y accession, y la
  hora de aceptación en EDGAR cuando el formulario está en S0002.
- **Regla de disponibilidad:** un hecho solo se usa para el mail del día d si está disponible desde el día siguiente a
  su aceptación en EDGAR. 30.551 hechos vienen de formularios cuya hora de aceptación no se guardó (8-K, folletos y
  similares); para ellos se usa el día siguiente a `filed`. Entre los disponibles se toma la fecha de referencia más
  reciente.
- **Cobertura por ficha** (11.940 fichas con un solo CIK): acciones de portada en 10.365, float en 10.920 y acciones
  de balance en 9.417. Sin ningún dato XBRL: 514 (101 válidas). En las 2.305 fichas sin precios, 1.789 sí tienen
  acciones XBRL: lo que falta en las deslistadas es el precio, no el número de acciones.
- **Antigüedad en la fecha del mail (mediana):** 28 días para las acciones y 406 días para el float, que se publica una
  vez al año sobre el cierre del segundo trimestre fiscal.
- **Dato futuro evitado:** en 745 fichas ya existía un número de acciones con fecha de referencia anterior al mail
  pero todavía no publicado. Usarlo habría sido mirar el futuro; la regla lo excluye.
- **Calidad:** se excluyen valores de relleno de menos de 10.000 acciones (1, 100 o 1.000 acciones de sociedades recién
  creadas, como FOX o TTGT), números de acciones de más de 400 días y floats de más de 640 días. 251 fichas tienen un
  float publicado de 0 USD porque la empresa aún no cotizaba en la fecha de referencia.
- **Float en acciones:** no existe como dato gratuito con fecha. El porcentaje de float que uso para comparar es una
  estimación marcada como tal: float en USD / (acciones XBRL más cercanas a esa fecha x precio nominal de ese día).

## 8. Eventos corporativos y deslistados identificados

- **Bajas en EDGAR** de los 5.842 emisores: 4.176 formularios de baja de cotización (25 y 25-NSE) en 2.328 emisores y
  1.767 de baja de registro (15-12B/G, 15-15D, 15F) en 1.381.
- **Emisores de las fichas** (3.174), según ticker actual, bajas e informes periódicos:
  - cotizan y presentan informes: 1.686, más 909 que además tienen algún Form 25 o 15 (otra clase de valores, warrants
    o cambio de bolsa, no baja de la acción);
  - **deslistados o dados de baja: 512** (última baja: 2 en 2021, 21 en 2022, 84 en 2023, 126 en 2024, 150 en 2025 y
    127 en 2026);
  - con ticker pero sin informes desde marzo de 2026: 52; sin ticker y sin informes ni Form 25/15: 7; con informes pero
    sin ticker: 7; sin informes periódicos (fondo o similar): 1.
- **Cambios de nombre:** 2.949 en los emisores de las fichas (890 dentro de la ventana del backtest).
- **Cambios de símbolo** detectados en los Form 4: 1.167 (616 en la ventana).
- **Fichas sin precios (2.306):** Yahoo no devolvió nada en 1.697 y en 609 había menos de 22 sesiones antes del mail.
  Por año, las primeras pesan sobre todo en 2022 (677) y 2023 (410).
- **Splits:** la caché de Yahoo los trae en `Stock Splits`. Se usan para pasar precios ajustados a nominales en las
  comparaciones; su validez se mide con la coherencia de precios (sección 9).

## 9. Comparación con los datasets originales

**Fichas (`candidatas.json`) frente a Form 4:** coincidencia del 100 % en importe, precio, fechas, declarante y
símbolo de las 16.380 compras. Lo que la ficha no deja ver está en las secciones 4 a 6: 530 compras mezclan directa e
indirecta, 811 son de una clase no ordinaria, 145 de varias clases, 281 son enmiendas y 768 están repetidas dentro de
su ficha.

**Formularios no incluidos:** en la ventana del backtest hay 72.593 formularios con compras; 16.380 están en las fichas
y 56.213 no. De estos, 43.401 son de menos de 100.000 USD y 1.519 de importe 0. De los 11.318 de 100.000 USD o más,
unos 7.900 no tienen ningún declarante directivo ni consejero (sobre todo accionistas del 10 %), que la regla original
excluye a propósito. Los otros unos 3.400 dependen del resto de filtros originales (SPAC, fondos cerrados,
publicación tardía, plan 10b5-1, pago en acciones, umbral por insider); comprobarlos uno a uno es reimplementar el
generador de señales, que queda fuera de esta fase.

**Publicación:** 0 compras usadas antes de existir. 14.862 se aceptaron antes del día del mail y 1.518 entre las 00:00
y las 02:59 UTC del propio día (de 19:00 a 22:59 de Nueva York de la víspera), antes del envío.

**Precio del Form 4 frente al cierre de Yahoo de ese día (en nominal):**

| Resultado | Compras |
| --- | --- |
| Coherente (razón entre 0,67 y 1,5) | 12.918 |
| Incoherente | 540 |
| Sin precio de Yahoo | 2.336 |
| Yahoo empieza después de la compra | 586 |

En 324 fichas ninguna compra cuadra: 88 válidas, 209 descartadas y 27 sin precios. En 137 de ellas el Form 4 es
mayor que el precio de Yahoo (splits inversos mal recogidos o divisa local) y en el resto menor (ticker reutilizado,
clase de acción distinta, por ejemplo BRK.A comprada como clase B).

**Acciones, capitalización y float frente a Yahoo:** 

- **Acciones de Yahoo usadas por el backtest frente a acciones XBRL publicadas:** 8.035 fichas comparables, razón
  mediana 1,00. 806 difieren más del 10 %, 246 más de x2 y 84 más de x10. El backtest usó `shares_hist` en 9.164 fichas,
  el valor de hoy en 19 y no tenía dato en 2.758.
- **Capitalización** (estimación: acciones XBRL x último cierre antes del mail, pasado a nominal): 7.902 comparables,
  razón mediana 1,00 y 592 fuera de x2. En 393 de esas 592 las acciones coinciden: el error está en multiplicar acciones
  de la fecha por un precio ajustado por splits posteriores (H03). En las otras 199 las acciones de Yahoo no son las
  publicadas (ampliaciones o fusiones posteriores a la portada, varias clases, ADR). **137 fichas (60 válidas) pasaron
  el mínimo de 50 M$ con la capitalización original y no lo pasarían con la estimación; 8 al revés.** Las fichas de más
  de 100.000 M$ bajan de 233 a 215: la mayoría son grandes empresas reales; los errores evidentes de la fase 1 (WKHS,
  XELA, NVVE por encima de 1 billón) desaparecen. En ADR como TSM o TM la estimación XBRL también exagera, porque
  cuenta acciones ordinarias y no ADS.
- **Float en %** (estimación): 6.563 comparables, diferencia mediana +0,39 puntos frente al float de hoy que usó el
  backtest. 171 estimaciones salen fuera de 0-120 % (varias clases, ADR) y no son fiables. **262 fichas tenían un
  float actual de al menos 50 % y un float estimado en su fecha por debajo de 50 %; 207 al revés.**

**Impacto en las operaciones de E0001** (sin recalcular la estrategia). De las 557 operaciones de la estrategia
afinada, 83 tienen alguna alerta de datos, con un P&L registrado de -300,67 USD. Las 474 sin alerta suman
4.869,29 USD del total de 4.568,63 USD.

| Alerta | Operaciones | P&L registrado (USD) |
| --- | --- | --- |
| Capitalización original fuera de x2 de la estimada con XBRL | 43 | -519,24 |
| Float de hoy >= 50 % pero estimado en su fecha < 50 % | 22 | +39,99 |
| Capitalización >= 50 M$ con el dato original pero < 50 M$ con la estimación | 7 | -308,47 |
| Incluye una enmienda (4/A) | 6 | +35,04 |
| Compra contada dos veces en la ficha | 6 | -34,65 |
| Compra de una clase no ordinaria | 5 | +284,87 |
| Precio del Form 4 incoherente con Yahoo | 5 | +316,77 |
| Ticker de otro CIK hoy, con precio coherente (reorganización) | 2 | -5,31 |

Una operación puede tener varias alertas. Este P&L es el que calculó el motor original con los datos originales: si
la serie de precios es de otra empresa, ese P&L tampoco es real. No lo recalculo aquí porque eso es la Fase 2 y la
reimplementación del motor..

## 10. Limitaciones que siguen sin resolverse

1. **Supervivencia:** 1.697 fichas sin precios de valores que existían. Sin una fuente gratuita de precios de
   deslistadas, el efecto solo se puede acotar con escenarios, no medir.
2. **Float histórico en acciones:** XBRL da el float de no afiliados en USD a una fecha anual. El porcentaje se puede
   estimar, pero es una estimación y no un dato publicado.
3. **Yahoo no es point-in-time:** precios ajustados retroactivamente, splits que a veces no cuadran con el Form 4 y
   series reasignadas cuando un ticker cambia de dueño. La coherencia con el Form 4 detecta los casos graves, no todos.
4. **Clasificación de clases de acción:** por el texto del título del valor, orientativa.
5. **Duplicidades:** se identifican, pero decidir qué compra cuenta (por ejemplo en cadenas fondo-gestora-persona) es
   una regla de la estrategia y se decidirá al reimplementar el motor.
6. **Filtros originales de las señales** (SPAC, fondos, 10b5-1, pago en acciones): no se han reaplicado.
7. **282 enmiendas sin original localizado**, probablemente anteriores a 2017q3.
8. **XBRL:** `companyfacts` solo trae hechos sin dimensiones, así que en empresas con varias clases el número por clase
   puede faltar o ser de una sola clase. La portada va por detrás de ampliaciones y fusiones (TONX, WULF), en ADR
   cuenta acciones ordinarias y el float se publica una vez al año y en USD. Las estimaciones de capitalización y
   float sirven para medir discrepancias, no sustituyen ningún dato.
9. **Divisa local y precios del Form 4 erróneos:** se detectan por incoherencia, pero no se corrigen (por ejemplo
   BRBR o CTM, con razones de más de 1.000).

## 11. Seguridad y producción

- **Workflow:** se dispara solo con un push a `auditoria` que añade un único `auditoria/solicitudes/S####.json`.
  `permissions: {}` a nivel de workflow y `contents: write` solo en el trabajo; sin acciones de terceros; código
  obtenido con `git clone` del repositorio público y fijado al commit del push; lista cerrada de 3 tareas con validación
  de cada parámetro; ningún valor de la solicitud llega a la shell; push con destino fijo `refs/heads/auditoria`.
- **Secreto `SEC_CONTACT`:** solo en el paso que habla con la SEC; el código nunca lo escribe. En los registros de
  Actions solo aparece como `SEC_CONTACT: ***` en la cabecera de entorno del paso, que GitHub enmascara; no hay ninguna
  dirección de correo en los registros.
- **Ejecuciones de Actions desde el inicio de la Fase 1:** solo las tres del workflow de auditoría, todas en
  `auditoria`. Mis pushes de análisis no tocan `auditoria/solicitudes/` y no dispararon nada.
- **Ramas:** las 12 ramas que existían al empezar tienen el mismo commit que en `fase0/ramas_antes.csv` (comprobado a
  las 18:07 UTC). La única rama nueva es `auditoria`. Desde `1ccd517`, el único fichero fuera de `auditoria/` es
  `.github/workflows/auditoria.yml`.
- **Datos originales:** los 8 ficheros de `backtest/out` conservan el SHA-256 de antes de la auditoría y la copia congelada de
  los ficheros del proyecto verifica 13 de 13 ficheros contra su manifiesto.
- **No se ha modificado** `scripts/`, el mail diario, sus reglas, destinatarios ni workflows de producción. No se ha
  borrado ninguna caché ni fichero. No se ha enviado ninguna orden a ningún broker.

## 12. Ficheros y tests

- Código: `auditoria/scripts/solicitud.py`, `scripts/tareas/` (3 tareas), `scripts/fase1/` (7 análisis).
- Datos: `auditoria/datos_fase1/S0001` (77 MB), `S0002` (12 MB), `S0003` (7,4 MB).
- Salidas: `auditoria/fase1/{form345,comparacion,identidad,coherencia,xbrl,alertas}/`.
- Documentación: `PLAN_FASE1.md`, este informe, `DATA_DICTIONARY.md`, `DATA_SOURCES.md`, `AUDIT_FINDINGS.md`.
- Tests: 46 de 46 pasan (`auditoria/tests/`: 11 de la Fase 0, 28 del workflow y las tareas, 7 de los análisis). Uno
  falló durante la fase porque el test del validador leía la carpeta real de datos (ya creada por S0001) en lugar de la
  temporal; corregí el aislamiento del test y el validador resuelve ahora esa carpeta al llamarse, sin cambiar lo que
  acepta o rechaza el workflow.
- Reproducibilidad: ejecutados dos veces con semillas de hash distintas, los 23 ficheros de salida son idénticos
  byte a byte. SHA-256 de todos los datos y salidas (sin los .md de documentación) en `fase1/MANIFEST_FASE1.csv`.
- Reproducción: recuperar la copia congelada en `backtest/out` con `auditoria/scripts/recuperar_congelado.py` y
  ejecutar los scripts de `auditoria/scripts/fase1/` en el orden de la sección 1.

## 13. Qué queda bloqueado

- **Fase 2:** no empezada. Espero tu autorización.
- Nada bloqueado dentro de la Fase 1: lo ausente está en la sección 3 y no tiene fuente gratuita.
