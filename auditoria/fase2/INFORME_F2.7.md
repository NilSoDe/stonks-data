# Informe F2.7: robustez por grupos y revisión de los 12 sesgos

Rama `auditoria`. Periodo 01/10/2021 a 30/09/2026. Los criterios de agrupación, umbrales, pruebas y muestra mínima se
fijaron en `fase2/f27/CRITERIOS_F27.md` y se subieron a la rama (commit 120c5b4) antes de calcular ningún resultado por
grupo. No se ha cambiado ningún parámetro, filtro, regla de entrada o salida ni tamaño de posición; ningún grupo se ha
elegido, descartado ni combinado por su rentabilidad; el periodo sellado (mails de octubre de 2017 a septiembre de 2021)
no se ha leído y no se ha ejecutado ningún workflow. Los resultados son descriptivos y no prueban causalidad.

## 1. Resumen ejecutivo

- **El resultado negativo de F2.6 es general, no está concentrado en un grupo.** De los 44 grupos con muestra
  suficiente, 34 dan una subcartera por debajo de C2. Los 10 que quedan por encima lo hacen por poco (entre +27 y
  +1.370 EUR) y ninguno se distingue de cero: la mayor probabilidad de diferencia positiva es del 84 % y ningún p-valor
  sobrevive al ajuste por pruebas múltiples. Por operación, solo 12 de esos 44 grupos tienen un exceso medio positivo
  frente a la reserva, y ninguno es significativo tras el ajuste.
- **Ninguna característica de la señal explica el resultado.** En la regresión del exceso por operación sobre todas las
  dimensiones a la vez, capitalización, liquidez, sector, tipo de insider, importe y número de insiders no son
  significativos (contrastes conjuntos con p entre 0,13 y 0,97). La única dimensión significativa es el **año de
  entrada** (p < 0,001).
- **El resultado depende del periodo.** Las entradas de 2021 a 2023 pierden entre un 4,5 % y un 10,8 % frente a la reserva;
  las de 2025 ganan un 5,7 %. Por la regla de muestra mínima fijada antes (12 meses de entrada), los grupos por año no se
  interpretan solos: un año filtrado por el IWM tiene pocos meses activos y sus operaciones están muy agrupadas en el
  tiempo.
- **Único resultado significativo: un grupo definido con información posterior.** Las señales cuya serie de precios se
  recuperó con otro símbolo del mismo CIK (246 señales, 71 operaciones) pierden un 8,6 % frente a la reserva (p ajustado
  0,025). El símbolo cambió después de la señal, muchas veces por quiebra (sufijo Q) o reorganización: no sirve como
  filtro, pero confirma la dirección de los escenarios de supervivencia.
- **Selección**: las operaciones ejecutadas representan bien al conjunto de señales. Su exceso hipotético a 21 sesiones
  es de -0,8 %, frente al -0,3 % de todas las señales y el -0,6 % de las que tenían el filtro desactivado.
- **Versión con analistas (análisis separado)**: más grupos con exceso positivo (31 de 39), pero ninguna subcartera se
  distingue de C2 tras el ajuste. Su +616 EUR global sigue sin distinguirse de cero.
- **Sesgos**: de los 12, seis empujan a favor de la estrategia y no se pueden eliminar con los datos disponibles:
  supervivencia, data snooping, sobreajuste, deslistados, liquidez y ejecución. Corregirlos solo puede empeorar C1, así
  que refuerzan la conclusión negativa de F2.6. Anticipación, selección, momento de publicación, supervivencia de
  tickers, acciones corporativas y divisa están corregidos o medidos y no cambian la lectura.
- **Recomendación**: avanzar a F2.8 como cierre. Consistiría en un registro previo, una única apertura del periodo
  sellado para C1 frente a C2 con las reglas fijadas, y el veredicto. No se espera que cambie la conclusión. Su valor
  está en cerrar la auditoría con una prueba fuera de la muestra en la que se eligieron las reglas.
- Conciliación al céntimo en todas las subcarteras (principal y con analistas), 161 tests pasan (11 nuevos) y salidas
  idénticas con dos semillas de hash.

## 2. Metodología

**Unidad y muestra.** Stonks Reconstruido principal: 3.495 señales y las 1.101 operaciones de C1 (F2.6). Cada señal se
etiqueta con información anterior a la apertura de entrada: régimen con el cierre previo de SPY e IWM, capitalización XBRL
y volumen medio de la regla original calculados en F2.3, sector de la SEC, cargos de los declarantes de las compras de la
señal (F2.1), importe y número de insiders de la ficha v3, y calidad de los datos de F2.2 y F2.3.

**Medidas por grupo.**
- Operaciones de C1: número, emisores y meses distintos, rentabilidad neta (media, mediana, percentiles, acierto),
  resultado en USD, comisiones y exceso bruto frente a la reserva activa (CSPX.L) en la misma ventana. El exceso lleva
  error típico agrupado por emisor y por mes de entrada, con t, intervalo del 95 % y p-valor.
- Subcartera: el motor de C1 con solo las señales del grupo, frente a C2. Para cada una se calcula la diferencia final,
  CAGR, volatilidad, máxima caída, Sharpe y exposición, más un bootstrap estacionario de la diferencia diaria (bloques de
  21 y 63 sesiones, 10.000 réplicas). Los costes se prueban con 25 y 50 pb por lado en las órdenes de acciones.
- Aportación marginal: C1 menos C1 sin el grupo. Las subcarteras y las aportaciones no son sumables entre grupos, porque
  el tamaño y el efectivo de cada operación dependen de las demás señales.

**Dependencia.** Las operaciones solapadas no se tratan como independientes. Por operación se usan errores agrupados en
dos dimensiones (emisor y mes); por cartera, bootstrap por bloques sobre la diferencia diaria.

**Muestra mínima.** Un grupo necesita 30 operaciones, 20 emisores y 12 meses de entrada. Con menos se muestran sus cifras
pero no se interpretan. Esta regla deja como insuficientes todos los años salvo 2024: estaba fijada así y se aplica sin
cambios.

**Pruebas múltiples.** Hay 55 grupos con operaciones. Los p-valores se dan sin ajustar y ajustados: Holm dentro de cada
dimensión y Benjamini-Hochberg sobre todas.

**Regresión descriptiva.** Exceso por operación sobre año, volatilidad, margen del filtro, capitalización, liquidez,
sector, tipo de insider, importe y número de insiders, con errores agrupados por emisor y mes. Los niveles con menos de
30 operaciones se absorben en la categoría de referencia, porque un indicador con 1 o 2 operaciones deja singular la
covarianza agrupada.

**Separación de etiquetas.** Stonks Reconstruido es la base. La versión con analistas va en tablas aparte con las mismas
pruebas. El diagnóstico de selección es Stonks Sensibilidad: usa rentabilidades hipotéticas de señales no ejecutadas.
Stonks Original solo aparece en la revisión de sesgos.

## 3. Resultados por grupo (Stonks Reconstruido, C1)

