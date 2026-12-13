# Informe F2.5: cuenta en EUR, costes completos y reconciliación

Rama `auditoria`. Periodo de cartera: 01/10/2021 a 30/09/2026 (1.254 sesiones de EE. UU.). El periodo sellado (mails de
octubre de 2017 a septiembre de 2021) no se ha leído. No se han modificado señales ni reglas de salida, no se ha
optimizado nada y no se han tocado producción, ramas originales ni datos congelados. Este informe no da rentabilidades
anualizadas, comparadores ni veredictos: eso es F2.6.

## 1. Resultado del bloque

- **Stonks Reconstruido principal en EUR**: 10.000 EUR terminan en **12.595,48 EUR a mercado** y **12.552,13 EUR
  liquidables** (descontando costes de salida y la conversión de vuelta a EUR). En USD, 14.302,17. 1.101 operaciones
  (48 abiertas al final).
- **Las operaciones con señal suman -1.036,35 USD** netos de sus comisiones; la reserva UCITS y el efectivo suman
  +3.788,47 USD. Por año de entrada: 2021-2023 -4.149,59 USD, 2024-2026 +3.113,24.
- **Órdenes y comisiones**: 2.577 órdenes al 0,1 % cada una; comisiones 914,38 USD (458,79 en acciones y 455,59 en
  reserva). Sin comisiones el final sería 13.822,61 EUR.
- **Costes no observados**: el diferencial estimado (Corwin-Schultz, media 0,72 % por orden de acciones) baja el final a
  9.356,93 EUR. Con 25 pb de deslizamiento por lado, 10.352,29 EUR.
- **Conciliación al céntimo** en USD y EUR en los 26 escenarios: 0 diferencias.
- **Esquema de F2.6 preparado** (`fase2/f25/esquema_comparacion_F26.json`), sin calcular.
- 137 tests pasan (20 nuevos). Salidas idénticas con dos semillas de hash. Ninguna ejecución de workflow.

## 2. Modelo de cuenta

| Elemento | Regla en F2.5 | Fuente o estado |
| --- | --- | --- |
| Capital | 10.000 EUR | decisión D8 |
| Conversión inicial | EUR a USD antes de la primera apertura (01/10/2021) al tipo BCE del 30/09/2021, 1,1579 | X0001 (F2.2) |
| Coste de conversión | 0,25 % sobre el importe convertido (25 EUR): 11.550,05 USD de partida | supuesto declarado, sensibilidades 0 / 0,1 / 0,5 % |
| Saldo operativo | USD. Compras, ventas, dividendos y comisiones se liquidan en USD; no hay conversión diaria | cuenta multidivisa |
| Valoración diaria | cada componente en USD dividido por el tipo BCE de valoración y redondeado al céntimo | `motor/divisa.py` |
| Disponibilidad del tipo | el BCE publica hacia las 16:00 CET: la apertura de EE. UU. solo ve tipos anteriores al día; el cierre usa el del día | 12 sesiones sin tipo heredan el último, marcadas |
| Comisión | 0,1 % por orden, cada compra y cada venta de acciones y de ETF de reserva, al céntimo | decisión aprobada para F2.5 |
| Reserva | CSPX.L con el filtro IWM de 3 cierres activado, IB01.L desactivado (UCITS en USD, acumulación). Una orden neta por sesión en la apertura, como F2.4 | D7, F2.4 |
| Reserva sin sesión en Londres | sin orden ese día; se valora al último cierre conocido; el efectivo espera | CSPX.L 28 sesiones, IB01.L 26 |
| Efectivo no invertido | sin rendimiento | F2.4 |
| Dividendos | derecho en la fecha ex (en patrimonio como pendiente), efectivo 45 días naturales después, neto de retención | supuesto D10, sensibilidades 30 / 60 |
| Retención | 15 % en dividendos de EE. UU. (W-8BEN, F2.0 §4.8) | supuesto, sensibilidades 0 / 30 % |
| Liquidable | patrimonio menos comisión y deslizamiento de vender todo al cierre y menos la conversión hipotética a EUR | diario |

