import time

import httpx
import pandas as pd

from .errors import DataError, MarketUnavailable, RateLimited, StaleData

COLUMNAS = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume"]
MS_DIA = 86_400_000


class MexcFeed:
    """Solo datos públicos: este cliente únicamente hace GET /api/v3/klines. No existe ninguna ruta de órdenes."""

    def __init__(self, base_url: str, symbol: str, interval: str = "1d", cliente: httpx.Client | None = None, reloj=time.time):
        self.base, self.symbol, self.interval = base_url.rstrip("/"), symbol, interval
        self.http = cliente or httpx.Client(timeout=15.0)
        self.reloj = reloj

    def cerradas(self, limite: int = 100) -> pd.DataFrame:
        try:
            r = self.http.get(f"{self.base}/api/v3/klines", params={"symbol": self.symbol, "interval": self.interval, "limit": limite})
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise MarketUnavailable(f"MEXC no respondió ({type(exc).__name__}). Revise la conexión o reintente más tarde.") from exc
        if r.status_code == 429:
            raise RateLimited("MEXC devolvió 429 (límite de solicitudes). Se esperará antes de reintentar.")
        if r.status_code >= 500:
            raise MarketUnavailable(f"MEXC devolvió HTTP {r.status_code}; el servicio no está disponible.")
        if r.status_code != 200:
            raise DataError(f"MEXC rechazó la consulta (HTTP {r.status_code}) para {self.symbol} {self.interval}: {r.text[:120]}")
        try:
            filas = r.json()
            df = pd.DataFrame([f[:8] for f in filas], columns=COLUMNAS)
            df = df.astype({c: "float64" for c in ["open", "high", "low", "close", "volume", "quote_volume"]})
            df[["open_time", "close_time"]] = df[["open_time", "close_time"]].astype("int64")
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            raise DataError(f"Respuesta de MEXC con formato inesperado: {exc}") from exc
        ahora_ms = int(self.reloj() * 1000)
        df = df[df.close_time < ahora_ms].reset_index(drop=True)
        return df


class CsvFeed:
    def __init__(self, ruta: str):
        d = pd.read_csv(ruta, parse_dates=["fecha"])
        t = d.fecha.dt.tz_convert("UTC") if d.fecha.dt.tz is not None else d.fecha.dt.tz_localize("UTC")
        self.df = pd.DataFrame({"open_time": ((t - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)).astype("int64"), "open": d.open, "high": d.high, "low": d.low,
                                "close": d.close, "volume": d.volume_btc}).reset_index(drop=True)
        self.df["close_time"] = self.df.open_time + MS_DIA - 1

    def hasta(self, open_time_ms: int) -> pd.DataFrame:
        return self.df[self.df.open_time <= open_time_ms].reset_index(drop=True)


def verificar_antiguedad(velas: pd.DataFrame, ahora_s: float, max_horas: float) -> float:
    if len(velas) == 0:
        raise DataError("No hay velas cerradas disponibles.")
    edad_h = (ahora_s * 1000 - float(velas.close_time.iloc[-1])) / 3_600_000
    if edad_h > max_horas:
        raise StaleData(f"Dato atrasado: la última vela cerrada tiene {edad_h:.1f} h y el máximo permitido es {max_horas:.1f} h.")
    return edad_h