Rentabilidad media neta por operación; exceso bruto frente a CSPX.L en la misma ventana con IC 95 % agrupado; p ajustado
por Benjamini-Hochberg sobre los 55 grupos; subcartera con solo las señales del grupo frente a C2 (17.872,89 EUR);
probabilidad bootstrap de que la diferencia de CAGR sea positiva; aportación del grupo dentro de C1.


### Año de entrada

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2021 (insuficiente) | 195 | 60 | 58 | 2 | -10,3 % | 22 % | -10,8 % [-14,2 %; -7,5 %] | 0,000 | -2.083 | 3 % | -1.729 |
| 2022 (insuficiente) | 929 | 48 | 47 | 3 | -11,3 % | 19 % | -4,5 % [-9,0 %; -0,0 %] | 0,322 | -1.513 | 6 % | -1.339 |
| 2023 (insuficiente) | 622 | 169 | 149 | 8 | -5,1 % | 37 % | -5,1 % [-9,7 %; -0,5 %] | 0,266 | -3.092 | 5 % | -2.584 |
| 2024 | 427 | 294 | 232 | 12 | +1,3 % | 41 % | -0,6 % [-2,9 %; +1,7 %] | 0,818 | -1.001 | 25 % | -854 |
| 2025 (insuficiente) | 716 | 206 | 184 | 8 | +6,1 % | 57 % | +5,7 % [+1,7 %; +9,7 %] | 0,071 | +3.219 | 90 % | +2.110 |
| 2026 (insuficiente) | 606 | 324 | 272 | 9 | -0,2 % | 49 % | -0,6 % [-3,2 %; +2,0 %] | 0,818 | -1.235 | 19 % | -796 |

### Régimen: SPY frente a su media de 200 sesiones

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| por encima | 2.466 | 1.040 | 699 | 41 | -0,2 % | 44 % | -0,7 % [-2,9 %; +1,5 %] | 0,774 | -4.259 | 14 % | -3.861 |
| por debajo (insuficiente) | 1.029 | 61 | 59 | 7 | -3,9 % | 38 % | -3,6 % [-8,5 %; +1,2 %] | 0,645 | -1.416 | 6 % | -1.019 |

### Régimen: volatilidad de SPY a 21 sesiones

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| menos de 15 % | 1.811 | 869 | 626 | 36 | -0,0 % | 44 % | -0,4 % [-2,8 %; +2,0 %] | 0,818 | -2.278 | 28 % | -2.575 |
| 15 % a 25 % | 1.106 | 208 | 188 | 12 | -1,2 % | 43 % | -2,3 % [-5,9 %; +1,3 %] | 0,660 | -2.403 | 6 % | -2.656 |
| más de 25 % (insuficiente) | 578 | 24 | 24 | 2 | -7,6 % | 25 % | -3,3 % [-9,8 %; +3,2 %] | 0,660 | -593 | 10 % | -326 |

### Régimen: margen de IWM sobre su media de 200 sesiones

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 % a 5 % | 561 | 384 | 331 | 27 | -1,2 % | 42 % | -1,7 % [-4,6 %; +1,3 %] | 0,660 | -3.276 | 11 % | -3.045 |
| 5 % a 10 % | 547 | 287 | 245 | 29 | -2,0 % | 37 % | -3,2 % [-6,7 %; +0,2 %] | 0,399 | -2.742 | 13 % | -2.913 |
| más de 10 % | 686 | 430 | 348 | 23 | +1,4 % | 49 % | +1,5 % [-0,8 %; +3,7 %] | 0,660 | +1.354 | 75 % | +472 |
| filtro desactivado (insuficiente) | 1.701 | 0 | 0 | 0 | — | — | — | — | — | — | — |

### Capitalización XBRL

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| menos de 300 M USD | 758 | 268 | 206 | 42 | +0,5 % | 44 % | +0,2 % [-2,7 %; +3,2 %] | 0,883 | +215 | 54 % | -1.101 |
| 300 M a 2.000 M USD | 1.320 | 409 | 300 | 42 | -1,5 % | 40 % | -2,1 % [-4,6 %; +0,4 %] | 0,491 | -2.253 | 19 % | -4.374 |
| 2.000 M a 10.000 M USD | 667 | 195 | 145 | 37 | +0,7 % | 47 % | +0,2 % [-2,4 %; +2,8 %] | 0,883 | -316 | 37 % | -2.544 |
| más de 10.000 M USD | 205 | 63 | 46 | 27 | +1,9 % | 57 % | +1,6 % [-2,7 %; +5,9 %] | 0,734 | +56 | 55 % | -292 |
| no verificable | 545 | 166 | 113 | 37 | -1,4 % | 44 % | -1,6 % [-5,5 %; +2,2 %] | 0,712 | -1.211 | 15 % | -2.260 |

### Volumen medio diario

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0,5 M a 1 M USD | 278 | 87 | 79 | 35 | -0,2 % | 41 % | -0,9 % [-6,2 %; +4,3 %] | 0,818 | -814 | 21 % | -160 |
| 1 M a 5 M USD | 991 | 314 | 234 | 42 | -1,2 % | 41 % | -1,4 % [-3,8 %; +1,0 %] | 0,660 | -773 | 34 % | -2.201 |
| 5 M a 20 M USD | 940 | 273 | 217 | 42 | -1,2 % | 40 % | -1,9 % [-5,4 %; +1,7 %] | 0,660 | -2.522 | 9 % | -4.249 |
| más de 20 M USD | 1.286 | 427 | 305 | 40 | +0,6 % | 48 % | +0,2 % [-2,2 %; +2,7 %] | 0,883 | -77 | 47 % | -2.072 |

### Sector (oficina de la SEC)

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 01 Energy & Transportation | 224 | 75 | 57 | 33 | +1,8 % | 44 % | +0,9 % [-3,9 %; +5,6 %] | 0,818 | +90 | 53 % | -407 |
| 02 Finance | 357 | 87 | 53 | 30 | -1,9 % | 45 % | -2,1 % [-6,4 %; +2,1 %] | 0,660 | -403 | 27 % | -799 |
| 03 Life Sciences | 551 | 197 | 134 | 42 | -1,0 % | 39 % | -1,7 % [-6,1 %; +2,7 %] | 0,734 | -444 | 39 % | -1.640 |
| 04 Manufacturing | 504 | 149 | 101 | 34 | -0,7 % | 46 % | -1,5 % [-5,4 %; +2,3 %] | 0,734 | -878 | 22 % | -1.384 |
| 05 Real Estate & Construction | 214 | 55 | 41 | 26 | -4,0 % | 36 % | -4,9 % [-10,3 %; +0,5 %] | 0,399 | -1.039 | 4 % | -952 |
| 06 Technology | 519 | 178 | 114 | 36 | -0,5 % | 46 % | -0,3 % [-3,6 %; +3,0 %] | 0,883 | -1.017 | 20 % | -1.723 |
| 07 Trade & Services | 604 | 175 | 113 | 35 | -1,8 % | 41 % | -2,1 % [-5,4 %; +1,1 %] | 0,660 | -733 | 25 % | -2.647 |
| 08 Industrial Applications and Services | 408 | 142 | 89 | 34 | +2,5 % | 49 % | +2,2 % [-1,5 %; +6,0 %] | 0,660 | +811 | 72 % | -509 |
| 09 Crypto Assets | 77 | 32 | 20 | 14 | +6,0 % | 53 % | +6,0 % [-10,6 %; +22,7 %] | 0,734 | +228 | 59 % | +501 |
| sin oficina asignada (insuficiente) | 37 | 11 | 9 | 7 | -2,7 % | 45 % | -5,0 % [-9,5 %; -0,5 %] | 0,266 | -158 | 11 % | -241 |

