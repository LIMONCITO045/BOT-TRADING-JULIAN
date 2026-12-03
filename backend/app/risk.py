from dataclasses import dataclass


@dataclass
class Limites:
    max_exposure: float
    max_daily_loss: float
    max_data_age_hours: float


@dataclass
class ResultadoRiesgo:
    permitida: bool
    accion: str
    motivo: str


def evaluar(accion: str, estado: str, qty: float, equity: float, equity_inicio_dia: float, edad_h: float, lim: Limites, aumentar: bool = False) -> ResultadoRiesgo:
    if estado != "ACTIVO":
        return ResultadoRiesgo(False, "mantener", f"agente en estado {estado}: no se aceptan nuevas órdenes")
    if edad_h > lim.max_data_age_hours:
        return ResultadoRiesgo(False, "mantener", f"dato atrasado ({edad_h:.1f} h > {lim.max_data_age_hours:.1f} h)")
    if equity_inicio_dia > 0 and equity / equity_inicio_dia - 1 <= -lim.max_daily_loss and accion != "vender":
        return ResultadoRiesgo(False, "mantener", f"pérdida diaria máxima alcanzada ({equity / equity_inicio_dia - 1:.2%}); no se abren ni aumentan posiciones hoy (vender sí se permite: reduce riesgo)")
    if accion == "mantener":
        return ResultadoRiesgo(True, "mantener", "sin orden")
    if accion == "vender" and qty <= 0:
        return ResultadoRiesgo(False, "mantener", "no hay posición que vender (sin ventas en corto)")
    if accion == "comprar" and qty > 0 and not aumentar:
        return ResultadoRiesgo(False, "mantener", "ya hay una posición abierta; no se recompra ni se aumenta la exposición")
    return ResultadoRiesgo(True, accion, "aprobada")
