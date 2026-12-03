import sqlite3
import threading
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import features, paper, risk
from .errors import (AgenteError, DataError, InsufficientFunds, LLMAuthError, LLMInvalidResponse, LLMUnavailable, MarketUnavailable,
                     OrderRejected, RateLimited, StaleData)
from .market import verificar_antiguedad
from .retry import con_reintentos


def _fecha(open_time_ms: int) -> str:
    return datetime.fromtimestamp(open_time_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


class Agente:
    def __init__(self, settings, store, feed, forecaster, llm=None, run_id="live", modo="live", estrategia="llm", reloj=time.time, dormir=time.sleep):
        self.cfg, self.db, self.feed, self.modelo, self.llm = settings, store, feed, forecaster, llm
        self.run_id, self.modo, self.estrategia, self.reloj, self.dormir = run_id, modo, estrategia, reloj, dormir
        if estrategia == "llm" and llm is None:
            raise ValueError("La estrategia 'llm' requiere un cliente LLM; use estrategia='modelo' para la referencia sin LLM.")
        self.db.crear_run(run_id, modo, estrategia, {"modelo": forecaster.version, "umbral": settings.threshold}, settings.initial_capital)
        self.cerrojo = threading.RLock()
        self.parar = threading.Event()
        self.hilo = None
        s = self.estado()
        if s["estado"] == "ACTIVO" and modo == "live":
            self._fijar("PAUSADO", "reinicio del backend: estado recuperado desde la base de datos; reanude manualmente")
            self.db.evento(run_id, "info", "reinicio", "Estado recuperado sin duplicar operaciones; agente en pausa.")

    # estado y configuración
    def estado(self) -> dict:
        return self.db.una("SELECT * FROM state WHERE run_id=?", (self.run_id,))

    def limites(self) -> risk.Limites:
        o = self.db.get_config("limites_riesgo", {}) or {}
        return risk.Limites(float(o.get("max_exposure", self.cfg.max_exposure)), float(o.get("max_daily_loss", self.cfg.max_daily_loss)),
                            float(o.get("max_data_age_hours", self.cfg.max_data_age_hours)))

    def _fijar(self, estado, motivo=""):
        self.db.ejecutar("UPDATE state SET estado=?, motivo=?, actualizado=? WHERE run_id=?", (estado, motivo, self.reloj(), self.run_id))

    def _error(self, codigo, exc):
        self.db.evento(self.run_id, "error", codigo, exc)
        self._fijar("ERROR", f"{codigo}: {exc}")

    # control humano
    def iniciar(self):
        self._fijar("ACTIVO", "iniciado por el usuario")
        self.db.evento(self.run_id, "info", "iniciar", "Agente iniciado.")

    def pausar(self):
        self._fijar("PAUSADO", "pausado por el usuario")
        self.db.evento(self.run_id, "info", "pausar", "Agente pausado; no se procesan nuevas velas.")

    def detener(self, liquidar=None):
        liquidar = self.cfg.stop_liquidates if liquidar is None else liquidar
        self.parar.set()
        with self.cerrojo:
            s = self.estado()
            if liquidar and s["qty"] > 0:
                ultimo = self.db.una("SELECT * FROM equity WHERE run_id=? ORDER BY open_time DESC LIMIT 1", (self.run_id,))
                self.liquidar(ultimo["close"], ultimo["open_time"], "liquidación explícita al detener")
            self._fijar("DETENIDO", "detenido por el usuario" + ("; posición liquidada" if liquidar else "; posición conservada sin liquidar"))
        s = self.estado()
        self.db.evento(self.run_id, "info", "detener", f"Agente detenido. Posición: {s['qty']:.6f}; liquidada={bool(liquidar)}.")

    def liquidar(self, close, open_time, motivo="liquidación final"):
        s = self.estado()
        if s["qty"] <= 0:
            return None
        f = paper.vender(s["qty"], close, self.cfg.fee, self.cfg.slippage_bps)
        with self.db.transaccion() as t:
            self._aplicar_venta(t, s, f, open_time, motivo)
            cash = s["cash"] + f.monto - f.comision
            t.ejecutar("UPDATE state SET cash=?, qty=0, costo_entrada=0, equity=? WHERE run_id=?", (cash, cash, self.run_id))
            t.ejecutar("INSERT OR REPLACE INTO equity VALUES(?,?,?,?,?,?)", (self.run_id, open_time, close, cash, 0.0, cash))
        return f

    def _aplicar_venta(self, t, s, f, open_time, motivo):
        t.ejecutar("INSERT INTO orders(run_id,open_time,lado,qty,precio,monto,comision,deslizamiento,estado,motivo) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (self.run_id, open_time, "venta", f.qty, f.precio, f.monto, f.comision, f.deslizamiento, "ejecutada", motivo))
        pnl = f.monto - f.comision - s["costo_entrada"]
        ent = t.una("SELECT open_time FROM orders WHERE run_id=? AND lado='compra' AND estado='ejecutada' ORDER BY id DESC LIMIT 1", (self.run_id,))
        t.ejecutar("INSERT INTO trades(run_id,entrada,salida,pnl_neto) VALUES(?,?,?,?)", (self.run_id, ent["open_time"] if ent else None, open_time, pnl))
        t.ejecutar("UPDATE state SET comisiones=comisiones+?, deslizamiento=deslizamiento+? WHERE run_id=?", (f.comision, f.deslizamiento, self.run_id))

    # ciclo en vivo
    def ciclo(self):
        with self.cerrojo:
            s = self.estado()
            if s["estado"] != "ACTIVO":
                return {"omitido": s["estado"]}
            try:
                velas = con_reintentos(lambda: self.feed.cerradas(), (MarketUnavailable,), self.cfg.retries, self.cfg.backoff, self.dormir,
                                       lambda n, e: self.db.evento(self.run_id, "warn", "reintento_mexc", f"intento {n} falló: {e}"))
            except RateLimited as exc:
                self._error("mexc_limite_solicitudes", exc)
                return {"error": str(exc)}
            except (MarketUnavailable, DataError) as exc:
                self._error("mexc_no_disponible", exc)
                return {"error": str(exc)}
            return self.procesar(velas, self.reloj())

    def procesar(self, velas: pd.DataFrame, ahora_s: float) -> dict:
        with self.cerrojo:
            try:
                v = features.validar_velas(velas)
                edad_h = verificar_antiguedad(v, ahora_s, self.limites().max_data_age_hours)
                ot = int(v.open_time.iloc[-1])
                if self.db.una("SELECT 1 FROM decisions WHERE run_id=? AND open_time=?", (self.run_id, ot)):
                    self.db.evento(self.run_id, "warn", "vela_duplicada", f"La vela {_fecha(ot)} ya fue procesada; se ignora.")
                    return {"duplicada": True, "vela": _fecha(ot)}
                f = features.construir(v)
                pred = self.modelo.predecir(f["lags"])
            except StaleData as exc:
                self._error("dato_atrasado", exc)
                return {"error": str(exc)}
            except DataError as exc:
                self._error("datos_invalidos", exc)
                return {"error": str(exc)}
            s = self.estado()
            senal = "comprar" if pred > self.cfg.threshold else "efectivo"
            equity = s["cash"] + s["qty"] * f["close"]
            dia = _fecha(ot)
            inicio = s["equity_inicio_dia"] if s["dia"] == dia else s["equity"]
            try:
                accion, motivo_llm, lat = self._proponer(f, pred, senal, s, equity)
            except LLMAuthError as exc:
                self._error("llm_clave_incorrecta", exc)
                return {"error": str(exc)}
            except LLMUnavailable as exc:
                self._error("llm_no_disponible", exc)
                return {"error": str(exc)}
            except LLMInvalidResponse as exc:
                self._error("llm_json_invalido", exc)
                return {"error": str(exc)}
            return self._decidir_y_ejecutar(f, pred, senal, accion, motivo_llm, lat, s, equity, dia, inicio, edad_h)

    def _contexto(self, f, pred, senal, s, equity):
        lim = self.limites()
        return {"simbolo": self.cfg.symbol, "fecha_vela": _fecha(f["open_time"]), "cierre": round(f["close"], 2), "pronostico_rendimiento_siguiente_dia": round(pred, 6),
                "umbral_senal_modelo": self.cfg.threshold, "senal_modelo": senal, "rendimientos_recientes": [round(float(x), 5) for x in f["lags"][:5]],
                "dist_sma20": round(f["dist_sma20"], 5), "vol20": round(f["vol20"], 5),
                "posicion_abierta": s["qty"] > 0, "efectivo_pct": round(s["cash"] / equity, 4) if equity > 0 else 0.0, "patrimonio": round(equity, 2),
                "limites_riesgo_informativos": {"exposicion_maxima": lim.max_exposure, "perdida_diaria_maxima": lim.max_daily_loss}}

    def _proponer(self, f, pred, senal, s, equity):
        if self.estrategia == "modelo":
            if senal == "comprar" and s["qty"] <= 0:
                return "comprar", "regla del modelo: pronóstico por encima del umbral", None
            if senal == "efectivo" and s["qty"] > 0:
                return "vender", "regla del modelo: pronóstico por debajo del umbral", None
            return "mantener", "regla del modelo: sin cambio de posición", None
        ctx = self._contexto(f, pred, senal, s, equity)
        herr = {"consultar_indicadores": lambda: {"dist_sma20": ctx["dist_sma20"], "vol20": ctx["vol20"], "pronostico": ctx["pronostico_rendimiento_siguiente_dia"]},
                "consultar_posicion": lambda: {"posicion_abierta": ctx["posicion_abierta"], "efectivo_pct": ctx["efectivo_pct"], "patrimonio": ctx["patrimonio"]}}
        fecha = _fecha(f["open_time"])
        p, lat = con_reintentos(lambda: self.llm.proponer(ctx, self.cfg.symbol, fecha, herr), (LLMUnavailable, LLMInvalidResponse), self.cfg.retries, self.cfg.backoff,
                                self.dormir, lambda n, e: self.db.evento(self.run_id, "warn", "reintento_llm", f"intento {n} falló: {e}"))
        return p.accion, p.justificacion, lat

    def _decidir_y_ejecutar(self, f, pred, senal, accion, motivo_llm, lat, s, equity, dia, inicio, edad_h):
        ot, close = f["open_time"], f["close"]
        r = risk.evaluar(accion, s["estado"], s["qty"], equity, inicio, edad_h, self.limites(), self.cfg.allow_add_to_position)
        intento, accion_final = accion, r.accion
        fill, estado_dec, motivo_riesgo, nuevo_estado = None, "ejecutada" if r.permitida else "rechazada", r.motivo, s["estado"]
        if r.permitida and accion in ("comprar", "vender"):
            try:
                if accion == "comprar":
                    lim = self.limites()
                    fill = paper.comprar(s["cash"], s["qty"], close, equity, self.cfg.fee, self.cfg.slippage_bps, lim.max_exposure, self.cfg.qty_precision, self.cfg.min_notional,
                                          self.cfg.order_fraction, self.cfg.allow_add_to_position)
                else:
                    fill = paper.vender(s["qty"], close, self.cfg.fee, self.cfg.slippage_bps)
            except (InsufficientFunds, OrderRejected) as exc:
                estado_dec, motivo_riesgo, accion_final = "rechazada", str(exc), "mantener"
                self.db.evento(self.run_id, "warn", "saldo_insuficiente" if isinstance(exc, InsufficientFunds) else "orden_rechazada", exc)
        elif r.permitida:
            estado_dec = "mantenida"
        try:
            with self.db.transaccion() as t:
                t.ejecutar("INSERT INTO decisions(run_id,open_time,ts,close,pronostico,senal_modelo,dist_sma20,vol20,accion_llm,motivo_llm,accion_final,estado,motivo_riesgo,latencia_ms) "
                           "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (self.run_id, ot, self.reloj(), close, pred, senal, f["dist_sma20"], f["vol20"],
                           intento if self.estrategia == "llm" else None, motivo_llm, accion_final, estado_dec, motivo_riesgo, lat))
                cash, qty, costo = s["cash"], s["qty"], s["costo_entrada"]
                if fill and fill.lado == "compra":
                    t.ejecutar("INSERT INTO orders(run_id,open_time,lado,qty,precio,monto,comision,deslizamiento,estado,motivo) VALUES(?,?,?,?,?,?,?,?,?,?)",
                               (self.run_id, ot, "compra", fill.qty, fill.precio, fill.monto, fill.comision, fill.deslizamiento, "ejecutada", "propuesta aprobada"))
                    cash -= fill.monto + fill.comision
                    qty, costo = qty + fill.qty, costo + fill.monto + fill.comision
                    t.ejecutar("UPDATE state SET comisiones=comisiones+?, deslizamiento=deslizamiento+? WHERE run_id=?", (fill.comision, fill.deslizamiento, self.run_id))
                elif fill and fill.lado == "venta":
                    self._aplicar_venta(t, s, fill, ot, "propuesta aprobada")
                    cash += fill.monto - fill.comision
                    qty, costo = 0.0, 0.0
                elif estado_dec == "rechazada" and intento in ("comprar", "vender"):
                    t.ejecutar("INSERT OR IGNORE INTO orders(run_id,open_time,lado,qty,precio,monto,comision,deslizamiento,estado,motivo) VALUES(?,?,?,?,?,?,?,?,?,?)",
                               (self.run_id, ot, "compra" if intento == "comprar" else "venta", 0, close, 0, 0, 0, "rechazada", motivo_riesgo))
                eq = cash + qty * close
                t.ejecutar("INSERT OR REPLACE INTO equity VALUES(?,?,?,?,?,?)", (self.run_id, ot, close, cash, qty, eq))
                t.ejecutar("UPDATE state SET estado=?, cash=?, qty=?, costo_entrada=?, equity=?, dia=?, equity_inicio_dia=?, actualizado=?, motivo=? WHERE run_id=?",
                           (nuevo_estado, cash, qty, costo, eq, dia, inicio, self.reloj(), motivo_riesgo if nuevo_estado != s["estado"] else s["motivo"], self.run_id))
        except sqlite3.IntegrityError:
            self.db.evento(self.run_id, "warn", "vela_duplicada", f"La vela {_fecha(ot)} ya fue procesada (restricción única); se ignora.")
            return {"duplicada": True, "vela": _fecha(ot)}
        if estado_dec == "rechazada" and motivo_riesgo.startswith("pérdida diaria"):
            self.db.evento(self.run_id, "warn", "limite_riesgo", motivo_riesgo)
        return {"vela": _fecha(ot), "pronostico": pred, "accion_propuesta": intento, "estado": estado_dec, "motivo": motivo_riesgo, "patrimonio": eq}

    # bucle en segundo plano
    def arrancar_hilo(self):
        if self.hilo and self.hilo.is_alive():
            return
        self.parar.clear()
        self.hilo = threading.Thread(target=self._bucle, daemon=True, name=f"agente-{self.run_id}")
        self.hilo.start()

    def _bucle(self):
        while not self.parar.is_set():
            try:
                self.ciclo()
            except Exception as exc:  # frontera del hilo: se registra y se pausa; nunca se oculta
                self._error("error_inesperado", f"{type(exc).__name__}: {exc}")
            self.parar.wait(self.cfg.poll_seconds)

    # métricas
    def resumen(self) -> dict:
        return metricas_run(self.db, self.run_id, self.cfg.initial_capital)


def metricas_run(db, run_id, capital) -> dict:
    eq = db.filas("SELECT equity FROM equity WHERE run_id=? ORDER BY open_time", (run_id,))
    curva = np.array([capital] + [e["equity"] for e in eq], dtype=float)
    pico = np.maximum.accumulate(curva)
    dd = float(((curva - pico) / pico).min())
    trades = db.filas("SELECT pnl_neto FROM trades WHERE run_id=?", (run_id,))
    s = db.una("SELECT * FROM state WHERE run_id=?", (run_id,))
    lat = [d["latencia_ms"] for d in db.filas("SELECT latencia_ms FROM decisions WHERE run_id=? AND latencia_ms IS NOT NULL", (run_id,))]
    return {"rendimiento_neto": float(curva[-1] / capital - 1), "max_drawdown": dd, "operaciones": db.una("SELECT COUNT(*) n FROM orders WHERE run_id=? AND estado='ejecutada'", (run_id,))["n"],
            "win_rate": (sum(1 for t in trades if t["pnl_neto"] > 0) / len(trades)) if trades else None, "operaciones_cerradas": len(trades),
            "costos_totales": float(s["comisiones"] + s["deslizamiento"]), "latencia_media_ms": float(np.mean(lat)) if lat else None,
            "acciones_rechazadas": db.una("SELECT COUNT(*) n FROM decisions WHERE run_id=? AND estado='rechazada'", (run_id,))["n"],
            "decisiones": db.una("SELECT COUNT(*) n FROM decisions WHERE run_id=?", (run_id,))["n"], "patrimonio_final": float(curva[-1])}