### Tipo de insider

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CEO o presidente | 1.242 | 398 | 300 | 41 | -1,1 % | 40 % | -1,6 % [-4,7 %; +1,4 %] | 0,660 | -1.946 | 23 % | -3.162 |
| CFO u otro directivo | 481 | 171 | 152 | 37 | +0,6 % | 46 % | +0,5 % [-2,5 %; +3,5 %] | 0,818 | +1.370 | 84 % | -1.083 |
| solo consejeros | 1.755 | 529 | 391 | 42 | -0,2 % | 46 % | -0,7 % [-2,9 %; +1,6 %] | 0,786 | -2.551 | 16 % | -3.848 |
| solo titulares del 10 % (insuficiente) | 8 | 2 | 2 | 2 | -13,4 % | 0 % | -15,7 % [-24,9 %; -6,6 %] | 0,019 | -93 | 16 % | -166 |
| sin dato (insuficiente) | 9 | 1 | 1 | 1 | -4,9 % | — | +4,7 % | — | +4 | 56 % | +84 |

### Importe de la compra

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 100 k a 250 k USD | 1.315 | 404 | 331 | 41 | -0,4 % | 42 % | -0,6 % [-3,2 %; +2,0 %] | 0,818 | -437 | 42 % | -1.224 |
| 250 k a 1 M USD | 1.338 | 407 | 338 | 40 | -0,9 % | 44 % | -1,6 % [-4,0 %; +0,8 %] | 0,660 | -3.711 | 7 % | -3.350 |
| 1 M a 5 M USD | 591 | 203 | 174 | 40 | +1,0 % | 47 % | +0,8 % [-2,5 %; +4,1 %] | 0,818 | +27 | 49 % | -67 |
| más de 5 M USD | 251 | 87 | 72 | 37 | -1,6 % | 39 % | -2,5 % [-7,7 %; +2,7 %] | 0,691 | -1.175 | 7 % | -858 |

### Número de insiders

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2.628 | 787 | 559 | 42 | -1,1 % | 42 % | -1,5 % [-3,7 %; +0,7 %] | 0,660 | -4.029 | 11 % | -5.793 |
| 2 | 466 | 167 | 158 | 35 | +1,9 % | 46 % | +1,9 % [-1,7 %; +5,5 %] | 0,660 | +279 | 56 % | -253 |
| 3 o más | 401 | 147 | 127 | 38 | +0,7 % | 49 % | -0,3 % [-3,5 %; +2,9 %] | 0,883 | +81 | 52 % | -748 |

### Calidad: capitalización XBRL

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| verificada | 2.950 | 935 | 627 | 42 | -0,2 % | 44 % | -0,7 % [-2,8 %; +1,4 %] | 0,750 | -3.017 | 21 % | -4.067 |
| no verificable | 545 | 166 | 113 | 37 | -1,4 % | 44 % | -1,6 % [-5,5 %; +2,2 %] | 0,712 | -1.211 | 15 % | -2.260 |

### Calidad: salto de precio no verificable

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| no | 3.485 | 1.099 | 730 | 42 | -0,4 % | 44 % | -0,9 % [-2,9 %; +1,2 %] | 0,722 | -5.379 | 8 % | -5.336 |
| sí (insuficiente) | 10 | 2 | 2 | 2 | +7,2 % | 50 % | +9,7 % [-6,4 %; +25,9 %] | 0,660 | +58 | 68 % | +102 |

### Calidad: identidad de F2.2

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| recuperada con otro símbolo del mismo CIK | 246 | 71 | 48 | 30 | -8,1 % | 31 % | -8,6 % [-13,8 %; -3,3 %] | 0,025 | -2.510 | 0 % | -1.876 |
| válida con el símbolo declarado | 3.249 | 1.030 | 692 | 42 | +0,1 % | 45 % | -0,3 % [-2,3 %; +1,7 %] | 0,840 | -3.402 | 18 % | -2.767 |

### Calidad: alertas de datos de la señal

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| sin alertas | 2.947 | 933 | 626 | 42 | -0,2 % | 44 % | -0,7 % [-2,8 %; +1,4 %] | 0,750 | -2.920 | 22 % | -4.007 |
| con alertas | 548 | 168 | 115 | 39 | -1,4 % | 44 % | -1,7 % [-5,5 %; +2,1 %] | 0,712 | -1.271 | 14 % | -2.358 |

### Emisor: primera señal o repetida

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en C1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| primera señal del emisor | 1.205 | 470 | 470 | 42 | -2,1 % | 40 % | -2,6 % [-5,0 %; -0,1 %] | 0,322 | -4.186 | 3 % | -4.349 |
| señal repetida del emisor | 2.290 | 631 | 401 | 41 | +0,9 % | 46 % | +0,4 % [-2,0 %; +2,9 %] | 0,818 | -929 | 38 % | -1.092 |


**Concentración por emisor.** 731 emisores; 502 con una sola operación; como máximo 7 operaciones por emisor. Los 10
emisores más repetidos suman 53 operaciones y +161 USD. Quitando el emisor con mejor resultado, el total pasa de -1.036 a
-1.505 USD; sin los 10 mejores, a -3.416 USD. El resultado no depende de unos pocos emisores.

**Lectura por dimensión.**
- *Año*: es lo que más cambia. 2021 a 2023 son claramente negativos y 2025 positivo; 2024 y 2026 quedan cerca de cero.
  Ningún año tiene muestra suficiente salvo 2024 (12 meses). Las ventanas activas del filtro son cortas y las operaciones
  de un mismo mes se mueven juntas.
- *Régimen*: con SPY por encima de su media (1.040 operaciones) el exceso es -0,7 % [-2,9; +1,5]. El grupo "por debajo"
  es insuficiente. Por margen del filtro, solo "más de 10 %" queda por encima de C2 (+1.354 EUR, probabilidad 75 %;
  con 25 pb, +317 EUR). No es significativo.
- *Capitalización y liquidez*: sin patrón. Todos los tramos tienen un exceso cercano a cero (entre -2,1 % y +1,6 %) y
  ninguno se distingue de cero. Las 545 señales sin capitalización verificable no son peores que las verificadas.
