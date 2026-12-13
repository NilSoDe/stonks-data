"""Métricas y estadística de F2.6 (F2.0 §4.11) sobre patrimonios diarios en EUR.

- Rendimientos diarios simples del patrimonio a mercado; el primero va del capital inicial (10.000 EUR antes de la
  primera apertura) al cierre de la primera sesión.
- Tipo libre de riesgo: €STR del BCE (X0002), devengado por días naturales con convención act/360 entre dos sesiones
  de EE. UU. consecutivas, con el último tipo publicado para cada día natural. Sharpe y Sortino se dan con €STR y sin
  ajuste (tipo cero) para comparar con resultados anteriores.
- Las sesiones no son independientes (las operaciones duran 21 sesiones y se solapan): los intervalos salen de un
  bootstrap estacionario por bloques (Politis y Romano) con bloques medios de 21 y 63 sesiones, y los contrastes de
  medias diarias usan Newey-West. Las medias por operación usan errores agrupados por emisor y por mes de entrada.
"""
import csv
import math
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from statistics import NormalDist

import numpy as np

SESIONES_ANIO = 252
_N = NormalDist()


# ------------------------------------------------------------------ tipo libre de riesgo
class ESTR:
    def __init__(self, ruta):
        with open(ruta, newline="", encoding="utf-8") as f:
            filas = sorted((r["fecha_referencia"], float(r["estr_pct_anual"])) for r in csv.DictReader(f) if r["estr_pct_anual"])
        self.fechas = [f for f, _ in filas]
        self.tipos = [t for _, t in filas]

    def tipo(self, dia):
        k = bisect_right(self.fechas, dia) - 1
        if k < 0:
            raise ValueError(f"sin €STR hasta {dia}")
        return self.tipos[k]

    def devengo(self, desde, hasta):
        """Rentabilidad del €STR de `desde` (excluido, cierre) a `hasta` (incluido): días naturales act/360."""
        d, h = date.fromisoformat(desde), date.fromisoformat(hasta)
        f = 1.0
        while d < h:
            f *= 1 + self.tipo(d.isoformat()) / 100 / 360
            d += timedelta(days=1)
        return f - 1


def rf_por_sesion(fechas, estr, inicio):
    out, prev = [], inicio
    for d in fechas:
        out.append(estr.devengo(prev, d))
        prev = d
    return np.array(out)


# ------------------------------------------------------------------ métricas de una curva
def rendimientos(eq, inicial):
    eq = np.asarray(eq, dtype=float)
    return np.concatenate([[eq[0] / inicial - 1], eq[1:] / eq[:-1] - 1])


def _anios(inicio, fin):
    return (date.fromisoformat(fin) - date.fromisoformat(inicio)).days / 365.25


def caidas(fechas, eq, inicial):
    """Máxima caída y su episodio (pico, mínimo, recuperación) y el periodo más largo bajo el máximo anterior."""
    eq = np.asarray(eq, dtype=float)
    pico = np.maximum.accumulate(np.concatenate([[inicial], eq]))[1:]
    dd = eq / pico - 1
    k = int(np.argmin(dd))
    vp = pico[k]
    kp = next((j for j in range(k, -1, -1) if eq[j] >= vp), -1)  # -1: el pico es el capital inicial
    kr = next((j for j in range(k, len(eq)) if eq[j] >= vp), None)
    # periodos bajo el agua: sesiones seguidas con patrimonio por debajo del máximo anterior
    largo, ini, mejor = 0, None, (0, None, None)
    for j in range(len(eq)):
        if dd[j] < 0:
            if ini is None:
                ini = j
            largo = j - ini + 1
            if largo > mejor[0]:
                mejor = (largo, ini, j)
        else:
            ini = None
    recuperada = kr is not None
    return {
        "maxima_caida": float(dd[k]),
        "fecha_pico": fechas[kp] if kp >= 0 else "capital inicial", "fecha_minimo": fechas[k],
        "fecha_recuperacion": fechas[kr] if recuperada else "sin recuperar al final",
        "sesiones_pico_a_minimo": k - kp, "sesiones_pico_a_recuperacion": (kr - kp) if recuperada else None,
        "sesiones_bajo_maximo_mas_largo": mejor[0],
        "inicio_periodo_bajo_maximo_mas_largo": fechas[mejor[1]] if mejor[1] is not None else "",
        "fin_periodo_bajo_maximo_mas_largo": fechas[mejor[2]] if mejor[2] is not None else "",
        "periodo_mas_largo_sin_recuperar_al_final": bool(mejor[2] == len(eq) - 1 and dd[-1] < 0),
        "caida_al_final": float(dd[-1]),
    }


