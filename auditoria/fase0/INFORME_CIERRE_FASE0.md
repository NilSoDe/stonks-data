# Informe de cierre de la Fase 0: congelar y reproducir

Fecha: 12/12/2026. Rama `auditoria`, creada desde `1ccd51761677775972232b52cdca8c5c820cf431`.
**La Fase 1 no ha empezado: espera autorización expresa.**

## 1. Resumen

- **La estrategia afinada se reproduce al bit desde la copia congelada (E0001).** Valor final según `stats()`:
  20.494,75256390731 USD, idéntico al publicado. **El valor final real es 20.474,01 USD**: el 20.495 sale de dividir por
  el patrimonio del primer día (9.989,88) en vez de por 10.000. CAGR real 15,42 %, máxima caída -14,01 %, 557 compras.
- **Con una descarga nueva de Yahoo (E0002) sale 20.531,01 USD reales (+0,28 %)**, con las mismas 557 compras salvo
  una y la misma caída máxima. La diferencia la explica casi entera un solo valor, OGN, cuyo histórico desapareció de
  Yahoo entre el 11 y el 12/12: es el sesgo de supervivencia ocurriendo en directo.
- La copia congelada está en los ficheros privados del proyecto, con manifiesto SHA-256 también versionado en Git, y
  se ha recuperado y verificado desde otro contenedor, con la caché vacía: 13 de 13 y 3 de 3 ficheros correctos.
- Producción no se ha tocado: las 12 ramas originales tienen exactamente el mismo commit que al empezar, no se ha
  ejecutado ningún workflow y `backtest/out/` conserva sus hashes.

## 2. Qué se hizo, en orden

1. Registro del commit de las 12 ramas remotas antes de empezar (`fase0/ramas_antes.csv`).
2. Rama `auditoria` creada desde `1ccd517` y publicada. Ningún workflow tiene disparador para esa rama: no se ejecutó
   ninguno.
3. Copia congelada en `auditoria/congelado/` de los ficheros del proyecto: los 8 ficheros de `backtest/out/`, el script
   suelto que generó la caché de precios con sus logs y un `git archive` del código de `1ccd517`. Manifiesto SHA-256.
4. Entorno registrado (`fase0/entorno.json`, `fase0/pip_freeze_local.txt`) y versiones fijadas
   (`requirements-auditoria.txt`).
5. Manifiesto de entradas con tamaño, fecha, último commit y origen de cada fichero (`fase0/manifest_entradas.csv`).
6. Registro central de experimentos `EXPERIMENT_LOG.csv`, que solo admite filas nuevas con ID único.
7. E0001: reproducción exacta con datos congelados.
8. E0002: descarga nueva de precios de Yahoo (12/12, 16:11 a 16:38 UTC) y reproducción con ella, en carpetas
   propias. La descarga quedó también congelada en `auditoria/E0002/` de los ficheros del proyecto.
9. Comparación C001 de E0002 frente a E0001, solo lectura de ambas.
10. Documentación: `README_AUDITORIA.md`, `DATA_SOURCES.md`, `DATA_DICTIONARY.md`, `AUDIT_FINDINGS.md`,
    `fase0/DISCREPANCIA_20495_vs_20474.md`, `fase0/COPIA_CONGELADA.md`, este informe y `fase0/REGISTRO_SHA256.csv`.
11. Pruebas de recuperación de la copia congelada y de la descarga de E0002.

## 3. Resultados