- *Sector*: ocho oficinas con muestra suficiente; sus excesos van de -4,9 % (inmobiliario y construcción) a +2,2 %
  (aplicaciones industriales). Ninguno sobrevive al ajuste.
- *Tipo de insider*: CEO o presidente -1,6 %, otros directivos +0,5 %, solo consejeros -0,7 %. Los grupos "solo
  titulares del 10 %" (2 operaciones) y "sin dato" (1) son insuficientes.
- *Importe y número de insiders*: sin relación monótona. Las compras de 1 a 5 M USD y las de 2 o más insiders quedan
  cerca de cero; las de un solo insider (787 operaciones) -1,5 %.
- *Calidad de los datos*: capitalización no verificable, alertas de datos y saltos no verificables no cambian el
  resultado. La única diferencia grande es la identidad recuperada con otro símbolo (§1).
- *Emisor*: la primera señal de cada emisor (-2,6 %, p sin ajustar 0,042, ajustado 0,32) no es mejor que las repetidas
  (+0,4 %).

**Hipótesis que necesitarían validación posterior** (no son reglas ni se proponen como filtros): el margen del filtro
superior al 10 % y las compras de directivos distintos del CEO son los dos grupos con mejor subcartera frente a C2. Ambos
quedan positivos con la versión con analistas y ninguno se distingue de cero tras el ajuste.

## 4. Asociación multivariante y selección

**Regresión del exceso por operación** (1.101 operaciones, 731 emisores, 42 meses; R² 0,066). Contrastes conjuntos por
dimensión:

| Dimensión | Chi-cuadrado | Grados de libertad | p |
| --- | --- | --- | --- |
| Año de entrada | 72,97 | 5 | < 0,001 |
| Volatilidad de SPY | 0,16 | 1 | 0,687 |
| Margen del filtro IWM | 5,22 | 2 | 0,074 |
| Capitalización | 1,57 | 4 | 0,814 |
| Liquidez | 0,23 | 3 | 0,973 |
| Sector | 6,59 | 8 | 0,582 |
| Tipo de insider | 1,41 | 2 | 0,494 |
| Importe | 1,88 | 3 | 0,597 |
| Número de insiders | 4,02 | 2 | 0,134 |

Frente a 2021 (referencia), las entradas de cada año tienen un exceso mayor: 2022, +4,8 puntos (t 3,1); 2023, +5,8 (t 2,2); 2024, +11,0 (t 7,3); 2025, +15,1 (t 6,3); 2026, +9,3 (t 5,0). Ninguna otra dimensión es
significativa en conjunto. Un coeficiente suelto con p < 0,05 (margen del filtro de 5 % a 10 %, -3,2 puntos) no lo es
dentro de su dimensión (p 0,074) y es esperable entre 30 coeficientes.

**Diagnóstico de selección** (Stonks Sensibilidad). Exceso hipotético de cada señal principal: de la apertura de entrada
al cierre 21 sesiones después, con precios ajustados por splits, sin dividendos ni comisiones, frente a CSPX.L en la misma
ventana, según lo que hizo el motor con la señal. Quedan fuera 244 señales sin ventana completa: las
de las últimas 21 sesiones del periodo y las que caen en un día sin sesión de CSPX.L o sin precio en una de las dos
fechas.

| Señales | N | Media | Mediana | Acierto | t (emisor y mes) | Meses |
| --- | --- | --- | --- | --- | --- | --- |
| Todas | 3.251 | −0,3 % | −2,2 % | 44 % | −0,35 | 59 |
| Ejecutadas por C1 | 1.014 | −0,8 % | −2,4 % | 43 % | −0,71 | 41 |
| Filtro IWM desactivado | 1.613 | −0,6 % | −2,3 % | 45 % | −0,40 | 27 |
| Ya en cartera | 402 | −1,1 % | −2,6 % | 40 % | −0,77 | 39 |
| Sin efectivo | 204 | +5,2 % | +0,7 % | 52 % | 2,52 | 8 |
| Otro motivo | 18 | +3,5 % | +4,3 % | 61 % | 1,28 | 15 |

Las ejecutadas no son peores que el resto: la selección por orden, efectivo y filtro no explica el resultado. Las 204
señales que no se ejecutaron por falta de efectivo dan +5,2 %, pero se concentran en 8 meses (muestra insuficiente según
la regla de §2). Las 1.613 con el filtro desactivado también quedan por debajo de la reserva (-0,6 %).

## 5. Versión con analistas (análisis separado, D6)

Mismas agrupaciones, pruebas y muestra mínima sobre las señales con filtro de analistas y su cartera A1 (631
operaciones, 18.489,17 EUR). No entra en el resultado principal ni en la recomendación. El filtro de analistas usa una
foto actual de acciones pasadas (anticipación y supervivencia, sesgo 1) y se eligió con este periodo.

- 39 grupos con muestra suficiente: 31 con exceso medio positivo y 27 con subcartera por encima de C2. Ninguna
  subcartera sobrevive al ajuste. La mayor probabilidad de diferencia positiva es del 94 %: margen del filtro de más
  del 10 %, +2.555 EUR.
- Por operación, solo sobreviven al ajuste grupos con muestra insuficiente: 2021 (-7,2 %), 2025 (+6,2 %) y solo
  titulares del 10 % (2 operaciones).
- Regresión (631 operaciones): contrastes conjuntos.

| Dimensión | Chi-cuadrado | Grados de libertad | p |
| --- | --- | --- | --- |
| Año de entrada | 23,37 | 4 | < 0,001 |
| Volatilidad de SPY | 0,00 | 1 | 0,944 |
| Margen del filtro IWM | 6,78 | 2 | 0,034 |
| Capitalización | 1,13 | 3 | 0,771 |
| Liquidez | 1,64 | 3 | 0,651 |
| Sector | 12,36 | 6 | 0,054 |
| Tipo de insider | 1,23 | 2 | 0,541 |
| Importe | 4,09 | 3 | 0,251 |
| Número de insiders | 6,48 | 2 | 0,039 |

El año vuelve a ser la dimensión dominante. Número de insiders y margen del filtro tienen p < 0,05 sin ajustar, en una
muestra elegida con un filtro que no es point-in-time.

Tablas completas de A1 en `fase2/f27/grupos_A1_con_analistas_analisis_separado.csv`; resumen por dimensión en el
anexo A.

## 6. Revisión de los 12 sesgos

Lista de la especificación de Fase 2 (§9). Para cada sesgo: si está presente, en qué dirección empuja, cuánto se ha
podido medir, si se puede corregir con los datos disponibles, qué incertidumbre queda y si cambia la lectura de F2.6.
Documentar un sesgo no es corregirlo: la columna de corrección dice qué se ha corregido de verdad en C1 y qué no.

