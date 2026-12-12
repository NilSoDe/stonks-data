# F2.1 — Deduplicación y clasificación: informe de cierre

Fecha: 12/12/2026. Rama `auditoria`. Motor `auditoria/motor/` versión 0.1.0. Sin backtest y sin optimización de parámetros.

## 1. Resultado

- **Stonks Original reproducido al 100 %.** Desde los Form 4 de la SEC, el motor independiente reproduce las 11.941 fichas y las 16.380 compras originales, idénticas en ticker, mail, formulario, declarante e importe. También reproduce las 22.335 filas que quita `dedupe_rows`.
- **Cuatro versiones de deduplicación** construidas sobre una capa de 289.904 líneas P clasificadas, con trazabilidad por línea y por enmienda.
- **Stonks Reconstruido v3 (versión principal según D2-D4):** 12.132 fichas pasan el umbral, frente a 11.941 del original. Salen 443 y entran 634. Cada cambio tiene una causa individual. No queda ningún cambio sin explicar.
- **Las 557 operaciones de la afinada (E0001):** 544 siguen pasando en v3 y 13 dejan de pasar. De esas 13, 6 dependen de clases inciertas que se verifican con precios en F2.2.
- **Conclusión del bloque:** la deduplicación original no es neutral. Quita compras reales de consejeros (3.884 filas) y a la vez cuenta como nuevas enmiendas que repiten compras ya publicadas (84 fichas). Los dos efectos mueven fichas en sentidos opuestos. El efecto neto sobre la rentabilidad no se mide aquí: es trabajo de F2.4 y siguientes.

## 2. Qué se ha hecho

1. **Capa de líneas.** Todas las líneas con código P de los formularios 4, 4/A, 5 y 5/A del conjunto S0001 (SEC Form 345, 2017q3-2026q3): 284.677 de no derivados y 5.227 de derivados. Cada línea conserva formulario, declarantes, cargo, título del valor, propiedad directa o indirecta, naturaleza, notas, fecha de operación, fecha de presentación y hora de aceptación en EDGAR (S0002).
2. **Clasificación** de cada línea en familia (ordinaria, preferente, unidad, warrant, deuda, swap...) y categoría final, resolviendo la clase con el sufijo del símbolo (incluida la quinta letra de Nasdaq) y el nombre del emisor. Lo que no se puede resolver queda como «incierta» con su motivo.
3. **Enmiendas línea a línea (D5).** Cada 4/A se empareja con su original por emisor, fecha de presentación original y declarante. Después cada línea se empareja con las del original en cinco pasos. Resultado por línea: repetida sin cambios, modificada (con los campos que cambian), nueva, posible corrección por posición (incierta) o sin original. Se conservan las dos versiones con `vigente_desde` y `vigente_hasta`. Una línea del original que la enmienda no repite sigue vigente.
4. **Vínculos entre líneas** que pueden ser la misma compra económica: enmienda (C), repetida (D), cadena de propiedad evidente (B evidente), cadena con evidencia (B fuerte) y vínculos ambiguos (B, C y D inciertos).
5. **Cuatro versiones** de compras económicas (grupos de líneas unidas por vínculos) y, para cada una, las fichas que habría generado el mail con las reglas originales de filtro y umbral.
6. **Cascada de impacto** paso a paso y comparación ficha a ficha y compra a compra con el original.

## 3. Las cuatro versiones

| Versión | Etiqueta | Qué agrupa | Qué incluye |
| --- | --- | --- | --- |
| v1 | Stonks Original (reproducido) | filas por formulario y declarante, `dedupe_rows` original | lo mismo que el original |
| v2 | Stonks Reconstruido, mínima | C, D, D mismos declarantes, B evidente | las líneas que incluía el original |
| v3 | **Stonks Reconstruido, principal** | v2 + B fuerte | solo ordinarias de la clase cotizada, sin líneas con información insuficiente (H) |
| v4 | Stonks Sensibilidad | v3 + vínculos inciertos (B, D y C inciertos) | como v3 |
| v3_inciertas | Stonks Sensibilidad | como v3 | v3 + líneas de clase incierta |

Los vínculos ambiguos solo se agrupan en v4 (D2). La versión principal no agrupa nada ambiguo.

## 4. Recuento, importes e insiders por versión

Periodo de las fichas: mails del 01/10/2021 al 30/09/2026. «Inverosímil» es una compra o ficha de 1.000 M USD o más: errores de datos en el Form 4 (por ejemplo ISPO, SEVN o MYCB, con fichas del orden de 10^12 USD). Se señalan y se excluyen solo del importe agregado; no se corrigen.

