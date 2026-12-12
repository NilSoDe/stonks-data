# F2.3 — Motor de señales: informe de cierre

Fecha: 13/12/2026. Rama `auditoria`. Bloque de construcción y validación del motor de señales (módulos 3 a 9). Sin
cartera, sin rentabilidades, sin backtest, sin optimización y sin abrir el periodo sellado (octubre de 2017 a
septiembre de 2021). Producción, ramas originales y resultados congelados intactos.

## 1. Resultado

- **El motor independiente reproduce el original.** Con las fichas v1, `prices.pkl` y `meta.json`, el modo original
  reproduce las 11.941 fichas de `puntuadas.json` campo a campo (estado, precio, liquidez, capitalización, float,
  persecución, distancia al máximo, potencial y zona): 1.532 señales, cero diferencias.
- **Stonks Reconstruido principal (v3 con clases, sin float, sin analistas, filtro de 3 cierres): 3.495 señales**, de
  las que 1.794 caen con el filtro IWM activado. Con analistas (análisis separado, D6): 1.766 señales.
- **Cada diferencia con el original está explicada** por un puente de 7 pasos. Coinciden 1.482 señales; 50 solo están
  en el original y 2.013 solo en el reconstruido, la mayoría (1.729) por quitar el filtro de analistas (D6).
- **Reconciliación de las 12.233 fichas de v3c:** 10.466 con identidad verificada, 263 dudosas, 1.231 sin precio, 203
  truncadas y 70 salidas a bolsa. De las 122 fichas de F2-13, 114 están en v3c y 8 no (verificado ficha a ficha).
- **E0001:** de las 546 operaciones con identidad verificada, 537 siguen siendo señal; las 10 dudosas quedan fuera
  del resultado principal sin clasificarse como ganadoras ni perdedoras; OGN queda en supervivencia.
- **Point-in-time:** ningún dato usado tiene fecha igual o posterior a la decisión (cierres, XBRL, objetivos de
  analistas, IWM y aceptación de los Form 4 en EDGAR). Hay un test que lo comprueba ficha a ficha.
- **Supervivencia (señales):** faltan 1.698 fichas sin evaluar. Escenario B: unas 219 señales ejecutables (12 % de las
  observadas); escenario C: 703 (39 %). En 2021 las ausentes del escenario C superan a las observadas.

Etiquetas: el modo original es **Stonks Original**; v3c con las reglas aprobadas es **Stonks Reconstruido**; los
escenarios B y C, la versión con float y las dudosas son **Stonks Sensibilidad**. La versión con analistas es un
análisis separado (D6).

## 2. Decisiones aplicadas

| Decisión | Aplicación |
| --- | --- |
| D1 de F2.3 (identidad dudosa) | Las 263 fichas con serie dudosa quedan `pendiente: INVALID_ISSUER_IDENTITY`, fuera del principal y dentro de Sensibilidad. Las 10 de E0001 no tienen señal ni rentabilidad. Sin precio, truncadas y con eventos conservan su estado. |
| D2 de F2.3 (versión principal) | v3 con clases resueltas (12.233 fichas), con la v3 de F2.1 como comparación. Reconciliación exacta antes de usarla (sección 3). |
| D1 de F2.0 | Filtro IWM con confirmación de 3 cierres en el principal; sin confirmación para reproducir el original. |
| D6 | La señal principal no usa analistas. La versión con analistas se calcula aparte con los objetivos de `meta.json`, que no son verificables point-in-time. |
| D9 | Sin filtro de float en el principal (desviación declarada); el float actual queda como sensibilidad. |
| Reglas sin dato | Como en el original, una capitalización o un volumen sin dato no descartan la ficha; se marcan con alerta. |

## 3. Reconciliación de las 12.233 fichas de v3c

| Grupo | Estado de F2.2 | v1 | v3 (F2.1) | v3c | Tratamiento en F2.3 |
| --- | --- | ---: | ---: | ---: | --- |
| Identidad verificada | Válida con el símbolo declarado | 9.557 | 9.651 | 9.742 | Entra en el motor |
| Identidad verificada | Recuperada con otro símbolo del mismo CIK | 724 | 723 | 723 | Entra con el símbolo del CIK |
| Identidad verificada | Hueco de cotización en la fecha del mail | 1 | 1 | 1 | Entra; sin precio en esa fecha |
| Salida a bolsa | Serie posterior al mail con evidencia SEC | 68 | 70 | 70 | `SHORT_HISTORY` (regla original) |
| Serie truncada | Emisor ya existía | 203 | 203 | 203 | `TRUNCATED_PRICE_SERIES`, supervivencia |
| Identidad dudosa | Precios incoherentes | 146 | 146 | 146 | Fuera del principal |
| Identidad dudosa | Solo coherente en banda amplia | 75 | 69 | 79 | Fuera del principal |
| Identidad dudosa | Serie de otro emisor | 33 | 33 | 33 | Fuera del principal |
| Identidad dudosa | Sin poder verificar | 35 | 5 | 5 | Fuera del principal |
| Sin precio | Fusión, adquisición u oferta | 836 | 969 | 969 | Supervivencia |
| Sin precio | Quiebra | 191 | 194 | 194 | Supervivencia |
| Sin precio | Baja sin causa estructurada | 65 | 61 | 61 | Supervivencia |
| Sin precio | Sin evento SEC | 7 | 7 | 7 | Supervivencia |
| **Total** | | **11.941** | **12.132** | **12.233** | |

