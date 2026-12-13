# Informe F2.6: resultados económicos y estadísticos frente a los comparadores

Rama `auditoria`. Periodo 01/10/2021 a 30/09/2026 (1.254 sesiones de EE. UU.), todos los comparadores desde 10.000 EUR
aportados antes de la primera apertura. Reglas de F2.3 a F2.5 sin cambios: no se han modificado señales ni parámetros,
no se ha elegido ninguna configuración por su resultado y el periodo sellado (mails de octubre de 2017 a septiembre de
2021) no se ha leído. Este periodo se usó para diseñar la estrategia original (F2.0 §4.12): ningún resultado de aquí es
evidencia fuera de muestra. Los resultados son descriptivos y no prueban causalidad.

## 1. Resultado del bloque

- **Las señales no aportan valor frente a mantener el capital en la reserva.** C1 Stonks Reconstruido termina en
  12.595,48 EUR y C2 solo reserva, con el mismo filtro, órdenes y costes, en 17.872,89 EUR: **-5.277,41 EUR** (-5.258,52
  liquidable). C1 no está por encima de C2 en ninguna sesión.
- **La diferencia es sobre todo coste de oportunidad.** Las operaciones con señal pierden 1.036,35 USD netos; el resto
  (-4.956,14 USD) es la rentabilidad que dejan de ganar los 7.968 USD medios sacados de la reserva para financiarlas.
- **Estadística**: diferencia de CAGR -7,6 puntos, IC 95 % [-17,5; +3,7] (bloques de 21 sesiones); probabilidad de
  diferencia positiva 8,6 %. Sharpe con €STR 0,23 frente a 0,89, diferencia IC 95 % [-1,29; -0,05].
- **Costes**: no hay coste adicional que C1 pueda soportar: ya queda por debajo con coste cero. Haría falta una mejora de
  precio de 85,5 pb por lado en cada orden de acciones para igualar a C2. Sin ninguna comisión seguiría 4.329 EUR por
  debajo.
- **Supervivencia**: con las fichas ausentes el resultado empeora: escenario B mediana 8.952,74 EUR; escenario C entre
  4.049,99 y 3.923,04 EUR.
- **Solo la versión con analistas** (análisis separado) supera a C2, en +616,28 EUR, sin significación estadística
  (probabilidad positiva 57 %) y con peor Sharpe que C2.
- Todas las carteras con conciliación (comparadores, 12 sensibilidades con su C2 y 121 escenarios de supervivencia)
  cuadran al céntimo en USD y EUR. 150 tests pasan (13 nuevos). Salidas idénticas con dos semillas de hash.

## 2. Comparadores

Todos desde 10.000 EUR, 0,1 % por orden, acciones enteras, tipo BCE, valoración a mercado y liquidable.

| Id | Comparador | Final EUR | Liquidable EUR | CAGR | Volatilidad | Sharpe €STR | Sharpe sin ajuste | Sortino €STR | Calmar | Máxima caída |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | Stonks Reconstruido | 12.595,48 | 12.552,13 | 4,7 % | 17,3 % | 0,23 | 0,35 | 0,33 | 0,15 | -31,2 % |
| C2 | Solo reserva | 17.872,89 | 17.810,65 | 12,3 % | 11,5 % | 0,89 | 1,07 | 1,28 | 0,79 | -15,5 % |
| C3 | SPY comprar y mantener | 18.772,05 | 18.707,03 | 13,4 % | 17,8 % | 0,68 | 0,80 | 0,98 | 0,60 | -22,4 % |
| C4 | BIL comprar y mantener | 11.821,00 | 11.779,70 | 3,4 % | 7,7 % | 0,20 | 0,48 | 0,28 | 0,27 | -12,6 % |
| C5 | SXR8.DE comprar y mantener | 19.280,82 | 19.261,77 | 14,0 % | 15,0 % | 0,81 | 0,96 | 1,14 | 0,61 | -23,0 % |
| C6 | Mismas señales, reserva SPY/BIL | 12.429,66 | 12.386,88 | 4,4 % | 18,0 % | 0,22 | 0,33 | 0,31 | 0,14 | -31,2 % |
| C6b | Solo reserva SPY/BIL | 17.306,14 | 17.246,12 | 11,6 % | 12,1 % | 0,79 | 0,97 | 1,13 | 0,69 | -16,8 % |