| Sesgo | ¿Presente? | Dirección | Magnitud medida | ¿Corregible con los datos disponibles? | Incertidumbre restante | ¿Cambia F2.6? |
| --- | --- | --- | --- | --- | --- | --- |
| 1. Anticipación (look-ahead) | En el original, sí (dimensionado con el patrimonio del día, filtro del mismo día en la primera sesión, F2-24). En C1, no detectado. En A1, sí: foto actual de analistas | A favor, pequeña | Original: dimensionar con el patrimonio del día anterior resta 27,55 USD (B1 de F2.4). C1: 0 de 3.495 señales con aceptación de la SEC en o después de la apertura de entrada; 0 con XBRL publicado después del mail; régimen con el cierre previo | En C1, sí y está corregido. En A1, no: no hay historial gratuito de analistas con fecha | Baja en C1. Alta en A1 | No. Afecta a A1, que queda fuera del resultado principal |
| 2. Supervivencia | Sí: 1.698 fichas de v3c sin evaluar (1.232 sin precio, 203 truncadas, 263 con identidad dudosa) | Probablemente a favor: quiebras y deslistados faltan. Las fusiones podrían ir en contra si la prima cae dentro de las 21 sesiones | Escenario B, mediana 8.952,74 EUR (-3.643 frente a C1). Escenario C, entre 3.923 y 4.050 EUR. Para que C1 con las ausentes igualara a C2, las ausentes tendrían que ganar de media +4,3 % en 21 sesiones (las observadas -0,2 % bruto). Grupo de identidad recuperada con otro símbolo: -8,6 % por operación | No: faltan los precios de las cotizaciones desaparecidas. Solo hay escenarios | Alta en la magnitud. Baja en la dirección | No. Lo refuerza: el C1 observado es probablemente una cota superior |
| 3. Selección | Limitado: qué señales se ejecutan depende del orden, el efectivo, el filtro y las posiciones abiertas | Neutra o ligeramente en contra de la estrategia | Exceso hipotético a 21 sesiones: ejecutadas -0,8 % frente a -0,3 % de todas (diferencia no significativa). Sin efectivo, +5,2 % en 8 meses (muestra insuficiente) | Sí, medido con precios disponibles (Stonks Sensibilidad) | La de las 204 señales sin efectivo, concentradas en el tiempo | No |
| 4. Data snooping | Sí, en Stonks Original: la configuración se eligió entre 720 con el mismo periodo 2021-2026. F2.7 también hace 55 comparaciones | A favor | Original: la elegida queda en el puesto 155 de 720 (20.494,75 USD frente a una mediana de 16.930). Sharpe deflactado de C1, 0,003 (F2.6). En F2.7, criterios fijados antes y ajuste de Holm y Benjamini-Hochberg | Solo con datos fuera de la muestra: el periodo sellado (F2.8) | Alta hasta F2.8 | No. Lo refuerza: el resultado es negativo incluso con la ventaja de la selección |
| 5. Sobreajuste | Sí, en la elección de reglas. Poco en los parámetros numéricos | A favor | Las 14 configuraciones a un parámetro de la elegida dan una mediana de 20.354 USD (mín. 13.061, máx. 22.529): no es un pico aislado. Lo que sí pesa es el filtro de analistas, elegido con este periodo: quitarlo (B10 a B11 de F2.4) resta 5.587,82 USD | Solo fuera de la muestra (F2.8) | Media | No. Explica parte de la distancia entre el original y C1, no el signo de C1 - C2 |
| 6. Supervivencia de tickers | Sí, en el original: 44 fichas usaban la serie de otra empresa (F1) y los símbolos se resolvían con tickers actuales | A favor | Identidad por CIK con 12.486 periodos símbolo-CIK confirmados (F2.2). Quitar las 31 señales sin serie verificada: -74,91 USD (B6). Las señales recuperadas con otro símbolo del mismo CIK pierden -8,6 % por operación | Mayormente sí, y está corregido en C1. Quedan 263 fichas dudosas y 5 no verificables, que pasan a supervivencia | Baja | No |
| 7. Acciones corporativas | Sí: splits, dividendos y saltos de precio no explicados | Indeterminada | 3 operaciones con split durante la tenencia (exceso medio -38 %, con split nominal y efectivo por fracciones). Dividendos a 30 o 60 días, conversión y retención: C1 - C2 entre -5.374,60 y -5.237,29 EUR (menos de 100 EUR de diferencia, ruido según la regla aprobada). Sin los 10 saltos no verificables: C1 - C2 de -5.378,94 EUR | Splits y dividendos, sí y están aplicados. Escisiones y dividendos extraordinarios no se pueden verificar con fuentes gratuitas | Baja | No |
| 8. Momento de publicación | Se controló: entrada en la apertura siguiente al mail | Ninguna medida | 0 de 3.495 con aceptación en o después de la apertura. Margen mínimo de 11,5 horas, mediana de 17,0. 3.110 aceptaciones fuera del horario de mercado | Sí, y está corregido | La hora real de lectura del mail y de envío de la orden no se observa | No |
| 9. Deslistados | Sí, dentro de la supervivencia: 194 quiebras y 61 deslistados entre las ausentes. Ninguna salida forzada en C1, porque sin serie verificada no hay señal | A favor | Incluido en el escenario C (con -100 % para todas las ausentes, 3.923 EUR) | No: faltan precios de los valores deslistados | Alta en la magnitud | No. Lo refuerza |
| 10. Liquidez | Presente en costes, no en impacto | A favor: el principal no cobra diferencial | La participación mediana en el volumen diario es del 0,0019 % (p95 0,027 %, máx. 0,057 %), así que el impacto es despreciable con 10.000 EUR. El diferencial estimado con Corwin-Schultz deja C1 en 9.356,93 EUR | No: no hay cotizaciones históricas de compra y venta gratuitas. Solo estimación | Media | No. Lo refuerza |
| 11. Ejecución | Sí: precio de apertura y de cierre exactos, sin ejecución parcial ni deslizamiento en el principal | A favor | Equilibrio frente a C2 en -85,5 pb por lado: haría falta una mejora de precio. Con 25 pb por lado, C1 - C2 de -6.293,11 EUR | No: no hay datos de subasta ni de libro | Media | No. Lo refuerza |
| 12. Divisa | Sí: inversor en EUR con operaciones en USD | Neutra para C1 - C2, que tiene la misma exposición en los dos lados | Efecto del tipo en C1, +462,83 EUR (F2.5). C1 - C2 de -5.992,49 USD equivale a -5.277,40 EUR al tipo final (1,1355). Conversión del 0,25 % supuesta, con sensibilidad de 0 a 0,5 % | Sí con los tipos del BCE. El coste de conversión es un supuesto | Baja | No |

**Lectura conjunta.** Los sesgos que siguen abiertos (supervivencia, deslistados, liquidez, ejecución, data snooping y
sobreajuste) favorecen a la estrategia: corregirlos solo puede bajar C1, no subirlo. Ninguno que empuje en contra
deja de estar corregido o medido. Por eso la conclusión de F2.6 (C1 por debajo de C2) es robusta a los sesgos
conocidos; lo que queda incierto es cuánto más por debajo.

## 7. Hallazgos nuevos

