# Auditoría Stonks · F2.8 prueba fuera de muestra 2017-2021 (informe final)

13/12/2026 · Preparado para el responsable del proyecto. Copia del informe publicado como documento.

## Resumen y veredicto

El veredicto mecánico de la regla preregistrada es **Sin ventaja demostrada**. El responsable del proyecto decidió el 13/12 a las 21:54 (hora de Madrid) mantenerlo tal como salió, sin corregir ni repetir la prueba.

**Advertencia principal:** desde el 20/02/2019, C1 y C2 están contaminados por un error de precio de Yahoo en IB01.L (incidencia I-02). Ambas carteras compraron la reserva a 0,25 USD y la vieron saltar unas 20 veces dos sesiones después. Todas las cifras de patrimonio, el intervalo, la supervivencia, los costes y los contrastes A y B heredan ese salto.

| Medida | Valor sellado |
| --- | --- |
| C1 Reconstruido, patrimonio final | 282.837,58 EUR |
| C2 solo reserva, patrimonio final | 265.708,73 EUR |
| C1 − C2 (métrica primaria) | +17.128,85 EUR |
| IC95 bootstrap bloque 21 | −6.551.901 a +31.435.672 EUR |
| Mediana supervivencia B − C2 | −130.785 EUR |
| Mínimos de calidad | Cumplidos |

El intervalo es tan ancho que no informa de nada. En la práctica, el resultado fuera de muestra no permite juzgar la estrategia. Las cifras por operación, que no dependen del tamaño de la cartera, y la ventana limpia hasta el 19/02/2019 se dan solo como descripción, sin valor de veredicto.

## Incidencia I-02: precio erróneo de IB01.L

Yahoo da para IB01.L 0,252162 USD el 20 y 21/02/2019, y 5,0025 USD desde el 22/02/2019. El fondo registra una consolidación 1:19,8285 el 26/07/2021, así que los dos primeros precios no están ajustados como el resto de la serie.

| Fecha | Hecho | C2 (EUR) | C1 (EUR) |
| --- | --- | --- | --- |
| 20/02/2019 | Filtro apagado, ambas compran IB01.L a 0,25 USD | 11.478,40 | 12.214,74 |
| 22/02/2019 | El precio pasa a 5,0025 USD | 228.295,28 | 242.938,46 |

- Es el único salto superior al 12 % en CSPX.L, IB01.L, SPY o BIL en todo el periodo. IWM solo muestra la caída real del 16/03/2020.
- La conciliación diaria pasa, porque el motor contabiliza bien un precio de entrada erróneo. Ningún control preregistrado lo detectó.
- Decisión del responsable del proyecto (13/12, 21:54 Madrid): informar la salida mecánica con esta advertencia. No se corrige la serie ni se repite la prueba, conforme a la regla de apertura única.
- Documentado en `fase2/f28/INCIDENCIAS_F28.md` y `fase2/f28/incidencias/I-02_cadena.log` de la rama `auditoria`.

## Preregistro, hashes y ejecución

El preregistro se publicó en `auditoria` (commit c3e3aba, 13/12 19:32 Madrid) antes de descargar ni abrir un solo dato del periodo sellado. Ningún commit anterior a la apertura contiene datos sellados.

| Elemento | Valor |
| --- | --- |
| Documento | `fase2/f28/PREREGISTRO_F28.md`, SHA-256 b0b60f35…184a, sin cambios desde c3e3aba |
| Hashes congelados | `PREREGISTRO_F28_HASHES.csv`, 63 ficheros de código, reglas y salidas de reproducción |
| Periodo | 02/10/2017 a 30/09/2021, 1.007 sesiones, aportación 29/09/2017 |
| C1 | Reconstruido de F2.6 sin cambios |
| C2 | Solo reserva de F2.6, misma configuración |
| Métrica primaria | C1 − C2, patrimonio final en EUR |
| Intervalo | p2,5 a p97,5, bootstrap estacionario emparejado, bloque 21, 10.000 réplicas, semilla 20261213 |
| Efecto mínimo detectable | Unos 8.700 EUR (bloque 63: 9.264), potencia baja declarada en §12 |
| Hueco de reserva | Efectivo USD al 0 % hasta que IB01.L cotiza, BIL empalmado como sensibilidad |