def por_periodo(fechas, eq, inicial, largo):
    """Rentabilidad por año (largo 4) o por mes (largo 7) con el cierre del periodo anterior como base."""
    out, base, actual, ult = [], inicial, None, None
    for d, v in zip(fechas, eq):
        p = d[:largo]
        if actual is not None and p != actual:
            out.append({"periodo": actual, "rentabilidad": ult / base - 1})
            base = ult
        actual, ult = p, v
    out.append({"periodo": actual, "rentabilidad": ult / base - 1})
    return out


def metricas(fechas, eq, inicial, rf, inicio, exposicion=None):
    r = rendimientos(eq, inicial)
    ex = r - rf
    anios = _anios(inicio, fechas[-1])
    cum = eq[-1] / inicial - 1
    cagr = (1 + cum) ** (1 / anios) - 1
    sd = r.std(ddof=1)
    sdx = ex.std(ddof=1)
    abajo = math.sqrt(np.mean(np.minimum(ex, 0) ** 2))
    abajo0 = math.sqrt(np.mean(np.minimum(r, 0) ** 2))
    cd = caidas(fechas, eq, inicial)
    m = {
        "patrimonio_final": float(eq[-1]), "rentabilidad_acumulada": float(cum), "cagr": float(cagr), "anios": anios,
        "volatilidad_anual": float(sd * math.sqrt(SESIONES_ANIO)),
        "sharpe_estr": float(ex.mean() / sdx * math.sqrt(SESIONES_ANIO)) if sdx else None,
        "sharpe_sin_ajuste": float(r.mean() / sd * math.sqrt(SESIONES_ANIO)) if sd else None,
        "sortino_estr": float(ex.mean() * SESIONES_ANIO / (abajo * math.sqrt(SESIONES_ANIO))) if abajo else None,
        "sortino_sin_ajuste": float(r.mean() * SESIONES_ANIO / (abajo0 * math.sqrt(SESIONES_ANIO))) if abajo0 else None,
        "calmar": float(cagr / -cd["maxima_caida"]) if cd["maxima_caida"] < 0 else None,
        "rentabilidad_estr_acumulada": float(np.prod(1 + rf) - 1),
        "mejor_sesion": float(r.max()), "peor_sesion": float(r.min()),
        "asimetria": float(_asim(r)), "curtosis": float(_curt(r)),
        **cd,
    }
    if exposicion is not None:
        e = np.asarray(exposicion, dtype=float)
        m["exposicion_media"] = float(e.mean())
        m["exposicion_maxima"] = float(e.max())
    meses = por_periodo(fechas, eq, inicial, 7)
    mr = np.array([x["rentabilidad"] for x in meses])
    m.update(meses=len(meses), meses_positivos=int((mr > 0).sum()), mejor_mes=float(mr.max()), peor_mes=float(mr.min()))
    return m, por_periodo(fechas, eq, inicial, 4), meses


def _asim(x):
    x = np.asarray(x) - np.mean(x)
    return float(np.mean(x ** 3) / np.mean(x ** 2) ** 1.5)


