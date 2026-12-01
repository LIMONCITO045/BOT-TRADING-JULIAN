from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .agent import Agente
from .auth import exigir_clave
from .config import Settings, cargar_settings
from .db import Store
from .llm import LLMClient
from .market import MexcFeed
from .model import Forecaster


class Detener(BaseModel):
    liquidar: bool | None = None


class Riesgo(BaseModel):
    max_exposure: float = Field(gt=0, le=1)
    max_daily_loss: float = Field(gt=0, lt=1)
    max_data_age_hours: float = Field(gt=0, le=72)


def crear_app(settings: Settings | None = None, agente: Agente | None = None) -> FastAPI:
    cfg = settings or cargar_settings()
    if not cfg.api_key or len(cfg.api_key) < 16:
        raise RuntimeError("BACKEND_API_KEY no está definida o es demasiado corta (mínimo 16 caracteres). Copie .env.example a .env y genere una clave.")

    @asynccontextmanager
    async def ciclo_vida(app):
        yield
        app.state.agente.parar.set()

    app = FastAPI(title="Agente IA de trading (Paper)", version="1.0.0", lifespan=ciclo_vida)
    app.add_middleware(CORSMiddleware, allow_origins=list(cfg.allowed_origins), allow_methods=["GET", "POST", "PUT"], allow_headers=["X-API-Key", "Content-Type"])
    if agente is None:
        store = Store(cfg.db_path)
        agente = Agente(cfg, store, MexcFeed(cfg.mexc_base, cfg.symbol, cfg.interval), Forecaster(cfg.artifacts_dir),
                        LLMClient(cfg.llm_gateway_url, cfg.llm_gateway_key, cfg.llm_model, cfg.llm_timeout), run_id="live", modo="live", estrategia="llm")
    app.state.settings, app.state.agente, app.state.store = cfg, agente, agente.db
    dep = [Depends(exigir_clave)]

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/api/estado", dependencies=dep)
    def estado():
        a = app.state.agente
        s = a.estado()
        ult = a.db.una("SELECT * FROM decisions WHERE run_id=? ORDER BY open_time DESC LIMIT 1", (a.run_id,))
        lim = a.limites()
        return {"activo": cfg.symbol, "intervalo": cfg.interval, "modelo_version": a.modelo.version, "llm_modelo": cfg.llm_model, "modo": "PAPER (sin órdenes reales)",
                "estado": s["estado"], "motivo_estado": s["motivo"], "efectivo": s["cash"], "posicion_qty": s["qty"], "patrimonio": s["equity"],
                "capital_inicial": cfg.initial_capital, "ultima_decision": ult,
                "riesgo": {"max_exposure": lim.max_exposure, "max_daily_loss": lim.max_daily_loss, "max_data_age_hours": lim.max_data_age_hours,
                           "estado": "ERROR" if s["estado"] == "ERROR" else "LIMITE_DIARIO" if ult and (ult["motivo_riesgo"] or "").startswith("pérdida diaria") else "OK"}, "resumen": a.resumen()}

    @app.get("/api/decisiones", dependencies=dep)
    def decisiones(limite: int = 50):
        return app.state.store.filas("SELECT * FROM decisions WHERE run_id=? ORDER BY open_time DESC LIMIT ?", (app.state.agente.run_id, min(max(limite, 1), 500)))

    @app.get("/api/ordenes", dependencies=dep)
    def ordenes(limite: int = 50):
        return app.state.store.filas("SELECT * FROM orders WHERE run_id=? ORDER BY id DESC LIMIT ?", (app.state.agente.run_id, min(max(limite, 1), 500)))

    @app.get("/api/patrimonio", dependencies=dep)
    def patrimonio():
        return app.state.store.filas("SELECT open_time, close, equity FROM equity WHERE run_id=? ORDER BY open_time", (app.state.agente.run_id,))

    @app.get("/api/eventos", dependencies=dep)
    def eventos(limite: int = 50):
        return app.state.store.filas("SELECT * FROM events ORDER BY id DESC LIMIT ?", (min(max(limite, 1), 500),))

    @app.post("/api/agente/iniciar", dependencies=dep)
    def iniciar():
        app.state.agente.iniciar()
        app.state.agente.arrancar_hilo()
        return app.state.agente.estado()

    @app.post("/api/agente/pausar", dependencies=dep)
    def pausar():
        app.state.agente.pausar()
        return app.state.agente.estado()

    @app.post("/api/agente/detener", dependencies=dep)
    def detener(cuerpo: Detener | None = None):
        app.state.agente.detener(cuerpo.liquidar if cuerpo else None)
        return app.state.agente.estado()

    @app.post("/api/agente/ciclo", dependencies=dep)
    def ciclo_manual():
        return app.state.agente.ciclo()

    @app.get("/api/config/riesgo", dependencies=dep)
    def leer_riesgo():
        return vars(app.state.agente.limites())

    @app.put("/api/config/riesgo", dependencies=dep)
    def cambiar_riesgo(r: Riesgo):
        if r.max_exposure > 1:
            raise HTTPException(422, "La exposición máxima no puede superar 100% (sin apalancamiento).")
        app.state.store.set_config("limites_riesgo", r.model_dump())
        app.state.store.evento(app.state.agente.run_id, "info", "config_riesgo", f"Límites actualizados por el usuario: {r.model_dump()}")
        return vars(app.state.agente.limites())

    return app
