# Se genera desde la base SQL con `python src/dashboard.py`
# se guarda como imagen en dashboard/ para incluirlo en la presentación.
import matplotlib.pyplot as plt

import config
from preparacion import cargar_panel_mensual

df = cargar_panel_mensual()
df.index = df.index.to_timestamp()
df["Diferencial"] = df["TPM"] - df["FedFunds"]  # indicador derivado: TPM - Fed, en pp

fig, ax = plt.subplots(2, 2, figsize=(14, 8))
fig.suptitle("Monitor de coyuntura: TPM Chile", fontsize=15, fontweight="bold")

# 1. Serie principal con el último dato destacado
tpm = df["TPM"].dropna()
ax[0, 0].plot(tpm.index, tpm, color="tab:blue", linewidth=2)
ax[0, 0].scatter(tpm.index[-1], tpm.iloc[-1], color="red", zorder=3)
ax[0, 0].annotate(f"{tpm.iloc[-1]:.2f}% ({tpm.index[-1]:%b %Y})", (tpm.index[-1], tpm.iloc[-1]),
                  xytext=(-90, -30), textcoords="offset points", color="red")
ax[0, 0].set_title("Tasa de Política Monetaria (%)")

# 2. Inflación frente a la meta (3%) y el rango de tolerancia (2%-4%)
ax[0, 1].plot(df.index, df["IPC_ia"], label="IPC")
ax[0, 1].plot(df.index, df["IPC_SV_ia"], label="IPC sin volátiles")
ax[0, 1].plot(df.index, df["EEE_23m"], label="Expectativas 23 meses", linestyle="--")
ax[0, 1].axhspan(2, 4, color="gray", alpha=0.15, label="Rango meta 2%-4%")
ax[0, 1].axhline(3, color="gray")
ax[0, 1].set_title("Inflación, variación en 12 meses (%)")
ax[0, 1].legend(fontsize=8)

# 3. Diferencial con la Fed: si se estrecha, presiona al peso y a la inflación importada
ax[1, 0].plot(df.index, df["Diferencial"], color="tab:purple")
ax[1, 0].axhline(0, color="gray")
ax[1, 0].set_title("Diferencial TPM - Fed Funds (pp)")

# 4. Actividad y mercado laboral
ax[1, 1].plot(df.index, df["Imacec_NM_ia"], label="Imacec no minero (var. 12 meses)")
ax[1, 1].plot(df.index, df["Desempleo"], label="Desempleo (%)")
ax[1, 1].axhline(0, color="gray")
ax[1, 1].set_title("Actividad y empleo (%)")
ax[1, 1].legend(fontsize=8)

for a in ax.flat:
    a.grid(alpha=0.3)

fig.text(0.01, 0.01, "Fuente: Banco Central de Chile y FRED, base coyuntura.db", fontsize=8)
plt.tight_layout(rect=[0, 0.02, 1, 0.96])

salida = config.RAIZ / "dashboard"
salida.mkdir(exist_ok=True)
plt.savefig(salida / "dashboard_coyuntura.png", dpi=150)
print("Dashboard guardado en", salida / "dashboard_coyuntura.png")
plt.show()