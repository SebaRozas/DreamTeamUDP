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

# Regla de Taylor: especificación principal. Responde a las expectativas de inflación a 11 meses,
# a la actividad y a la depreciación esperada, con suavizamiento (TPM rezagada). Sigue la función
# de reacción preferida de Apablaza y Villena (2026, OCEC UDP, DT N°44), en frecuencia mensual.
X_COLS_TAYLOR = ["TPM_lag1", "brecha_e_lag1", "imacec_lag2", "dep_lag1"]

# Especificación inicial (expectativas a 23 meses, inflación observada y Fed), para comparar
X_COLS_TAYLOR_INICIAL = ["TPM_lag1", "brecha_pi_lag2", "brecha_e_lag1", "imacec_lag2", "fed_lag1"]


def variables_taylor(base, col_expectativas="EEE_11m"):
    """Variables candidatas de la regla, cada una con su rezago de publicación.

    IPC e Imacec entran con 2 meses (se publican con ~1 mes de desfase). Las variables de la
    EEE (expectativas de inflación y depreciación esperada) y la Fed entran con 1 mes.
    `base` debe tener TPM, IPC_ia, Imacec_ia, FedFunds, dep_esperada y la columna de expectativas.
    """
    return pd.DataFrame({
        "TPM_lag1": base["TPM"].shift(1),
        "brecha_pi_lag2": (base["IPC_ia"] - META).shift(2),
        "brecha_e_lag1": (base[col_expectativas] - META).shift(1),
        "imacec_lag2": base["Imacec_ia"].shift(2),
        "fed_lag1": base["FedFunds"].shift(1),
        "dep_lag1": base["dep_esperada"].shift(1),
    })


def construir_datos_taylor(df, col_expectativas="EEE_11m"):
    """TPM y variables de la regla a partir del panel mensual.

    La depreciación esperada es el tipo de cambio esperado a 11 meses (EEE) menos el
    observado, en pesos por dólar: positiva cuando el mercado espera que el peso se deprecie.
    """
    base = df.assign(dep_esperada=df["TCN_11m"] - df["Dolar"])
    return pd.concat([df["TPM"], variables_taylor(base, col_expectativas)], axis=1).dropna()


def crear_predictor_taylor(cols=X_COLS_TAYLOR):
    """Regla de Taylor por MCO con las variables `cols`. Los errores Newey-West no cambian el pronóstico."""
    cols = list(cols)

    def ajustar_predecir(train, test):
        modelo = sm.OLS(train["TPM"], sm.add_constant(train[cols])).fit()
        return modelo.predict(sm.add_constant(test[cols], has_constant="add"))

    return ajustar_predecir


predictor_taylor = crear_predictor_taylor()   # especificación principal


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
PIB_IPOM_RANGO = {2026: (0.25, 0.75), 2027: (2.0, 3.0), 2028: (2.25, 3.25)}   # Tabla 3, rangos de crecimiento del PIB
PIB_IPOM = {a: (lo + hi) / 2 for a, (lo, hi) in PIB_IPOM_RANGO.items()}         # centro de cada rango
FED_IPOM = {2026: 3.8, 2027: 4.0, 2028: 3.8}       # Tabla II.2, promedio anual (rango superior)
INFLACION_LARGO_PLAZO = 3.0                        # Tabla 1: IPC "en torno a 2 años" = 3,0% (meta)
DEPRECIACION_ESPERADA_IPOM = 0.0                   # Tipo de cambio real en su valor de largo plazo (IPoM)
TASA_NEUTRAL_BCCH = 4.25                           # TPM neutral nominal, IPoM dic-2025, Recuadro II.2 (rango 3,75-4,75%)
MESES_CONVERGENCIA_EXPECTATIVAS = 12               # meses en que las expectativas pasan del último dato a la trayectoria del IPoM


def trayectoria_inflacion(df, hasta):
    """IPC anual mensual: línea recta entre el último dato real y las anclas del IPoM; 3% después."""
    ultimo = df.index[-1]
    inflacion = pd.Series(np.nan, index=pd.period_range(ultimo, hasta, freq="M"))
    inflacion[ultimo] = df.loc[ultimo, "IPC_ia"]
    for mes, valor in ANCLAS_INFLACION_IPOM.items():
        inflacion[pd.Period(mes, freq="M")] = valor
    inflacion[inflacion.index > pd.Period(max(ANCLAS_INFLACION_IPOM), freq="M")] = INFLACION_LARGO_PLAZO
    return inflacion.interpolate()


def supuestos_ipom(df, horizonte=24):
    """Trayectoria mensual de las variables de la regla según el escenario central del IPoM.

    - Inflación (IPC_ia): línea recta entre el último dato real y las anclas del IPoM.
    - Expectativas a 11 meses (EEE_11m): parten del último dato de la encuesta y convergen en 12 meses
      a la inflación que el IPoM proyecta 11 meses más adelante (el mercado termina esperando lo mismo
      que proyecta el Banco Central, sin un salto artificial el primer mes).
    - Imacec y Fed: valor anual del IPoM para cada mes del año.
    - Depreciación esperada: cero. El IPoM supone que el tipo de cambio real se ubica en sus valores
      de largo plazo, sin depreciación esperada. Mantener el último dato (-58 pesos en sep-2026, bajo
      el percentil 10 histórico) llevaría la proyección a una TPM de largo plazo de 1,3%.
    """
    ultimo = df.index[-1]
    meses = pd.period_range(ultimo + 1, periods=horizonte, freq="M")
    inflacion = trayectoria_inflacion(df, hasta=meses[-1] + 11)
    # Peso del último dato observado: baja linealmente de 1 a 0 en MESES_CONVERGENCIA_EXPECTATIVAS meses
    peso_ultimo = np.clip(1 - np.arange(1, horizonte + 1) / MESES_CONVERGENCIA_EXPECTATIVAS, 0, 1)
    return pd.DataFrame({
        "IPC_ia": inflacion.loc[meses].values,
        "EEE_11m": peso_ultimo * df.loc[ultimo, "EEE_11m"] + (1 - peso_ultimo) * inflacion.loc[meses + 11].values,
        "Imacec_ia": [PIB_IPOM[m.year] for m in meses],
        "FedFunds": [FED_IPOM[m.year] for m in meses],
        "dep_esperada": DEPRECIACION_ESPERADA_IPOM,
    }, index=meses)