El €STR acumulado del periodo es +11,1 %. Volatilidad, Sharpe y Sortino con rendimientos diarios en EUR y 252 sesiones
por año.

| Id | Caída: pico, mínimo, recuperación | Sesiones hasta recuperar | Exposición media a acciones (máx.) | Renta variable total media | Rotación anual acciones / reserva | Comisiones USD | Retenciones USD | Meses positivos (de 60) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 14/07/2022, 29/11/2023, 25/11/2025 | 846 | 34 % (100 %) | 64 % | 8,6 / 8,6 | 914,38 | 34,89 | 33 |
| C2 | 28/09/2022, 14/04/2023, 12/02/2024 | 344 | 0 % | 62 % | 0 / 4,3 | 311,44 | 0 | 36 |
| C3 | 19/02/2025, 21/04/2025, 27/10/2025 | 173 | 98 % | 98 % | 0,2 / 0 | 11,61 | 131,71 | 38 |
| C4 | 28/09/2022, 18/07/2023, 22/11/2024 | 542 | 99 % | 0 % (renta fija) | 0,2 / 0 | 13,32 | 322,56 | 33 |
| C5 | 19/02/2025, 09/04/2025, 27/10/2025 | 173 | 98 % | 98 % | 0,1 / 0 | 9,76 | 0 | 35 |

Rentabilidad por año natural (2021 y 2026 parciales):

| Año | C1 | C2 | C3 | C4 | C5 | C1 - C2 |
| --- | --- | --- | --- | --- | --- | --- |
| 2021 (oct-dic) | -2,8 % | 9,6 % | 12,3 % | 1,8 % | 14,8 % | -12,4 |
| 2022 | -8,5 % | 0,3 % | -12,8 % | 7,5 % | -14,0 % | -8,8 |
| 2023 | -10,9 % | 4,4 % | 21,1 % | 0,5 % | 22,0 % | -15,3 |
| 2024 | 22,8 % | 33,0 % | 32,0 % | 11,0 % | 31,7 % | -10,1 |
| 2025 | 14,8 % | 0,7 % | 3,4 % | -8,5 % | 4,7 % | +14,1 |
| 2026 (ene-sep) | 12,8 % | 16,4 % | 16,0 % | 5,8 % | 16,2 % | -3,6 |

Las rentabilidades mensuales de todos están en `fase2/f26/rentabilidad_mensual.csv`.

**Diferencias inevitables entre comparadores.** C3 y C4 son ETF de EE. UU.: pagan dividendos a la cuenta, con retención
del 15 %. Los repartos de BIL podrían estar exentos como intereses, según el fondo y el bróker (con 0 % C4 termina en
12.135,72 EUR). Además no los puede comprar un minorista de la UE: son referencia histórica. C5 cotiza en EUR en Xetra:
no hay conversión ni efecto del tipo de cambio, y se valora en las sesiones de EE. UU. con su último cierre. Los UCITS de
acumulación (CSPX.L, IB01.L, SXR8.DE) no reparten: no hay retención en la cuenta y la del fondo ya está en el precio, así
que no se duplica. El impuesto personal sobre plusvalías no se modela en ningún comparador.

## 3. Valor incremental de las señales: C1 frente a C2

| Concepto | Valor |
| --- | --- |
| Diferencia final a mercado | -5.277,41 EUR |
| Diferencia final liquidable | -5.258,52 EUR |
| Sesiones con C1 por encima de C2 | 0 de 1.254 |
| Diferencia más negativa | -6.128,17 EUR el 18/12/2024 |
| Diferencia en USD | -5.992,49 |
| de ella, resultado de las operaciones con señal | -1.036,35 |
| de ella, reserva y efectivo de C1 menos los de C2 | -4.956,14 |
| de esto, comisiones de 397 órdenes de reserva más | -144,15 |
| Capital medio fuera de la reserva en C1 | 7.968,15 USD |

La segunda línea es el coste de oportunidad pedido: el dinero que financia las posiciones deja de estar en la reserva, y
en este periodo la reserva rindió más que las operaciones. Con la reserva SPY/BIL el resultado es el mismo
(C6 - C6b = -4.876,48 EUR): no depende de los UCITS.

**Contrastes sin suponer independencia** (bootstrap estacionario, 10.000 réplicas, semilla fija):