| ID | Hallazgo | Evidencia | Estado |
| --- | --- | --- | --- |
| F2-50 | El resultado negativo es general: 34 de 44 grupos con muestra suficiente terminan por debajo de C2. Los 10 por encima no se distinguen de cero (mayor probabilidad de diferencia positiva, 84 %; ningún p sobrevive al ajuste) | `fase2/f27/grupos_C1.csv` | medido |
| F2-51 | El año de entrada es la única dimensión con asociación significativa (chi-cuadrado 72,97 con 5 grados de libertad, p < 0,001). Las entradas de 2021 a 2023 pierden frente a la reserva y las de 2025 ganan. Por la regla de muestra mínima, cada año por separado no se interpreta | `fase2/f27/regresion_exceso_C1.csv` | medido |
| F2-52 | Las señales con serie recuperada con otro símbolo del mismo CIK (246 señales, 71 operaciones, 48 emisores) pierden un 8,6 % por operación frente a la reserva (IC 95 % [-13,8 %; -3,3 %], p ajustado 0,025; subcartera -2.510 EUR frente a C2). El atributo usa información posterior (cambio de símbolo, a menudo por quiebra) | `fase2/f27/grupos_C1.csv` | medido |
| F2-53 | Las operaciones ejecutadas representan bien a las señales: su exceso hipotético a 21 sesiones (-0,8 %) no difiere del de todas las señales (-0,3 %) ni del de las señales con el filtro desactivado (-0,6 %) | privado `seleccion_exceso_hipotetico_por_senal.csv`; agregado en `resumen_f27.json` | medido |
| F2-54 | Stonks Original: la configuración elegida queda en el puesto 155 de 720 y sus 14 vecinas a un parámetro tienen una mediana de 20.354 USD. El parámetro no está en un pico aislado. La caída hasta C1 viene de las correcciones de datos, reglas y costes (puente de F2.4), sobre todo de quitar el filtro de analistas | `resumen_f27.json` (sesgos) | medido |
| F2-55 | Momento de publicación limpio: ninguna de las 3.495 señales tiene una aceptación de la SEC en o después de la apertura de entrada (margen mínimo de 11,5 horas). Ninguna capitalización XBRL usada se publicó después del mail | `resumen_f27.json` | medido |
| F2-56 | Liquidez y eventos: la participación máxima de una orden de C1 en el volumen diario es del 0,057 %. 3 operaciones tienen un split durante la tenencia. No hay salidas forzadas por fin de serie | `resumen_f27.json` | medido |
| F2-57 | Versión con analistas (análisis separado): 27 de 39 grupos suficientes por encima de C2, ninguno significativo tras el ajuste. Año (p < 0,001), margen del filtro (p 0,034) y número de insiders (p 0,039) se asocian al exceso sin ajustar, sobre un filtro que no es point-in-time | `fase2/f27/grupos_A1_con_analistas_analisis_separado.csv`, `regresion_exceso_A1_analisis_separado.csv` | medido |

## 8. Limitaciones y calidad de datos

- **Muestras por año.** La regla de 12 meses de entrada deja como insuficientes cinco de los seis años, porque el filtro
  del IWM concentra las entradas en pocos meses. La regla se fijó antes y no se ha cambiado.
- **Grupos ex post.** La identidad de F2.2 y las alertas de datos se conocen después de la señal. Sirven para medir
  sesgos, no como reglas.
- **Subcarteras no sumables.** El tamaño de cada operación depende del efectivo y de las otras señales; las subcarteras
  y las aportaciones marginales no suman C1.
- **Potencia.** Con 1.101 operaciones solapadas y unos 40 meses activos, un exceso medio de 1 o 2 puntos por operación
  no se distingue de cero. "No significativo" no quiere decir "igual a cero".
- **Regresión descriptiva.** R² de 0,066. Los niveles con menos de 30 operaciones se absorben en la referencia. No es
  un modelo de selección ni una prueba causal.
- **Tipo de insider** según los cargos del Form 4 de las compras de la señal, con jerarquía fija. Un título de texto
  libre cuenta como CEO o presidente si lo nombra; cualquier otro título de directivo va a "CFO u otro directivo".
- **Sector** según la oficina de revisión de la SEC (S0002), no según una clasificación sectorial de mercado.
- **Datos de Yahoo**: precios congelados de F2.2, sin cotizaciones de compra y venta ni datos de subasta.
- **Reproducción**: C1, C2 y A1 se reproducen al céntimo y todas las subcarteras concilian. Las salidas públicas y
  privadas son idénticas con dos semillas de hash.

## 9. Conclusiones

Con evidencia estadística:
1. Ningún grupo definido con información disponible antes de la señal supera a la reserva de forma significativa.
2. El año de entrada se asocia al exceso por operación; ninguna otra característica de la señal lo hace.
3. Las operaciones ejecutadas son representativas de las señales.

Descriptivas, sin evidencia estadística:
4. 34 de 44 grupos quedan por debajo de C2.
5. 2025 es el único año con exceso positivo visible.

Explicaciones económicas posibles (no probadas):
6. La compra de insiders en valores que rebotan desde mínimos se comportó peor que el mercado en 2021-2023, con un
   mercado concentrado en grandes compañías, y mejor en 2025. Es una lectura de régimen, no una regla.

Limitaciones de datos:
7. Los sesgos abiertos van a favor de la estrategia; la conclusión negativa no depende de ellos.

Hipótesis que requieren validación posterior (no cambian la estrategia):
8. Margen del filtro IWM de más del 10 %: subcartera +1.354 EUR frente a C2 (probabilidad 75 %; con 25 pb por lado
   +317).
9. Tipo de insider "CFO u otro directivo": +1.370 EUR (probabilidad 84 %; con 25 pb +910).

Ninguna de las dos es significativa, y entre 44 grupos se esperan varios así por azar. Solo valdrían como contrastes
secundarios registrados antes de mirar otros datos.

## 10. Recomendación sobre F2.8 y decisiones

**Recomiendo avanzar a F2.8 como fase de cierre.** F2.7 no encuentra ninguna parte de la estrategia que se salve, y los
sesgos abiertos van en la misma dirección. Lo que falta es una prueba fuera de la muestra en que se eligieron las reglas.
Propuesta:
1. Registro previo, subido a la rama antes de abrir datos: reglas de C1 congeladas (commit de F2.6), mismo motor, costes
   y comparador C2, métrica principal C1 - C2 y criterio de veredicto.
2. Una única apertura del periodo sellado (mails de octubre de 2017 a septiembre de 2021) para C1 frente a C2.
3. Veredicto final de la auditoría, sea cual sea el resultado.

Necesita datos nuevos: compras de insiders y XBRL de 2016 a 2021 (SEC) y precios de Yahoo de ese periodo, con una
autorización específica para el workflow de descarga.

**Decisiones para ti:**
1. Aprobar F2.7 y autorizar F2.8 como cierre, con el registro previo y la única apertura del periodo sellado.
2. Decidir si las dos hipótesis de §9 (margen de más del 10 %, CFO u otro directivo) entran en F2.8 como contrastes
   secundarios registrados que nunca cambian el veredicto principal. Recomiendo que sí, con esa restricción.