| Versión | Compras económicas en ventana | Importe sin inverosímiles (M USD) | Fichas que pasan | Importe en fichas que pasan, sin inverosímiles (M USD) | Insiders en fichas que pasan | Compras económicas en fichas que pasan |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 (filas) | 66.884 | 99.196 | 11.941 | 35.599 | 16.380 | 16.380 filas |
| v2 | 122.017 | 119.309 | 12.504 | 38.769 | 19.329 | 28.960 |
| v3 | 116.919 | 110.961 | 12.132 | 36.681 | 18.805 | 27.857 |
| v4 | 114.542 | 109.461 | 12.103 | 36.337 | 18.700 | 27.379 |
| v3_inciertas | 118.111 | 114.280 | 12.289 | 37.387 | 19.020 | 28.174 |

v1 cuenta filas (una por formulario y declarante, ya agregadas por el original). Las versiones nuevas cuentan compras económicas a nivel de línea, por eso tienen más compras con un importe parecido. En v1, «insiders» son filas de compra; en v2-v3 son declarantes distintos que califican (CIK); en v4, componentes de declarantes unidos por vínculos.

Detalle completo, con medianas y recuentos de inverosímiles: `fase2/f21/resumen_versiones.csv`.

## 5. Cascada de impacto (cambio en cada paso)

| Paso | Fichas que pasan | Compras en fichas que pasan | Importe en fichas, sin inverosímiles (M USD) |
| --- | ---: | ---: | ---: |
| L0: cada línea, una compra | 12.618 | 30.448 | 41.315 |
| + enmiendas línea a línea (C) | -93 | -294 | -383 |
| + repetidas (D) | -7 | -122 | -95 |
| + cadenas evidentes (B evidente) = v2 | -14 | -1.072 | -2.068 |
| + cadenas con evidencia (B fuerte) | -1 | -133 | -423 |
| + solo ordinarias de la clase cotizada (G) | -371 | -970 | -1.665 |
| + fuera información insuficiente (H) = v3 | 0 | 0 | 0 |
| + vínculos inciertos = v4 | -29 | -478 | -344 |

El paso que más fichas mueve es la clase del valor (G): 371 fichas dependían de preferentes, unidades, otra clase o clases inciertas. Las líneas sin información suficiente (H: sin precio, sin acciones o código D en una línea P) no cambian ninguna ficha porque valen cero en el original. Fuente: `fase2/f21/impacto_por_paso.csv`.

## 6. Impacto sobre los clusters

| Versión | Fichas | 1 insider | 2 insiders | 3 o más | Clusters (2 o más) | Pasan solo por la regla de 250.000 USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 | 11.941 | 9.693 | 1.385 | 863 | 2.248 | 43 |
| v2 | 12.504 | 9.637 | 1.539 | 1.328 | 2.867 | 42 |
| v3 | 12.132 | 9.330 | 1.495 | 1.307 | 2.802 | 41 |
| v4 | 12.103 | 9.316 | 1.494 | 1.293 | 2.787 | 31 |

- Frente a v1, v3 tiene 554 clusters más. De las fichas que pasan en ambas, 534 eran de un insider en v1 y son clusters en v3, y solo 9 hacen lo contrario. La causa principal es el caso E: el original conservaba la fila de la entidad (titular del 10 %) y quitaba la del consejero que compraba con ella, de modo que el cluster quedaba reducido a un insider o desaparecía.
- 55 clusters de v1 no pasan en v3 (sobre todo por la clase del valor) y entran 84 clusters nuevos.
- Los clusters por persona física, uniendo CIK que son la misma persona o entidad controlada, se tratan en F2.2-F2.3.

Fuente: `fase2/f21/impacto_clusters.csv`.

## 7. Fichas que cambian de estado

| Frente a v1 | v2 | v3 | v4 | v3_inciertas |
| --- | ---: | ---: | ---: | ---: |
| Pasan en ambas | 11.843 | 11.498 | 11.470 | 11.633 |
| Dejan de pasar | 98 | 443 | 471 | 308 |
| Nuevas que pasan | 661 | 634 | 633 | 656 |
| Operadas en E0001 que dejan de pasar (de 557) | 2 | 13 | 13 | 5 |

Causas de las que **dejan de pasar** en v3 (443):

