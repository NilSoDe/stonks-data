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

## I-02 · 13/12/2026 · Dos cotizaciones erróneas de IB01.L en Yahoo invalidan C1 y C2

**Qué pasó.** La ejecución sellada completa (commit fe7d11e, 20:25-20:46 UTC; `incidencias/I-02_cadena.log`) terminó sin
errores y escribió resultados en `sellado/f28/resultados/`. C2, que solo tiene la reserva de ETF, termina en
265.708,73 EUR desde 10.000 EUR. Es imposible para CSPX.L, IB01.L y efectivo en cuatro años.

**Causa.** La serie de Yahoo de IB01.L tiene en sus dos primeras sesiones (20 y 21/02/2019) un precio de 0,252162 USD,
sin volumen, y desde el 22/02/2019 uno de 5,0025 USD (el nivel real antes de su consolidación 1:19,8285 del 26/07/2021,
que sí está registrada). El 20/02/2019, con el filtro desactivado, C1 y C2 compran IB01.L a 0,252162: unas 20 veces más
participaciones de las que el dinero permitía. El 22/02/2019 esas participaciones se valoran a 5,0025 y el patrimonio
salta de 11.478,40 a 228.295,28 EUR en C2 (de 12.214,74 a 242.938,46 en C1). La contabilidad cuadra al céntimo, por eso
ningún control de conciliación lo detecta. Es el único salto de más del 12 % en las series de reserva y de filtro del
periodo (CSPX.L, IB01.L, SPY, BIL; IWM solo tiene la caída real del 16/03/2020).

**Efecto.** Desde el 20/02/2019, C1, C2, C1 − C2, el intervalo, la supervivencia, los costes y los contrastes A y B
dependen sobre todo de cuánto dinero había en la reserva ese día, no de las señales. La salida mecánica de la regla del
§6 ("Sin ventaja demostrada", C1 − C2 = +17.128,85 EUR con un intervalo de −6,6 M a +31,4 M EUR) no es un juicio fiable.
Los controles de calidad del §7 no cubren este caso: no hay ningún mínimo sobre la coherencia de los precios de la reserva.

**Qué no se ha hecho.** No se ha corregido ningún dato ni se ha repetido ningún cálculo. Los resultados se publican tal
como salieron. Cómo seguir es una decisión del responsable del proyecto, que se anotará aquí.

**Decisión del responsable del proyecto (13/12/2026, 20:54 UTC).** Informar la salida mecánica: se mantiene "Sin ventaja
demostrada" tal como salió, con la advertencia de que C1 y C2 están contaminados por el error desde el 20/02/2019. No se
corrige la serie de IB01.L ni se repite la prueba. El informe final es `fase2/INFORME_F2.8.md`.
