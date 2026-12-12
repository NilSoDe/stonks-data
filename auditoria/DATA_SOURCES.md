# Fuentes de datos

Presupuesto para datos externos: 0 EUR. Solo fuentes públicas y gratuitas. Sin proveedores de pago.

## Usadas por el backtest original (y congeladas en la Fase 0)

### 1. SEC: conjuntos trimestrales de Form 3/4/5 (Insider Transactions Data Sets)

- **Qué:** ficheros `SUBMISSION`, `REPORTINGOWNER`, `NONDERIV_TRANS` y `FOOTNOTES` de cada trimestre, 2017q3 a 2026q3.
- **Dónde:** `https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/<trimestre>_form345.zip`.
  Desde 2026q2 la SEC publica en `https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets/`.
- **Cómo:** `backtest/download_sec.sh` en GitHub Actions, con un User-Agent que incluye el contacto del secreto
  `SEC_CONTACT` (la SEC exige un contacto identificable). Luego `backtest/build_signals.py` genera `candidatas.json`.
- **Cuándo:** ejecución de Actions del 11/12/2026 (commit `05c94f8`, 21:30 UTC).
- **Límites:** solo traen `FILING_DATE`, sin hora de aceptación. Los zips no se guardaron: solo queda lo derivado.
- **Condiciones:** política de acceso justo de la SEC (máximo 10 peticiones por segundo y User-Agent con contacto).

### 2. Yahoo Finance mediante yfinance 1.8.0

- **Precios diarios** (`prices.pkl`): Open, High, Low, Close (ajustado por splits), Adj Close (ajustado por splits y
  dividendos), Volume, Dividends y Stock Splits. Rango 2020-09-01 a 2026-12-11. Descargados en este tipo de contenedor
  con un script auxiliar no versionado (congelado como `auxiliares/prices.py`). BIL, SHY, IWM y SPY_LARGO se añadieron
  después con comandos sueltos.
- **Metadatos** (`meta.json`): `sharesOutstanding`, `floatShares`, `impliedSharesOutstanding`, `shortPercentOfFloat`,
  `quoteType`, `shares_hist` (de `get_shares_full`), `targets` (de `upgrades_downgrades`: fecha, casa y objetivo) y
  `targetMeanPrice_hoy`. Descargados con `backtest/market.py` en GitHub Actions el 11/12/2026 (commit `6b58000`).
- **Límites:** Yahoo no es point-in-time. El float y las acciones en circulación son de hoy. El histórico de objetivos
  solo cubre las casas que Yahoo conserva. Faltan los valores deslistados (19,3 % de las candidatas sin precios). Los
  precios ajustados cambian cuando Yahoo revisa dividendos o splits.
- **Condiciones:** uso personal. Por eso la caché de precios no se sube al repositorio público y se guarda solo en los
  ficheros privados del proyecto.

## Usadas en la Fase 0

- **Copia congelada** (`/mnt/project-files/auditoria/congelado/`): copia byte a byte de lo anterior, con su manifiesto.
  Ver `fase0/COPIA_CONGELADA.md`.
- **Descarga nueva de Yahoo para E0002:** mismos tickers, rangos y parámetros que la caché original
  (`scripts/descargar_precios.py`). Fecha y detalle en `runs/E0002_descarga_nueva/` y en la copia de la descarga en
  `/mnt/project-files/auditoria/E0002/`.

## Usadas en la Fase 1 (descargadas por el workflow `auditoria.yml`)

Todas con el User-Agent `Stonks auditoria <contacto del secreto SEC_CONTACT>` (el contacto no se imprime), un máximo
de 6 peticiones por segundo (la SEC permite 10) y reintentos ante 403, 429 y 5xx. Cada respuesta queda registrada con
su estado HTTP, tamaño y SHA-256.

