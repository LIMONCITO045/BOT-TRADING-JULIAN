import os
from dataclasses import dataclass, field, replace
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _cargar_env(ruta: Path) -> None:
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            k, v = linea.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _f(nombre: str, defecto: float) -> float:
    try:
        return float(os.environ.get(nombre, defecto))
    except ValueError as exc:
        raise ValueError(f"La variable {nombre} debe ser numérica; se recibió {os.environ.get(nombre)!r}.") from exc


@dataclass(frozen=True)
class Settings:
    api_key: str = ""
    llm_gateway_url: str = "http://127.0.0.1:8001"
    llm_gateway_key: str = ""
    llm_model: str = "llama3.2:3b"
    llm_timeout: float = 120.0
    symbol: str = "BTCUSDT"
    interval: str = "1d"
    mexc_base: str = "https://api.mexc.com"
    db_path: str = str(RAIZ / "agente.db")
    artifacts_dir: str = str(RAIZ / "artifacts")
    csv_path: str = str(RAIZ / "data" / "BTCUSDT_1d_procesado.csv")
    initial_capital: float = 50_000.0
    fee: float = 0.0
    slippage_bps: float = 5.0
    max_exposure: float = 0.90
    max_daily_loss: float = 0.05
    max_data_age_hours: float = 30.0
    threshold: float = 0.002
    retries: int = 3
    backoff: float = 1.0
    qty_precision: int = 6
    min_notional: float = 5.0
    poll_seconds: float = 300.0
    stop_liquidates: bool = False
    order_fraction: float = 1.0
    allow_add_to_position: bool = False
    allowed_origins: tuple = ("http://localhost:5173", "http://127.0.0.1:5173")
    enable_real_orders: bool = False

    def con(self, **cambios) -> "Settings":
        return replace(self, **cambios)


def cargar_settings() -> Settings:
    _cargar_env(RAIZ / ".env")
    s = Settings(
        api_key=os.environ.get("BACKEND_API_KEY", ""),
        llm_gateway_url=os.environ.get("LLM_GATEWAY_URL", "http://127.0.0.1:8001"),
        llm_gateway_key=os.environ.get("LLM_GATEWAY_KEY", ""),
        llm_model=os.environ.get("OLLAMA_MODEL", "llama3.2:3b"),
        llm_timeout=_f("LLM_TIMEOUT_SECONDS", 120),
        symbol=os.environ.get("SYMBOL", "BTCUSDT"),
        interval=os.environ.get("INTERVAL", "1d"),
        mexc_base=os.environ.get("MEXC_BASE_URL", "https://api.mexc.com"),
        db_path=os.environ.get("DB_PATH", str(RAIZ / "agente.db")),
        initial_capital=_f("INITIAL_CAPITAL", 50_000),
        fee=_f("FEE_RATE", 0.0),
        slippage_bps=_f("SLIPPAGE_BPS", 5),
        max_exposure=_f("MAX_EXPOSURE", 0.90),
        max_daily_loss=_f("MAX_DAILY_LOSS", 0.05),
        max_data_age_hours=_f("MAX_DATA_AGE_HOURS", 30),
        threshold=_f("SIGNAL_THRESHOLD", 0.002),
        retries=int(_f("MAX_RETRIES", 3)),
        backoff=_f("RETRY_BACKOFF_SECONDS", 1.0),
        qty_precision=int(_f("QTY_PRECISION", 6)),
        min_notional=_f("MIN_NOTIONAL", 5),
        poll_seconds=_f("POLL_SECONDS", 300),
        stop_liquidates=os.environ.get("STOP_LIQUIDATES", "false").lower() == "true",
        order_fraction=_f("ORDER_FRACTION", 1.0),
        allow_add_to_position=os.environ.get("ALLOW_ADD_TO_POSITION", "false").lower() == "true",
        allowed_origins=tuple(o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()),
        enable_real_orders=os.environ.get("ENABLE_REAL_ORDERS", "false").lower() == "true",
    )
    validar(s)
    return s


def validar(s: Settings) -> None:
    if s.enable_real_orders:
        raise RuntimeError("Las órdenes reales están deshabilitadas por diseño: este proyecto solo opera en modo Paper. Elimine ENABLE_REAL_ORDERS.")
    if not 0 < s.max_exposure <= 1:
        raise ValueError(f"MAX_EXPOSURE debe estar en (0, 1]; se recibió {s.max_exposure}.")
    if not 0 < s.max_daily_loss < 1:
        raise ValueError(f"MAX_DAILY_LOSS debe estar en (0, 1); se recibió {s.max_daily_loss}.")
    if not 0 < s.order_fraction <= 1:
        raise ValueError(f"ORDER_FRACTION debe estar en (0, 1]; se recibió {s.order_fraction}.")
    if s.initial_capital <= 0 or s.fee < 0 or s.slippage_bps < 0 or s.max_data_age_hours <= 0:
        raise ValueError("INITIAL_CAPITAL y MAX_DATA_AGE_HOURS deben ser positivos; FEE_RATE y SLIPPAGE_BPS no pueden ser negativos.")