- 344 por la clase del valor (G): la compra era de preferentes, unidades, otra clase o una clase que no se puede resolver sin precios.
- 84 por enmiendas (C): un 4/A repetía una compra ya publicada y el original la contaba como compra nueva en el mail de la enmienda.
- 7 por repetidas (D), 7 por cadena evidente (B evidente), 1 por cadena con evidencia (B fuerte).

Causas de las **nuevas que pasan** en v3 (634):

- 596 por el caso E: el original quitó la fila del consejero o directivo al deduplicar y conservó la de una entidad que no califica.
- 38 por calendario: la compra se cuenta en su primera publicación; el original la contó en el mail del otro formulario.

Las 13 operaciones de E0001 que dejan de pasar en v3: EVER (2), TDUP, STEP (2) y GLIBK por clase incierta, pendiente de F2.2; SOUN y MSTR por compras de preferentes; BHR por compra mixta; STRZ (2) por ordinaria sin letra en emisor con varias clases; LOVE y PLAY porque una enmienda repetía una compra anterior.

Detalle ficha a ficha, con importe e insiders en cada versión y la causa del cambio: `fase2/f21/fichas_por_version.csv.gz`.

## 8. Comparación con las 16.380 compras originales

Cada compra original (formulario y declarante) se sigue en cada versión (`fase2/f21/compras_originales_por_version.csv.gz`):

- **v2:** las 16.380 tienen al menos una compra económica. 16.274 se cuentan en la misma ficha y 106 en otra (su primera publicación). 4.892 contenían varias compras económicas que el original agregaba en una. 130 están en fichas que dejan de pasar.
- **v3:** 443 compras originales no tienen ninguna línea válida (todo era otra clase o información insuficiente) y 499 pierden alguna línea. 15.800 siguen en fichas que pasan.
- **v4:** como v3, con 15.701 en fichas que pasan.
- **Enmiendas:** 452 compras originales tienen alguna línea afectada por una enmienda (152 con el original sustituido, 88 modificadas, 75 nuevas porque el original no tenía compras P, 27 inciertas por posición...).

## 9. Enmiendas

- 3.415 enmiendas con líneas P: 2.436 con un único original, 22 con el original elegido entre varios por sus líneas, 117 con varios originales posibles (sin resolver, inciertas), 23 con original sin líneas comparables, 536 cuyo original no tenía compras P y 281 sin original localizado.
- Estado de las líneas: 3.175 originales sustituidas, 1.950 modificadas, 1.330 repetidas sin cambios, 997 nuevas porque el original no tenía compras P, 400 nuevas en la enmienda, 636 posibles correcciones por posición (inciertas, no sustituyen a nada), 546 sin original y 386 con varios originales posibles.
- Campos modificados: saldo tras la operación 1.585, acciones 735, precio 494, naturaleza 141, adquirido o dispuesto 104, título 73.

Fuente: `fase2/f21/enmiendas_resueltas.csv` y la capa de líneas.

## 10. Clasificación de las líneas

De las 277.897 líneas que el original incluía:

- Ordinarias de la clase cotizada: 271.602.
- Preferentes 2.393, unidades 712, ordinarias de otra clase 564, deuda 72, equity swap 29, warrants 24.
- Inciertas: varias clases sin sufijo en el símbolo 1.572, título no reconocido 431, ordinaria sin letra en emisor con varias clases 386, restringida 110, compensación 2.
- Propiedad: directa 157.135 e indirecta 120.762.
- Información insuficiente (H), sobre las 289.904 líneas: sin precio 8.142, sin acciones 1.464, código D en una línea P 820.

## 11. Decisiones de implementación tomadas en F2.1

- **Formato:** CSV comprimido (`.csv.gz`, sin fecha en la cabecera gzip) en lugar del parquet previsto en F2.0, para no añadir dependencias y para que los hashes sean estables.
- **Importe de una compra económica:** el de la última versión conocida al cierre de la ventana del mail (nunca una versión posterior).
- **Mail de una compra:** el de su primera publicación apta. Una compra que el original contó en el mail de otro formulario aparece como desplazada, no como nueva ni como perdida.
- **Umbral:** se mantiene la regla original (100.000 USD de un insider o 250.000 USD en total), con el redondeo al dólar del original (99.999,6 pasa).
- **B evidente** exige mismo valor, misma fecha, mismas acciones, mismo saldo y al menos una línea indirecta. Sin línea indirecta, el vínculo es B fuerte o ambiguo, porque dos consejeros de una SPAC pueden comprar lo mismo el mismo día.
- **Símbolo «NA»:** el original lo conserva, así que se marca como «ambiguo (NA)» y no se excluye en v1-v2.
- **Inverosímiles:** se señalan en los informes y no se corrigen ni se eliminan.