def _curt(x):
    x = np.asarray(x) - np.mean(x)
    return float(np.mean(x ** 4) / np.mean(x ** 2) ** 2)


# ------------------------------------------------------------------ bootstrap por bloques
_INDICES = {}


def indices_estacionarios(n, media_bloque, reps, semilla):
    """Índices del bootstrap estacionario: bloques de longitud geométrica con media `media_bloque`, circulares.
    Se guardan en memoria por (n, bloque, réplicas, semilla): son deterministas y no se modifican."""
    k = (n, media_bloque, reps, semilla)
    if k not in _INDICES:
        _INDICES[k] = _indices(n, media_bloque, reps, semilla)
    return _INDICES[k]


def _indices(n, media_bloque, reps, semilla):
    rng = np.random.default_rng(semilla)
    nuevo = rng.random((reps, n)) < 1.0 / media_bloque
    inicio = rng.integers(0, n, size=(reps, n))
    idx = np.empty((reps, n), dtype=np.int32)
    idx[:, 0] = inicio[:, 0]
    for t in range(1, n):
        idx[:, t] = np.where(nuevo[:, t], inicio[:, t], (idx[:, t - 1] + 1) % n)
    return idx


def _cagr(R, anios):
    return np.exp(np.log1p(R).sum(axis=-1) / anios) - 1


def _sharpe(X):
    return X.mean(axis=-1) / X.std(axis=-1, ddof=1) * math.sqrt(SESIONES_ANIO)


def _maxdd(R):
    eq = np.cumprod(1 + R, axis=-1)
    pico = np.maximum.accumulate(np.concatenate([np.ones(eq.shape[:-1] + (1,)), eq], axis=-1), axis=-1)[..., 1:]
    return (eq / pico - 1).min(axis=-1)


def _resumen(muestras, punto):
    q = np.percentile(muestras, [2.5, 5, 50, 95, 97.5])
    return {"punto": float(punto), "media_bootstrap": float(np.mean(muestras)), "p2_5": float(q[0]), "p5": float(q[1]),
            "mediana": float(q[2]), "p95": float(q[3]), "p97_5": float(q[4]), "prob_mayor_que_cero": float(np.mean(muestras > 0))}


def bootstrap(r, rf, anios, media_bloque, reps=10_000, semilla=20261213, r2=None):
    """Intervalos para una curva (r) o para la diferencia frente a otra (r - r2), con los mismos índices para las dos."""
    n = len(r)
    idx = indices_estacionarios(n, media_bloque, reps, semilla)
    R, F = r[idx], rf[idx]
    out = {"media_bloque_sesiones": media_bloque, "replicas": reps, "semilla": semilla}
    if r2 is None:
        out["cagr"] = _resumen(_cagr(R, anios), _cagr(r, anios))
        out["sharpe_estr"] = _resumen(_sharpe(R - F), _sharpe(r - rf))
        out["maxima_caida"] = _resumen(_maxdd(R), _maxdd(r))
        return out
    R2 = r2[idx]
    out["diferencia_cagr"] = _resumen(_cagr(R, anios) - _cagr(R2, anios), _cagr(r, anios) - _cagr(r2, anios))
    out["diferencia_sharpe_estr"] = _resumen(_sharpe(R - F) - _sharpe(R2 - F), _sharpe(r - rf) - _sharpe(r2 - rf))
    out["diferencia_media_diaria_anualizada"] = _resumen((R - R2).mean(axis=-1) * SESIONES_ANIO, (r - r2).mean() * SESIONES_ANIO)
    out["diferencia_patrimonio_final_por_eur_inicial"] = _resumen(np.prod(1 + R, axis=-1) - np.prod(1 + R2, axis=-1),
                                                                  np.prod(1 + r) - np.prod(1 + r2))
    return out


