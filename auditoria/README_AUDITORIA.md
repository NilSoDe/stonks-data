# Auditoría cuantitativa independiente de Stonks: fase 2

Esta carpeta contiene la auditoría independiente de la estrategia afinada del backtest de Stonks. Vive en la rama
aislada `auditoria`, creada desde `1ccd51761677775972232b52cdca8c5c820cf431` (último commit de `backtest-5anos`, el estado
exacto con el que se calculó la estrategia afinada).

**Estado actual: Fase 1 terminada (reconstrucción y validación de datos), informe en `fase1/INFORME_FASE1.md`.** La
Fase 2 no empieza sin autorización expresa.

## Reglas de aislamiento que se cumplen

- No se modifican `main`, `backtest-5anos`, `backtest-3estrellas` ni ninguna otra rama. Su estado antes de empezar está en
  `fase0/ramas_antes.csv` y se comprueba de nuevo al cerrar cada fase.
- No se modifican `scripts/`, `templates/`, el mail diario, sus reglas, sus destinatarios ni los workflows de producción.
- No se sobrescriben datos históricos ni resultados originales: `backtest/out/` queda intacto (hashes comprobados antes
  y después en el informe de cierre).
- No se borran cachés ni ficheros existentes.
- No se publica ni se imprime ningún secreto. `SEC_CONTACT` solo lo recibe el paso del workflow que habla con la SEC.
- No se envían órdenes a ningún broker ni se hace ninguna operación financiera.
- Cada ejecución tiene un ID único y carpetas propias; nada se reescribe: las correcciones son ejecuciones nuevas.

## Estructura

| Ruta | Qué es |
| --- | --- |
| `EXPERIMENT_LOG.csv` | Registro central de ejecuciones. Solo se añaden filas (`scripts/registrar_experimento.py`). |
| `AUDIT_FINDINGS.md` | Hallazgos, con su evidencia y su estado (demostrado, pendiente, refutado). |
| `DATA_SOURCES.md` | Fuentes de datos, cómo se obtienen, fechas, límites y condiciones de uso. |
| `DATA_DICTIONARY.md` | Campos de cada fichero de entrada y de salida. |
| `requirements-auditoria.txt` | Versiones exactas usadas. Entorno completo en `fase0/pip_freeze_local.txt` y `fase0/entorno.json`. |
| `fase0/` | Estado de ramas, manifiestos de entradas, copia congelada, discrepancias 20.495 / 20.474 y 20.551 / 20.531 e informe de cierre. |
| `solicitudes/` | Solicitudes de datos al workflow (`S####.json`, una por push, nunca se modifican). |
| `datos_fase1/` | Datos públicos de la SEC descargados por cada solicitud, sin modificar después. |
| `fase1/` | Plan, análisis derivados (Form 4, comparación con las fichas, identidad, coherencia, XBRL, alertas) e informe. |
| `scripts/solicitud.py`, `scripts/tareas/`, `scripts/fase1/` | Validador del workflow, tareas de descarga de la lista cerrada y análisis locales. |
| `runs/E0001_original/` | Reproducción exacta con datos congelados. |
| `runs/E0002_descarga_nueva/` | Reproducción con descarga nueva de precios. |
| `comparaciones/C001_E0002_vs_E0001/` | Deriva entre las dos reproducciones (solo lectura de ambas). |
| `scripts/` | Manifiestos, registro, descarga, reproducción y comparación. |
| `tests/` | Tests de la Fase 0 (`python3 -m pytest auditoria/tests`). |

## Cómo reproducir la Fase 0

Requisitos: Python 3.13 con `requirements-auditoria.txt`, acceso a los ficheros privados del proyecto
(`/mnt/project-files/auditoria/congelado/`, ver `fase0/COPIA_CONGELADA.md`) y una copia de esta rama.

```bash
# 1. Verificar la copia congelada
python3 -I auditoria/scripts/manifest.py verificar <congelado> <congelado>/MANIFEST_CONGELADO.csv

# 2. E0001: reproducción exacta (código extraído del tar de 1ccd517, datos de la copia congelada)
python3 -I auditoria/scripts/reproducir_original.py congelado <congelado> <trabajo_nuevo> auditoria/runs/<carpeta_nueva> <ID_nuevo>

# 3. E0002: descarga nueva de precios y reproducción con ellos
python3 -I auditoria/scripts/descargar_precios.py <congelado>/datos/candidatas.json <descarga_nueva>
python3 -I auditoria/scripts/reproducir_original.py descarga_nueva <congelado> <descarga_nueva> <trabajo_nuevo> auditoria/runs/<carpeta_nueva> <ID_nuevo>

# 4. Comparación (solo lectura de ambas ejecuciones)
python3 -I auditoria/scripts/comparar_ejecuciones.py <trabajo_A> <resultados_A> <trabajo_B> <resultados_B> auditoria/comparaciones/<carpeta_nueva>
```