Antes de abrir, la cadena se ejecutó en modo ensayo con las fechas de desarrollo y reprodujo exactamente C1 12.595,48, C2 17.872,89, los intervalos de F2.6 y los contrastes A y B. En modo sellado, `periodo.py` se niega a ejecutar si un solo fichero difiere de su hash.

### Incidencia I-01

La primera ejecución sellada se detuvo en el paso 6 por una aserción (desajuste de 22.509 fichas v3c), antes de producir ningún resultado. `f22_v3_clases.py` usaba por defecto las aceptaciones S0002 y la ventana 2021–2026 en lugar de las del periodo.

- Corrección técnica en fe7d11e: tres líneas que leen el periodo, sin tocar reglas ni parámetros. Diff en `incidencias/I-01_correccion.diff`.
- Las salidas de desarrollo siguen siendo idénticas byte a byte, se añadió un test y se actualizaron dos filas de hashes.
- La cadena completa se ejecutó de nuevo una sola vez. Es la única ejecución con resultados.

## Inventario y calidad de datos

Los datos cumplen los mínimos preregistrados, pero la cobertura es bastante peor que en desarrollo: el 32,4 % de las fichas v3c no tiene serie verificada, frente al 13,9 % de 2021–2026.

| Fuente | Resultado |
| --- | --- |
| S0007, envíos SEC por CIK | 5.496 CIK, 0 fallos |
| S0008, XBRL | 5.246 con datos, 250 sin XBRL (404), 0 errores |
| S0009, eventos corporativos | 5.610 CIK, 135.690 eventos, 0 fallos |
| X0003, tipo pre-€STR del BCE | 649 observaciones, 15/03/2017 a 30/09/2019; DFR no hizo falta |
| Yahoo, precios | 7.692 símbolos: 4.684 con datos, 3.008 sin datos; 138 reintentados |

| Calidad de las fichas v3c | Número |
| --- | --- |
| Fichas totales | 10.288 |
| Con serie verificada | 5.803 |
| Sin precio histórico | 2.768 |
| Serie truncada | 374 |
| Identidad no válida | 194 |
| Sin serie verificada, total | 3.336 (32,4 %) |

- Señales principales: 1.906, de las que 838 eran ejecutables y 1.068 cayeron con el filtro IWM apagado.
- 899 señales llevan la alerta de capitalización no disponible.
- Mínimos de calidad: C1 con 555 operaciones (mínimo 100), 32,4 % sin serie (máximo 50 %), conciliación sin diferencias sin explicar.
- Los datos privados de Yahoo quedan fuera del repositorio; solo sus hashes están publicados. Copias verificadas en `/mnt/project-files/auditoria/f28/`.

## C1 frente a C2

C1 termina 17.128,85 EUR por encima de C2, pero ambos niveles están inflados unas 20 veces por I-02 y la diferencia no es distinguible de cero (t de Newey-West 0,32, probabilidad bootstrap de ser positiva 62 %). Todas las cifras de esta tabla están contaminadas desde el 20/02/2019.

| Medida | C1 Reconstruido | C2 solo reserva |
| --- | --- | --- |
| Patrimonio final, mercado (EUR) | 282.837,58 | 265.708,73 |
| Patrimonio final, liquidable (EUR) | 281.867,81 | 264.779,45 |
| CAGR | 130,5 % | 126,9 % |
| Volatilidad anual | 945 % | 945 % |
| Máxima caída | −37,9 % | −24,9 % |
| Sesiones bajo máximo, tramo más largo | 381 (20/02/2020 a 23/08/2021) | 342 (20/02/2020 a 28/06/2021) |
| Sharpe con €STR | 0,511 | 0,509 |
| Operaciones de acciones | 555 (17 abiertas al final) | 0 |
| Emisores independientes | 402 (310 con una sola operación) | 0 |
| Órdenes | 1.593 | 26 |
| Comisiones (USD) | 12.017 (acciones 4.407, reserva 7.610) | Solo reserva |
| Exposición media a acciones | 22,7 % | 0 % |
| Exposición media a renta variable | 74,2 % | 72,6 % |