3. Dejar la versión con analistas fuera de la prueba fuera de muestra: sus datos no son point-in-time y no hay historial
   gratuito para 2017-2021. Recomiendo dejarla fuera.

## 11. Archivos y reproducibilidad

Públicos (`auditoria/fase2/f27/`): `CRITERIOS_F27.md` (fijado en el commit 120c5b4), `grupos_C1.csv`,
`grupos_A1_con_analistas_analisis_separado.csv`, `regresion_exceso_C1.csv`,
`regresion_exceso_A1_analisis_separado.csv`, `resumen_f27.json` y `MANIFEST_F27.csv` (hashes de entradas, código y
salidas). Código: `scripts/fase2/f27_robustez.py`, `f27_manifiesto.py`, `tests/test_f27.py` y las funciones nuevas de
`motor/metricas.py` (chi-cuadrado, Holm, Benjamini-Hochberg, MCO con errores agrupados en dos vías y Wald).

Privado (carpeta del proyecto, `auditoria/f27/privado_20261213.tar`, con `tars.sha256` y `LEEME.md`): operaciones de C1
con atributos y precios, y exceso hipotético por señal. Los atributos derivados de Yahoo por señal no están en la rama.

```
python3 -I auditoria/scripts/fase2/f27_robustez.py <privado F2.2> <privado F2.3> <privado F2.7 nuevo>   # ~6 min
python3 -I auditoria/scripts/fase2/f27_manifiesto.py
python3 -I -m pytest auditoria/tests -q   # 161 tests
```

Experimento E0004 en `EXPERIMENT_LOG.csv`. Los manifiestos de F2.1 a F2.6 se regeneraron porque cambió
`motor/metricas.py`; solo cambia esa fila de código.

## Anexo A. Versión con analistas por grupo (análisis separado)

Mismas columnas que §3, con A1 (18.489,17 EUR) y su C2. No forma parte del resultado principal.

### Año de entrada

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2021 (insuficiente) | 105 | 32 | 31 | 2 | -6,8 % | 28 % | -7,2 % [-11,3 %; -3,1 %] | 0,019 | -674 | 8 % | -766 |
| 2022 (insuficiente) | 495 | 24 | 24 | 3 | -8,3 % | 29 % | -2,0 % [-8,2 %; +4,3 %] | 0,769 | -633 | 5 % | -667 |
| 2023 (insuficiente) | 271 | 77 | 69 | 8 | -2,2 % | 40 % | -2,3 % [-9,3 %; +4,7 %] | 0,769 | -739 | 26 % | -881 |
| 2024 | 220 | 152 | 125 | 12 | +0,8 % | 39 % | -0,9 % [-4,0 %; +2,3 %] | 0,810 | -733 | 21 % | -681 |
| 2025 (insuficiente) | 354 | 133 | 120 | 8 | +7,3 % | 56 % | +6,2 % [+2,4 %; +9,9 %] | 0,024 | +2.492 | 92 % | +2.205 |
| 2026 (insuficiente) | 321 | 213 | 187 | 9 | +2,2 % | 53 % | +2,0 % [-1,3 %; +5,4 %] | 0,769 | +1.182 | 77 % | +1.105 |

### Régimen: SPY frente a su media de 200 sesiones

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| por encima | 1.237 | 604 | 444 | 41 | +1,5 % | 46 % | +1,0 % [-1,3 %; +3,4 %] | 0,769 | +904 | 61 % | +622 |
| por debajo (insuficiente) | 529 | 27 | 27 | 6 | +1,4 % | 52 % | +2,1 % [-4,8 %; +9,0 %] | 0,769 | -5 | 52 % | -288 |

### Régimen: volatilidad de SPY a 21 sesiones

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| menos de 15 % | 905 | 524 | 399 | 36 | +1,6 % | 46 % | +1,2 % [-1,3 %; +3,7 %] | 0,769 | +1.302 | 67 % | +982 |
| 15 % a 25 % (insuficiente) | 560 | 93 | 90 | 11 | +1,7 % | 51 % | +0,2 % [-4,2 %; +4,7 %] | 0,981 | -213 | 40 % | -663 |
| más de 25 % (insuficiente) | 301 | 14 | 14 | 2 | -3,8 % | 43 % | +0,6 % [-9,1 %; +10,2 %] | 0,981 | -79 | 40 % | -182 |

### Régimen: margen de IWM sobre su media de 200 sesiones

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 % a 5 % | 275 | 195 | 176 | 26 | +1,4 % | 49 % | +0,8 % [-2,9 %; +4,5 %] | 0,873 | +115 | 52 % | -180 |
| 5 % a 10 % | 284 | 190 | 163 | 27 | -0,2 % | 38 % | -1,6 % [-5,2 %; +2,0 %] | 0,769 | -1.679 | 11 % | -2.165 |
| más de 10 % | 345 | 246 | 216 | 19 | +3,0 % | 50 % | +3,3 % [+0,5 %; +6,0 %] | 0,264 | +2.555 | 94 % | +2.157 |
| filtro desactivado (insuficiente) | 862 | 0 | 0 | 0 | — | — | — | — | — | — | — |

### Capitalización XBRL

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| menos de 300 M USD | 372 | 163 | 125 | 37 | +2,1 % | 44 % | +1,9 % [-2,0 %; +5,8 %] | 0,769 | +580 | 72 % | +284 |
| 300 M a 2.000 M USD | 738 | 264 | 204 | 40 | +0,9 % | 44 % | +0,3 % [-3,1 %; +3,7 %] | 0,981 | -493 | 38 % | -1.047 |
| 2.000 M a 10.000 M USD | 286 | 86 | 76 | 29 | +0,9 % | 51 % | -0,1 % [-3,0 %; +2,9 %] | 0,981 | +161 | 61 % | -482 |
| más de 10.000 M USD (insuficiente) | 76 | 19 | 16 | 12 | +4,1 % | 63 % | +4,0 % [-0,5 %; +8,6 %] | 0,623 | +125 | 79 % | -365 |
| no verificable | 294 | 99 | 72 | 30 | +2,2 % | 48 % | +2,2 % [-2,6 %; +6,9 %] | 0,769 | +504 | 74 % | -91 |

### Volumen medio diario

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0,5 M a 1 M USD | 121 | 54 | 47 | 27 | +4,3 % | 46 % | +3,2 % [-3,4 %; +9,8 %] | 0,769 | +222 | 63 % | +439 |
| 1 M a 5 M USD | 515 | 180 | 136 | 36 | +1,6 % | 43 % | +1,4 % [-2,0 %; +4,7 %] | 0,769 | +325 | 59 % | -47 |
| 5 M a 20 M USD | 537 | 181 | 148 | 38 | +0,7 % | 46 % | +0,1 % [-3,2 %; +3,3 %] | 0,981 | -424 | 34 % | -1.195 |
| más de 20 M USD | 593 | 216 | 178 | 36 | +1,5 % | 50 % | +1,1 % [-2,2 %; +4,4 %] | 0,769 | +698 | 69 % | -44 |

