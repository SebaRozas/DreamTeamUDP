# Dashboard de coyuntura y pronóstico: se genera desde la base SQL con `python src/dashboard.py`
# y se guarda como imagen en dashboard/ para incluirlo en la presentación.
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

import config
from preparacion import cargar_panel_mensual
from evaluacion import walk_forward, benchmark_ingenuo
from modelos import (construir_datos_taylor, predictor_taylor, supuestos_ipom, proyectar_taylor,
                     anclar_a_neutral, X_COLS_TAYLOR)

INICIO_TEST = "2023-07"   # misma partición que los notebooks de modelos
HORIZONTE = 24

df = cargar_panel_mensual()

# Pronóstico con la regla de Taylor (mismo procedimiento que notebooks/05_evaluacion_proyeccion.ipynb)
datos = construir_datos_taylor(df)
inicio_oos = datos.index.get_loc(pd.Period(INICIO_TEST, freq="M"))
pred_taylor = walk_forward(datos, inicio_oos, predictor_taylor, paso=12)
pred_ingenuo = benchmark_ingenuo(datos["TPM"]).loc[pred_taylor.index]

modelo = sm.OLS(datos["TPM"], sm.add_constant(datos[X_COLS_TAYLOR])).fit()
b = anclar_a_neutral(modelo)
proy = proyectar_taylor(b, df, supuestos_ipom(df, horizonte=HORIZONTE))
# Intervalo del 95%: el error se acumula a través de la TPM rezagada
h = np.arange(1, HORIZONTE + 1)
de = np.sqrt(modelo.scale) * np.sqrt((1 - b["TPM_lag1"] ** (2 * h)) / (1 - b["TPM_lag1"] ** 2))

df.index = df.index.to_timestamp()
df["Diferencial"] = df["TPM"] - df["FedFunds"]  # indicador derivado: TPM - Fed, en pp

fig = plt.figure(figsize=(14, 12), layout="constrained")  # ajusta márgenes al guardar
gs = fig.add_gridspec(3, 2)
ax1, ax2 = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])
ax3, ax4 = fig.add_subplot(gs[1, 0]), fig.add_subplot(gs[1, 1])
ax5 = fig.add_subplot(gs[2, :])
fig.suptitle("Monitor de coyuntura y proyección: TPM Chile", fontsize=15, fontweight="bold")

# 1. Serie principal con el último dato destacado
tpm = df["TPM"].dropna()
ax1.plot(tpm.index, tpm, color="tab:blue", linewidth=2)
ax1.scatter(tpm.index[-1], tpm.iloc[-1], color="red", zorder=3)
ax1.annotate(f"{tpm.iloc[-1]:.2f}% ({tpm.index[-1]:%b %Y})", (tpm.index[-1], tpm.iloc[-1]),
             xytext=(-90, -30), textcoords="offset points", color="red")
ax1.set_title("Tasa de Política Monetaria (%)")

# 2. Inflación frente a la meta (3%) y el rango de tolerancia (2%-4%)
ax2.plot(df.index, df["IPC_ia"], label="IPC")
ax2.plot(df.index, df["IPC_SV_ia"], label="IPC sin volátiles")
ax2.plot(df.index, df["EEE_11m"], label="Expectativas 11 meses", linestyle="--")
ax2.axhspan(2, 4, color="gray", alpha=0.15, label="Rango meta 2%-4%")
ax2.axhline(3, color="gray")
ax2.set_title("Inflación, variación en 12 meses (%)")
ax2.legend(fontsize=8)

# 3. Diferencial con la Fed: si se estrecha, presiona al peso y a la inflación importada
ax3.plot(df.index, df["Diferencial"], color="tab:purple")
ax3.axhline(0, color="gray")
ax3.set_title("Diferencial TPM - Fed Funds (pp)")

# 4. Actividad y mercado laboral
ax4.plot(df.index, df["Imacec_NM_ia"], label="Imacec no minero (var. 12 meses)")
ax4.plot(df.index, df["Desempleo"], label="Desempleo (%)")
ax4.axhline(0, color="gray")
ax4.set_title("Actividad y empleo (%)")
ax4.legend(fontsize=8)

# 5. Pronóstico: evaluación fuera de muestra y proyección a 24 meses frente al benchmark ingenuo
hist = df["TPM"].loc["2021-01":]
x_oos, x_proy = pred_taylor.index.to_timestamp(), proy.index.to_timestamp()
ax5.plot(hist.index, hist, color="black", linewidth=2, label="TPM observada")
ax5.plot(x_oos, pred_ingenuo, color="gray", linestyle=":", label="Benchmark ingenuo (fuera de muestra)")
ax5.plot(x_oos, pred_taylor, color="tab:orange", linestyle="--", label="Regla de Taylor (fuera de muestra)")
ax5.plot(x_proy, proy, color="tab:orange", linewidth=2, label="Proyección regla de Taylor (escenario IPoM)")
ax5.fill_between(x_proy, proy - 1.96 * de, proy + 1.96 * de, color="tab:orange", alpha=0.15,
                 label="Intervalo 95%")
ax5.plot(x_proy, [tpm.iloc[-1]] * HORIZONTE, color="gray", linestyle=":")  # ingenuo: la TPM no cambia
ax5.axvline(pd.Period(INICIO_TEST, freq="M").to_timestamp(), color="gray", linewidth=1)
ax5.axvline(tpm.index[-1], color="gray", linewidth=1)
ax5.annotate(f"{proy.iloc[-1]:.2f}% ({proy.index[-1].strftime('%b %Y')})", (x_proy[-1], proy.iloc[-1]),
             xytext=(-60, 20), textcoords="offset points", color="tab:orange")
ax5.set_title("Pronóstico de la TPM: evaluación fuera de muestra (desde jul 2023) y proyección a 24 meses (%)")
ax5.set_ylim(-3, 12)
ax5.legend(fontsize=8, loc="lower center", ncol=3)

for a in [ax1, ax2, ax3, ax4, ax5]:
    a.grid(alpha=0.3)

fig.supxlabel("Fuente: Banco Central de Chile y FRED, base coyuntura.db. Proyección: regla de Taylor "
              "con supuestos del IPoM septiembre 2026.", fontsize=8)

salida = config.RAIZ / "dashboard"
salida.mkdir(exist_ok=True)
fig.set_size_inches(14, 12)  # la ventana puede achicar la figura para que quepa en la pantalla
plt.savefig(salida / "dashboard_coyuntura.png", dpi=150)
print("Dashboard guardado en", salida / "dashboard_coyuntura.png")
plt.show()