# ------------------------------------------------------------------ contrastes sin suponer independencia
def newey_west(x, retardos):
    """Media, error típico HAC (núcleo de Bartlett) y t de una serie diaria."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    u = x - x.mean()
    s = u @ u / n
    for k in range(1, retardos + 1):
        s += 2 * (1 - k / (retardos + 1)) * (u[k:] @ u[:-k]) / n
    se = math.sqrt(s / n)
    return {"media": float(x.mean()), "error_tipico": se, "t": float(x.mean() / se) if se else None, "retardos": retardos}


def media_agrupada(x, grupos_a, grupos_b=None):
    """Media con error típico agrupado (CR1) por un criterio o por dos (Cameron, Gelbach y Miller)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    u = x - x.mean()

    def var(g):
        s = defaultdict(float)
        for ui, gi in zip(u, g):
            s[gi] += ui
        G = len(s)
        return sum(v * v for v in s.values()) / n ** 2 * (G / (G - 1) if G > 1 else 1.0), G
    va, ga = var(grupos_a)
    out = {"n": n, "media": float(x.mean()), "grupos_a": ga, "error_tipico_a": math.sqrt(va)}
    if grupos_b is not None:
        vb, gb = var(grupos_b)
        vab, gab = var([f"{a}|{b}" for a, b in zip(grupos_a, grupos_b)])
        v2 = max(va + vb - vab, max(va, vb))
        out.update(grupos_b=gb, error_tipico_b=math.sqrt(vb), error_tipico_dos_vias=math.sqrt(v2),
                   t_dos_vias=float(x.mean() / math.sqrt(v2)) if v2 else None)
    return out


def sharpe_deflactado(r, n_pruebas):
    """Probabilidad de que el Sharpe diario supere el máximo esperado de `n_pruebas` estrategias sin ventaja
    (Bailey y López de Prado), con varianza del estimador 1/(T-1): un indicio con supuestos, no una prueba."""
    r = np.asarray(r, dtype=float)
    T = len(r)
    sr = r.mean() / r.std(ddof=1)
    g = 0.5772156649
    sr0 = math.sqrt(1 / (T - 1)) * ((1 - g) * _N.inv_cdf(1 - 1 / n_pruebas) + g * _N.inv_cdf(1 - 1 / (n_pruebas * math.e)))
    den = math.sqrt(max(1 - _asim(r) * sr + (_curt(r) - 1) / 4 * sr ** 2, 1e-12))
    return {"sharpe_diario": float(sr), "sharpe_umbral_diario": sr0, "pruebas": n_pruebas,
            "dsr": float(_N.cdf((sr - sr0) * math.sqrt(T - 1) / den))}


# ------------------------------------------------------------------ operaciones
def distribucion(x):
    x = np.asarray(x, dtype=float)
    q = np.percentile(x, [5, 25, 50, 75, 95])
    return {"n": len(x), "media": float(x.mean()), "desviacion": float(x.std(ddof=1)), "p5": float(q[0]), "p25": float(q[1]),
            "mediana": float(q[2]), "p75": float(q[3]), "p95": float(q[4]), "minimo": float(x.min()), "maximo": float(x.max()),
            "positivas": int((x > 0).sum()), "tasa_acierto": float((x > 0).mean())}


def concentracion(pnl, tops=(1, 5, 10, 20, 50)):
    """Resultado total de las operaciones quitando las N mejores y peso de las N mejores en el beneficio bruto."""
    p = np.sort(np.asarray(pnl, dtype=float))[::-1]
    total = float(p.sum())
    bruto = float(p[p > 0].sum())
    return {"resultado_total": total, "beneficio_bruto": bruto, "perdida_bruta": float(p[p < 0].sum()),
            "sin_las_mejores": {str(n): total - float(p[:n].sum()) for n in tops},
            "peso_de_las_mejores_en_beneficio_bruto": {str(n): float(p[:n].sum()) / bruto if bruto else None for n in tops}}