Los scripts se niegan a escribir en carpetas que ya existen y a registrar un ID repetido.

## Diseño de seguridad del workflow de GitHub Actions (`.github/workflows/auditoria.yml`, creado en la Fase 1)

`workflow_dispatch` exige que el workflow esté en la rama por defecto, y `main` no se toca. El workflow se creó al
empezar la Fase 1 y cumple estas condiciones (la implementación final no usa ninguna acción de terceros: el código se
obtiene con `git clone` del repositorio público, y la lista cerrada vive en `scripts/solicitud.py`):

1. **Solo en la rama `auditoria`:** `on: push: branches: [auditoria]` con filtro `paths: auditoria/solicitudes/**`.
   Sin `schedule`, sin `pull_request`, sin `workflow_run` y sin `repository_dispatch`. Un trabajo comprueba además
   `github.ref == 'refs/heads/auditoria'` y se detiene si no coincide.
2. **Permisos mínimos:** `permissions: {}` a nivel de workflow. Solo el trabajo que guarda resultados recibe
   `contents: write`, y únicamente hace `git push origin HEAD:auditoria`. El checkout usa `persist-credentials: false`
   en los trabajos que no suben nada.
3. **Lista cerrada de tareas:** la solicitud es un JSON con un campo `tarea` que se compara contra una lista fija
   escrita en el propio workflow (por ejemplo `sec_form345`, `sec_submissions`, `xbrl_companyfacts`, `bce_eurusd`).
   Los parámetros se validan con expresiones regulares estrictas (trimestres `20\d\dq[1-4]`, CIK de 10 dígitos).
   Ningún valor de la solicitud se interpola en comandos de shell: se pasan como variables de entorno a scripts
   Python versionados en la rama, que vuelven a validarlos. No hay `eval`, ni `bash -c` con contenido de la solicitud,
   ni descarga de código.
4. **Secretos solo donde hacen falta:** `SEC_CONTACT` solo se expone, como variable de entorno, al paso que llama a la
   SEC. Nunca se imprime. Los pasos que no hablan con la SEC no lo reciben.
5. **Sin efectos en producción:** acciones de terceros fijadas por SHA, `concurrency` para no solapar ejecuciones,
   `timeout-minutes` en cada trabajo y commits con `[skip ci]`.

## Workflow de fuentes externas (`.github/workflows/auditoria_externos.yml`, creado en F2.2)

Decisión D12: las fuentes públicas que no son la SEC van en un workflow separado. Se dispara solo con un push a
`auditoria` que añade exactamente un `auditoria/solicitudes_externas/X####.json`; no recibe ningún secreto; la lista
cerrada (`scripts/externos.py`) tiene una tarea, `ecb_eurusd`, sin parámetros, y el cliente solo habla con
`data-api.ecb.europa.eu` y `www.ecb.europa.eu`. Mismas reglas que el workflow de la SEC: permisos mínimos, código
obtenido con `git clone`, carpeta de salida nueva (`auditoria/datos_externos/X####/`) y commit con `[skip ci]`.

Las tareas de la SEC añadidas en F2.2 (`sec_form345_derivados`, `sec_eventos`) usan el workflow de la SEC existente.

## Motor de señales (F2.3)

Orden de ejecución (rama `auditoria`; las series privadas de F2.2 se recuperan de `auditoria/f22/privado_20261212.tar`
en la carpeta privada del proyecto):

```
python3 -I auditoria/scripts/fase2/f23_reconciliacion.py
python3 -I auditoria/scripts/fase2/f23_fichas.py                       # lee S0001 (~1,5 min)
python3 -I auditoria/scripts/fase2/f23_senales.py <privado F2.2> <privado F2.3 nuevo>
python3 -I auditoria/scripts/fase2/f23_eventos.py <privado F2.2> <privado F2.3>
python3 -I auditoria/scripts/fase2/f23_e0001.py
python3 -I auditoria/scripts/fase2/f23_supervivencia.py
python3 -I auditoria/scripts/fase2/f23_manifiesto.py
```

Las salidas públicas (`auditoria/fase2/f23/`) solo llevan estados, motivos, fechas y fuentes. Las métricas derivadas de
los precios de Yahoo (capitalización, liquidez, persecución, distancia al máximo y potencial) van a la carpeta privada.

## Motor de cartera USD (F2.4)