**Las 122 fichas de F2-13:** 114 están en v3c (50 incoherentes, 39 banda amplia, 21 de otro emisor y 4 truncadas) y
8 no (7 por clase G y 1 por enmienda C, ya excluidas en F2.1). No se restaron automáticamente: las 110 dudosas que
están en v3c quedan pendientes por identidad y las 4 truncadas pasan a supervivencia. 11 de las 122 son operaciones de
E0001 (las 10 dudosas y OGN).

## 4. El motor

Código nuevo en `auditoria/motor/` (no importa nada de `backtest/` ni de `scripts/`):

| Módulo | Fichero | Qué hace |
| --- | --- | --- |
| 3-6 Formularios, normalización, deduplicación y fichas | `datos_sec.py`, `normalizacion.py`, `enmiendas.py`, `deduplicacion.py`, `original_v1.py` (F2.1) | Ahora guardan además el precio medio ponderado, el CIK, la última presentación y la última aceptación en EDGAR de cada ficha |
| 7 Filtros empresariales | `senales.py` | Historia, liquidez, capitalización, float, persecución y divisa local con las reglas y umbrales del original; un parámetro por cada cambio aprobado |
| 7 Precios | `precios.py` | Series de F2.2 (nominal y ajustada por splits) y la caché original para el modo original |
| 7 Acciones | `xbrl.py` | Acciones XBRL publicadas antes del mail (aceptación en EDGAR), máximo 400 días |
| 8 Filtro de mercado | `mercado.py` | IWM con y sin confirmación de 3 cierres, solo con cierres anteriores a la entrada |
| 9 Señales | `senales.py` | Zona por distancia al máximo (principal) y con analistas (análisis separado), estado de la señal en su día de entrada |

Cada ficha termina en un estado (ok, descartada, pendiente) con el primer motivo en el orden del original, todos los
motivos que fallan y sus alertas. Los códigos son los de F2.0, sección 4.4. Además, cada línea P de no derivados tiene
su estado de universo en `fichas/estado_universo_lineas_v3c.csv.gz` (277.897 líneas: 28.035 en fichas, 3.978
agrupadas como duplicadas o enmendadas y el resto fuera por motivo de universo: 10b5-1, cargo, SPAC o fondo, plazo,
importe, clase o datos).

## 5. Comparación ficha a ficha con el original

| Paso | Cambio | Fichas | ok | Señales | Entran | Salen |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| P1 | Stonks Original | 11.941 | 7.333 | 1.532 | | |
| P2 | Precios e identidad de F2.2 | 11.941 | 7.207 | 1.502 | 1 | 31 |
| P3 | Capitalización XBRL point-in-time | 11.941 | 7.170 | 1.498 | 1 | 5 |
| P4 | Persecución con precio nominal | 11.941 | 7.173 | 1.495 | 1 | 4 |
| P5 | Sin filtro de float (D9) | 11.941 | 8.649 | 1.690 | 195 | 0 |
| P6 | Fichas v3 con clases resueltas | 12.233 | 8.813 | 1.766 | 87 | 11 |
| P7 | Sin analistas (D6): Reconstruido principal | 12.233 | 8.813 | 3.495 | 1.729 | 0 |

Las 50 señales que solo tiene el original: 28 por identidad de serie no verificada, 3 por serie truncada, 10 por
deduplicación o clase (F2.1), 5 porque la capitalización con acciones XBRL baja de 50 M USD y 4 porque con el precio
nominal ya cotizaban más de un 30 % por encima del insider. Las 87 que entran en P6 son sobre todo compras de
consejeros que el original perdió al deduplicar (caso E, 83). Cada ficha tiene su explicación en
`senales/puente_por_ficha.csv.gz`.

## 6. Señales de Stonks Reconstruido

