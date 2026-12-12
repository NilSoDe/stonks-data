# Diccionario de datos (Fase 0)

## Entradas del backtest original (`backtest/out/`, congeladas)

### candidatas.json (11.941 fichas)
Una ficha por ticker y día de mail reconstruido.

| Campo | Significado |
| --- | --- |
| `ticker`, `company` | Ticker y nombre según el Form 4 (no es el ticker point-in-time verificado). |
| `mail_date` | Día del mail simulado. Usa filings con `FILING_DATE` del día hábil anterior. |
| `window_end` | Último día de filings incluido. |
| `insiders[]` | Compras: `name`, `title`, `value` (USD según el Form 4), `price`, `trade_date`, `filing_date`, `delta_own`, `sec_link` (accession), `tipo` (Persona o Fondo), `ceo_cfo`, `form4`, `pattern`. |
| `total_value` | Suma de `value` de la ficha. |
| `cluster_30d` | Número de compras del mismo emisor en 30 días. |
| `pattern` | Oportunista o Rutinario. |

### meta.json (2.187 tickers)
`sharesOutstanding`, `floatShares`, `impliedSharesOutstanding`, `shortPercentOfFloat`, `quoteType`: valores de Yahoo del
11/12/2026, no históricos. `shares_hist`: fecha a acciones en circulación (Yahoo `get_shares_full`). `targets`: lista
`[fecha, casa, objetivo]` en precio nominal de su fecha. `targetMeanPrice_hoy`: objetivo medio actual.

### prices.pkl (3.277 claves, 622 vacías)
Diccionario ticker a DataFrame diario. Columnas: `Open`, `High`, `Low`, `Close` (ajustado por splits), `Adj Close`
(ajustado por splits y dividendos), `Volume`, `Dividends`, `Stock Splits` (y `Capital Gains` en 14 fondos). Claves
añadidas a mano: `BIL`, `SHY`, `IWM`, `SPY_LARGO` (SPY desde 2020-01-02).

### puntuadas.json
Las fichas de `candidatas.json` más lo que añade `simulate.score_all`: `status` (ok, sin precios, descartada: motivo),
`price` (cierre del día anterior al mail), `market_cap_num` (acciones de `shares_hist` por precio ajustado),
`float_pct` (float actual / acciones actuales), `dollar_volume`, `chase_pct`, `importe_nd`, `from_high` (% respecto al
máximo de 252 sesiones), `upside` (% hasta el objetivo medio de 365 días), `zona_rebote`, `score`, `stars`, `flags`,
`tipo`, `ya_salio`, `short_float_pct` (siempre vacío).

### afinado.json y afinado_elegidas.json
Rejilla de 720 configuraciones de `afinar.py` y configuraciones elegidas. Ojo: sus `final` están normalizados por el
patrimonio del primer día, no por 10.000 (ver `fase0/DISCREPANCIA_20495_vs_20474.md`).

## Salidas de la Fase 0

### runs/<ID>/curva_diaria.csv
`fecha`; `patrimonio_usd` (al cierre); `efectivo_usd` (incluye el efectivo aparcado en SPY o BIL); `posiciones_usd`;
`n_posiciones`; `filtro_iwm_verde` (IWM > SMA200 ese día); `compras_permitidas` (según el filtro del día anterior);
`efectivo_aparcado_en` (SPY o BIL, según el filtro del día anterior; vacío el primer día).

### runs/<ID>/operaciones.csv
Una fila por compra: `ticker`, `empresa`, `mail`, `entrada`, `precio_entrada_ajustado` (Open × Adj Close / Close),
`importe` (USD antes de comisión), `estrellas`, `from_high`, `upside`, `importe_nd`, `cap_calculada`,
`float_pct_actual`, `salida` (vacía si sigue abierta al final), `sesiones`, `rel_salida` (cierre ajustado / entrada),
`valor_salida` (tras comisión; sin comisión de venta si está abierta), `pnl`, `ret`, `abierta`.

### runs/<ID>/metricas.json
Métricas, comprobaciones y entorno. `final_declarado_por_stats` reproduce el cálculo original; `final_real_usd` es el
patrimonio real del último día. `sharpe_rf0_diario` usa tipo sin riesgo cero y es provisional hasta la Fase 6.

### runs/<ID>/manifiesto_entradas.csv y manifiestos de la Fase 0
`ruta`, `bytes`, `sha256` de cada fichero. `fase0/manifest_entradas.csv` añade fecha de modificación, último commit y
origen de cada entrada original.

