# F2.8 · Preregistro de la prueba única fuera de muestra

Estado: **congelado**. Este documento, `PREREGISTRO_F28_HASHES.csv` y `preregistro_comprobaciones.json` se suben a la
rama `auditoria` antes de pedir ningún dato del periodo sellado. El commit que los contiene es la referencia del
preregistro. A partir de él:

- `scripts/fase2/periodo.py` se niega a ejecutar el periodo sellado si cualquiera de los ficheros listados en
  `PREREGISTRO_F28_HASHES.csv` no coincide byte a byte (SHA-256). Es decir, ninguna regla, umbral, coste, comparador,
  métrica ni criterio de veredicto puede cambiar sin que la prueba se detenga.
- Este documento no se edita. Cualquier incidencia posterior se anota en un fichero aparte
  (`INCIDENCIAS_F28.md`), con fecha, y nunca cambia lo escrito aquí.

La comprobación la puede repetir cualquiera: `git show <commit>:auditoria/fase2/f28/PREREGISTRO_F28_HASHES.csv` y
`sha256sum` de cada fichero en el commit de la ejecución sellada.

## 1. Objetivo e hipótesis

Una sola validación fuera de muestra de la hipótesis original de Stonks: que las compras de insiders filtradas con sus
reglas aportan valor sobre tener el mismo dinero en la reserva. No se busca mejorar la rentabilidad, optimizar
parámetros ni rescatar hipótesis.

- Hipótesis nula: C1 no supera a C2.
- Métrica principal, única que decide: **C1 − C2, patrimonio final en EUR, valoración a mercado**. El patrimonio
  liquidable se informa al lado, pero no decide.

## 2. Periodo sellado

| Concepto | Valor |
|---|---|
| Mails (señales) | 01/10/2017 a 30/09/2021, días laborables |
| Sesiones de la cuenta | sesiones de EE. UU. del 01/10/2017 al 30/09/2021 |
| Aportación | 10.000 EUR el 29/09/2017, convertidos a USD antes de la primera apertura |
| Formularios SEC de entrada | Form 3/4/5 presentados del 01/09/2017 al 30/09/2021 (S0001, ya descargado) |

No hay solapamiento con el periodo de desarrollo (mails desde el 01/10/2021). Las posiciones abiertas al final se valoran
al último cierre (a mercado) y con coste de salida (liquidable), igual que en F2.6.

## 3. C1: Stonks Reconstruido de F2.6, sin ningún cambio

C1 es exactamente la cartera principal de F2.6 (E4 de F2.5), con el código congelado:

- **Señales**: identificación de compras P (Form 4 y 4/A, tabla de no derivados), deduplicación y fichas v3c de F2.1 y
  F2.3, identidad CIK-ticker con fecha de F2.2, filtros de `motor/senales.py` con `CONFIG_RECONSTRUIDO` (precios F2.2,
  acciones XBRL publicadas antes del mail, persecución nominal, sin filtro de float): capitalización mínima 50 M USD,
  volumen medio mínimo 0,5 M USD, precio como mucho un 30 % por encima del precio del insider, historial mínimo de 22
  sesiones. Versión sin analistas.
- **Filtro de mercado**: IWM sobre su media de 200 sesiones con 3 cierres de confirmación (`motor/mercado.py`).
- **Cartera** (`motor/cartera.py`, configuración CORREGIDO de F2.4 con los cambios aprobados en F2.5): 2 % del
  patrimonio del cierre anterior por señal, entrada en la apertura de la primera sesión en o después del día del mail, salida al cierre a las 21
  sesiones con el efectivo disponible en la apertura siguiente, acciones enteras, una posición por CIK.
- **Costes**: 0,1 % sobre el valor negociado en cada orden, de acciones y de reserva, cada compra y cada venta por
  separado. Conversión inicial EUR → USD al tipo del BCE del día hábil anterior, con un 0,25 % de coste (supuesto de
  modelización).
- **Dividendos y eventos**: derecho desde la fecha ex, efectivo a los 45 días, retención del 15 % solo en dividendos de
  acciones de EE. UU.; splits con efectivo por fracciones.
- **Reserva**: CSPX.L con el filtro activado e IB01.L con el filtro desactivado, una orden neta por sesión en la
  apertura; sin sesión en Londres no hay orden.
- **Divisa**: cuenta operativa en USD y valoración diaria en EUR con el tipo del BCE (X0001).

