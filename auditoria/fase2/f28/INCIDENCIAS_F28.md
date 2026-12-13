# F2.8 · Incidencias de la ejecución sellada

Registro previsto en el §9 de `PREREGISTRO_F28.md`. El preregistro no se modifica.

## I-01 · 13/12/2026 · f22_v3_clases leía la ventana y las aceptaciones de desarrollo

**Qué pasó.** La primera ejecución de `f28_cadena.py` en el periodo sellado (commit 3fbea29, 20:05 UTC) se detuvo en el
paso 6 (`f23_fichas`) por un control interno: las fichas v3c que calcula `f23_fichas` no coincidían con las que había
escrito `f22_v3_clases` en el paso 4 (diferencia simétrica de 22.509 fichas). Registro en `incidencias/I-01_cadena.log`
y error en `incidencias/I-01_error_f23_fichas.txt`. `f28_prueba` no llegó a ejecutarse: no hay ningún resultado
económico del periodo sellado (ni carteras, ni rentabilidades, ni señales finales).

**Causa.** Al parametrizar la cadena por periodo quedaron en `f22_v3_clases.py` tres llamadas con los valores por
defecto del periodo de desarrollo: `FormulariosSEC()` (S0001, correcto en los dos periodos), `aceptaciones_edgar()`
(horas de aceptación de S0002 en lugar de S0007) y `Constructor.fichas()` (ventana de mails de 2021-2026 en lugar de
2017-2021). El ensayo con fechas de desarrollo no podía detectarlo, porque ahí esos valores por defecto coinciden con los
del periodo.

**Corrección.** Las tres llamadas pasan los valores del periodo (`incidencias/I-01_correccion.diff`). No cambia ninguna
regla, umbral, coste, comparador, métrica ni criterio: solo hace que el paso 4 use los datos y la ventana del periodo que
se está ejecutando, como ya hacían `f21_dedup` y `f23_fichas`. Comprobaciones:

- En desarrollo, `f22_v3_clases` vuelve a dar salidas idénticas byte a byte a las publicadas.
- Nuevo test (`test_cadena_no_usa_valores_por_defecto_del_periodo_de_desarrollo`) que recorre las llamadas de los nueve
  scripts de la cadena: falla con el código anterior y pasa con el corregido. 171 tests.
- `PREREGISTRO_F28_HASHES.csv` actualizado solo en las dos filas que cambian (`f22_v3_clases.py` y `test_f28.py`).

**Qué se vio del periodo sellado antes de detenerse.** Solo información de preparación de datos de los pasos 1 a 5
(deduplicación, identidad, series de precios, clases y supervivencia de fichas) y, al diagnosticar, el número de fichas
que pasaban en la salida errónea del paso 4 y su rango de fechas. Ningún precio de entrada o salida, ninguna operación y
ninguna rentabilidad.

**Continuación.** La cadena se ejecuta de nuevo completa, desde el paso 1, en una carpeta nueva y con el mismo
comando y los mismos parámetros. Las salidas parciales de la ejecución detenida se guardan fuera del repositorio y no se
usan.

## Observación sin efecto

`f22_identidad.py` escribe la etiqueta de estado "vigente hoy (tabla ticker-CIK de la SEC, 12/12/2026)". En el periodo
sellado la tabla es la de S0007 (13/12/2026). Es solo el texto de la etiqueta; no se cambia para no tocar código que no
falla.