| Solicitud | Fuente | Qué se guardó | Ejecución |
| --- | --- | --- | --- |
| S0001 | `www.sec.gov/files/structureddata/.../<q>_form345.zip` (y la ruta nueva desde 2026q2) | 37 zips (2017q3 a 2026q3): índice de todos los formularios y detalle completo de los 147.155 con compras P | 12/12/2026 17:10 UTC, run 49002011009 |
| S0002 | `data.sec.gov/submissions/CIK##########.json` (+ páginas antiguas) y `www.sec.gov/files/company_tickers(_exchange).json` | Entidad, nombres anteriores, hora de aceptación, formularios de baja e informes periódicos de 5.842 emisores; tabla ticker-CIK actual | 12/12/2026 17:12 UTC, run 49002287798 |
| S0003 | `data.sec.gov/api/xbrl/companyfacts/CIK##########.json` | `dei:EntityCommonStockSharesOutstanding`, `dei:EntityPublicFloat` y `us-gaap:CommonStockSharesOutstanding` con fecha de referencia, de presentación y accession | 12/12/2026 17:32 UTC, run 49002314860 |
| S0004 | Los mismos zips Form 345 que S0001, 2021q3 a 2026q3 | Formularios cuyas compras P están solo en derivados (1.848), con todas sus tablas, y lista de formularios con P en derivados (F2.2, hallazgo F2-11) | 12/12/2026 21:21 UTC, run 49027781944 |
| S0005 | `data.sec.gov/submissions/CIK##########.json` (+ páginas antiguas) | Eventos desde 2015 de 5.869 CIK (emisores con compras y 27 dueños actuales de sus símbolos): fusiones, ofertas, 8-A, bajas, salidas a bolsa, 8-K 1.03/2.01/3.01/3.03/5.01/5.03 | 12/12/2026 21:42 UTC, run 49027845109 |

## Usadas en F2.2 fuera de la SEC

| Solicitud | Fuente | Qué se guardó | Ejecución |
| --- | --- | --- | --- |
| X0001 (workflow `auditoria_externos.yml`, sin secretos) | API SDMX del BCE (`EXR/D.USD.EUR.SP00.A`) y `eurofxref-hist.zip` | Tipo de referencia USD por EUR, 1999-01-04 a 2026-12-11 (7.156 días), en bruto y en tabla con fecha de referencia y fecha de publicación según la regla del BCE (16:00 CET; la API no da la hora real de cada dato). Las dos fuentes coinciden en todos los días | 12/12/2026 21:22 UTC, run 49027848769 |
| Descarga local privada | Yahoo Finance, endpoint chart v8 (`period1=0`, diario, dividendos, splits) | 8.563 símbolos (5.933 con serie) el 12/12/2026 21:24-21:50 UTC, y un reintento de 265 respuestas truncadas. Los precios NO están en el repositorio público: copia en la carpeta privada del proyecto y hashes en `fase2/f22/precios/MANIFEST_PRECIOS_F22.csv` | local, `scripts/fase2/f22_precios_descarga.py` |

Límites conocidos:

- `acceptanceDateTime` de EDGAR está en UTC (comprobado: los Form 4 se concentran a las 20-21 UTC, las 16-17 de Nueva
  York, y ninguno pasa de las 03:00 UTC).
- `companyfacts` solo contiene hechos sin dimensiones: en empresas con varias clases el dato por clase puede faltar.
- `EntityPublicFloat` es el valor en USD de las acciones en manos de no afiliados al cierre del segundo trimestre
  fiscal, publicado una vez al año en el 10-K. No es un número de acciones ni un dato diario.
- La tabla ticker-CIK es la de hoy: sirve para detectar tickers reutilizados, no da el histórico.

## Previstas para fases siguientes (no usadas todavía)

| Fuente | Para qué | Fase |
| --- | --- | --- |
| BCE, tipo de cambio de referencia EUR/USD | Conversión a EUR | 4 |
| FRED, letras del Tesoro a 3 meses (DTB3) | Tipo sin riesgo para Sharpe y Sortino | 6 |

El BCE y FRED no están en la red de esta sesión ni en la lista cerrada del workflow: añadirlos exigirá una tarea nueva
y tu autorización.