| Medida C1 - C2 | Punto | IC 95 % bloques 21 | P(>0) | IC 95 % bloques 63 | P(>0) |
| --- | --- | --- | --- | --- | --- |
| Diferencia de CAGR | -7,6 puntos | [-17,5; +3,7] | 8,6 % | [-17,5; +4,7] | 9,9 % |
| Diferencia de Sharpe con €STR | -0,65 | [-1,29; -0,05] | 1,9 % | [-1,33; 0,00] | 2,5 % |
| Diferencia media diaria anualizada | -6,2 puntos | [-16,1; +4,0] | 11,3 % | [-16,1; +5,0] | 12,8 % |

Newey-West sobre la diferencia de rendimiento diario: t = -1,29 con 21 retardos y -1,22 con 63. Sharpe deflactado de C1
con 1.100 pruebas (indicio con supuestos): 0,003. Sobre C1 solo: CAGR 4,7 % con IC 95 % [-9,3 %; +21,1 %] y Sharpe con
€STR 0,23 con IC [-0,60; +1,08] (bloques de 21).

**Lectura.** No hay evidencia de valor incremental positivo. El peor Sharpe frente a C2 es casi significativo; la menor
rentabilidad no lo es al 5 % porque cinco años de una estrategia volátil dan intervalos anchos. Las sesiones se tratan
como dependientes (bloques y Newey-West), nunca como observaciones independientes.

## 4. Punto de equilibrio de costes

C2 no opera acciones, así que un coste adicional en las órdenes de acciones solo mueve C1.

| Coste adicional por lado en órdenes de acciones | C1 - C2 (EUR) |
| --- | --- |
| Mejora de 100 pb | +1.120,40 |
| Mejora de 50 pb | -2.438,84 |
| 0 pb (principal) | -5.277,41 |
| 10 pb | -5.833,48 |
| 25 pb | -6.293,11 |
| 50 pb | -7.494,11 |
| 100 pb | -9.471,17 |

**No existe un coste adicional positivo que la estrategia soporte frente a C2.** El equilibrio está en -85,5 pb por
lado: haría falta comprar 0,85 % más barato y vender 0,85 % más caro que la apertura y el cierre en cada operación.

Capas separadas (no se suman entre sí):

| Capa | C1 EUR | C2 EUR | C1 - C2 |
| --- | --- | --- | --- |
| Sin ninguna comisión (referencia) | 13.822,61 | 18.151,82 | -4.329,21 |
| Principal | 12.595,48 | 17.872,89 | -5.277,41 |
| 10 pb en todas las órdenes | 11.721,33 | 17.308,90 | -5.587,57 |
| 25 pb | 10.352,29 | 16.613,56 | -6.261,27 |
| 50 pb | 8.202,19 | 15.689,49 | -7.487,30 |
| 100 pb | 5.584,96 | 13.964,38 | -8.379,42 |
| Corwin-Schultz en acciones (estimado, sensibilidad) | 9.356,93 | 17.872,89 | -8.515,96 |

## 5. Operaciones de C1

| Medida | Valor |
| --- | --- |
| Operaciones | 1.101 (1.053 a 21 sesiones, 48 abiertas al final) |
| Resultado neto medio / mediana | -0,42 % / -2,5 % |
| Percentiles 5 / 25 / 75 / 95 | -27,4 % / -11,5 % / +7,9 % / +33,1 % |
| Acierto | 43,7 % |
| Abiertas al final | -5,6 % de media, -813,78 USD en total |
| Exceso bruto frente a CSPX.L en la misma ventana | media -0,84 %, error típico agrupado (emisor y mes) 1,06 %, t -0,80 |
| Señales no ejecutadas | 1.701 filtro desactivado, 439 ya en cartera, 235 sin efectivo, 19 por debajo de una acción |
| Capital medio en acciones | 3.847 USD (34 % del patrimonio) |

Por año de entrada, resultado neto medio y acierto: 2021 -10,3 % (22 %), 2022 -11,3 % (19 %), 2023 -5,1 % (37 %), 2024
+1,3 % (41 %), 2025 +6,1 % (57 %), 2026 -0,2 % (49 %).