- Tipo libre de riesgo: pre-€STR hasta el 30/09/2019 y €STR después, acumulado −2,02 % en el periodo.
- Descomposición en USD: diferencia +19.833,50 = resultado neto de operaciones +23.960,51 + reserva y efectivo −4.127,01. El resultado de reserva y efectivo de C1 (+291.760,64 USD) está dominado por el salto de IB01.L.
- C1 estuvo por encima de C2 en 626 de 1.007 sesiones. Diferencia máxima +25.571,66 EUR (03/09/2021), mínima −36.048,10 EUR (18/03/2020).

| Año | C1 | C2 | Diferencia |
| --- | --- | --- | --- |
| 2017 (oct–dic) | +5,2 % | +5,3 % | −0,07 pp |
| 2018 | +15,2 % | +8,2 % | +7,0 pp |
| 2019 | No válido por I-02 | No válido por I-02 | No válido |
| 2020 | −15,4 % | −8,0 % | −7,4 pp |
| 2021 (ene–sep) | +33,4 % | +24,5 % | +8,9 pp |

Los años 2020 y 2021 son rendimientos porcentuales sobre una base ya inflada; las diferencias en puntos son comparables entre sí, pero arrastran que la reserva de partida era la errónea.

## Lo que el error no toca (solo descriptivo)

Las medidas en porcentaje por operación y la ventana anterior al 20/02/2019 no dependen del tamaño de la reserva. Apuntan a una diferencia pequeña y no significativa a favor de las señales, pero no forman parte de la regla de veredicto y no pueden sustituirla.

| Medida | Sellado 2017–2021 | Desarrollo 2021–2026 |
| --- | --- | --- |
| Operaciones | 555 | 1.101 |
| Resultado neto medio por operación | +2,0 % | No comparable |
| Mediana del resultado neto | +0,18 % | No comparable |
| Tasa de acierto | 51 % (283 de 555) | No comparable |
| Exceso bruto medio frente a CSPX.L | +1,53 % | −0,84 % |
| Mediana del exceso bruto | −0,40 % | No disponible aquí |
| Error típico agrupado por fecha y emisor | 1,83 % | No disponible aquí |
| t del exceso medio | 0,84 | −0,80 |

- Ventana limpia, 02/10/2017 a 19/02/2019 (347 sesiones): C1 12.291,91 EUR frente a C2 11.550,92 EUR, +740,99 EUR. C1 estuvo por encima de C2 en 299 de esas 347 sesiones.
- La media del resultado neto (+2,0 %) la sostiene la cola derecha: la mediana es casi cero y una sola operación de 2020 ganó +205,7 %.
- Por año, el resultado neto medio baja de +5,9 % (2017, 36 operaciones) a +0,1 % (2020, 154 operaciones).
- Salvedad: después del 20/02/2019 el capital disponible estaba inflado, así que el conjunto de señales que llegó a ejecutarse puede no ser el mismo que con precios correctos.

Un exceso medio de +1,53 % con t 0,84 es compatible tanto con una ventaja pequeña como con ninguna. El signo es el contrario al de desarrollo, lo que refuerza que no hay un efecto estable que se pueda medir con esta muestra.

## Contrastes secundarios (exploratorios)

Ninguno de los dos contrastes confirma su hipótesis de F2.7, y por regla ninguno cambia el veredicto. Las subcarteras están contaminadas por I-02; los excesos agrupados por operación no.

