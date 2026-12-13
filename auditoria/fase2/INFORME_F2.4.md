# Informe F2.4: motor de cartera USD, ejecución y contabilidad

Rama `auditoria`. Periodo de cartera: 01/10/2021 a 30/09/2026 (1.254 sesiones). El periodo sellado (mails de octubre de
2017 a septiembre de 2021) no se ha leído. No se han optimizado parámetros ni modificado señales, producción o datos
congelados. Este informe no da rentabilidades anualizadas, comparadores ni veredictos: eso es F2.6.

## 1. Resultado del bloque

- **Modo original reproducido al 100 %** (D16). El motor independiente repite las 557 operaciones de E0001 campo a campo
  y las 1.254 sesiones de la curva diaria con igualdad exacta de coma flotante (patrimonio final 20.474,013637452947 USD
  en ambos). Sin tolerancia.
- **Motor corregido construido y conciliado al céntimo.** En los 10 escenarios con datos de F2.2: 0 sesiones con
  diferencias entre el diario de efectivo y el efectivo, 0 entre el patrimonio y sus componentes, 0 entre las posiciones
  y su revaloración independiente, 0 operaciones cuyo movimiento de efectivo no cuadre con su resultado, 0 días con
  efectivo negativo.
- **Puente de 11 pasos** de E0001 (20.474,01 USD) a Stonks Reconstruido principal (12.528,60 USD). Cada paso cambia una
  regla y su diferencia se descompone en operaciones comunes (efecto tamaño y efecto rentabilidad), operaciones que entran
  o salen y resultado de la reserva.
- **Stonks Reconstruido principal**: 1.098 operaciones; las operaciones suman -753,31 USD netos de comisiones y la
  reserva SPY/BIL y el efectivo +3.281,91 USD. La versión con analistas (análisis separado) termina en 18.116,42 USD.
- 117 tests pasan (20 nuevos). Salidas idénticas con dos semillas de hash. Ninguna ejecución de workflow.

## 2. Qué se ha construido

`auditoria/motor/cartera.py` (módulos 10 a 12): un solo bucle diario con opciones que cambian una regla cada una.

| Opción | Original (`ORIGINAL`) | Corregido (`CORREGIDO`) |
| --- | --- | --- |
| datos | prices.pkl, cierres ajustados (dividendos implícitos) | series de F2.2 en precio nominal |
| dimensionado | 2 % del patrimonio del cierre del mismo día, con las ventas de ese cierre | 2 % del patrimonio del cierre de ayer |
| ventas | antes de las compras, financian compras del mismo día | al cierre; el efectivo se usa en la apertura siguiente |
| reserva | todo el efectivo sigue a SPY o BIL de cierre a cierre, sin órdenes | acciones de SPY o BIL, una orden neta por sesión en la apertura (D13) |
| acciones | fraccionadas | enteras (D13) |
| comisiones | 0,1 % descontado del importe en valores; reserva gratis | 0,1 % en todas las órdenes, también las de reserva |
| redondeo | no | cada movimiento al céntimo |
| ya en cartera | mismo símbolo | mismo CIK (un cambio de ticker no duplica la posición) |
| dividendos | implícitos en el cierre ajustado | derecho en la fecha ex (cuenta en el patrimonio); efectivo 45 días naturales después (D10) |
| fin de serie | no aplica | `FORCED_EXIT_END_OF_SERIES` al último cierre conocido; sensibilidades -30 % y -100 % |

Orden de cada sesión en modo corregido:

1. Antes de la apertura: splits sobre las posiciones (un contrasplit con fracción se liquida en efectivo), dividendos
   devengados de las posiciones y de la reserva, cobro de los dividendos cuya fecha de pago llega.
2. Apertura: compras de las señales del día con el filtro activado. Tamaño: 2 % del patrimonio de ayer; efectivo
   disponible: el de ayer más la reserva (neta de su comisión de venta). Se omite si ya está en cartera, si el efectivo
   no llega al 50 % del objetivo, si no cotiza en la apertura o si no alcanza una acción. Precio: apertura nominal.
3. Apertura: una orden neta de reserva. Si cambia el filtro se vende entera la reserva anterior y se compra la otra.
4. Cierre: ventas de las posiciones con 21 sesiones o más al cierre nominal (si no hay cierre ese día, al siguiente). El
   efectivo queda sin invertir hasta la apertura siguiente: no gana ningún rendimiento intradía ni nocturno.
5. Valoración al cierre nominal; el libro diario registra patrimonio, efectivo, posiciones, reserva, dividendos
   pendientes, comisiones y dividendos cobrados.

