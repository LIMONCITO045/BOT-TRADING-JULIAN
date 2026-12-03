import math
from dataclasses import dataclass

from .errors import InsufficientFunds, OrderRejected


@dataclass
class Relleno:
    lado: str
    qty: float
    precio: float
    monto: float
    comision: float
    deslizamiento: float


def _piso(x: float, decimales: int) -> float:
    f = 10 ** decimales
    return math.floor(x * f + 1e-9) / f


def comprar(cash: float, qty_actual: float, close: float, equity: float, fee: float, slip_bps: float, max_exposure: float, qty_precision: int, min_notional: float,
            fraccion: float = 1.0, aumentar: bool = False) -> Relleno:
    if close <= 0:
        raise OrderRejected("Precio no positivo; orden rechazada.")
    if qty_actual > 0 and not aumentar:
        raise OrderRejected("Ya existe una posición; no se aumenta la exposición.")
    px = close * (1 + slip_bps / 10_000)
    objetivo = min(fraccion * equity, max_exposure * equity - qty_actual * px)
    if cash <= 0:
        raise InsufficientFunds("Saldo insuficiente: no hay efectivo disponible para comprar.")
    if qty_actual > 0 and objetivo < min_notional:
        raise OrderRejected(f"Exposición máxima alcanzada ({max_exposure:.0%} del patrimonio); no se aumenta la posición.")
    monto = min(objetivo, cash)
    qty = _piso(monto / (px * (1 + fee)), qty_precision)
    if qty * px < min_notional:
        if cash < min_notional:
            raise InsufficientFunds(f"Saldo insuficiente: {cash:.2f} es menor al tamaño mínimo de orden ({min_notional:.2f}).")
        raise OrderRejected(f"Orden por debajo del tamaño mínimo ({qty * px:.2f} < {min_notional:.2f}).")
    notional = qty * px
    comision = notional * fee
    if notional + comision > cash + 1e-9:
        raise InsufficientFunds(f"Saldo insuficiente: la orden requiere {notional + comision:.2f} y hay {cash:.2f}.")
    return Relleno("compra", qty, px, notional, comision, qty * (px - close))


def vender(qty: float, close: float, fee: float, slip_bps: float) -> Relleno:
    if qty <= 0:
        raise OrderRejected("No hay posición para vender (sin ventas en corto).")
    px = close * (1 - slip_bps / 10_000)
    notional = qty * px
    return Relleno("venta", qty, px, notional, notional * fee, qty * (close - px))