# ------------------------------------------------------------------ F2.7: regresión agrupada y pruebas múltiples
def p_normal(t):
    """p-valor bilateral de un estadístico t con la aproximación normal (muchos grupos)."""
    return None if t is None else float(2 * (1 - _N.cdf(abs(t))))


def _gamma_q(a, x):
    """Gamma incompleta regularizada superior Q(a, x) (serie o fracción continua, Numerical Recipes)."""
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1:
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(1000):
            ap += 1
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-15:
                break
        return 1.0 - s * math.exp(-x + a * math.log(x) - gln)
    b = x + 1 - a
    c, d = 1e300, 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1.0 / d
        h *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def chi2_sf(x, gl):
    return float(_gamma_q(gl / 2.0, x / 2.0))


def holm(p):
    """p-valores ajustados por Holm (None se conserva)."""
    idx = [i for i, v in enumerate(p) if v is not None]
    orden = sorted(idx, key=lambda i: p[i])
    m = len(orden)
    out = [None] * len(p)
    acum = 0.0
    for k, i in enumerate(orden):
        acum = max(acum, min(1.0, (m - k) * p[i]))
        out[i] = acum
    return out


def benjamini_hochberg(p):
    idx = [i for i, v in enumerate(p) if v is not None]
    orden = sorted(idx, key=lambda i: p[i])
    m = len(orden)
    out = [None] * len(p)
    prev = 1.0
    for k in range(m - 1, -1, -1):
        i = orden[k]
        prev = min(prev, p[i] * m / (k + 1))
        out[i] = min(1.0, prev)
    return out


def ols_agrupada(y, X, nombres, grupos_a, grupos_b):
    """MCO con errores agrupados en dos dimensiones (Cameron, Gelbach y Miller, corrección CR1 por dimensión).
    Devuelve coeficientes, errores, t y la matriz de covarianzas. Descriptivo: asociación, no causalidad."""
    y = np.asarray(y, dtype=float)
    X = np.asarray(X, dtype=float)
    n, k = X.shape
    XtX_inv = np.linalg.pinv(X.T @ X)
    b = XtX_inv @ X.T @ y
    u = y - X @ b

    def carne(g):
        s = defaultdict(lambda: np.zeros(k))
        for i, gi in enumerate(g):
            s[gi] += X[i] * u[i]
        G = len(s)
        m = sum(np.outer(v, v) for v in s.values())
        c = (G / (G - 1)) * ((n - 1) / (n - k)) if G > 1 else 1.0
        return c * m, G
    ma, ga = carne(grupos_a)
    mb, gb = carne(grupos_b)
    mab, _ = carne([f"{a}|{c}" for a, c in zip(grupos_a, grupos_b)])
    V = XtX_inv @ (ma + mb - mab) @ XtX_inv
    w, Q = np.linalg.eigh((V + V.T) / 2)
    V = Q @ np.diag(np.clip(w, 0, None)) @ Q.T  # proyección a semidefinida positiva si hiciera falta
    se = np.sqrt(np.clip(np.diag(V), 0, None))
    r2 = 1 - float(u @ u) / float(((y - y.mean()) ** 2).sum())
    return {"n": n, "k": k, "grupos_a": ga, "grupos_b": gb, "r2": r2,
            "coeficientes": [{"variable": nm, "coef": float(bi), "error_tipico": float(si),
                              "t": float(bi / si) if si > 0 else None, "p": p_normal(float(bi / si)) if si > 0 else None}
                             for nm, bi, si in zip(nombres, b, se)],
            "_b": b, "_V": V}


def wald(b, V, cols):
    """Contraste conjunto de que los coeficientes `cols` son cero (chi-cuadrado)."""
    bb = b[cols]
    VV = V[np.ix_(cols, cols)]
    W = float(bb @ np.linalg.pinv(VV) @ bb)
    gl = int(np.linalg.matrix_rank(VV))
    return {"chi2": W, "gl": gl, "p": chi2_sf(W, gl) if gl else None}