def proyectar_taylor(modelo, df, supuestos, cols=X_COLS_TAYLOR, col_expectativas="EEE_11m"):
    """Proyección recursiva de la TPM con la regla estimada (`modelo` o sus coeficientes, sobre `cols`).

    Cada mes usa la TPM proyectada el mes anterior; las demás variables salen de los datos
    reales mientras existen y, después, de los supuestos, siempre con su rezago de publicación.
    """
    real = df.assign(dep_esperada=df["TCN_11m"] - df["Dolar"])
    base = pd.concat([real[["TPM", "IPC_ia", col_expectativas, "Imacec_ia", "FedFunds", "dep_esperada"]],
                      supuestos])
    b = modelo.params if hasattr(modelo, "params") else modelo   # acepta el modelo o sus coeficientes
    for t in supuestos.index:
        x = variables_taylor(base.loc[:t], col_expectativas).loc[t, cols]
        base.loc[t, "TPM"] = b["const"] + (b[cols] * x).sum()
    return base.loc[supuestos.index, "TPM"].astype(float)


# Dispersión de la Encuesta de Expectativas Económicas de septiembre 2026 (BCCh, recepción 9-sep-2026):
# inflación esperada (variación 12 meses) a 11 y 23 meses, mediana y deciles 1 y 9 de 48 respuestas
EEE_DISPERSION = {
    "11 meses": {"mediana": 3.30, "decil 1": 2.90, "decil 9": 3.60},
    "23 meses": {"mediana": 3.00, "decil 1": 3.00, "decil 9": 3.20},
}


def shocks_expectativas(horizonte=24, meses_transicion=12):
    """Desvío de las expectativas a 11 meses en los escenarios alto y bajo, mes a mes.

    El escenario alto supone que el mercado se alinea con el decil 9 de la EEE y el bajo con el
    decil 1, medidos como distancia a la mediana. El primer mes se usa la dispersión a 11 meses;
    en 12 meses se pasa linealmente a la dispersión a 23 meses (la expectativa a 11 meses de dentro
    de un año corresponde a la de 23 meses de hoy) y se mantiene después.
    """
    d11, d23 = EEE_DISPERSION["11 meses"], EEE_DISPERSION["23 meses"]
    peso_11 = np.clip(1 - np.arange(0, horizonte) / meses_transicion, 0, 1)
    alto = peso_11 * (d11["decil 9"] - d11["mediana"]) + (1 - peso_11) * (d23["decil 9"] - d23["mediana"])
    bajo = peso_11 * (d11["decil 1"] - d11["mediana"]) + (1 - peso_11) * (d23["decil 1"] - d23["mediana"])
    return pd.DataFrame({"Alto": alto, "Bajo": bajo})


def escenarios_ipom(df, horizonte=24):
    """Supuestos del escenario central y de los dos escenarios de riesgo del corredor de TPM del IPoM.

    - Alto (límite superior del corredor): inflación más persistente y economía más dinámica.
      Expectativas a 11 meses en el decil 9 de la EEE y PIB en el techo del rango del IPoM.
    - Bajo (límite inferior): demanda interna más débil y menores presiones inflacionarias.
      Expectativas en el decil 1 de la EEE y PIB en el piso del rango del IPoM.
    """
    central = supuestos_ipom(df, horizonte)
    shocks = shocks_expectativas(horizonte)
    shocks.index = central.index
    alto, bajo = central.copy(), central.copy()
    alto["EEE_11m"] += shocks["Alto"]
    bajo["EEE_11m"] += shocks["Bajo"]
    alto["Imacec_ia"] = [PIB_IPOM_RANGO[m.year][1] for m in central.index]
    bajo["Imacec_ia"] = [PIB_IPOM_RANGO[m.year][0] for m in central.index]
    return {"Central": central, "Alto": alto, "Bajo": bajo}, shocks


def anclar_a_neutral(modelo, neutral=TASA_NEUTRAL_BCCH, imacec_largo_plazo=PIB_IPOM[2028],
                     dep_largo_plazo=DEPRECIACION_ESPERADA_IPOM):
    """Coeficientes de la regla con la constante ajustada para que converja a la tasa neutral.

    La constante estimada resume el promedio de la muestra 2011-2026, con muchos años de TPM baja,
    y lleva a la regla a una tasa de largo plazo de ~3,15% (Apablaza y Villena, 2026, obtienen
    3,14% y la interpretan igual: un intercepto de la muestra, no una tasa neutral). Para proyectar
    se reemplaza por la que hace que, con las expectativas en la meta, la actividad en su supuesto
    de largo plazo y sin depreciación esperada, la TPM converja a la tasa neutral del Banco Central.
    Los coeficientes de respuesta no cambian.
    """
    b = modelo.params.copy()
    b["const"] = (neutral * (1 - b["TPM_lag1"])
                  - b["imacec_lag2"] * imacec_largo_plazo
                  - b["dep_lag1"] * dep_largo_plazo)
    return b