### EXPERIMENT_LOG.csv
`id`, `utc`, `commit_auditoria`, `arbol_sucio`, `commit_codigo_evaluado`, `script`, `script_sha256`, `hash_datos`
(SHA-256 de las líneas `sha256  ruta` ordenadas del manifiesto de entradas), `manifiesto_datos`, `parametros`,
`universo`, `periodo`, `benchmark`, `costes`, `metricas`, `ruta_resultados`, `estado`, `notas`.

## Datasets reconstruidos en la Fase 1 (`auditoria/datos_fase1/S####/`)

Cada carpeta es la salida de una solicitud del workflow `auditoria.yml` y no se modifica después. Todos los CSV van en
gzip determinista (sin nombre ni fecha en la cabecera) y conservan el texto tal cual lo publica la SEC.

### S0001 — Form 3/4/5 (`form345/<trimestre>/`)

- `SUBMISSION`, `REPORTINGOWNER`, `NONDERIV_TRANS`, `NONDERIV_HOLDING`, `DERIV_TRANS`, `DERIV_HOLDING`, `FOOTNOTES`,
  `OWNER_SIGNATURE` (`.csv.gz`): **todas las columnas y todas las filas** de cada formulario que tiene al menos una línea
  `NONDERIV_TRANS` con `TRANS_CODE = P`. Una fila por línea, declarante, nota o firma: no se agrega nada. Las líneas no P
  de esos formularios también se guardan, para poder ver mezclas de compras con otras operaciones.
- Lectura: con `csv.QUOTE_NONE`, de modo que el texto queda literal. Los campos que la SEC publica entre comillas
  porque llevan comas (por ejemplo `"Common Stock, par value $0.001 per share"`) conservan esas comillas; quien los use
  debe quitarlas. Ninguna fila quedó mal formada con este lector.
- `indice_formularios.csv.gz`: **todos** los formularios del zip (también los que no tienen compras), con accession,
  fechas, tipo de documento, CIK, nombre y símbolo del emisor, `N_LINEAS_NONDERIV` y `N_LINEAS_P`.
- `indice_declarantes.csv.gz`: accession, CIK del declarante y relación, para todos los formularios del zip.
- `zip.json`: URL usada, intentos, bytes y SHA-256 del zip, columnas y recuentos por tabla y datos del lector.
- `resumen.json` (en la raíz de la solicitud): trimestres, trimestres que faltan, peticiones HTTP, inicio y fin.

### S0002 — EDGAR submissions (`edgar/`)

- `entidades.csv.gz`: una fila por CIK: nombre actual, tipo de entidad, SIC y su descripción, categoría de
  presentador, cierre fiscal, estado de constitución, tickers y bolsas actuales y organización.
- `nombres_anteriores.csv.gz`: CIK, nombre anterior y fechas desde y hasta.
- `presentaciones.csv.gz`: CIK, accession, formulario, `filingDate`, `reportDate`, `acceptanceDateTime` (hora exacta de
  aceptación en EDGAR), ley, número de expediente, items, tamaño, marcas XBRL e iXBRL y documento principal. Se guardan los Form 3/4/5 cuyas compras están en S0001, todos los formularios de baja (25,
  25-NSE, 15-12B/G, 15-15D, 15F y sus enmiendas) y los informes periódicos (10-K, 10-Q, 20-F, 40-F y enmiendas).
- `registro_descargas.csv.gz`: una fila por petición: URL, estado HTTP, bytes, SHA-256 del JSON recibido.
- `company_tickers.json` y `company_tickers_exchange.json`: tabla ticker-CIK actual de la SEC el día de la descarga.

### S0003 — XBRL companyfacts (`xbrl/`)

- `hechos.csv.gz`: una fila por hecho XBRL de `dei:EntityCommonStockSharesOutstanding`, `dei:EntityPublicFloat` y
  `us-gaap:CommonStockSharesOutstanding`: CIK, taxonomía, concepto, unidad, valor, inicio, **fin (fecha de
  referencia)**, año y periodo fiscal, formulario, **filed (fecha de presentación)**, accession y frame.
- `registro_descargas.csv.gz`: como en S0002.

## Análisis de la Fase 1 (`auditoria/fase1/`)

Derivados reproducibles con `auditoria/scripts/fase1/*.py` a partir de las carpetas anteriores y de la copia congelada
de `backtest/out` (solo lectura). Las columnas que acaban en `_estimada` o `_estimado` son cálculos de comparación, no
datos publicados.