Ninguna mejora derivada de F2.6 o F2.7 entra en C1. La versión con analistas (A1) queda fuera de F2.8 por completo.

## 4. C2: solo reserva de F2.6

C2 es el mismo motor, con la misma configuración, sin señales: mismo filtro IWM de 3 cierres, mismas órdenes netas en la
apertura, mismos costes, misma conversión inicial y misma valoración en EUR. No se sustituye por SPY ni por ningún otro
índice.

## 5. Reserva antes de IB01.L

IB01.L empezó a cotizar el 20/02/2019. Antes de esa fecha, con el filtro desactivado:

- **Principal**: el código congelado no da orden de un activo sin precio, así que C1 y C2 venden CSPX.L y dejan el
  efectivo en USD sin remunerar hasta que el filtro vuelve a activarse o hasta el 20/02/2019. Es la regla del motor tal
  cual, sin cambios. Afecta igual a C1 y a C2.
- **Sensibilidad** (no decide): IB01.L empalmado hacia atrás con el rendimiento total de BIL hasta el 20/02/2019, para C1
  y C2 (`SerieEmpalmada` en `f28_prueba.py`).

## 6. Regla de veredicto

Intervalo de referencia: percentiles 2,5 y 97,5 de C1 − C2 en EUR con el bootstrap estacionario emparejado de los
rendimientos diarios de C1 y C2 (bloque medio de 21 sesiones, 10.000 réplicas, semilla 20261213). El bloque de 63
sesiones se informa como robustez. Las cuatro categorías se aplican en este orden (función `veredicto` de
`f28_prueba.py`):

1. **Inconcluso**, si no se cumple algún mínimo de calidad del §7.
2. **Ventaja respaldada**, si C1 − C2 > 0 y el límite inferior del intervalo es > 0, y además la mediana del escenario B
   de supervivencia supera a C2. Si las dos primeras condiciones se cumplen pero la tercera no: **Inconcluso**.
3. **Resultado desfavorable**, si C1 − C2 < 0 y el límite superior del intervalo es < 0.
4. **Sin ventaja demostrada**, en cualquier otro caso.

El criterio no se cambia después de ver los resultados. Los contrastes secundarios del §10 no pueden alterarlo.

## 7. Mínimos de calidad de datos

El veredicto es Inconcluso si ocurre cualquiera de estos:

- C1 ejecuta menos de 100 operaciones.
- Más del 50 % de las fichas v3c del periodo quedan sin serie de precios verificada (sin precio, serie truncada o
  identidad dudosa). En desarrollo fue el 13,9 % (1.698 de 12.233).
- C1 o C2 tienen alguna diferencia de conciliación en USD o en EUR sin explicar.

## 8. Tipo libre de riesgo (Sharpe)

€STR del BCE (X0002) desde el 01/10/2019. Antes, pre-€STR del BCE (serie MMSR del tipo medio recortado ponderado por
volumen, la misma metodología, publicada del 15/03/2017 al 30/09/2019), solicitud X0003. Si X0003 no trae el pre-€STR, se
usa el tipo de la facilidad de depósito del BCE de la misma solicitud, y se dice. Convención act/360. El tipo libre de
riesgo solo afecta al Sharpe, no al veredicto.

## 9. Datos, orden de ejecución y apertura única

Datos necesarios, ninguno descargado todavía (las solicitudes están en `fase2/f28/solicitudes_preparadas/`, fuera de la
carpeta que dispara los workflows):

| Paso | Solicitud | Contenido | Fuente |
|---|---|---|---|
| 1 | S0007 sec_submissions | aceptación, tickers, nombres y bajas de los emisores con compras de sep 2017 a sep 2021 | SEC EDGAR |
| 2 | S0008 xbrl_companyfacts | acciones en circulación XBRL con fecha de referencia y de presentación | SEC EDGAR |
| 3 | S0009 sec_eventos | fusiones, ofertas, bajas y 8-K de sucesión (depende de S0007) | SEC EDGAR |
| 4 | X0003 ecb_pre_estr | pre-€STR y facilidad de depósito | BCE |
| 5 | Yahoo (sesión) | series diarias congeladas de los símbolos del universo y de referencia | Yahoo Finance |

Cada solicitud se sube en un push propio y solo con la autorización específica del responsable del proyecto. Las derivadas (S0006) no se
piden: no alimentan señales (hallazgo F2-11 de F2.2).