## 12. Problemas detectados

- **Caso E (mide F2-05):** 3.884 filas de consejeros o directivos quitadas por `dedupe_rows` sin que su compra sobreviviera en el mail; en 3.118 la fila conservada era de un titular del 10 %. Afecta a 1.930 pares de mail y ticker, y 596 fichas habrían pasado (v3).
- **Enmiendas como compras nuevas:** 84 fichas originales existen solo porque un 4/A repetía una compra anterior.
- **Clases no ordinarias en fichas originales:** 344 fichas dependían de preferentes, unidades u otra clase, incluidas dos operadas (SOUN y MSTR, preferentes).
- **Agrupación sin evidencia del original:** `dedupe_rows` une filas idénticas de declarantes distintos sin prueba de que sean la misma compra (MYCB: v2 duplica su importe frente a v1 porque esas filas son ambiguas y solo se agrupan en v4).
- **Importes inverosímiles** en 56-95 compras de la ventana según versión (23-26 fichas), heredados de errores del Form 4.

## 13. Limitaciones

- Formularios cuya única compra P está en la tabla de derivados no entran en S0001, que solo descargó formularios con al menos una línea P de no derivados.
- Las clases inciertas (1.572 + 386 líneas) solo se pueden resolver comparando el precio del Form 4 con el de cada clase cotizada (F2.2). El número de fichas de v3 puede cambiar ligeramente tras esa verificación; v3_inciertas acota el efecto (157 fichas).
- 117 enmiendas con varios originales posibles y 636 correcciones por posición siguen inciertas por diseño.
- Los clusters se cuentan por CIK. Unir CIK de la misma persona o entidad es parte de F2.2-F2.3.

## 14. Tests y determinismo

- 64 tests pasan (`auditoria/tests/`), 18 de ellos de F2.1: reglas originales, clasificación, enmiendas (incluida la corrección por posición), vínculos, versiones, formularios conjuntos, calendario de enmiendas, reproducción exacta del original, todos los cambios explicados y hashes del manifiesto.
- Ejecución del pipeline: unos 3,5 minutos. Dos ejecuciones con `PYTHONHASHSEED` distinto dan salidas idénticas byte a byte.
- Los datos originales congelados (`backtest/out`) conservan sus hashes. No se ha modificado ningún fichero existente fuera de `auditoria/`.
- `MANIFEST_F21.csv` recoge el hash de las entradas (S0001, S0002, ficheros de comparación), del código y de cada salida.

## 15. Entregables

| Pedido | Fichero |
| --- | --- |
| Dataset original intacto | `auditoria/datos_fase1/S0001/` (sin cambios, hashes en el manifiesto) y `fase2/f21/compras_v1_original.csv.gz` (reproducción del original) |
| Dataset con líneas clasificadas | `fase2/f21/lineas_P_clasificadas.csv.gz` |
| Cuatro versiones de deduplicación | `fase2/f21/compras_economicas_{v2,v3,v4,v3_inciertas}.csv.gz` y `vinculos.csv.gz` |
| Recuento de compras económicas, importe total e insiders por versión | `fase2/f21/resumen_versiones.csv` |
| Impacto sobre los clusters | `fase2/f21/impacto_clusters.csv` |
| Fichas que cambian de estado | `fase2/f21/fichas_por_version.csv.gz`, `impacto_por_paso.csv` |
| Comparación con las 16.380 compras originales | `fase2/f21/compras_originales_por_version.csv.gz`, `caso_E_compras_perdidas_por_el_original.csv` |
| Enmiendas | `fase2/f21/enmiendas_resueltas.csv` |
| Tests y manifiesto de hashes | `auditoria/tests/test_f21.py`, `fase2/f21/MANIFEST_F21.csv`, `resumen_f21.json` |
| Código | `auditoria/motor/`, `auditoria/scripts/fase2/f21_dedup.py` |
| Decisiones aprobadas | `fase2/DECISIONES_F2.0_APROBADAS.md` |

## 16. ¿Puede empezar F2.2?

Sí, a juicio de esta auditoría. La reproducción del original es exacta y cada diferencia está explicada. Lo que queda abierto en F2.1 (clases inciertas, CIK de una misma persona) depende de precios o identidades, que son el contenido de F2.2. No se empieza sin aprobación.