**Concentración.** Beneficio bruto 15.948,91 USD y pérdida bruta -16.985,26. La mejor operación es el 2,5 % del beneficio
bruto, las 10 mejores el 13,6 % y las 50 mejores el 38,3 %. Sin las 10 mejores el resultado pasa de -1.036 a -3.201 USD;
sin las 50, a -7.150 USD. El resultado no depende de unos pocos ganadores: es negativo con ellos.

## 6. Supervivencia (Stonks Sensibilidad)

Las 1.698 fichas sin serie verificada de F2.3 entran como operaciones sintéticas en su fecha, con el mismo tamaño,
comisiones, filtro y control de "ya en cartera", y una rentabilidad supuesta a 21 sesiones. Son supuestos, no
rentabilidades observadas.

- **Escenario B** (probabilidad observada por año y cuartil de importe; rentabilidad bruta del percentil 25 de las
  operaciones observadas de su año, de -20,5 % en 2022 a -6,7 % en 2025; 100 sorteos): mediana 8.952,74 EUR (p5-p95
  8.545-9.352), unas 174 operaciones sintéticas, ningún sorteo por encima de C2.
- **Escenario C** (todas las ausentes, pérdida fija):

| Categoría | Fichas | -25 %: final EUR | -50 % | -100 % |
| --- | --- | --- | --- | --- |
| Todas | 1.698 | 4.049,99 | 4.013,47 | 3.923,04 |
| Identidad dudosa | 263 | 7.866,37 | 5.448,41 | 3.852,63 |
| Serie truncada | 203 | 10.138,43 | 8.170,02 | 4.810,89 |
| Sin precio: fusión, adquisición u oferta | 969 | 5.870,25 | 5.757,52 | 5.477,12 |
| Sin precio: quiebra | 194 | 11.171,60 | 9.062,01 | 6.273,77 |
| Sin precio: baja sin causa estructurada | 61 | 11.740,41 | 11.050,74 | 8.929,35 |
| Sin precio: sin evento SEC | 8 | 12.450,04 | 12.110,08 | 11.669,95 |

Con todas las ausentes, menos operaciones llegan a ejecutarse cuanto mayor es la pérdida (273, 125 y 54), porque el
patrimonio y el tamaño caen; por eso los tres finales son parecidos.

**Punto de equilibrio frente a C2.** Como C1 ya queda por debajo de C2 sin las ausentes, no hay pérdida de equilibrio:
las ausentes tendrían que ganar de media un **+4,3 % en 21 sesiones** para que C1 con ellas igualara a C2, frente al
-0,2 % bruto de las observadas.

## 7. Sensibilidades aprobadas, frente a su C2 coherente

| Código | Cambio | Final EUR | C2 EUR | Diferencia |
| --- | --- | --- | --- | --- |
| S1 | sin las 545 señales sin capitalización verificable | 14.855,82 | 17.872,89 | -3.017,07 |
| S2 | sin las 10 señales con salto no verificable | 12.493,95 | 17.872,89 | -5.378,94 |
| S3 | sin ambas | 14.942,43 | 17.872,89 | -2.930,46 |
| D30 / D60 | dividendos a 30 / 60 días | 12.603,33 / 12.601,96 | 17.872,89 | -5.269,56 / -5.270,93 |
| X0 / X0,1 / X0,5 | conversión 0 / 0,1 / 0,5 % (C2 también) | 12.590,36 / 12.510,79 / 12.511,09 | 17.896,26 / 17.885,39 / 17.860,70 | -5.305,90 / -5.374,60 / -5.349,61 |
| R0 / R30 | retención 0 / 30 % | 12.635,60 / 12.567,86 | 17.872,89 | -5.237,29 / -5.305,03 |
| S4 | acciones fraccionadas (C2 también) | 12.650,68 | 18.002,84 | -5.352,16 |
| A1 | con analistas (análisis separado) | 18.489,17 | 17.872,89 | +616,28 |

**A1 frente a C2** (análisis separado, D6): diferencia de CAGR +0,8 puntos con IC 95 % [-5,9; +8,7] y probabilidad
positiva 57 %; Sharpe con €STR 0,78 frente a 0,89 (diferencia -0,11, IC [-0,55; +0,32]); máxima caída -19,5 % frente a
-15,5 %; Sharpe deflactado 0,001. La ventaja no se distingue de cero, y el filtro de analistas también se eligió con este
periodo. Por D6, si solo esta versión mostrara ventaja el veredicto máximo sería PROMETEDORA, PERO NO VALIDADA.

