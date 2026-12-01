import numpy as np

from . import paper


def comprar_y_mantener(velas, cfg) -> dict:
    cierres = velas.close.to_numpy(dtype=float)
    if len(cierres) < 2:
        raise ValueError("Comprar y mantener requiere al menos dos velas.")
    cash = cfg.initial_capital
    f = paper.comprar(cash, 0.0, cierres[0], cash, cfg.fee, cfg.slippage_bps, cfg.max_exposure, cfg.qty_precision, cfg.min_notional)
    cash -= f.monto + f.comision
    costo_entrada, qty = f.monto + f.comision, f.qty
    curva = [cash + qty * c for c in cierres]
    v = paper.vender(qty, cierres[-1], cfg.fee, cfg.slippage_bps)
    final = cash + v.monto - v.comision
    curva[-1] = final
    serie = np.array([cfg.initial_capital] + curva)
    pico = np.maximum.accumulate(serie)
    return {"rendimiento_neto": float(final / cfg.initial_capital - 1), "max_drawdown": float(((serie - pico) / pico).min()), "operaciones": 2,
            "win_rate": 1.0 if v.monto - v.comision - costo_entrada > 0 else 0.0, "operaciones_cerradas": 1, "costos_totales": float(f.comision + v.comision + f.deslizamiento + v.deslizamiento),
            "latencia_media_ms": None, "acciones_rechazadas": 0, "decisiones": 0, "patrimonio_final": float(final)}
