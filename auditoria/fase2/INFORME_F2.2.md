# F2.2 — Identidad histórica y universo: informe de cierre

Fecha: 12/12/2026. Rama `auditoria`. Fase solo de datos e identidad: sin motor de señales ni de cartera, sin
backtest, sin optimización y sin abrir el periodo sellado (octubre de 2017 a septiembre de 2021).

## 1. Resultado

- **Identidad por CIK.** Tabla histórica de 12.486 periodos emisor-símbolo construida con lo que cada emisor declaró
  en sus Form 3/4/5 en su fecha (1,85 millones de formularios). El ticker actual solo se usa para saber qué símbolo
  tiene hoy cada CIK.
- **Las 2.098 fichas sin precios utilizables:** 734 recuperadas con precio e identidad verificados, 1.099 siguen sin
  precio y el resto queda clasificado (193 series truncadas o con símbolo anterior no enlazado, 67 salidas a bolsa con
  evidencia SEC, 5 con precio sin identidad verificable). Ninguna ficha se elimina.
- **Clases inciertas:** 1.218 líneas resueltas con identidad y precio y 2.074 siguen inciertas. De las 6 operaciones
  de E0001 pendientes por clase, 5 vuelven a pasar; GLIBK sigue incierta.
- **F2-11 cuantificado:** 1.848 formularios y 3.129 líneas P solo en derivados. Ninguna versión cambia por regla; como
  sensibilidad, 11 fichas nuevas como máximo.
- **Hallazgo nuevo importante (F2-13):** 122 fichas que el original daba por válidas no tienen una serie verificable
  del emisor, y 10 operaciones de E0001 tienen identidad dudosa.
- **Etiquetas:** todo lo de este bloque es Stonks Reconstruido (datos e identidad). La versión v3 con clases resueltas
  es Stonks Reconstruido; la cota de derivados es Stonks Sensibilidad.

## 2. Datos nuevos y dónde están

| Dato | Origen | Dónde |
| --- | --- | --- |
| Formularios solo con derivados (S0004) | zips Form 345 de la SEC, 2021q3-2026q3, workflow de la SEC | `datos_fase1/S0004/` (público) |
| Eventos corporativos (S0005) | `data.sec.gov/submissions` de 5.869 CIK, eventos desde 2015 | `datos_fase1/S0005/` (público) |
| EUR/USD del BCE (X0001) | API SDMX y fichero histórico del BCE, workflow externo sin secretos | `datos_externos/X0001/` (público) |
| Precios de Yahoo | endpoint chart v8, 8.563 símbolos, más un reintento de 265 | carpeta privada del proyecto (`auditoria/f22/*.tar`), hashes en el repo |

Los datos de Fase 0, Fase 1 y F2.1 no se han tocado (hashes de `backtest/out` verificados). Cada descarga queda en una
carpeta nueva y nunca se sobrescribe. Las ramas originales y la producción siguen intactas.

## 3. Identidad histórica CIK-ticker (punto 2)

| Elemento | Resultado |
| --- | --- |
| Pares CIK-símbolo declarados | 13.599 (12.486 confirmados con 3 o más formularios o por ser el ticker actual; 1.113 declaraciones aisladas) |
| Tabla histórica | 12.486 periodos con nombre legal del periodo, clase por símbolo, bolsa actual (6.048 periodos), vigencia desde y hasta con su fuente, estado y símbolo siguiente |
| Cambios de ticker | 1.488 (por ejemplo CECE -> CECO, RWC -> BKTI, ACET -> ACETQ en quiebra) |
| Cambios de nombre | 5.528 (nombres anteriores de EDGAR con fechas) |
| Eventos corporativos | 141.256: 41.957 ofertas registradas (S-1, F-1, 424B), 38.215 documentos de fusión, 9.741 8-K de adquisición completada, 8.792 ofertas públicas, 8.110 avisos de exclusión, 5.655 registros 8-A, 4.208 Form 25, 1.771 Form 15, 694 exclusiones, 478 quiebras, 234 sucesiones |
| Símbolos reutilizados | 404 en dos o más CIK (111 con periodos solapados, en su mayoría errores de declaración o letras de clase) |

Ejemplos verificados por los tests:

- **TCBI:** Texas Capital cambió a TXCP y se fue a la bolsa de Texas; Yahoo sirve hoy bajo TCBI 11 días y la historia
  completa (desde 2003) bajo TXCP. Las 74 fichas de TCBI se recuperan con TXCP.
- **DOC:** Physicians Realty (CIK 1574540) hasta marzo de 2024 y después Healthpeak (CIK 765880).

Limitaciones:

- El símbolo de cada periodo se conoce desde 2017q3 y solo mientras el emisor presenta Form 3/4/5.
- La bolsa histórica no existe en fuentes gratuitas: hay bolsa actual (SEC y Yahoo) y eventos de cambio (8-A, Form 25).
- La relación de canje de una fusión no está en datos estructurados (F2-19).

## 4. Series de precios congeladas (puntos 4 y 5)