| Estado de las 12.233 fichas | Fichas |
| --- | ---: |
| ok | 8.813 |
| descartada: liquidez | 806 |
| descartada: capitalización < 50 M USD | 555 |
| descartada: historia corta (incluye 70 salidas a bolsa) | 289 |
| descartada: más de 30 % sobre el insider | 72 |
| pendiente: sin precio | 1.232 |
| pendiente: identidad dudosa | 263 |
| pendiente: serie truncada | 203 |

- De las 8.813 ok, 3.495 están a 40 % o más de su máximo de 252 sesiones (señal principal) y 5.318 no
  (`INSUFFICIENT_DRAWDOWN`). Con analistas quedan 1.766 (1.044 no llegan al 60 % de potencial y 685 no tienen objetivo).
- Filtro IWM: con 3 cierres cambia 12 veces en el periodo, frente a 35 sin confirmación. 1.701 señales principales
  caen con el filtro desactivado (873 en 2022). Todas las señales cotizan el día de entrada.
- Alertas: 1.271 fichas sin acciones XBRL utilizables (545 señales principales) y 50 con precio del Form 4 en divisa
  local (7 señales). Ninguna descarta la ficha, igual que en el original.

## 7. E0001

| Grupo | Operaciones | Tratamiento |
| --- | ---: | --- |
| Identidad verificada | 546 | 537 siguen siendo señal (517 ejecutables con 3 cierres y 20 con el filtro desactivado); 6 fichas no están en v3c (clase o enmienda); 2 bajan de 50 M USD con acciones XBRL; 1 supera el 30 % con precio nominal |
| Identidad dudosa | 10 | AFIB, MBX x2, EWTX, FIG, RZLV, IPX x2, BRCB, CNXU: fuera del resultado principal, sin clasificar como ganadoras ni perdedoras |
| Serie truncada | 1 | OGN: supervivencia |

Detalle por operación en `e0001/reconciliacion_E0001.csv` (sin rentabilidades).

## 8. Saltos sin split y eventos corporativos

- 123 señales principales tienen un salto sin split en las 252 sesiones de la distancia al máximo y 50 dependen de él
  (sin el máximo anterior al salto no serían señal). Comparando las acciones XBRL antes y después del salto, 40 son
  caídas reales y **ninguna es un split no registrado**. 10 no se pueden verificar: VERA (7 fichas de 2023, acciones
  x1,6 por una ampliación), FTCI, UPXI y MFP. Se mantienen en el principal y se marcan para una sensibilidad en F2.6.
- En E0001, 9 dependen de caídas reales y 1 de un salto no verificable (VERA).
- Durante la tenencia teórica de 21 sesiones, 101 señales principales tienen un evento corporativo de su CIK (fusión,
  oferta, exclusión, quiebra) y 4 un salto sin split. Ninguna serie termina antes de la salida. Esto se usará en las
  salidas forzadas de F2.4; no se ha inventado ningún precio de salida ni relación de canje.

## 9. Supervivencia: escenarios B y C a nivel de señal

| Categoría ausente | Fichas | B: señales esperadas con filtro activado | C: señales con filtro activado |
| --- | ---: | ---: | ---: |
| Sin precio: fusión, adquisición u oferta | 969 | 105,9 | 344 |
| Sin precio: quiebra | 194 | 18,4 | 57 |
| Sin precio: baja sin causa | 61 | 8,5 | 27 |
| Sin precio: sin evento SEC (incluye la del hueco) | 8 | 2,4 | 7 |
| Serie truncada | 203 | 24,4 | 80 |
| Identidad dudosa | 263 | 59,1 | 188 |
| **Total** | **1.698** | **218,7** | **703** |

| Año | Observadas (filtro activado) | B | C | C / observadas |
| --- | ---: | ---: | ---: | ---: |
| 2021 (oct-dic) | 91 | 41,0 | 130 | 1,43 |
| 2022 | 56 | 15,8 | 39 | 0,70 |
| 2023 | 236 | 56,9 | 176 | 0,75 |
| 2024 | 427 | 44,9 | 177 | 0,41 |
| 2025 | 378 | 22,2 | 66 | 0,17 |
| 2026 | 606 | 37,9 | 115 | 0,19 |

En B cada ficha ausente es señal con la probabilidad observada en las fichas evaluadas de su año y su cuartil de
importe comprado (cortes en 171.840, 320.250 y 993.010 USD, fijados con todas las fichas, no con resultados). En C todas
son señal. El filtro IWM se aplica en su día de entrada porque no necesita precios del valor.

