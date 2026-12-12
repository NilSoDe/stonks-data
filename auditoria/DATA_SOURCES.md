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

## Previstas para fases siguientes (no usadas todavía)

| Fuente | Para qué | Fase |
| --- | --- | --- |
| EDGAR submissions (`data.sec.gov/submissions/CIK##########.json`) | Hora de aceptación, tickers históricos, nombres anteriores, Form 25 | 1 y 2 |
| XBRL companyfacts (`data.sec.gov/api/xbrl/companyfacts/`) | `dei:EntityCommonStockSharesOutstanding` y `dei:EntityPublicFloat` con fecha de referencia y de publicación | 1 |
| BCE, tipo de cambio de referencia EUR/USD | Conversión a EUR | 4 |
| FRED, letras del Tesoro a 3 meses (DTB3) | Tipo sin riesgo para Sharpe y Sortino | 6 |

`data.sec.gov`, el BCE y FRED no están permitidos en la red de esta sesión: se descargarán con el workflow de la rama
`auditoria`, cuando se cree con autorización.
