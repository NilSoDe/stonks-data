# F2.7: criterios de agrupación y de prueba fijados antes de calcular resultados

Este fichero se escribe y se sube a la rama `auditoria` antes de ejecutar ningún cálculo de resultados por grupo. Fija
las agrupaciones, los umbrales, las pruebas y la muestra mínima. Ningún umbral se ha elegido mirando rentabilidades: son
cortes convencionales o derivados de las reglas de la estrategia. No se cambia ningún parámetro, filtro, regla de entrada,
regla de salida ni tamaño de posición, y no se lee el periodo sellado (mails de octubre de 2017 a septiembre de 2021).

## 1. Muestra y etiquetas

- **Stonks Reconstruido (principal)**: las 3.495 señales sin filtro de analistas de F2.3 y su cartera C1 de F2.6
  (1.101 operaciones). Es la base de todos los resultados principales.
- **Con analistas (análisis separado, D6)**: las señales A1 y su cartera, con las mismas agrupaciones, pruebas y
  muestra mínima, en tablas aparte. Nunca entra en el resultado principal ni en la recomendación.
- **Stonks Sensibilidad**: diagnósticos con supuestos (por ejemplo, rentabilidad hipotética de señales no ejecutadas),
  siempre etiquetados.
- Stonks Original solo aparece en la revisión de sesgos (por ejemplo, la distribución de las configuraciones originales).

## 2. Atributos por señal (solo información disponible antes de la apertura de entrada)

| Dimensión | Atributo | Grupos | Fuente |
| --- | --- | --- | --- |
| Año de entrada | año de `dia_entrada` | 2021 (oct-dic), 2022, 2023, 2024, 2025, 2026 (ene-sep) | F2.3 |
| Régimen: tendencia | cierre de SPY frente a su media de 200 sesiones al cierre anterior a la entrada | por encima, por debajo | F2.2 |
| Régimen: volatilidad | volatilidad realizada de SPY en las 21 sesiones hasta el cierre anterior, anualizada | menos de 15 %, 15 % a 25 %, más de 25 % | F2.2 |
| Régimen: margen del filtro | IWM frente a su media de 200 sesiones al cierre anterior | 0 % a 5 %, 5 % a 10 %, más de 10 %, filtro desactivado | F2.2 |
| Capitalización | capitalización XBRL a la fecha de la señal (acciones XBRL publicadas por precio) | menos de 300 M USD, 300 M a 2.000 M, 2.000 M a 10.000 M, más de 10.000 M, no verificable | F2.3 |
| Liquidez | volumen medio diario en USD de la regla original | 0,5 M a 1 M USD, 1 M a 5 M, 5 M a 20 M, más de 20 M | F2.3 |
| Sector | oficina sectorial de la SEC del emisor (`ownerOrg` de submissions) | cada oficina; las de menos de la muestra mínima se marcan | S0002 |
| Tipo de insider | cargos de los declarantes que califican en las compras de la señal, por jerarquía fija | CEO o presidente; CFO u otro directivo; solo consejeros; solo titulares del 10 %; sin dato | F2.1 |
| Importe de la compra | importe total de la señal (v3) | 100 k a 250 k USD, 250 k a 1 M, 1 M a 5 M, más de 5 M | F2.3 |
| Número de insiders | insiders distintos de la señal (v3) | 1, 2, 3 o más | F2.3 |
| Calidad de los datos | capitalización XBRL verificada o no; señal que depende de un salto no verificable; estado de identidad de F2.2; alertas de datos de la señal; operación con split durante la tenencia | según la etiqueta | F2.2, F2.3, F2.4 |

Jerarquía del tipo de insider: si algún declarante que califica tiene un cargo con CEO, Chief Executive o President (no
Vice President), "CEO o presidente"; si no, si alguno tiene otro cargo ejecutivo, "CFO u otro directivo"; si no, si
alguno es consejero (`Dir`), "solo consejeros"; si no, si alguno es titular del 10 %, "solo titulares del 10 %"; si no,
"sin dato". El sector es la clasificación actual de la SEC, no histórica: limitación declarada.

Además: concentración por emisor (operaciones y resultado de los emisores con más operaciones) y primera señal de un
emisor frente a señales repetidas.

## 3. Medidas por grupo

Sobre las operaciones de C1 del grupo: señales y operaciones ejecutadas (y no ejecutadas por motivo), emisores
distintos, meses de entrada distintos, rentabilidad neta media, mediana, percentiles 5/25/75/95, acierto, resultado neto
en USD, comisiones, capital medio, exceso bruto frente a la reserva activa (CSPX.L) en la misma ventana, con error típico
agrupado en dos dimensiones (emisor y mes de entrada), t e intervalo del 95 %, y la parte de las operaciones que cae en el
año con más operaciones del grupo.

Sobre una **subcartera** por grupo: el mismo motor y configuración de C1 con solo las señales del grupo, frente a C2
(misma reserva, filtro, órdenes y costes): patrimonio final, C1g - C2, CAGR, volatilidad, máxima caída, Sharpe con
€STR, exposición media, comisiones, y bootstrap estacionario de la diferencia diaria (bloques de 21 y 63 sesiones,
10.000 réplicas, semilla 20261213) con intervalo de la diferencia de CAGR y probabilidad de que sea positiva. Costes:
la misma diferencia con 25 y 50 pb adicionales por lado en órdenes de acciones. Y la cartera **C1 sin el grupo**, para
medir la aportación marginal del grupo dentro de C1 (C1 - C1 sin g). Las subcarteras no son sumables entre sí: el
tamaño y el efectivo dependen de qué otras señales hay.

Asociación multivariante (descriptiva): regresión del exceso por operación sobre las dimensiones a la vez (efectos de
año incluidos), con errores agrupados por emisor y mes. No es causalidad.

## 4. Muestra mínima y pruebas múltiples

- Un grupo tiene **muestra insuficiente** si tiene menos de 30 operaciones, menos de 20 emisores distintos o menos de 12
  meses de entrada distintos. Se muestran sus cifras, pero no se interpretan ni se usan en las conclusiones.
- Con unas 50 comparaciones, se informan los p-valores sin ajustar y ajustados (Holm dentro de cada dimensión y
  Benjamini-Hochberg sobre todas). Un grupo solo cuenta como evidencia si su resultado sobrevive al ajuste y tiene muestra
  suficiente; aun así es una hipótesis que habría que validar en el periodo sellado, no una regla nueva.
- Ningún grupo se elige, se descarta ni se combina por su rentabilidad. No se proponen filtros nuevos.

## 5. Revisión de los 12 sesgos

Los de la especificación de la Fase 2 (§9): anticipación, supervivencia, selección, data snooping, sobreajuste,
supervivencia de tickers, eventos corporativos, momento de publicación, deslistados, liquidez, ejecución y divisa. Para
cada uno: si está presente, dirección probable, magnitud cuando se pueda medir, si se puede corregir con los datos
disponibles, incertidumbre que queda y si afecta a la lectura de F2.6. Documentar un sesgo no equivale a corregirlo.