- **5.933 series con datos** de 8.563 símbolos pedidos (todos los símbolos declarados por los emisores con compras en
  la ventana, sus tickers actuales y las referencias SPY, IWM, BIL, SHY, CSPX.L, SXR8.DE e IB01.L).
- **Precio nominal frente a ajustado.** Yahoo sirve los precios ajustados por splits posteriores. El nominal se
  reconstruye multiplicando por los splits con fecha posterior. Se guardan por separado el OHLC y el volumen
  nominales, el cierre ajustado por splits y el ajustado por splits y dividendos.
- **Splits:** 6.468, de los que 6.292 se verifican con el salto del precio nominal, 131 no se verifican y 45 no tienen
  datos alrededor. Hay 6.449 saltos de más de x2,5 sin split registrado desde 2017; se marcan, no se corrigen.
- **Dividendos:** 213.705 registros con fecha ex y dividendo nominal. Yahoo no da la fecha de pago: cuando haga
  falta (D10) se marcará como ausente.
- **Continuidad:** 193 series terminan antes del fin de la descarga, 49 tienen huecos de más de 7 días, y la primera y
  última fecha de cada serie están en `metadatos_series.csv.gz`.
- **Truncamiento de Yahoo (F2-15):** 265 respuestas empiezan mucho después de la primera negociación que declara el
  propio Yahoo; el reintento solo mejoró una. Una serie truncada nunca se interpreta como salida a bolsa: esta solo se
  acepta con evidencia de la SEC.
- **Identidad de cada serie:** el precio de cada compra del Form 4 se compara con el cierre nominal del día. Una serie
  es del emisor si el 80 % de las compras cae en el rango del día o a menos del 25 %.

## 5. Recuperación de las 2.098 fichas y supervivencia (punto 6)

| Categoría anterior | Recuperadas | Truncadas o símbolo no enlazado | Salida a bolsa | Sin precio | Sin identidad verificable |
| --- | ---: | ---: | ---: | ---: | ---: |
| Yahoo no devolvió precios (1.697) | 563 | 23 | 23 | 1.084 | 4 |
| Serie truncada de F2.0 (401) | 171 | 170 | 44 | 15 | 1 |
| Total (2.098) | 734 | 193 | 67 | 1.099 | 5 |

Las 1.099 sin precio: 836 tienen documentación de fusión u oferta en EDGAR, 191 quiebra, 65 una baja sin causa
estructurada y 7 ningún evento. Entre los emisores desaparecidos o con baja (1.337), 779 tienen precio verificado en
todas sus fichas hasta su desaparición, 513 siguen sin datos y 38 tienen identidad o serie dudosa.

Supervivencia por año en v3 (fichas sin precio verificado): 28,7 % en 2021, 23,0 % en 2022, 17,4 % en 2023, 9,9 % en
2024, 5,9 % en 2025 y 5,8 % en 2026. El sesgo se concentra al principio del periodo. Los escenarios B y C de las
condiciones adicionales se construirán sobre estas categorías en F2.3, como sensibilidades.

## 6. Clases inciertas (punto 3)

Para cada línea con clase incierta se compara el precio del Form 4 con el cierre nominal de cada clase cotizada del
emisor en esa fecha. Solo se resuelve cuando una única clase es coherente, o cuando varias lo son y la letra del título
coincide con la del símbolo. Lo demás sigue incierto.

- 3.292 líneas evaluadas: 876 resueltas como clase cotizada, 342 como otra clase cotizada y 2.074 siguen inciertas.
- **Stonks Reconstruido v3 con clases resueltas:** 12.233 fichas, frente a 12.132 en F2.1 (entran 101, no sale ninguna).

| Operación de E0001 | F2.1 | F2.2 | Motivo |
| --- | --- | --- | --- |
| EVER 08/11/2021 | incierta | pasa | solo EVER cotiza y el precio es coherente |
| EVER 08/12/2021 | incierta | pasa | ídem (4 líneas) |
| TDUP 06/09/2024 | incierta | pasa | solo TDUP es coherente |
| STEP 26/02/2026 | incierta | pasa | solo STEP es coherente |
| STEP 12/06/2026 | incierta | pasa | ídem |
| GLIBK 05/06/2026 | incierta | sigue incierta | GLIBA y GLIBK cotizan a precios casi iguales y "Series C" no decide |
| STRZ 20/08/2025 y 20/11/2025 | ordinaria sin letra | pasan | solo STRZ es coherente (no estaban entre las seis) |

## 7. Formularios solo con derivados (punto 1, F2-11)

