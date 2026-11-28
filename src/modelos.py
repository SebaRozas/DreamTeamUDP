"""
Modelos de pronóstico de la TPM que se comparan en la evaluación fuera de muestra.

Cada modelo se entrega como una función ajustar_predecir(train, test), el formato que
recibe walk_forward() de src/evaluacion.py: estima con `train` y devuelve el pronóstico
a un mes para cada fila de `test`.
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import norm
from statsmodels.tsa.statespace.sarimax import SARIMAX

META = 3.0

# Regla de Taylor: variables con sus rezagos de publicación
X_COLS_TAYLOR = ["TPM_lag1", "brecha_pi_lag2", "brecha_e_lag1", "imacec_lag2", "fed_lag1"]


def construir_datos_taylor(df):
    """Arma la TPM y las variables de la regla con sus rezagos de publicación.

    IPC e Imacec entran con 2 meses (se publican con ~1 mes de desfase); expectativas
    (EEE) y Fed Funds con 1 mes; la TPM rezagada recoge el suavizamiento.
    """
    X = pd.DataFrame({
        "TPM_lag1": df["TPM"].shift(1),
        "brecha_pi_lag2": (df["IPC_ia"] - META).shift(2),
        "brecha_e_lag1": (df["EEE_23m"] - META).shift(1),
        "imacec_lag2": df["Imacec_ia"].shift(2),
        "fed_lag1": df["FedFunds"].shift(1),
    })
    return pd.concat([df["TPM"], X], axis=1).dropna()


def predictor_taylor(train, test):
    """Regla de Taylor por MCO. Los errores Newey-West no cambian el pronóstico."""
    modelo = sm.OLS(train["TPM"], sm.add_constant(train[X_COLS_TAYLOR])).fit()
    return modelo.predict(sm.add_constant(test[X_COLS_TAYLOR], has_constant="add"))


def crear_predictor_arima(order=(2, 1, 1), reestimar_cada_mes=False):
    """ARIMA(2,1,1) para la TPM (orden elegido por AIC con el período de entrenamiento).

    Las especificaciones con componente estacional se descartaron por AIC: la TPM no
    tiene estacionalidad, porque la fija el Consejo según la coyuntura y no según el mes.

    reestimar_cada_mes=False: estima una vez por bloque, igual que la regla de Taylor,
        y pronostica cada mes con los parámetros fijos y la TPM observada hasta el mes anterior.
    reestimar_cada_mes=True: reestima todos los meses.
    """
    def ajustar_predecir(train, test):
        opciones = dict(order=order, enforce_stationarity=False, enforce_invertibility=False)
        if reestimar_cada_mes:
            historia, preds = train["TPM"].copy(), []
            for fecha, valor in test["TPM"].items():
                res = SARIMAX(historia, **opciones).fit(disp=False)
                preds.append(float(res.forecast(steps=1).iloc[0]))
                historia.loc[fecha] = valor          # el dato real entra recién después de pronosticar
            return pd.Series(preds, index=test.index)

        res = SARIMAX(train["TPM"], **opciones).fit(disp=False)
        serie = pd.concat([train["TPM"], test["TPM"]])
        # Mismos parámetros sobre la serie extendida; get_prediction sin dynamic = pronóstico
        # a un paso: cada mes usa solo la TPM observada hasta el mes anterior
        res_ext = res.apply(serie)
        pred = res_ext.get_prediction(start=len(train), end=len(serie) - 1).predicted_mean
        return pd.Series(np.asarray(pred), index=test.index)

    return ajustar_predecir


def clark_west(y, f_bench, f_modelo, maxlags=12):
    """Test de Clark y West (2007) para modelos anidados.

    Devuelve (estadístico t, p-valor). p < 0,05: el modelo grande pronostica
    significativamente mejor que el benchmark contenido en él.
    """
    y, f_bench, f_modelo = (np.asarray(v, dtype=float) for v in (y, f_bench, f_modelo))
    f_cw = (y - f_bench) ** 2 - ((y - f_modelo) ** 2 - (f_bench - f_modelo) ** 2)
    reg = sm.OLS(f_cw, np.ones(len(f_cw))).fit(cov_type="HAC", cov_kwds={"maxlags": maxlags})
    t_stat = reg.tvalues[0]
    return t_stat, 1 - norm.cdf(t_stat)


# Escenario central del IPoM de septiembre 2026 (Banco Central de Chile, cierre estadístico 2-sep-2026)
ANCLAS_INFLACION_IPOM = {   # IPC, variación anual (%)
    "2026-12": 4.3,         # Tabla 1, IPC diciembre 2026
    "2027-06": 3.0,         # Resumen: "del orden de 3% en el segundo trimestre de 2027"
    "2027-12": 2.8,         # Tabla 1, IPC diciembre 2027
    "2028-12": 3.0,         # Tabla 1, IPC diciembre 2028
}
EEE_IPOM = 3.0                                     # Resumen: expectativas a 2 años en torno a 3%
PIB_IPOM = {2026: 0.5, 2027: 2.5, 2028: 2.75}      # Tabla 3, centro de cada rango de crecimiento
FED_IPOM = {2026: 3.8, 2027: 4.0, 2028: 3.8}       # Tabla II.2, promedio anual (rango superior)


def supuestos_ipom(df, horizonte=24):
    """Trayectoria mensual de las variables de la regla según el escenario central del IPoM.

    Inflación: línea recta entre el último dato real y las anclas del IPoM.
    Expectativas: constante. Imacec y Fed: valor anual del IPoM para cada mes del año.
    """
    ultimo = df.index[-1]
    meses = pd.period_range(ultimo + 1, periods=horizonte, freq="M")
    fin = max(meses[-1], pd.Period(max(ANCLAS_INFLACION_IPOM), freq="M"))
    inflacion = pd.Series(np.nan, index=pd.period_range(ultimo, fin, freq="M"))
    inflacion[ultimo] = df.loc[ultimo, "IPC_ia"]
    for mes, valor in ANCLAS_INFLACION_IPOM.items():
        inflacion[pd.Period(mes, freq="M")] = valor
    inflacion = inflacion.interpolate()
    return pd.DataFrame({
        "IPC_ia": inflacion.loc[meses],
        "EEE_23m": EEE_IPOM,
        "Imacec_ia": [PIB_IPOM[m.year] for m in meses],
        "FedFunds": [FED_IPOM[m.year] for m in meses],
    }, index=meses)
