# Fase 1: plan y cambios estructurales (escrito antes de hacerlos)

Aprobado por NSD el 12/12/2026 a las 17:02 (Madrid): reconstrucción y validación de datos. **Sin reimplementar el
motor y sin optimizar la estrategia.** Los datos originales no se tocan; los nuevos se construyen aparte.

## Qué voy a crear y por qué

1. **`.github/workflows/auditoria.yml`, solo en la rama `auditoria`.** Hace falta porque la red de las sesiones de Claude
   no llega a `data.sec.gov` y la SEC exige un User-Agent con contacto real (secreto `SEC_CONTACT`). Restricciones:
   - Se dispara únicamente con un push a `auditoria` que añada **un** fichero `auditoria/solicitudes/S####.json`.
     Sin `schedule`, `pull_request`, `workflow_dispatch`, `workflow_run` ni `repository_dispatch`. Un `if:` comprueba
     además la rama y el repositorio.
   - `permissions: {}` a nivel de workflow; el único trabajo pide `contents: write` porque tiene que subir los
     resultados a `auditoria`. El push está escrito a mano con destino fijo `HEAD:refs/heads/auditoria`.
   - **Sin acciones de terceros.** El código se obtiene con `git clone` del repositorio público (sin credenciales) y
     se fija al commit exacto del push. Las tareas solo usan la biblioteca estándar de Python: no se instala nada.
   - **Lista cerrada de tareas** (`sec_form345`, `sec_submissions`, `xbrl_companyfacts`), cada una con sus parámetros
     y una expresión regular por valor. Una solicitud con cualquier otra clave, valor o tarea se rechaza antes de
     descargar nada. Ningún valor de la solicitud llega a la shell: el validador escribe solo constantes validadas.
   - Las solicitudes no se pueden modificar ni borrar (el validador exige que el fichero sea nuevo) y cada una escribe
     en su propia carpeta `auditoria/datos_fase1/S####/`, que no puede existir antes.
   - `SEC_CONTACT` solo se pasa al paso que habla con la SEC y nunca se imprime. El cliente HTTP solo admite
     `www.sec.gov` y `data.sec.gov`, a 6 peticiones por segundo como máximo (la SEC permite 10).
2. **Tareas** en `auditoria/scripts/tareas/`:
   - `sec_form345`: baja los zips trimestrales Form 3/4/5 (2017q3 a 2026q3, las dos rutas de la SEC), guarda su
     SHA-256 y extrae **todas las columnas de todas las tablas** de cada formulario que tenga al menos una línea
     `TRANS_CODE = P` (transacciones, tenencias, derivados, declarantes, notas y firmas). Además, un índice de todos los
     formularios del zip (incluidos los que no tienen compras) para la identidad histórica y la detección de enmiendas.
   - `sec_submissions`: para cada emisor (CIK) con compras presentadas en la ventana del backtest, el JSON de EDGAR:
     hora de aceptación de cada formulario, tickers actuales, nombres anteriores con fechas y formularios de baja
     (25, 25-NSE, 15-12B/G, 15-15D) y de informes periódicos (10-K, 10-Q, 20-F, 40-F).
   - `xbrl_companyfacts`: para los mismos CIK, `dei:EntityCommonStockSharesOutstanding`, `dei:EntityPublicFloat` y
     `us-gaap:CommonStockSharesOutstanding`, con fecha de referencia (`end`), fecha de presentación (`filed`), formulario
     y número de accession. La hora exacta de publicación se cruza con la de aceptación de EDGAR.
3. **Análisis locales** en `auditoria/scripts/fase1/` (identidad por CIK, comparación con `candidatas.json` y
   `meta.json`, cobertura). Leen los datos nuevos y los originales, y escriben solo en `auditoria/fase1/`.

## Reglas de datos

- La identidad histórica se construye por **CIK del emisor**. El ticker es un atributo con fechas, no la clave.
- Ningún dato XBRL se considera disponible antes de su publicación: se usa la hora de aceptación de EDGAR si se
  conoce y, si no, el día siguiente a `filed`.
- Lo que no se pueda recuperar gratis se marca como ausente, con su motivo. No se rellena con estimaciones.
- No se agrega nada que oculte diferencias: cada línea, declarante y formulario se conserva por separado.
