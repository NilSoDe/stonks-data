# C001: deriva de E0002 (descarga nueva) frente a E0001 (datos congelados)

Las dos ejecuciones usan el mismo código (tar de `1ccd517`), el mismo script de reproducción y las mismas
`candidatas.json` y `meta.json`. Solo cambian los precios: E0001 usa la caché congelada (descargada el 11/12/2026
entre las 21:44 y las 22:00 UTC aprox.) y E0002 una descarga nueva del 12/12/2026, de 16:11 a 16:38 UTC.

## Resultado

| Medida | E0001 | E0002 | Diferencia |
| --- | --- | --- | --- |
| Valor final real | 20.474,01 USD | 20.531,01 USD | +56,99 USD (+0,28 %) |
| Valor final según `stats()` | 20.494,75 USD | 20.551,80 USD | +57,05 USD |
| CAGR real desde 10.000 | 15,421 % | 15,485 % | +0,064 puntos |
| Máxima caída | -14,0089 % | -14,0089 % | prácticamente nula (mismas fechas: 2021-11-08 a 2023-03-23) |
| Compras / cerradas / abiertas | 557 / 537 / 20 | 557 / 537 / 20 | ninguna |
| P&L cerradas | 4.915,67 USD | 4.968,37 USD | +52,70 USD |
| Mayor diferencia diaria de patrimonio | | | 59,38 USD |

**La reproducción con datos nuevos es estable: mismas operaciones salvo una, misma caída máxima y +0,28 % de valor
final.** Casi toda la diferencia se explica por un solo valor (OGN).

## De dónde sale la diferencia

1. **OGN (Organon) desapareció de Yahoo entre las dos descargas.** La caché congelada tenía 1.401 sesiones
   (2021-05-14 a 2026-12-10); la descarga nueva solo trae una fila (2026-12-10). Un segundo intento a las 16:41 UTC dio
   lo mismo. Sus cuatro fichas pasan de `ok` a `sin precios`, tres de ellas en la zona de rebote. En la cartera
   desaparece la operación OGN del 2025-11-14 (-29,04 USD) y entra en su lugar BAER del 2025-12-05 (+21,32 USD).
   **Es el sesgo de supervivencia del hallazgo H01 ocurriendo en directo:** un valor que ayer estaba en la muestra hoy
   ya no está.
2. **Cinco tickers (HI, RPTX, SHCO, SMLR, SNCR) pasan de una fila suelta a ninguna.** Sus fichas ya estaban como
   `sin precios` en E0001, así que no cambian nada.
3. **Ajustes retroactivos de dividendos.** 1.127 tickers tienen diferencias mínimas en `Adj Close` (las de SPY, BIL e
   IWM no llegan a 0,0001 %), 30 superan el 0,01 % y 11 superan el 1 %. El caso mayor es DDS: la descarga nueva
   incluye un dividendo extraordinario de 35 USD con fecha 2026-12-11 que no estaba en la congelada, y Yahoo reescala
   todo el histórico de `Adj Close` (factor mínimo 0,931). Como el motor trabaja con cocientes de `Adj Close`, el efecto
   sobre las operaciones es casi nulo: en las 555 operaciones comunes, la mediana de la diferencia de P&L es
   0,00004 USD, la mayor 2,07 USD y la suma 1,37 USD.
4. **`Close`** (sin ajuste de dividendos) solo cambia en un ticker (BLNK, 0,47 % como máximo). No hay splits distintos
   entre descargas.

## Comprobaciones de aislamiento

- E0001 y E0002 usan carpetas de trabajo y de resultados distintas, creadas por cada ejecución y rechazadas si ya
  existían.
- Los manifiestos de resultados y de trabajo de E0001 se tomaron antes de ejecutar E0002 y se verificaron después de
  E0002 y después de esta comparación: sin cambios.
- La comparación solo lee las dos ejecuciones y escribe en esta carpeta.
- El reintento de diagnóstico de OGN y los cinco tickers se hizo en una carpeta aparte y no se usó en ninguna ejecución.