**Ruido de trayectoria**: las diferencias de menos de unos 100 EUR (D30, D60, X, R) no son interpretables por sí solas.

## 8. Patrimonio a mercado y liquidable

| Id | A mercado | Liquidable | Diferencia | Coste de salida (USD) | Conversión a EUR | Dividendos pendientes (USD, en patrimonio) |
| --- | --- | --- | --- | --- | --- | --- |
| C1 | 12.595,48 | 12.552,13 | 43,35 | 13,50 | 31,46 | 124,94 |
| C2 | 17.872,89 | 17.810,65 | 62,24 | 19,98 | 44,64 | 0 |
| C3 | 18.772,05 | 18.707,03 | 65,02 | 20,59 | 46,88 | 43,35 |
| C4 | 11.821,00 | 11.779,70 | 41,30 | 13,38 | 29,52 | 34,51 |
| C5 | 19.280,82 | 19.261,77 | 19,05 | 19,05 (EUR) | 0 | 0 |

Los dividendos pendientes son derechos reconocidos en la fecha ex y aún no cobrados (45 días): forman parte de los dos
patrimonios y no tienen coste de salida. Dividendos cobrados brutos en C1: 232,71 USD (34,89 de retención).

## 9. Reconciliación

Cada cartera (C1, C2, C6, C6b, A1, las 12 sensibilidades con su C2 y los 121 escenarios de supervivencia B y C) pasa las
comprobaciones de F2.4 y F2.5: diario de efectivo frente a efectivo, componentes frente a patrimonio, revaloración
independiente de posiciones, movimientos de cada operación frente a su resultado, efectivo nunca negativo, libro EUR
componente a componente y aportación más resultados más efecto del tipo igual al patrimonio. Comprar y mantener (C3, C4,
C5 y sus sensibilidades) pasa diario, componentes, efectivo no negativo y libro EUR. 0 diferencias en todas.

## 10. Limitaciones estadísticas

- Cinco años y una estrategia volátil: los intervalos de la diferencia de CAGR tienen unos 20 puntos de ancho.
- El periodo está contaminado: la zona de rebote, el filtro IWM, el tamaño y el plazo se eligieron con él. Un resultado
  positivo aquí no habría sido evidencia; uno negativo pesa más, pero tampoco es fuera de muestra.
- El Sharpe deflactado supone 1.100 pruebas independientes y varianza 1/(T-1) del estimador: es un indicio.
- Los escenarios B y C usan rentabilidades supuestas.
- Robustez por grupos (capitalización, liquidez, sector, tipo de insider) y la revisión de los 12 sesgos son F2.7.

## 11. Ficheros y reproducibilidad

- Código: `motor/metricas.py` y `motor/supervivencia.py` (nuevos), `motor/cartera.py` (opción
  `deslizamiento_acciones_pb`), `scripts/fase2/f26_resultados.py`, `f26_manifiesto.py`, `tests/test_f26.py`;
  `scripts/externos.py` con la tarea `ecb_estr` (X0002).
- Salidas públicas en `auditoria/fase2/f26/`: comparadores, curvas diarias en EUR (a mercado y liquidables), rentabilidad
  anual y mensual, sensibilidades, costes, supervivencia, libros de cada comparador y `resumen_f26.json`. Manifiesto
  `MANIFEST_F26.csv`. Las salidas de F2.1 a F2.5 no cambian; solo los hashes de código de sus manifiestos.
- Privado: `privado_20261213.tar` en la carpeta privada del proyecto (`auditoria/f26/`): operaciones de C1 con precio y
  exceso por operación frente a la reserva.
- `EXPERIMENT_LOG.csv`: E0003.

## 12. Para tu decisión antes de F2.7

1. Aceptar los resultados de F2.6 como base de F2.7, con C1 - C2 como medida principal.
2. Confirmar que F2.7 haga la robustez por grupos sin cambiar parámetros (año, régimen, capitalización, liquidez, sector,
   tipo de insider, importe, número de insiders, calidad de datos) y la revisión de los 12 sesgos.
3. Decidir si la versión con analistas sigue como análisis separado en F2.7 y F2.8 (propuesta: sí, sin cambiar su papel).