| Medida | Publicado | E0001 (congelado) | E0002 (descarga nueva) |
| --- | --- | --- | --- |
| Valor final según `stats()` | 20.494,75 | 20.494,75256390731 | 20.551,80 |
| **Valor final real** | no publicado | **20.474,01** | **20.531,01** |
| CAGR real desde 10.000 | 15,44 % (normalizado) | 15,42 % | 15,48 % |
| Máxima caída | -14,01 % | -14,0089 % (2021-11-08 a 2023-03-23) | -14,0089 % (mismas fechas) |
| Compras / cerradas / abiertas | 557 | 557 / 537 / 20 | 557 / 537 / 20 |
| P&L cerradas / abiertas | | 4.915,67 / -347,04 | 4.968,37 / -348,01 |
| Exposición media a señales | 18,51 % | 18,51 % | 18,51 % |
| Volatilidad anual / Sharpe con tipo cero | | 13,66 % / 1,12 | 13,66 % / 1,13 |
| SPY compra y mantiene (`spy_stats` original) | | 18.777,25 | |
| SPY con filtro IWM y BIL (`spy_stats` original) | | 16.780,95 | |

Comprobaciones de E0001: código extraído idéntico a Git; repuntuar las fichas desde los datos congelados da un
`puntuadas.json` idéntico byte a byte; la instrumentación da una curva idéntica a `afinar.run()`; valor final, CAGR,
caída, Calmar, compras y exposición coinciden exactamente con `afinado_elegidas.json` y `afinado.json`.

Deriva de E0002 (detalle en `comparaciones/C001_E0002_vs_E0001/DIAGNOSTICO.md`): OGN pasa de 1.401 sesiones a una
sola (desaparece la operación OGN del 2025-11-14, -29,04 USD, y entra BAER del 2025-12-05, +21,32 USD); cinco tickers
pierden una fila suelta sin efecto; 11 tickers cambian su `Adj Close` histórico más de un 1 % por dividendos nuevos
(DDS, dividendo extraordinario de 35 USD), con efecto casi nulo en las operaciones.

Estos números siguen el motor original, con sus fallos conocidos (hallazgos H01 a H11 y F0-01 a F0-08). **No son una
validación de la estrategia.**

## 4. Tests

`python3 -m pytest auditoria/tests`: 11 de 11 pasan. Cubren el SHA-256 con un valor conocido, la detección de
ficheros cambiados, ausentes o con otro tamaño, que los manifiestos y el registro no sobrescriben, que el registro
rechaza IDs repetidos, mal formados, rutas reutilizadas y campos desconocidos sin tocar el fichero, que la reproducción
y la descarga se niegan a usar carpetas existentes sin tocar su contenido, y que la recuperación verifica y detecta
corrupción.

## 5. Aislamiento E0001 / E0002

- Carpetas de trabajo y de resultados distintas, creadas por cada ejecución; el script se niega si ya existen.
- E0001 lee solo de la copia congelada, verificada antes de usarla. E0002 lee los precios de su propia descarga; de la
  copia congelada solo toma `candidatas.json`, `meta.json` y el código, verificados por hash y copiados a su carpeta.
- Manifiestos de E0001 (resultados: 4 ficheros; trabajo: 45) tomados antes de E0002 y verificados después de E0002 y
  después de la comparación: sin cambios. Lo mismo con los de E0002 tras la comparación.
- Procesos de Python separados: nada en memoria compartido entre ejecuciones.

## 6. Pruebas de recuperación

| Prueba | Origen | Manifiesto usado | Resultado |
| --- | --- | --- | --- |
| Huellas del almacén | rclone, 12/12 16:12 y 16:42 UTC | MD5 local frente a la huella del almacén | 14/14 congelado, 5/5 E0002; todos subidos |
| R1, este contenedor | `auditoria/congelado` | Git (raw.githubusercontent.com, rama `auditoria`) | 13/13 SHA-256 correctos, 16:43 UTC |
| R2, este contenedor | `auditoria/E0002` (origen equivocado) | Git | fallo: el manifiesto es relativo a `descarga/`; error de uso, no de datos |
| R3, este contenedor | `auditoria/E0002/descarga` | Git | 3/3 SHA-256 correctos, 16:43 UTC |
| R4, otro contenedor | `auditoria/congelado` | Git | 13/13 SHA-256 correctos, 16:44:55 a 16:45:05 UTC |
| R5, otro contenedor | `auditoria/E0002/descarga` | Git | 3/3 SHA-256 correctos, 16:45:05 a 16:45:12 UTC |

