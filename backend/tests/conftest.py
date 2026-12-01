import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent import Agente
from app.config import Settings
from app.db import Store
from app.llm import LLMClient
from app.market import CsvFeed
from app.model import Forecaster

RAIZ = Path(__file__).resolve().parents[1]
DIA = 86_400_000


@pytest.fixture(scope="session")
def csv_feed():
    return CsvFeed(str(RAIZ / "data" / "BTCUSDT_1d_procesado.csv"))


@pytest.fixture(scope="session")
def forecaster():
    return Forecaster(str(RAIZ / "artifacts"))


@pytest.fixture
def cfg(tmp_path):
    return Settings(api_key="k" * 32, llm_gateway_key="g" * 32, db_path=str(tmp_path / "t.db"), backoff=0.0, retries=3)


@pytest.fixture
def db(cfg):
    return Store(cfg.db_path)


def llm_con(handler):
    return LLMClient("http://gw", "g" * 32, "m", http=httpx.Client(transport=httpx.MockTransport(handler)))


def llm_respuesta(accion="comprar", simbolo="BTCUSDT", fecha=None):
    def handler(request):
        cuerpo = json.loads(request.content)
        ctx = json.loads(cuerpo["messages"][1]["content"].split("\n", 1)[1])
        out = {"accion": accion, "simbolo": simbolo, "fecha_vela": fecha or ctx["fecha_vela"], "justificacion": "prueba"}
        return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(out)}})
    return handler


@pytest.fixture
def mk_agente(cfg, db, forecaster, csv_feed):
    def _mk(estrategia="modelo", llm=None, run_id="t", modo="replay", **cambios):
        c = cfg.con(**cambios) if cambios else cfg
        a = Agente(c, db, csv_feed, forecaster, llm, run_id=run_id, modo=modo, estrategia=estrategia, dormir=lambda s: None)
        return a
    return _mk


def velas_hasta(csv_feed, indice):
    return csv_feed.df.iloc[: indice + 1].reset_index(drop=True)


def ahora_de(velas):
    return (int(velas.open_time.iloc[-1]) + DIA) / 1000