`motor/cartera.py` simula la cuenta con un solo bucle diario y opciones que cambian una regla cada una. La configuración
`ORIGINAL` repite `afinar.run()` (E0001, igualdad exacta); `CORREGIDO` aplica F2.0 §4.7, D10 y D13: compras en la apertura
con el 2 % del patrimonio de ayer, ventas al cierre tras 21 sesiones con el efectivo disponible en la apertura siguiente,
reserva SPY/BIL con una orden neta por sesión en la apertura, acciones enteras, 0,1 % en todas las órdenes, céntimos,
splits y dividendos explícitos (derecho en la fecha ex, efectivo 45 días después) y salida forzada al último cierre si la
serie termina.

```
python3 -I auditoria/scripts/fase2/f24_cartera.py <privado F2.2> <privado F2.4 nuevo>   # lee S0001 y prices.pkl (~1 min)
python3 -I auditoria/scripts/fase2/f24_manifiesto.py
```

Si cambia `motor/`, hay que regenerar también `MANIFEST_F21` (`f21_dedup.py`), `MANIFEST_F22` y `MANIFEST_F23`.
Las salidas públicas (`auditoria/fase2/f24/`) llevan importes, fechas, motivos, libro diario y diario de efectivo; el
precio y el número de acciones de cada operación van a la carpeta privada.

## Cuenta en EUR y costes completos (F2.5)

`motor/divisa.py` añade la cuenta multidivisa: 10.000 EUR convertidos a USD antes de la primera apertura (tipo BCE
publicado antes de la apertura y coste de conversión supuesto), operaciones liquidadas en USD y un libro diario en EUR que
valora cada componente al tipo BCE del día (o el último publicado, marcado) y separa resultado en USD y efecto del tipo.
`motor/cartera.py` admite además reserva UCITS (`activos_reserva`), retención de dividendos, deslizamiento por orden,
diferencial estimado de Corwin-Schultz en acciones y coste de liquidación diario. `motor/comparadores.py` deja preparado
comprar y mantener para F2.6 (no se calcula en F2.5).

```
python3 -I auditoria/scripts/fase2/f25_eur.py <privado F2.2> <privado F2.5 nuevo>   # lee S0001 y candidatas.json (~1 min)
python3 -I auditoria/scripts/fase2/f25_manifiesto.py
```

Si cambia `motor/`, hay que regenerar también `MANIFEST_F21` a `MANIFEST_F24`. Las salidas públicas
(`auditoria/fase2/f25/`) llevan importes, libros diarios en USD y EUR, diario de efectivo y conversiones; el precio y el
número de acciones de cada operación van a la carpeta privada. `esquema_comparacion_F26.json` fija los comparadores de F2.6.

## Resultados y comparadores (F2.6)

`scripts/fase2/f26_resultados.py` evalúa Stonks Reconstruido con las reglas fijadas frente a los seis comparadores
aprobados (C1 principal, C2 solo reserva, C3 SPY, C4 BIL, C5 SXR8.DE, C6 con reserva SPY/BIL), todos desde 10.000 EUR.
`motor/metricas.py` calcula las métricas, el bootstrap estacionario por bloques, Newey-West, errores agrupados y el
Sharpe deflactado; `motor/supervivencia.py` mete las fichas ausentes de F2.3 como señales sintéticas (escenarios B y C).
El tipo libre de riesgo es el €STR del BCE (solicitud externa X0002).

```
python3 -I auditoria/scripts/fase2/f26_resultados.py <privado F2.2> <privado F2.6 nuevo>   # ~6 min
python3 -I auditoria/scripts/fase2/f26_manifiesto.py
```

Las salidas públicas (`auditoria/fase2/f26/`) llevan curvas, métricas, libros y resultados agregados; las operaciones con
precio y el exceso por operación frente a la reserva van a la carpeta privada.

## Robustez por grupos (F2.7)

`scripts/fase2/f27_robustez.py` reparte las 3.495 señales y las 1.101 operaciones de C1 por las dimensiones fijadas en
`fase2/f27/CRITERIOS_F27.md` (subido antes de calcular): año, régimen, capitalización, liquidez, sector, tipo de insider,
importe, número de insiders y calidad de datos. Para cada grupo calcula estadística por operación con errores agrupados
por emisor y mes, una subcartera con solo sus señales frente a C2 (bootstrap 21/63) y la aportación marginal en C1;
ajusta por pruebas múltiples (Holm y Benjamini-Hochberg), estima una regresión descriptiva con contrastes por dimensión y
revisa los 12 sesgos. No cambia ningún parámetro. La versión con analistas va en archivos aparte.

```
python3 -I auditoria/scripts/fase2/f27_robustez.py <privado F2.2> <privado F2.3> <privado F2.7 nuevo>   # ~6 min
python3 -I auditoria/scripts/fase2/f27_manifiesto.py
```

Las salidas públicas (`auditoria/fase2/f27/`) solo llevan agregados por grupo; las operaciones con atributos derivados de
Yahoo y el exceso hipotético por señal van a la carpeta privada.