**Lectura que he hecho de tu condición 2:** F2.3 cuantifica el impacto en número de señales. La rentabilidad que se
asigna a las ausentes (percentil 25 en B; −25 %, −50 % y −100 % en C) y el punto de equilibrio frente al comparador
necesitan el motor de cartera, así que se calculan en F2.6 sobre estas mismas fichas. No he calculado ninguna
rentabilidad en este bloque.

## 10. Correcciones de datos de F2.2

- `fase2/f22/clases/fichas_v3_clases_resueltas.csv.gz` se escribía sin comillas y dejaba mal formadas las filas con
  comas (por ejemplo VIACA,VIAC). Corregido el script y regenerado el fichero; los recuentos no cambian.
- El factor de splits posteriores de las series privadas está redondeado a 6 decimales y vale 0 en fechas antiguas de
  62 series con contrasplits acumulados. El motor no divide por él: usa el cierre ajustado guardado con precisión
  completa y las razones exactas del registro de splits. Los datos congelados no se han reescrito.
- Volumen sin dato: la media de 63 sesiones ignora los días sin volumen, como la media de pandas del original. Una
  ficha no tiene ningún volumen y queda con alerta.
- Al cambiar el código del motor se regeneraron F2.1 (salidas idénticas, solo cambia su manifiesto) y el manifiesto
  de F2.2.

## 11. Tests, determinismo, manifiestos y datos privados

- 97 tests pasan, 17 nuevos en F2.3: historia corta e identidad, solo datos anteriores al mail, persecución nominal
  tras un split, divisa local y capitalización XBRL, sin float en el principal, objetivos ajustados por split, filtro
  IWM sin mirar el día, XBRL point-in-time (aceptación, clases, antigüedad), modo original contra `puntuadas.json`,
  point-in-time de todas las señales, identidad no verificada fuera del principal, las 122, el puente, salidas
  públicas sin métricas de precio, supervivencia y manifiesto.
- Dos ejecuciones con semilla de hash distinta dan salidas idénticas, públicas y privadas.
- `fase2/f23/MANIFEST_F23.csv`: hashes de entradas, código y salidas públicas.
- Las métricas derivadas de los precios de Yahoo (capitalización, liquidez, persecución, distancia al máximo y
  potencial) están en la carpeta privada del proyecto (`auditoria/f23/privado_20261213.tar`, con su hash), no en el
  repositorio público.

## 12. Entregables

| Entregable | Fichero (bajo `auditoria/fase2/f23/`) |
| --- | --- |
| Reconciliación de v3c y las 122 | `reconciliacion/` |
| Fichas de entrada del motor (v1 y v3c) y estado de universo por línea | `fichas/` |
| Señales con trazabilidad, puente y resumen | `senales/` |
| Saltos y eventos por señal y por operación de E0001 | `eventos/` |
| Reconciliación de E0001 | `e0001/` |
| Escenarios B y C a nivel de señal | `supervivencia/` |
| Código | `auditoria/motor/` y `auditoria/scripts/fase2/f23_*.py` |
| Tests | `auditoria/tests/test_f23.py` |
| Hallazgos | F2-21 a F2-27 en `AUDIT_FINDINGS.md` |

## 13. Limitaciones y pendientes

- 1.698 fichas siguen sin evaluar por falta de datos o identidad; entran en las sensibilidades B y C.
- Los objetivos de analistas no son point-in-time verificables (descargados en 2026 con fechas antiguas) y solo
  existen para los símbolos que el original consultó; por eso la versión con analistas es un análisis aparte.
- La capitalización usa todas las clases de la portada XBRL con el precio de la clase cotizada cuando hay varias; 1.271
  fichas no tienen acciones XBRL utilizables.
- La hora de publicación de los objetivos de analistas no se conoce; solo se usan los de días anteriores al mail.
- Rentabilidades, salidas forzadas, dividendos y comisiones son de F2.4 y F2.5.

## 14. ¿Puede empezar F2.4?

Sí, a juicio de esta auditoría: el motor reproduce el original sin diferencias, cada diferencia con el reconstruido
está explicada y no hay datos posteriores a la decisión. Antes conviene que confirmes tres puntos:

1. **Señal principal sin analistas (D6).** Con D6 aplicado al pie de la letra, la estrategia principal tiene 3.495
   señales, el doble que la afinada con analistas (1.766). Propuesta: mantenerlo así y llevar la versión con
   analistas como análisis separado en F2.4 a F2.6, como dice D6.
2. **Capitalización sin dato XBRL (545 señales).** Propuesta: no descartarlas, como el original, y medir en F2.6 la
   sensibilidad que las excluye.
3. **Las 10 señales que dependen de un salto no verificable.** Propuesta: mantenerlas en el principal y medir en F2.6
   la sensibilidad sin ellas.

No empiezo F2.4 sin tu aprobación.