Cumplimiento de las condiciones de F2.4:

| Condición | Cómo se cumple | Comprobación |
| --- | --- | --- |
| Motor de cartera USD independiente | `motor/cartera.py` no importa nada de `backtest/` ni de `scripts/`; el modo original se reescribió desde el código de 1ccd517 | reproduce E0001 exacto |
| Señales reconstruidas con filtro IWM de 3 cierres | señales de `f23/senales/senales_reconstruido_v3c.csv.gz`; filtro de `motor/mercado.py` con el cierre de IWM de F2.2 | el estado del filtro de cada señal coincide con el de F2.3 (aserción en el corredor) |
| Original, Reconstruido y Sensibilidad separados | carpetas `original/`, `principal/`, `con_analistas/`, `sensibilidades/` y etiqueta en cada paso | `resumen_f24.json` |
| Entradas en apertura, salidas en cierre, efectivo disponible, orden cronológico | pasos 1-5 | `test_entrada_en_apertura_con_patrimonio_de_ayer`, `test_venta_al_cierre_y_efectivo_hasta_la_apertura_siguiente` |
| No usar el patrimonio de cierre para compras en apertura | tamaño con el patrimonio de ayer | mismo test (SPY +50 % el día de la compra no cambia el tamaño) |
| Sin rendimiento intradía de capital no invertido | reserva con órdenes en la apertura; las ventas del cierre quedan en efectivo | `test_venta_al_cierre...` |
| Posiciones abiertas, dividendos, eventos y salidas forzadas | `OPEN_AT_END` valoradas al último cierre; dividendos D10; splits; salida forzada | tests de dividendos, contrasplit, salida forzada y sin precio el día 21 |
| Comisiones sin costes cero artificiales | 0,1 % en toda orden, incluida la reserva | `test_cambio_de_filtro...` |
| Trazabilidad y conciliación al céntimo | operación con id `mail|ticker`, diario de efectivo con referencia | `test_conciliacion_al_centimo`, `test_operaciones_publicas_cuadran_con_el_libro` |

## 3. Reproducción de E0001 (D16)

Señales: el motor de F2.3 en modo original (P1, ya validado contra `puntuadas.json`) da las 1.532 señales zona; el orden
dentro de cada fecha de mail es el de las fichas de `original_v1`, que se comprueba igual al de `candidatas.json`
(11.941 fichas). Filtro: `iwm200` sin confirmación calculado con prices.pkl. Resultado:

| Comparación | Motor | E0001 | Diferencias |
| --- | --- | --- | --- |
| Operaciones | 557 | 557 | 0 (8 campos, igualdad exacta) |
| Sesiones de la curva | 1.254 | 1.254 | 0 (patrimonio, efectivo y número de posiciones) |
| Patrimonio final | 20.474,013637452947 | 20.474,013637452947 | 0 |

Fichero: `fase2/f24/original/reconciliacion_operaciones_E0001.csv` (una fila por operación, todas `identica = True`).

## 4. Puente de E0001 a Stonks Reconstruido principal

Cada paso cambia una cosa respecto al anterior. "Operaciones" es el resultado de todas las operaciones (netas de sus
comisiones, con dividendos); "reserva" es el resto del patrimonio (rendimiento de SPY/BIL menos sus comisiones). Importes
en USD.

| Paso | Cambio | Señales | Operaciones | Patrimonio final | Variación | Resultado operaciones | Reserva y efectivo | Comisiones |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | Stonks Original (E0001) | 1.532 | 557 | 20.474,01 | — | 4.568,63 | 5.905,38 | 320,70 |
| B1 | tamaño con el patrimonio de ayer | 1.532 | 557 | 20.446,46 | -27,55 | 4.551,07 | 5.895,39 | 320,15 |
| B2 | ventas disponibles en la apertura siguiente | 1.532 | 555 | 20.528,55 | +82,09 | 4.635,37 | 5.893,18 | 319,08 |
| B3 | sin rendimiento intradía del efectivo gastado o recibido | 1.532 | 555 | 20.735,97 | +207,42 | 4.679,37 | 6.056,60 | 322,07 |
| B4 | reserva con órdenes netas en la apertura | 1.532 | 555 | 20.624,12 | -111,85 | 4.671,22 | 5.952,90 | 321,46 |
| B5 | 0,1 % en todas las órdenes y céntimos | 1.532 | 555 | 19.156,05 | -1.468,07 | 4.330,01 | 4.826,04 | 1.117,49 |
| B6 | solo identidad verificada en F2.2 | 1.501 | 545 | 19.081,14 | -74,91 | 4.215,89 | 4.865,25 | 1.111,19 |
| B7 | series de F2.2 en precio nominal, dividendos a 45 días, cartera por CIK | 1.501 | 545 | 19.061,29 | -19,85 | 4.213,75 | 4.847,54 | 1.109,32 |
| B8 | acciones enteras | 1.501 | 543 | 18.757,70 | -303,59 | 4.058,64 | 4.699,06 | 1.093,98 |
| B9 | filtro IWM con 3 cierres (= motor corregido completo) | 1.501 | 556 | 19.357,45 | +599,75 | 3.845,35 | 5.512,10 | 750,90 |
| B10 | señales Reconstruido con analistas (análisis separado) | 1.766 | 631 | 18.116,42 | -1.241,03 | 3.057,07 | 5.059,35 | 750,35 |
| B11 | Stonks Reconstruido principal (sin analistas) | 3.495 | 1.098 | 12.528,60 | -5.587,82 | -753,31 | 3.281,91 | 783,82 |

