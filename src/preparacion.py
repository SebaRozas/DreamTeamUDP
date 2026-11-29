# Base mensual del proyecto: la usan todos los notebooks para que las cifras coincidan.
import sqlite3
import pandas as pd
import config

# Nombres cortos por código (buscar por palabras confundía la TPM con la Fed)
NOMBRES = {
    "F022.TPM.TIN.D001.NO.Z.D": "TPM",
    "F089.IPC.V12.15.M": "EEE_23m",
    "F089.IPC.V12.14.M": "EEE_11m",
    "F089.TCN.PRE.14.M": "TCN_11m",
    "F032.IMC.IND.Z.Z.EP18.Z.Z.0.M": "Imacec",
    "F032.IMC.IND.Z.Z.EP18.N03.Z.0.M": "Imacec_NM",
    "F049.DES.TAS.INE9.10.M": "Desempleo",
    "F073.TCO.PRE.Z.D": "Dolar",
    "F019.PPB.PRE.40.M": "Cobre",
    "F074.IPC.IND.Z.EP23.C.M": "IPC",
    "G073.IPCSV.IND.2023.M": "IPC_SV",
    "FEDFUNDS": "FedFunds",
    "DCOILWTICO": "WTI",
    "CPIAUCSL": "CPI_US",
}


def cargar_panel_mensual():
    conn = sqlite3.connect(config.RUTA_DB)
    obs = pd.read_sql_query("SELECT id_serie, fecha, valor FROM observaciones", conn)
    conn.close()

    obs["fecha"] = pd.to_datetime(obs["fecha"])
    df = obs.pivot(index="fecha", columns="id_serie", values="valor").sort_index()

    df = df.rename(columns=NOMBRES)[list(NOMBRES.values())]
    df.columns.name = None

    # De diario a mensual:
    # - Dólar y WTI: promedio del mes, que es lo que se usa para indicadores macro.
    # - TPM: último dato del mes, porque es la tasa vigente al cierre; el promedio
    #   mezclaría la tasa anterior y la nueva en los meses con reunión de política.
    # Las series mensuales tienen un dato por mes, así que mean() no las altera.
    mensual = df.resample("ME").mean()
    mensual["TPM"] = df["TPM"].resample("ME").last()
    df = mensual
    df.index = df.index.to_period("M")

    # CPI EE.UU. de octubre 2025 no se publicó (cierre del gobierno de EE.UU.).
    # Se arrastra el dato anterior (ffill con límite de 1 mes) en vez de bfill o
    # interpolar: esos usan el dato siguiente y meterían información futura.
    df["CPI_US"] = df["CPI_US"].ffill(limit=1)

    # Variación interanual solo en índices; las tasas quedan en nivel
    for col in ["IPC", "IPC_SV", "CPI_US", "Imacec", "Imacec_NM"]:
        df[col + "_ia"] = 100 * (df[col] / df[col].shift(12) - 1)

    # Muestra común: todas las columnas parten y terminan en el mismo mes.
    # Inicio: 2011-01, primer mes con variaciones interanuales (necesitan 12 meses previos).
    # Fin: último mes en que todas las series ya están publicadas (el Imacec sale
    # con ~1 mes de rezago, así que el mes más reciente suele venir incompleto).
    completos = df.dropna().index
    df = df.loc[completos[0]:completos[-1]]
    assert not df.isna().any().any(), "Quedaron faltantes dentro de la muestra común"
    return df


if __name__ == "__main__":
    print(cargar_panel_mensual().tail(6).round(2))