| Medida | Valor |
| --- | --- |
| Formularios omitidos en S0001 | 1.848 (1.780 Form 4, 57 4/A, 11 Form 5); ninguno estaba en S0001 |
| Líneas P | 3.129 (2.991 en mails del periodo) |
| Emisores, símbolos y declarantes | 544 CIK, 557 símbolos, 1.428 declarantes |
| Instrumentos | warrants 1.530, preferentes 450, deuda 359, título no reconocido 289, compensación 172, acción ordinaria 137, ADS 103, unidades 43, participaciones 34, restringidas 12 |
| Efecto en v1-v4 | ninguno por regla: el original y las versiones reconstruidas solo leen no derivados |
| Cota superior (título de acción, cargo que califica) | 30 fichas nuevas |
| Con precio coherente con la clase cotizada | 45 líneas, 11 fichas nuevas en v1 y en v3, 2 fichas de v3 con más importe |

## 8. EUR/USD del BCE (punto 8)

7.156 tipos diarios del 04/01/1999 al 11/12/2026, de la API SDMX y del fichero histórico; coinciden en todos los días.
Cada fila tiene fecha de referencia y fecha de publicación. La publicación sigue la regla del BCE (16:00 CET) porque la
API no da la hora real de cada dato, y así se indica en la tabla. No se ha ejecutado ningún modelo en euros.

## 9. Tests, determinismo y manifiestos

- 80 tests pasan, 16 nuevos en F2.2: identidad, tipos de evento, nominal frente a ajustado, splits, coherencia de
  precios, continuidad, ninguna ficha eliminada, TCBI y DOC, clases no forzadas, tareas nuevas y workflow externo.
- Dos ejecuciones con semilla de hash distinta dan salidas idénticas, públicas y privadas.
- `fase2/f22/MANIFEST_F22.csv`: hashes de entradas, código y salidas públicas. `fase2/f22/precios/MANIFEST_PRECIOS_F22.csv`:
  hash de cada respuesta cruda de Yahoo y de cada serie privada. Los tres tar privados tienen su propio fichero de hashes.

## 10. Entregables

| Pedido | Fichero |
| --- | --- |
| 1. Tabla histórica CIK-ticker | `fase2/f22/identidad/identidad_historica_cik_ticker.csv.gz`, `simbolos_declarados_por_cik.csv.gz` |
| 2. Identidad y reutilización de símbolos | `identidad/reutilizacion_simbolos.csv.gz`, `cambios_de_ticker.csv.gz`, `cambios_de_nombre.csv.gz`, `identidad_por_ficha.csv.gz`, `precios/identidad_series.csv.gz` |
| 3. Resolución de clases inciertas | `precios/clases_resueltas.csv.gz`, `clases/fichas_v3_clases_resueltas.csv.gz` |
| 4. Series congeladas y manifiesto | carpeta privada `auditoria/f22/` (tres tar), `precios/metadatos_series.csv.gz`, `precios/MANIFEST_PRECIOS_F22.csv` |
| 5. Splits y dividendos | `precios/registro_splits.csv.gz`, `precios/dividendos_por_simbolo.csv.gz`, `precios/saltos_sin_split.csv.gz`; importes de dividendos en la carpeta privada |
| 6. Delistings y eventos corporativos | `identidad/eventos_corporativos.csv.gz`, `precios/fin_de_series_y_eventos.csv.gz` |
| 7. Recuperación de las 2.098 fichas | `supervivencia/recuperacion_2098.csv.gz`, `resumen_recuperacion_2098.csv` |
| 8. Sesgo de supervivencia | `supervivencia/supervivencia_por_anio.csv`, `empresas_desaparecidas.csv.gz`, `precios/fichas_estado_precios.csv.gz` |
| 9. Seis operaciones de E0001 por clase | `clases/reconciliacion_E0001_clases.csv` |
| 10. Cuantificación de F2-11 | `derivados/` |
| 11. Tests | `tests/test_f22.py`, `tests/test_f22_tareas.py` |
| 12. Informe de cierre | este documento; hallazgos F2-12 a F2-20 en `AUDIT_FINDINGS.md` |

## 11. Problemas pendientes y limitaciones

- 1.099 de las 2.098 fichas siguen sin precio en fuentes gratuitas. No se inventa precio: en F2.3 entran en las
  sensibilidades de supervivencia con su punto de equilibrio.
- 2.074 líneas de clase siguen inciertas (GLIBK entre ellas): quedan fuera de v3 y dentro de la sensibilidad.
- 122 fichas válidas en el original y 10 operaciones de E0001 tienen la identidad de la serie dudosa (F2-13). Hay que
  decidir en F2.3 cómo tratarlas (propuesta: excluirlas de la versión principal y medirlas aparte).
- Yahoo trunca series de forma reproducible (F2-15) y no da fechas de pago de dividendos.
- La relación de canje de fusiones no es verificable con datos gratuitos (F2-19).
- Los saltos de precio sin split registrado (F2-18) pueden ser contrasplits que faltan; se revisarán donde afecten a
  operaciones.

## 12. ¿Puede empezar F2.3?

Sí, a juicio de esta auditoría: el universo tiene identidad por CIK, cada ficha tiene un estado de precios explicado y
los datos están congelados y verificados. Quedan dos decisiones para F2.3: el tratamiento de las fichas con identidad
dudosa y si la versión principal pasa a ser v3 con clases resueltas. No se empieza sin aprobación.