Explicación de cada diferencia (detalle por operación en `fase2/f24/puente/operaciones_por_paso.csv.gz` y resumen en
`pasos_consecutivos.csv`):

- **B1 (-27,55).** Mismas 557 operaciones con la misma rentabilidad; solo cambia el tamaño (-17,56 USD de efecto tamaño)
  y la reserva (-9,99).
- **B2 (+82,09).** Las ventas del cierre ya no pagan compras del mismo día: 554 operaciones comunes, 3 salen (-28,51 USD)
  y 1 entra (+56,11) porque cambia el efectivo disponible o la posición sigue abierta ese día.
- **B3 (+207,42).** El efectivo gastado en la apertura deja de ganar el tramo apertura-cierre de SPY/BIL: la reserva
  gana 163,42 USD más porque, en los días con compras, ese tramo intradía fue negativo en conjunto. El original atribuía
  rendimiento a dinero que ya no estaba en la reserva (F2-03); aquí ese error le restaba resultado.
- **B4 (-111,85).** Con órdenes en la apertura, el dinero de las ventas del cierre no gana el salto nocturno hasta la
  apertura siguiente (-103,70 USD en la reserva).
- **B5 (-1.468,07).** El original suponía reserva sin coste. Con 0,1 % por orden neta, las 575 órdenes de reserva cuestan
  814,84 USD (34 cambios de SPY a BIL y los movimientos diarios). El menor patrimonio reduce el tamaño de cada operación
  un 5,5 % de media: -341,45 USD de efecto tamaño, rentabilidad de cada operación sin cambio (+0,24).
- **B6 (-74,91).** Salen las 31 señales sin serie verificada en F2.2 (13 con identidad solo coherente en banda amplia, 12
  con precios incoherentes, 3 truncadas, 2 con símbolo reutilizado, 1 sin verificar). Salen 12 operaciones (+167,42 USD
  que ya no cuentan): las 11 de E0001 sin serie verificada (AFIB, MBX x2, EWTX, FIG, RZLV, IPX x2, BRCB, CNXU y OGN) y
  SBSW del 23/03/2026, que se sustituye por la señal SBSW del 20/03/2026 al cambiar la cartera; entra también BAER
  (+62,71 entre las dos). Las 10 operaciones dudosas no se clasifican como ganadoras ni perdedoras (D1 de F2.3).
- **B7 (-19,85).** Cambio de datos: precio nominal de F2.2, splits que cambian acciones, dividendos como efectivo a 45
  días, cartera por CIK. Las 545 operaciones son las mismas; su rentabilidad difiere 2,57 USD en total. Valida que los
  precios de F2.2 y prices.pkl son coherentes y que los dividendos explícitos equivalen al cierre ajustado.
- **B8 (-303,59).** Acciones enteras sobre precio nominal: 2 operaciones salen por no alcanzar una acción, el resto pierde
  tamaño por el redondeo (-132,57 USD) y la reserva en acciones enteras deja más efectivo sin invertir (efectivo medio de
  117 a 302 USD; -148,48 en la reserva).
- **B9 (+599,75).** Filtro con 3 cierres (D1): 12 cambios de reserva en vez de 34; las comisiones de reserva bajan de
  811,68 a 454,68 USD y el efectivo pasa más tiempo en SPY (+813,04 en la reserva). Las operaciones bajan 213,29 USD: 19
  salen (+128,10) y 32 entran (-232,84) porque cambian los días con compras permitidas.
- **B10 (-1.241,03).** Señales de v3c con analistas (F2.3 P6): 1.766 señales; 533 operaciones comunes, 23 salen
  (+725,33) y 98 entran (+100,07).