| Contraste | Señales | Operaciones | Emisores | Meses | Muestra | Subcartera − C2 (EUR, contaminado) | P > 0 | Exceso medio agrupado | p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A: margen IWM superior al 10 % sobre su media de 200 sesiones | 157 | 118 | 107 | 12 | Suficiente (justo en el mínimo de meses) | +31.565,58 | 85 % | +5,85 % | 0,22 |
| B: CFO u otro directivo, sin el grupo de solo consejeros | 320 | 89 | 66 | 25 | Suficiente | −9.178,68 | 29 % | +1,33 % | 0,45 |

- En desarrollo, A dio +1.353,71 EUR y B +1.369,54 EUR sobre C2. Fuera de muestra, B cambia de signo y A no alcanza significación.
- A no se recomienda como regla: 12 meses es el mínimo exacto y p 0,22 no es evidencia.
- A1 (analistas) quedó completamente fuera de F2.8, como se acordó.

## Supervivencia, costes y hueco de reserva

Las tres sensibilidades se calcularon como estaba preregistrado, pero todas parten de niveles inflados por I-02. Sirven para ver el sentido de los efectos, no su tamaño.

### Supervivencia

El 32,4 % de las fichas no tiene serie verificada, y suponer que esas operaciones habrían rendido como el percentil 25 de su año basta para dejar a C1 muy por debajo de C2.

| Escenario | C1 final (EUR) | C1 − C2 (EUR) |
| --- | --- | --- |
| B, rentabilidad p25 por año, mediana de 100 sorteos | 134.924 | −130.785 (0 de 100 sorteos por encima de C2) |
| C, pérdida del 25 % en las 3.336 fichas | 4.093 | −261.616 |
| C, solo identidad dudosa (194 fichas) | 178.241 | −87.468 |
| C, solo series truncadas (374 fichas) | 128.861 | −136.848 |
| C, solo sin precio por fusión u oferta (2.143 fichas) | 7.732 | −257.977 |
| C, solo sin precio por quiebra (498 fichas) | 113.573 | −152.136 |

Los escenarios de pérdida del 50 % y del 100 % quedan todavía más abajo. La rentabilidad común de equilibrio para las operaciones sin precio es +1,2 %. Como la tercera condición de Ventaja (mediana B por encima de C2) no se cumple, el resultado no podría haber sido Ventaja respaldada aunque el intervalo hubiera quedado por encima de cero.

### Costes

- Coste adicional de equilibrio: +26,87 pb por lado en las órdenes de acciones (en desarrollo era −85,5 pb, es decir, hacía falta mejora de precio).
- Deslizamiento en todas las órdenes, C1 − C2: 10 pb +6.363 EUR; 25 pb −6.005; 50 pb −22.861; 100 pb −48.772.
- Corwin-Schultz como sensibilidad solo en acciones: −24.881 EUR. Sin costes (bruto): +27.284 EUR.
- Deslizamiento y Corwin-Schultz se presentan por separado y nunca se suman.

### Hueco de reserva antes de IB01.L

Hubo 86 sesiones con el filtro apagado antes de que IB01.L cotizara. Con BIL empalmado por rendimiento total en lugar de efectivo sin remunerar, C1 − C2 queda en +17.205,60 EUR, frente a +17.128,85 en la versión principal. El hueco no cambia nada.

## Conciliación financiera y pruebas estadísticas

La conciliación diaria en USD y EUR pasa para C1, C2 y todos los escenarios de supervivencia y costes. Esto demuestra que la contabilidad es coherente con los precios recibidos, no que los precios sean correctos: I-02 pasó por ella sin dejar rastro.

| Prueba | Resultado |
| --- | --- |
| Conciliación diaria C1 y C2 (efectivo, posiciones, reserva, dividendos, comisiones, cambio) | Correcta, sin diferencias sin explicar |
| C1 − C2 final, IC95 bloque 21 | −6.551.901 a +31.435.672 EUR, P > 0 62 % |
| C1 − C2 final, IC95 bloque 63 | −6.642.430 a +11.540.393 EUR, P > 0 62 % |
| Diferencia de CAGR, IC95 bloque 21 | −42,2 a +68,4 pp |
| Diferencia de Sharpe con €STR, IC95 bloque 21 | −0,57 a +0,63 |
| Diferencia de rendimiento diario, Newey-West | t 0,32 (21 retardos), t 0,30 (63 retardos) |
| Exceso por operación, error típico agrupado por fecha y emisor | t 0,84 |