Antes de abrir: se registran el manifiesto y los hashes de cada descarga y se comprueba de nuevo que el código coincide
con este preregistro. Apertura: una sola ejecución de `f28_cadena.py` con `AUDITORIA_PERIODO=sellado`, que corre en orden
f21_dedup, f22_identidad, f22_precios, f22_v3_clases, f22_supervivencia, f23_fichas, f23_senales, f23_eventos,
f23_supervivencia y f28_prueba. Las fechas reales de las tablas de identidad y de la descarga de Yahoo se pasan por
entorno (`AUDITORIA_FECHA_IDENTIDAD`, `AUDITORIA_FIN_DESCARGA_YAHOO`).

Protocolo ante fallos técnicos: si un paso se detiene con un error antes de que `f28_prueba` escriba resultados, se
documenta en `INCIDENCIAS_F28.md`. Solo se admite una corrección que no cambie ninguna regla ni ningún número que
`f28_prueba` produciría con datos correctos. Esa corrección va en un commit propio, con el diff, la nueva lista de hashes y
la explicación, antes de seguir. Una vez que `f28_prueba` ha escrito resultados, no se repite nada ni se prueba otra
configuración. Los problemas que aparezcan después se documentan sin cambiar la metodología.

Datos posteriores a cada señal: las señales solo usan precios anteriores a la apertura de entrada, acciones XBRL
presentadas antes del mail y formularios aceptados antes del mail (controles de F2.3; F2.7 sesgo 8: 0 de 3.495 aceptados
en o después de la apertura). La identidad CIK-ticker usa tablas actuales con vigencias. Los eventos posteriores
(fusiones, bajas) solo clasifican datos ausentes y no intervienen en ninguna señal.

## 10. Contrastes secundarios (exploratorios)

Autorizados por el responsable del proyecto el 13/12. No cambian el veredicto, no justifican cambios de parámetros y no crean una versión nueva.