- **B11 (-5.587,82).** Sin filtro de analistas (D6): 3.495 señales; 532 comunes, 99 salen (+820,15) y 566 entran
  (-2.153,86). Con más señales la cartera está más llena: 236 señales sin efectivo suficiente y el tamaño medio de las
  comunes baja (-836,36). Las operaciones pasan a -753,31 USD y la reserva baja a 3.281,91 porque hay menos efectivo
  aparcado (reserva media 5.558 USD frente a 9.332 en B9).

## 5. Stonks Reconstruido principal

Configuración `CORREGIDO`, 3.495 señales sin analistas, filtro IWM con 3 cierres. Capital 10.000 USD.

| Concepto | Valor |
| --- | --- |
| Operaciones | 1.098 (1.050 cerradas a 21 sesiones, 48 abiertas al final) |
| Señales no ejecutadas | 1.701 filtro desactivado, 438 ya en cartera, 236 efectivo insuficiente, 22 menos de una acción |
| Patrimonio final | 12.528,60 USD (efectivo 604,04; posiciones 11.027,85; reserva 762,63; dividendos pendientes 134,08) |
| Resultado de las operaciones | -753,31 USD (comisiones de operaciones 397,89) |
| Reserva y efectivo | +3.281,91 USD (comisiones de reserva 385,93 en 395 órdenes) |
| Dividendos cobrados | 681,74 USD (125 cobros; posiciones y reserva) |
| Efectivo por fracciones de contrasplits | 9,27 USD (4 casos: BDSX, AGL, ADV, ABTC) |
| Posiciones simultáneas | máximo 55; medias 3.336 USD en posiciones y 5.558 en reserva |
| Patrimonio mínimo | 7.115,51 USD el 13/10/2023 |

Resultado de las operaciones por año de entrada:

| Año | Operaciones | Resultado USD | Sobre importe | Positivas |
| --- | --- | --- | --- | --- |
| 2021 (oct-dic) | 61 | -1.236,61 | -10,2 % | 14 |
| 2022 | 48 | -962,34 | -11,7 % | 9 |
| 2023 | 167 | -1.346,38 | -5,3 % | 61 |
| 2024 | 294 | +571,86 | +1,3 % | 122 |
| 2025 | 205 | +2.407,28 | +6,2 % | 118 |
| 2026 (ene-sep) | 323 | -187,12 | -0,2 % | 157 |

Estado de capitalización (XBRL point-in-time de F2.3) de las operaciones:

| Estado | Operaciones | Resultado USD | Sobre importe |
| --- | --- | --- | --- |
| verificada (50 M USD o más) | 934 | -392,86 | -0,2 % |
| inferior al umbral | 0 (esas fichas no son señal) | — | — |
| no verificable | 164 | -360,45 | -1,1 % |

Revisión de saltos y eventos de F2.3 en las operaciones: 1.057 sin incidencias (-484,32 USD), 26 con evento corporativo
del CIK durante la tenencia (-231,94), 13 que dependen de una caída real verificada (-62,34) y 2 que dependen de un salto
no verificable (+25,29). Las 3 señales con salto sin split durante la tenencia no llegaron a ejecutarse.

No hay ninguna salida forzada por fin de serie: todas las series de las operaciones siguen al menos hasta su salida. La
razón es que F2.3 ya dejó fuera de las señales las fichas sin serie verificada (sin precio, truncadas o dudosas); el sesgo
de supervivencia está en esas fichas y se trata con los escenarios B y C en F2.6.

## 6. Análisis con analistas (separado)

Con el filtro de analistas de F2.3 (1.766 señales) y el mismo motor: 631 operaciones (22 abiertas), 18.116,42 USD; las
operaciones suman +3.057,07 USD y la reserva +5.059,35. No se usa para elegir configuración: los objetivos de analistas no
son verificables en la fecha de cada señal (D6).

## 7. Stonks Sensibilidad sobre el principal

| Escenario | Señales | Operaciones | Patrimonio final | Frente al principal | Operaciones USD | Reserva USD |
| --- | --- | --- | --- | --- | --- | --- |
| S1 sin las 545 con capitalización no verificable | 2.950 | 973 | 14.600,35 | +2.071,75 | +953,51 | 3.646,84 |
| S2 sin las 10 con salto no verificable | 3.485 | 1.095 | 12.313,38 | -215,22 | -901,76 | 3.215,14 |
| S3 sin las 545 y sin las 10 | 2.940 | 973 | 14.718,15 | +2.189,55 | +1.038,82 | 3.679,33 |
| S4 acciones fraccionadas | 3.495 | 1.098 | 12.499,16 | -29,44 | -707,23 | 3.206,39 |
| S5 dividendos cobrados en la fecha ex | 3.495 | 1.099 | 12.604,40 | +75,80 | -683,98 | 3.288,38 |
| S6 salidas forzadas -30 % | 3.495 | 1.098 | 12.528,60 | 0 | -753,31 | 3.281,91 |
| S7 salidas forzadas -100 % | 3.495 | 1.098 | 12.528,60 | 0 | -753,31 | 3.281,91 |