- El bootstrap estacionario emparejado remuestrea bloques de sesiones de C1 y C2 a la vez, así que respeta la dependencia temporal. El error típico agrupado por fecha y emisor respeta que las operaciones se solapan y que 92 emisores repiten.
- El intervalo en EUR es tan ancho porque algunas réplicas encadenan varias veces el salto ×20 de IB01.L. En el intervalo de la diferencia de CAGR el efecto es menor, pero sigue siendo inutilizable.
- No se calculó el Sharpe deflactado: con un solo ensayo preregistrado no tiene sentido, y el código lo omite.

## Limitaciones

La limitación que domina es I-02, pero aunque no hubiera ocurrido la prueba tenía poca potencia.

1. **Precio erróneo de IB01.L.** Contamina C1, C2, el intervalo, la supervivencia, los costes y las subcarteras A y B desde el 20/02/2019. Ningún control preregistrado comprobaba saltos de precio en la reserva.
2. **Potencia baja.** El efecto mínimo detectable era de unos 8.700 EUR sobre 10.000 EUR, unos 16 pp de rendimiento anual. Una ventaja realista de pocos puntos no se habría podido confirmar ni con datos limpios.
3. **Cobertura de precios.** El 32,4 % de las fichas no tiene serie verificada, sobre todo por fusiones y ofertas (2.143). Es más del doble que en desarrollo y la supervivencia pesa mucho en el resultado.
4. **Sesgos abiertos de F2.7.** Supervivencia, data snooping, sobreajuste, bajas de cotización, liquidez y ejecución siguen abiertos y favorecen a la estrategia.
5. **Supuestos de modelo.** Conversión de divisa al 0,25 %, retención del 15 % solo en dividendos de acciones, dividendos cobrados a los 45 días e impuestos personales no modelados, todo igual que en F2.5 y F2.6.
6. **Muestra concentrada.** 310 de 402 emisores tienen una sola operación y la media por operación depende de pocas operaciones grandes.

## Recomendación

Recomiendo no seguir desarrollando Stonks como estrategia para dinero real. Ninguna prueba de la auditoría ha mostrado que las señales añadan valor frente a dejar el dinero en la reserva.

- **Desarrollo, 2021–2026:** C1 − C2 −5.277,41 EUR. C1 por debajo de C2 en todas las sesiones.
- **Robustez, F2.7:** ningún grupo supera las correcciones por comparaciones múltiples. Los dos mejores no se confirman fuera de muestra.
- **Fuera de muestra, 2017–2021:** el veredicto mecánico es Sin ventaja demostrada. En la práctica el resultado no sirve para juzgar por I-02.
  - Las cifras que el error no toca son pequeñas y no significativas: +1,53 % de exceso medio por operación, t 0,84.
  - La ventana limpia da +741 EUR en 16 meses.

Una ventaja pequeña sigue siendo posible, pero sería menor de lo que esta auditoría puede detectar. En desarrollo, además, haría falta mejorar el precio en 85,5 pb por lado solo para igualar a la reserva.

Si en el futuro se quisiera retomar, haría falta una hipótesis nueva y una prueba nueva, preregistrada y con más potencia. Esa prueba debería incluir controles de saltos de precio en todos los activos. No debe abrirse el mismo periodo 2017–2021 otra vez.

Seguir usando las notificaciones como información, sin operar con ellas, no tiene este problema. Pero tampoco hay evidencia de que mejoren las decisiones.

Con este informe termina F2.8. No se inicia ninguna fase adicional ni se modifica la estrategia.