**Coste de conversión.** No hay un dato verificable del coste que pagaría la cuenta real. El 0,25 % se toma como
supuesto prudente en el rango alto de la conversión automática de brókeres minoristas; en el extremo bajo, Interactive
Brokers publica 0,2 pb con un mínimo de 2 USD por conversión
([tarifa](https://www.interactivebrokers.com/en/pricing/commissions-spot-currencies.php)), equivalente en la práctica a
la sensibilidad del 0 %. Como solo hay una conversión real al principio y una hipotética al final, su efecto es pequeño
(ver §6).

**Por qué el motor en USD no cambia.** El 2 % del patrimonio de ayer en EUR por el tipo es el 2 % del patrimonio de ayer
en USD: el dimensionado es el mismo. El tipo solo entra en la conversión inicial, la valoración y el liquidable.

## 3. Puente de F2.4 a Stonks Reconstruido principal en EUR

| Paso | Cambio | Final EUR | Liquidable EUR | Diferencia EUR |
| --- | --- | --- | --- | --- |
| E0 | F2.4 principal (10.000 USD, SPY/BIL, sin retención) | 12.528,60 USD | - | - |
| E1 | 10.000 EUR convertidos al tipo BCE sin coste | 12.620,27 | 12.608,38 | - |
| E2 | coste de conversión 0,25 % | 12.577,26 | 12.534,03 | -43,01 |
| E3 | reserva UCITS CSPX.L / IB01.L | 12.635,60 | 12.592,13 | +58,34 |
| E4 | retención del 15 % = **principal** | **12.595,48** | **12.552,13** | -40,12 |

E0 está en USD con 10.000 USD de partida y no es comparable en importe con E1-E4 (11.579 USD de partida). Las
diferencias entre pasos son de la misma magnitud que el ruido de trayectoria de §6.

## 4. Stonks Reconstruido principal (E4)

| Concepto | Valor |
| --- | --- |
| Señales | 3.495 |
| Operaciones | 1.101 (1.053 salidas a 21 sesiones, 48 abiertas al final, 0 forzadas) |
| No ejecutadas | 1.701 filtro desactivado, 439 ya en cartera, 235 sin efectivo, 19 por debajo de una acción |
| Resultado de las operaciones | -1.036,35 USD (salidas a 21 sesiones -222,57; abiertas al final -813,78) |
| Reserva y efectivo | +3.788,47 USD |
| Dividendos cobrados | 232,71 USD brutos, 34,89 de retención; 124,94 USD netos pendientes al final |
| Patrimonio final | 14.302,17 USD; 12.595,48 EUR a mercado; 12.552,13 EUR liquidable |
| Mínimo | 7.556,29 EUR el 29/11/2023 |
| Medias diarias | reserva 6.392,28 USD, posiciones 3.847,34, efectivo 380,56; máximo 55 posiciones |
| Efecto del tipo de cambio | +462,83 EUR acumulado (1,1579 al inicio, 1,1355 al final) |

Por año de entrada (USD): 2021 -1.488,06; 2022 -1.090,05; 2023 -1.571,48; 2024 +647,89; 2025 +2.723,48; 2026 -258,13.
Por capitalización XBRL: verificada 935 operaciones, -573,26 USD; no verificable 166, -463,09 USD.

## 5. Órdenes, comisiones y liquidación

| Tipo | Órdenes | Comisión USD |
| --- | --- | --- |
| Compras de acciones | 1.101 | |
| Ventas de acciones | 1.053 | |
| Total acciones | 2.154 | 458,79 |
| Compras de reserva | 216 | |
| Ventas de reserva | 207 | |
| Total reserva | 423 | 455,59 |
| **Total** | **2.577** | **914,38** |

Cada orden tiene su apunte de comisión en el diario de efectivo (2.577 apuntes). La reserva paga casi tanto como las
acciones porque cada entrada y cada salida de una acción mueve la reserva en la apertura siguiente.

Capas de coste (todas con el mismo modelo EUR):

| Capa | Final EUR | Frente al principal |
| --- | --- | --- |
| Bruta, sin comisiones (solo referencia) | 13.822,61 | +1.227,13 |
| **Principal: 0,1 % por orden** | **12.595,48** | - |
| Principal + medio diferencial Corwin-Schultz en acciones | 9.356,93 | -3.238,55 |
| Principal + 10 pb por lado en todas las órdenes | 11.721,33 | -874,15 |
| Principal + 25 pb | 10.352,29 | -2.243,19 |
| Principal + 50 pb | 8.202,19 | -4.393,29 |
| Principal + 100 pb | 5.584,96 | -7.010,52 |

Coste hipotético de liquidar al final: 12,67 USD en posiciones y 0,83 USD en reserva, más 0,25 % de conversión. El
liquidable queda 43,35 EUR por debajo del valor a mercado.

**Diferencial estimado.** Corwin-Schultz con máximos y mínimos de Yahoo de las 21 sesiones anteriores (sin datos de la
sesión): mitad del diferencial media 0,72 % por orden de acciones, mediana 0,63 %, p90 1,24 %; 7 órdenes sin estimación
(0). Es una estimación sobre datos diarios, no un coste observado: va como sensibilidad, no en el principal. No se aplica a
la reserva porque en CSPX.L e IB01.L da valores inverosímiles para ETF muy líquidos (p90 2,0 %), por la calidad de
máximos y mínimos de Londres en Yahoo; se guarda solo como diagnóstico.

## 6. Sensibilidades

| Código | Cambio sobre el principal | Final EUR | Liquidable EUR |
| --- | --- | --- | --- |
| D30 | dividendos cobrados a 30 días | 12.603,33 | 12.559,95 |
| D60 | dividendos cobrados a 60 días | 12.601,96 | 12.558,59 |
| X0 | conversión 0 % | 12.590,36 | 12.578,49 |
| X0.1 | conversión 0,1 % | 12.510,79 | 12.486,44 |
| X0.5 | conversión 0,5 % | 12.511,09 | 12.436,75 |
| R0 | retención 0 % | 12.635,60 | 12.592,13 |
| R30 | retención 30 % | 12.567,86 | 12.524,53 |
| S1 | sin las 545 señales con capitalización no verificable | 14.855,82 | 14.804,73 |
| S2 | sin las 10 señales con salto no verificable | 12.493,95 | 12.450,97 |
| S3 | sin ambas | 14.942,43 | 14.891,03 |
| S4 | acciones fraccionadas | 12.650,68 | 12.606,73 |
| S6 / S7 | salidas forzadas -30 % / -100 % | igual al principal | igual |

**Ruido de trayectoria.** Con acciones enteras, un cambio pequeño del capital inicial cambia qué señales encuentran
efectivo y cuántas acciones se compran. Por eso el 0 % de conversión termina por debajo del 0,25 % y el 0,1 % y el 0,5 %
dan casi lo mismo. El efecto directo de la conversión es lineal y pequeño (25 EUR por cada 0,25 % al inicio, más lo
mismo sobre el liquidable); el resto es ruido de unos ±90 EUR. Diferencias menores de unos 100 EUR entre escenarios no
se deben interpretar. Ningún escenario se ha elegido por su resultado: el principal es el que fijan D7, D8, D10 y las
condiciones de F2.5.

**A mercado frente a liquidable.** La diferencia va de 11,87 EUR (sin coste de conversión) a 89,89 EUR (con diferencial
estimado) y es 43,35 EUR en el principal: unos 12 EUR de salida y unos 31 EUR de conversión. El coste de salida final es
pequeño frente a las comisiones acumuladas.

## 7. Análisis separados (no sustituyen al principal)

| Código | Etiqueta | Operaciones | Final EUR |
| --- | --- | --- | --- |
| A1 | Stonks Reconstruido con analistas (análisis separado) | 631 | 18.489,17 |
| O1 | Stonks Sensibilidad: señales de Stonks Original con identidad verificada, motor corregido y modelo EUR | 555 | 20.177,01 |

## 8. Reconciliación

Para cada uno de los 26 escenarios:

- **USD** (de F2.4): el diario de efectivo explica el efectivo de cada sesión al céntimo; patrimonio = efectivo +
  posiciones + reserva + dividendos pendientes; posiciones = revaloración independiente; los movimientos de cada
  operación = su resultado; nunca hay efectivo negativo. 0 diferencias en todos.
- **EUR**: componentes en EUR = patrimonio en EUR en las 1.254 sesiones; aportación convertida + suma de resultados
  diarios en USD pasados al tipo anterior + suma de efectos del tipo = patrimonio en EUR en cada sesión (al céntimo).
  El efecto del tipo calculado se compara con el teórico E_usd x (1/t - 1/t_anterior): desviación máxima 0,027 EUR en el
  principal (0,034 en el peor escenario), dentro de la cota de redondeo de 0,045 EUR. 0 diferencias en todos.

Ficheros por escenario guardado: `libro_diario_usd.csv`, `libro_diario_eur.csv`, `diario_efectivo_usd.csv.gz` (cada
compra, venta, comisión, dividendo, retención y efectivo por fracción con su referencia), `conversiones.csv`,
`operaciones.csv` y `senales_no_ejecutadas.csv`.

## 9. Preparación de F2.6

`fase2/f25/esquema_comparacion_F26.json` fija, antes de ver resultados:

| Id | Comparador | Definición |
| --- | --- | --- |
| C1 | Stonks Reconstruido principal | E4 sin cambios |
| C2 | Solo reserva | `simular` sin señales con la configuración de E4: mismo filtro, órdenes netas y costes |
| C3 | SPY comprar y mantener | compra en la primera apertura, dividendos netos a 45 días reinvertidos |
| C4 | BIL comprar y mantener | igual que C3 |
| C5 | UCITS para un inversor europeo | SXR8.DE (S&P 500 UCITS, acumulación, en EUR en Xetra) con los 10.000 EUR, sin conversión, 0,1 % por orden |
| C6 | Mismas señales con SPY/BIL | E3 frente a E2, para separar el efecto UCITS |

**Comparación fundamental: C1 menos C2**, diferencia diaria de patrimonio en EUR, su acumulado y su distribución, con
bootstrap por bloques de 21 y 63 sesiones. Misma reserva, filtro, órdenes y costes: la diferencia solo se debe a las
señales. `motor/comparadores.py` tiene comprar y mantener con tests; no se ha ejecutado sobre datos reales.

## 10. Supuestos y limitaciones

- Coste de conversión, retención y fecha de cobro de dividendos son supuestos declarados con sensibilidad.
- La comisión del 0,1 % sin mínimo por orden es la decisión aprobada; un bróker con mínimo fijo por orden cambiaría el
  coste de las órdenes pequeñas de reserva.
- El diferencial y el deslizamiento no se observan: van solo en capas de sensibilidad.
- Los precios de CSPX.L e IB01.L ya llevan descontado el coste anual de los ETF; no se resta otra vez.
- La reserva UCITS acumula y no paga dividendos; no se modela impuesto sobre plusvalías (fuera del alcance de F2.5).
- Sin rendimiento del efectivo no invertido ni del saldo en USD.

## 11. Hallazgos nuevos

F2-35 a F2-41 en `AUDIT_FINDINGS.md`: resultado del principal en EUR, órdenes y comisiones, costes no observados, ruido
de trayectoria, tipo de cambio, reserva UCITS y supuestos de dividendos, y análisis separados.

## 12. Ficheros, tests y reproducibilidad

- Código: `motor/divisa.py` (nuevo), `motor/comparadores.py` (nuevo), `motor/cartera.py` (reserva configurable,
  retención, deslizamiento, diferencial, coste de liquidación, comisiones "ninguna"), `scripts/fase2/f25_eur.py`,
  `scripts/fase2/f25_manifiesto.py`, `tests/test_f25.py`.
- Las salidas de F2.1 a F2.4 son idénticas con el motor nuevo; solo cambian los hashes de código en sus manifiestos.
- Salidas públicas: `fase2/f25/` (sin precios ni número de acciones), manifiesto `fase2/f25/MANIFEST_F25.csv`.
- Datos privados: `privado_20261213.tar` en la carpeta privada del proyecto (operaciones con precio y acciones), con su
  hash.
- Regenerar: `python3 -I auditoria/scripts/fase2/f25_eur.py <privado F2.2> <carpeta nueva>` y
  `python3 -I auditoria/scripts/fase2/f25_manifiesto.py`. Dos ejecuciones con semillas de hash distintas dan salidas
  públicas y privadas idénticas byte a byte.

## 13. Para tu decisión antes de F2.6

1. Confirmar el 0,25 % de conversión como supuesto principal (sensibilidades 0 / 0,1 / 0,5 %).
2. Confirmar la retención del 15 % como principal.
3. Confirmar que el diferencial Corwin-Schultz se queda como capa de sensibilidad solo en acciones y que F2.6 informe
   el punto de equilibrio de coste por orden.
4. Aceptar que diferencias de menos de unos 100 EUR entre escenarios son ruido de trayectoria.
5. Aprobar el esquema de comparadores de §9, con C1 menos C2 como comparación fundamental.
