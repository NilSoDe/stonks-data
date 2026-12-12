# Discrepancia de E0002: 20.551,80 frente a 20.531,01 USD

Añadido el 12/12/2026 a petición de NSD, tras aprobar la Fase 0. No cambia ningún resultado de E0001 ni de E0002.

**Conclusión: es exactamente el mismo error de normalización que en E0001.** `afinar.stats()` divide el patrimonio
final por el del cierre del primer día (`c.iloc[0]`) en vez de por los 10.000 iniciales.

| Medida | E0001 | E0002 |
| --- | --- | --- |
| Patrimonio al cierre del primer día (2021-10-01) | 9.989,880860288655 | 9.989,880860288655 |
| Valor final real (`c.iloc[-1]`) | 20.474,013637452947 | 20.531,007327631945 |
| Valor final según `stats()` (`c.iloc[-1] / c.iloc[0] × 10.000`) | 20.494,75256390731 | 20.551,803985216604 |
| Diferencia | 20,74 USD | 20,80 USD |
| Factor `stats()` / real | 1,0010129389782385 | 1,0010129389782385 |
| CAGR según `stats()` / real desde 10.000 | 15,444 % / 15,421 % | 15,507 % / 15,485 % |

**Por qué el factor es idéntico al bit.** El primer día las dos ejecuciones hacen lo mismo: compran SVRA en la apertura
por 200 USD (2 % de 10.000) y la valoran al cierre. El precio de entrada (`Open × Adj Close / Close`) y el cierre
ajustado de SVRA ese día salen iguales en las dos descargas, así que la posición vale 189,88086028865473 USD en ambas
(`curva_diaria.csv`, primera fila). Con el mismo patrimonio de partida, el factor 10.000 / 9.989,8809 es el mismo.

**Consecuencia.** La diferencia de 20,80 USD en E0002 no tiene nada que ver con la deriva de precios. La deriva real
entre las dos ejecuciones se mide con los valores reales: 20.531,01 − 20.474,01 = +56,99 USD (+0,28 %), como recoge
`comparaciones/C001_E0002_vs_E0001/DIAGNOSTICO.md`. Con los valores de `stats()` la diferencia es +57,05 USD: también
lleva el factor 1,001013.

La caída máxima no se ve afectada, porque es un cociente dentro de la propia curva.