### Sector (oficina de la SEC)

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 01 Energy & Transportation | 97 | 36 | 30 | 22 | +5,1 % | 53 % | +3,3 % [-3,8 %; +10,4 %] | 0,769 | +406 | 79 % | +183 |
| 02 Finance | 144 | 44 | 28 | 21 | -0,5 % | 43 % | -0,7 % [-6,7 %; +5,3 %] | 0,981 | +163 | 62 % | -226 |
| 03 Life Sciences | 349 | 137 | 98 | 40 | +1,2 % | 43 % | +0,5 % [-4,4 %; +5,4 %] | 0,981 | -155 | 44 % | -795 |
| 04 Manufacturing | 241 | 85 | 64 | 28 | +0,6 % | 45 % | -0,1 % [-4,6 %; +4,4 %] | 0,981 | -252 | 35 % | -735 |
| 05 Real Estate & Construction (insuficiente) | 74 | 23 | 20 | 12 | -6,4 % | 39 % | -7,2 % [-15,3 %; +0,9 %] | 0,623 | -748 | 0 % | -1.022 |
| 06 Technology | 295 | 103 | 78 | 30 | -0,9 % | 48 % | -0,6 % [-4,2 %; +3,0 %] | 0,944 | -690 | 18 % | -1.502 |
| 07 Trade & Services | 275 | 85 | 63 | 27 | +4,0 % | 48 % | +3,4 % [-2,3 %; +9,0 %] | 0,769 | +797 | 82 % | +385 |
| 08 Industrial Applications and Services | 231 | 92 | 62 | 30 | +4,9 % | 51 % | +4,7 % [-0,9 %; +10,2 %] | 0,647 | +1.233 | 91 % | +700 |
| 09 Crypto Assets (insuficiente) | 45 | 22 | 14 | 9 | +2,1 % | 50 % | +2,5 % [-20,4 %; +25,4 %] | 0,981 | +280 | 63 % | +6 |
| sin oficina asignada (insuficiente) | 15 | 4 | 2 | 3 | -2,6 % | 25 % | -5,1 % [-19,6 %; +9,5 %] | 0,769 | -54 | 26 % | -23 |

### Tipo de insider

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CEO o presidente | 635 | 230 | 188 | 38 | +2,3 % | 46 % | +1,9 % [-1,3 %; +5,1 %] | 0,769 | +1.793 | 85 % | +691 |
| CFO u otro directivo | 230 | 90 | 83 | 30 | +0,3 % | 46 % | +0,0 % [-3,6 %; +3,6 %] | 0,985 | +513 | 76 % | -734 |
| solo consejeros | 894 | 309 | 239 | 39 | +1,4 % | 48 % | +0,8 % [-1,7 %; +3,4 %] | 0,769 | -519 | 37 % | -938 |
| solo titulares del 10 % (insuficiente) | 5 | 2 | 2 | 2 | -13,4 % | 0 % | -15,7 % [-24,9 %; -6,6 %] | 0,019 | -93 | 16 % | -75 |
| sin dato (insuficiente) | 2 | 0 | 0 | 0 | — | — | — | — | — | — | — |

### Importe de la compra

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 100 k a 250 k USD | 644 | 232 | 199 | 39 | +2,3 % | 47 % | +2,2 % [-0,8 %; +5,1 %] | 0,769 | +1.075 | 75 % | +1.026 |
| 250 k a 1 M USD | 665 | 228 | 199 | 37 | +1,4 % | 48 % | +0,6 % [-2,3 %; +3,6 %] | 0,873 | -606 | 33 % | -290 |
| 1 M a 5 M USD | 314 | 117 | 103 | 34 | +1,9 % | 49 % | +1,4 % [-2,9 %; +5,8 %] | 0,769 | +184 | 56 % | +475 |
| más de 5 M USD | 143 | 54 | 46 | 31 | -2,2 % | 35 % | -2,8 % [-8,6 %; +3,0 %] | 0,769 | -735 | 8 % | -1.001 |

### Número de insiders

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1.321 | 450 | 350 | 42 | +0,5 % | 45 % | +0,1 % [-2,3 %; +2,5 %] | 0,981 | -853 | 35 % | -1.531 |
| 2 | 218 | 98 | 92 | 33 | +4,1 % | 50 % | +3,9 % [-1,0 %; +8,7 %] | 0,677 | +1.077 | 87 % | +1.016 |
| 3 o más | 227 | 83 | 71 | 31 | +4,2 % | 52 % | +3,0 % [-1,3 %; +7,4 %] | 0,769 | +938 | 87 % | +404 |

### Calidad: capitalización XBRL

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| verificada | 1.472 | 532 | 390 | 42 | +1,4 % | 46 % | +0,8 % [-1,6 %; +3,3 %] | 0,769 | +707 | 59 % | +112 |
| no verificable | 294 | 99 | 72 | 30 | +2,2 % | 48 % | +2,2 % [-2,6 %; +6,9 %] | 0,769 | +504 | 74 % | -91 |

### Calidad: salto de precio no verificable

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| no | 1.758 | 630 | 458 | 42 | +1,5 % | 47 % | +1,1 % [-1,2 %; +3,3 %] | 0,769 | +633 | 57 % | +603 |
| sí (insuficiente) | 8 | 1 | 1 | 1 | -5,0 % | — | +1,5 % | — | +14 | 62 % | -16 |

### Calidad: identidad de F2.2

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| válida con el símbolo declarado | 1.766 | 631 | 459 | 42 | +1,5 % | 46 % | +1,1 % [-1,2 %; +3,3 %] | 0,769 | +616 | 57 % | +616 |

### Calidad: alertas de datos de la señal

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| sin alertas | 1.471 | 531 | 389 | 42 | +1,4 % | 46 % | +0,9 % [-1,6 %; +3,3 %] | 0,769 | +618 | 58 % | +142 |
| con alertas | 295 | 100 | 73 | 30 | +2,2 % | 48 % | +2,1 % [-2,6 %; +6,8 %] | 0,769 | +475 | 73 % | -2 |

### Emisor: primera señal o repetida

| Grupo | Señales | Operaciones | Emisores | Meses | Rentab. media | Acierto | Exceso medio [IC 95 %] | p ajustado (BH) | Subcartera - C2 (EUR) | P(>0) bloques 21 | Aportación en A1 (EUR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| primera señal del emisor | 604 | 274 | 274 | 41 | -0,3 % | 43 % | -1,0 % [-3,7 %; +1,7 %] | 0,769 | -1.513 | 14 % | -2.189 |
| señal repetida del emisor | 1.162 | 357 | 250 | 40 | +3,0 % | 49 % | +2,6 % [+0,1 %; +5,2 %] | 0,471 | +2.805 | 86 % | +2.129 |
