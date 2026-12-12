# Discrepancia 20.495 frente a 20.474,01 USD (ejecución E0001)

**Conclusión: el valor final real de la cuenta es 20.474,01 USD. El 20.495 publicado sale de una normalización de
`afinar.stats()`, no de la cuenta.** La reproducción E0001 obtiene los dos números exactos, sin diferencias de redondeo.

## Qué hace el código

```python
def stats(c):
    ...
    return {"final": float(c.iloc[-1] / c.iloc[0] * CAP), ...}
```

`c` es la curva de patrimonio al cierre de cada sesión y `CAP` = 10.000. `stats()` divide por `c.iloc[0]`, que es el
patrimonio **al cierre del primer día**, no los 10.000 iniciales.

## Qué pasa el primer día (2021-10-01)

- La estrategia compra SVRA en la apertura con el 2 % de la cuenta (200 USD) y paga la comisión del 0,10 %.
- SVRA cierra por debajo del precio de entrada: la posición vale 189,88 USD al cierre.
- Patrimonio al cierre del primer día: 9.800 + 189,88 = **9.989,880860288655 USD**.

## Números (E0001, `runs/E0001_original/metricas.json`)

| Medida | Publicado (`stats()`) | Real | Diferencia |
| --- | --- | --- | --- |
| Valor final | 20.494,75256390731 USD | 20.474,013637452947 USD | 20,74 USD |
| CAGR | 15,4440 % | 15,4206 % (desde 10.000) | 0,023 puntos |
| Máxima caída | -14,0089 % | -14,0089 % | ninguna (es un cociente) |
| Calmar | 1,1024 | 1,1008 con el CAGR real | 0,0017 |

Factor de inflado: 10.000 / 9.989,8809 = 1,001013.

## Alcance

- Afecta a todos los `final` y `cagr` de `afinado.json` (720 configuraciones) y de `afinado_elegidas.json`. El sesgo de
  cada configuración depende de cómo le fue el primer día del tramo (entrenamiento, validación o completo).
- No cambia el orden entre configuraciones de forma apreciable: el factor es pequeño y parecido entre ellas. Esto
  último no se ha medido configuración a configuración; queda pendiente para la Fase 3.
- `spy_stats()` sin filtro normaliza por el cierre del SPY del primer día (equivale a comprar al cierre del día 1);
  con filtro parte de 10.000 al cierre del día 1. Ninguno de los dos paga comisiones.

## Comprobaciones de E0001

- El código evaluado se extrajo del tar congelado de `1ccd517` y es idéntico byte a byte a Git
  (`afinar.py`, `simulate.py`, `scripts/signals.py`, `scripts/render_mail.py`).
- Repuntuar con `simulate.score_all` desde `candidatas.json`, `meta.json` y `prices.pkl` congelados da un
  `puntuadas.json` idéntico byte a byte al congelado.
- La instrumentación (copia del bucle de `afinar.run()` con registro de operaciones) da una curva idéntica a la de
  `afinar.run()`: 1.254 sesiones, cero diferencias.
- Valor final, CAGR, máxima caída, Calmar, número de compras (557) y exposición media coinciden exactamente con
  `afinado_elegidas.json` y con la fila correspondiente de `afinado.json`.