- **A**: señales con el filtro activado y margen de IWM sobre su media de 200 sesiones de al menos el 10 % (tramo "más de
  10 %" de F2.7).
- **B**: señales cuyos declarantes incluyen a un CFO u otro directivo con cargo, sin ser CEO ni presidente, con la
  jerarquía fija de F2.7 (`tipo_insider` de `f27_robustez.py`). Excluye "solo consejeros".

Para cada uno: subcartera con solo sus señales frente a C2 (C1 − C2 del grupo en EUR, bootstrap 21 y 63), exceso por
operación frente a CSPX.L en la misma ventana con errores agrupados por emisor y mes, y muestra suficiente si hay al
menos 30 operaciones, 20 emisores y 12 meses de entrada. Si no la hay, se declara y no se interpreta.

## 11. Qué se informa

C1 y C2 en EUR (a mercado y liquidable) y C1 − C2; rentabilidad acumulada y anual compuesta, máxima caída y duración,
volatilidad, Sharpe con €STR (y pre-€STR) y sin ajustar; señales, operaciones, emisores independientes, resultado neto de
las operaciones, comisiones y costes por tipo, exposición media; rentabilidad por año y por mes; descomposición en USD de
C1 − C2 (operaciones frente a reserva y efectivo); distribución y concentración de operaciones; exceso por operación con
errores agrupados por emisor y mes; Newey-West de la diferencia diaria; bootstrap 21 y 63 de C1 − C2; punto de equilibrio
de costes por orden frente a C2; supervivencia B (100 sorteos) y C (−25 %, −50 %, −100 %) y su punto de equilibrio;
sensibilidad del hueco de reserva; datos ausentes por categoría; conciliación financiera en USD y EUR; veredicto y
recomendación sobre seguir desarrollando Stonks. No se calculan C3 a C6 ni A1.

## 12. Potencia: efecto mínimo detectable

Con la volatilidad de la diferencia diaria C1 − C2 del periodo de desarrollo (13,8 % anual) y unos 4 años de sesiones
(1.008 supuestas), el bootstrap estacionario de bloque 21 da un error típico de C1 − C2 al final de unos 3.100 EUR. El
efecto mínimo detectable, con contraste bilateral al 5 % y potencia del 80 %, es de unos **8.700 EUR** sobre 10.000 EUR,
unos 16 puntos de rentabilidad logarítmica anual (bloque 63: 9.260 EUR). Detalle en `preregistro_comprobaciones.json`.

Consecuencia, declarada antes de ver nada: la prueba solo puede respaldar una ventaja o una desventaja muy grande. Una
diferencia real menor tiene una probabilidad alta de acabar en "Sin ventaja demostrada", y ese resultado no prueba que
el efecto sea cero. Como referencia, la misma regla aplicada al periodo de desarrollo (C1 − C2 = −5.277,41 EUR, intervalo
de −12.087,77 a +3.169,91 EUR) da "Sin ventaja demostrada".

## 13. Declaración de no consulta previa

Se comprueba con `f28_preregistro.py` (resultado en `preregistro_comprobaciones.json`): no existen salidas selladas ni
datos de S0006 a S0009 ni de X0003; ninguna salida de resultados publicada tiene fechas anteriores al 01/10/2021; ningún
commit ha tocado esas rutas. Lo que ya existe del periodo sellado, y para qué se usó:

- S0001 (Form 3/4/5 de 2017q3 a 2026q3) incluye los formularios de 2017-2021. En F1 y F2.1 se usaron para recuentos de
  calidad de datos y para clasificar líneas (`lineas_P_clasificadas`), nunca para señales, carteras ni rentabilidades.
- Las series de Yahoo de F2.2 (privadas) se descargaron con historia completa, también para años anteriores a 2021, para
  los símbolos del universo de desarrollo y los de referencia (SPY, IWM, BIL, CSPX.L, IB01.L). Ningún cálculo de
  resultados ha leído fechas anteriores al 01/10/2021, salvo las 200 sesiones de la media de IWM y las 22 sesiones de
  historial previas a cada señal de desarrollo.
- Se consultó la fecha de la primera sesión de IB01.L, CSPX.L y BIL (metadatos de Yahoo) para preparar el §5. No se miró
  ningún precio ni ninguna rentabilidad del periodo sellado.

Nadie, ni la auditoría ni el responsable del proyecto, ha calculado C1, C2 ni ninguna señal del periodo sellado.

## 14. Comprobación de reproducción

`f28_prueba.py` con `AUDITORIA_PERIODO=desarrollo` reproduce al céntimo C1 12.595,48 EUR y C2 17.872,89 EUR, el intervalo
de F2.6 de la diferencia de CAGR (bloque 21) y los contrastes A (+1.353,71 EUR) y B (+1.369,54 EUR) de F2.7
(`reproduccion_desarrollo/`). Con `AUDITORIA_PERIODO=ensayo`, la cadena completa sigue el camino de código del periodo
sellado (sin comparaciones con el original) con datos de desarrollo y da los mismos números (registro en
`ensayo_cadena.log`, comparación en `ensayo_comparacion.json`). En el ensayo solo cambian las columnas de comparación con
el original y las del filtro de analistas, que fuera del periodo de desarrollo no tiene datos (otra razón por la que A1 no
entra). La repetición de F2.1-F2.3 en modo desarrollo da salidas públicas y privadas idénticas byte a byte; solo cambian
las filas de código de los manifiestos.

## 15. Limitaciones conocidas

- Supervivencia: Yahoo no tiene muchas empresas que dejaron de cotizar. En 2017-2021 la proporción de fichas sin serie
  puede ser mayor que en desarrollo (más fusiones y bajas acumuladas). Se trata con los escenarios B y C y con el mínimo
  del §7. El sesgo favorece a la estrategia.
- Identidad: tablas CIK-ticker actuales con vigencias y símbolos declarados en los formularios; los cambios de ticker
  antiguos pueden no enlazarse.
- XBRL: las acciones en circulación de 2017-2018 pueden faltar más a menudo; las señales sin capitalización verificable se
  mantienen como en F2.6 (alerta MARKET_CAP_UNAVAILABLE).
- Precios: series ajustadas de Yahoo descargadas hoy; IWM con rendimiento total ajustado hacia atrás, como en desarrollo.
- Costes: sin diferencial ni deslizamiento en el principal (sensibilidades de costes, separadas).
- Reserva: hueco de IB01.L de 16 meses (§5).
- Potencia: §12.
- Dependencia: las operaciones se solapan y repiten emisores; por eso el intervalo de referencia es el bootstrap por
  bloques de la cartera, y el exceso por operación se agrupa por emisor y mes.