S1 y S3 cambian mucho más que la contribución directa de esas operaciones, porque quitar 545 señales libera hueco y
efectivo para otras y deja más reserva. S6 y S7 no cambian nada porque no hay salidas forzadas (sección 5). Las
sensibilidades no se usan para elegir configuración.

## 8. Supuestos y limitaciones

1. **Fecha de pago de dividendos**: Yahoo no la da. Se supone 45 días naturales después de la fecha ex (conservador); el
   derecho cuenta en el patrimonio desde la fecha ex. S5 mide el supuesto (+75,80 USD).
2. **Eventos corporativos sin precio**: escisiones o canjes que Yahoo no refleja como dividendo reducen el precio y el
   resultado; 26 operaciones del principal tienen un evento durante la tenencia. No se corrige ningún precio.
3. **Fracciones de contrasplit**: se pagan al último cierre en términos del split (aproximación del pago en efectivo).
4. **Precio de ejecución**: apertura y cierre nominales de Yahoo sin redondear a tick; los importes sí se redondean al
   céntimo.
5. **Posiciones abiertas al final**: se valoran al último cierre sin comisión de salida (48 en el principal).
6. **Comisiones**: 0,1 % por orden en USD, la regla original. El coste de 1 EUR por orden en una cuenta en EUR es F2.5.
7. **Supervivencia**: no hay salidas forzadas porque las fichas sin serie verificada no son señal; su efecto es F2.6.
8. **prices.pkl solo en los pasos B0-B6**; desde B7 todo usa las series congeladas de F2.2.

## 9. Hallazgos nuevos

F2-28 a F2-34 en `AUDIT_FINDINGS.md`: reproducción exacta de E0001; efecto medido de la contabilidad del original
(F2-03); efecto de datos, identidad, acciones enteras y filtro; resultados del principal; estados de capitalización;
ausencia de salidas forzadas; supuesto de pago de dividendos.

## 10. Ficheros, tests y reproducibilidad

- Código: `motor/cartera.py`, `scripts/fase2/f24_cartera.py`, `scripts/fase2/f24_manifiesto.py`, `tests/test_f24.py`.
- Públicos en `fase2/f24/`: `resumen_f24.json`; `original/` (reconciliación con E0001, libro diario, operaciones, señales
  no ejecutadas); `original_motor_corregido/`, `con_analistas/`, `principal/` (además diario de efectivo);
  `puente/` (resumen, pasos consecutivos, operaciones por paso, patrimonio por paso); `sensibilidades/`; `MANIFEST_F24.csv`.
  Sin precios ni número de acciones (test).
- Privados (carpeta del proyecto, `auditoria/f24/privado_20261213.tar` con su hash): operaciones con precio de entrada y
  salida y acciones de cada escenario guardado.
- Tests: 117 pasan (97 anteriores y 20 nuevos: 13 de reglas con datos sintéticos y 7 sobre las salidas).
- Determinismo: salidas públicas y privadas idénticas con dos semillas de hash distintas.
- Manifiestos F2.1, F2.2 y F2.3 regenerados: solo añaden `motor/cartera.py`; sus salidas no cambian.
- Aislamiento: solo rutas `auditoria/`; ningún workflow nuevo ni ejecutado; sin cambios en producción, `main`, ramas de
  backtest ni datos congelados.

## 11. Para tu decisión antes de F2.5

1. **Comisión de la reserva.** El 0,1 % por orden neta de SPY/BIL cuesta 386 USD en el principal y explica gran parte
   del paso B5. En F2.5 propongo sustituirlo por el modelo aprobado de 1 EUR por orden (D8) y los ETF UCITS de la
   comparación (D7), manteniendo una orden neta por sesión.
2. **Supuesto de 45 días para el cobro de dividendos.** Propongo mantenerlo en el principal y S5 como sensibilidad.
3. **Comparador de la reserva.** La mayor parte del resultado de todos los pasos viene de la reserva SPY/BIL. Para F2.6
   propongo un comparador "solo reserva con el mismo filtro y las mismas órdenes" además de los ya previstos, para
   separar la aportación de las señales. No se ha calculado.
