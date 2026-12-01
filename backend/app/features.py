import numpy as np
import pandas as pd

from .errors import DataError

VENTANA = 20
LAGS = [f"lag_{k}" for k in range(VENTANA)]
CONTRATO = {"version": "features-v1", "lags": LAGS, "indicadores": ["dist_sma20", "vol20"],
            "definicion": "lag_k = close[t-k]/close[t-k-1]-1; dist_sma20 = close/SMA20(close)-1; vol20 = std muestral (ddof=1) de los últimos 20 rendimientos, sin anualizar"}


def validar_velas(velas: pd.DataFrame) -> pd.DataFrame:
    if velas is None or len(velas) == 0:
        raise DataError("No hay velas: el conjunto de datos está vacío. Verifique la fuente de datos y el símbolo.")
    columnas = {"open_time", "close"}
    if not columnas.issubset(velas.columns):
        raise DataError(f"Faltan columnas {sorted(columnas - set(velas.columns))}; se recibieron {list(velas.columns)}.")
    v = velas.sort_values("open_time").reset_index(drop=True)
    if v.open_time.duplicated().any():
        raise DataError(f"Hay {int(v.open_time.duplicated().sum())} velas con fecha duplicada; corrija la fuente.")
    cierre = v.close.to_numpy(dtype=float)
    if not np.isfinite(cierre).all() or (cierre <= 0).any():
        raise DataError("Hay cierres no finitos o no positivos; no se puede calcular el pronóstico.")
    paso = np.diff(v.open_time.to_numpy())
    if len(paso) and (paso != paso[0]).any():
        raise DataError("Hay huecos en el calendario continuo de velas; no se rellenan datos faltantes.")
    return v


def construir(velas: pd.DataFrame) -> dict:
    v = validar_velas(velas)
    if len(v) < VENTANA + 1:
        raise DataError(f"Ventana insuficiente: se requieren {VENTANA + 1} cierres y se recibieron {len(v)}.")
    cierre = v.close.to_numpy(dtype=float)
    rend = cierre[1:] / cierre[:-1] - 1
    lags = rend[::-1][:VENTANA]
    ult = cierre[-VENTANA:]
    out = {"lags": lags, "dist_sma20": float(cierre[-1] / ult.mean() - 1), "vol20": float(np.std(rend[-VENTANA:], ddof=1)),
           "close": float(cierre[-1]), "open_time": int(v.open_time.iloc[-1])}
    if not (np.isfinite(lags).all() and np.isfinite(out["dist_sma20"]) and np.isfinite(out["vol20"])):
        raise DataError("Las variables calculadas no son finitas.")
    return out