R1 y R3 pueden haberse servido de la caché local de rclone de este contenedor, así que no demuestran por sí solas
que la copia sobrevive al contenedor. **R4 y R5 sí lo demuestran:** se hicieron desde otra sesión del proyecto, en
otro contenedor. Su rclone arrancó a las 16:44:39 UTC sin nada de `auditoria` en la caché local, así que los ficheros
se leyeron del almacén remoto. Bajó los scripts de la rama `auditoria`, verificó contra los manifiestos de Git y no
modificó nada. Resultado: `todo_ok` en las dos, con `prices.pkl` congelado = `8160cccb…bcf004f` y `prices.pkl` de
E0002 = `5ffb1745…f1914c8b`.

## 7. Problemas encontrados

1. **Primer intento de E0001 abortado** a las 16:15:59 UTC, antes de leer datos: el tar del código trae la entrada de
   directorio `backtest/out` y el script fallaba al crearla. No produjo resultados ni fila en el registro; sus carpetas
   se apartaron a `/home/user/aud/fallidos/` del contenedor. Corregido en `b69562a` antes de la ejecución buena.
2. **R2 con origen equivocado** (ver tabla). Repetido bien como R3.
3. **OGN desaparece de Yahoo** entre descargas: confirma que una descarga nueva nunca será idéntica y que la muestra
   pierde valores con el tiempo.
4. **El almacén no admite permisos Unix**: `chmod 444` no tiene efecto. La protección es el manifiesto en Git.
5. El comando `pip` del sistema apunta a otra instalación; la lista de paquetes se generó desde el intérprete usado.
6. `metricas.json` escribe algunas comprobaciones booleanas como texto ("True") porque vienen de numpy. Es cosmético;
   no se tocó el script entre E0001 y E0002 para que las dos usaran exactamente el mismo.

## 8. Bloqueado o pendiente para la Fase 1

- Crear el workflow de Actions de la rama `auditoria` con el diseño de seguridad de `README_AUDITORIA.md`. Necesita tu
  autorización para la Fase 1.
- `data.sec.gov`, el BCE y FRED no están permitidos en la red de esta sesión: se descargarán en Actions.
- Sin fuente gratuita de precios de empresas deslistadas, el sesgo de supervivencia seguramente quedará INCONCLUSO.

## 9. Confirmación de que producción no se ha tocado

- **Ramas:** las 12 ramas originales (`main` `0608302`, `backtest-5anos` `1ccd517`, `backtest-3estrellas` `8de312c`,
  gh-pages y las demás) tienen el mismo commit antes (16:08 UTC) y después (16:44 UTC). Solo hay una rama nueva:
  `auditoria`.
- **Código:** sin diferencias en `backtest/`, `scripts/`, `templates/`, `.github/` ni `requirements.txt` frente a
  `1ccd517`. Todo lo nuevo está dentro de `auditoria/`.
- **Datos originales:** los 8 ficheros de `backtest/out/` (incluida la caché `prices.pkl`) conservan su SHA-256.
- **Workflows:** ninguna ejecución desde el 11/12 a las 23:38 UTC; los pushes a `auditoria` no dispararon nada. No se
  creó ningún workflow.
- **Secretos:** `SEC_CONTACT` no se ha leído ni usado en esta fase. No se ha enviado ninguna orden a ningún broker.

## 10. Commits de la rama `auditoria`

| Commit | Contenido |
| --- | --- |
| `720981d` | Scripts de manifiesto, registro, reproducción y descarga, tests y entorno |
| `b69562a` | Corrección de la extracción del tar (commit con el que corrieron E0001 y E0002) |
| `19d164b` | Script de comparación |
| `8466950` | Resultados de E0001, E0002 y C001, manifiestos y documentación |
| siguiente | Este informe, el registro SHA-256 y las pruebas de recuperación |
