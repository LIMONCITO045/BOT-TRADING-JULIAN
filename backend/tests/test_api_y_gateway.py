import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import crear_app
from gateway.main import crear_gateway
from conftest import llm_con, llm_respuesta

KEY = "k" * 32


@pytest.fixture
def cliente(mk_agente, cfg):
    a = mk_agente("llm", llm_con(llm_respuesta("comprar")), run_id="live", modo="live")
    return TestClient(crear_app(cfg, a))


def test_api_rechaza_sin_clave_o_con_clave_incorrecta(cliente):
    assert cliente.get("/api/estado").status_code == 401
    assert cliente.get("/api/estado", headers={"X-API-Key": "x" * 32}).status_code == 401
    assert cliente.post("/api/agente/iniciar").status_code == 401
    assert cliente.post("/api/agente/detener").status_code == 401
    assert cliente.put("/api/config/riesgo", json={"max_exposure": 0.5, "max_daily_loss": 0.1, "max_data_age_hours": 30}).status_code == 401
    assert cliente.get("/health").status_code == 200


def test_api_estado_y_control(cliente):
    cliente.get("/api/estado", headers={"X-API-Key": "x" * 32})
    h = {"X-API-Key": KEY}
    e = cliente.get("/api/estado", headers=h).json()
    assert e["modo"].startswith("PAPER") and e["estado"] == "DETENIDO"
    assert cliente.post("/api/agente/pausar", headers=h).json()["estado"] == "PAUSADO"
    assert cliente.post("/api/agente/detener", headers=h, json={"liquidar": False}).json()["estado"] == "DETENIDO"
    r = cliente.put("/api/config/riesgo", headers=h, json={"max_exposure": 0.5, "max_daily_loss": 0.1, "max_data_age_hours": 30})
    assert r.json()["max_exposure"] == 0.5
    assert cliente.put("/api/config/riesgo", headers=h, json={"max_exposure": 1.5, "max_daily_loss": 0.1, "max_data_age_hours": 30}).status_code == 422
    assert any(ev["codigo"] == "auth_rechazada" for ev in cliente.get("/api/eventos", headers=h).json())


def test_el_backend_no_arranca_sin_clave(cfg):
    with pytest.raises(RuntimeError, match="BACKEND_API_KEY"):
        crear_app(cfg.con(api_key=""))


def gw(handler=None, **kw):
    http = httpx.Client(transport=httpx.MockTransport(handler or (lambda r: httpx.Response(200, json={"message": {"content": "{}"}}))))
    return TestClient(crear_gateway(clave="g" * 32, ollama_url="http://ollama", modelos={"m"}, http=http, **kw))


def test_gateway_exige_clave_y_modelo_permitido():
    c = gw()
    cuerpo = {"model": "m", "messages": []}
    assert c.post("/api/chat", json=cuerpo).status_code == 401
    assert c.post("/api/chat", json=cuerpo, headers={"X-API-Key": "mala" * 8}).status_code == 401
    assert c.post("/api/chat", json={**cuerpo, "model": "otro"}, headers={"X-API-Key": "g" * 32}).status_code == 403
    assert c.post("/api/chat", json=cuerpo, headers={"X-API-Key": "g" * 32}).status_code == 200


def test_gateway_reporta_ollama_detenido_y_no_arranca_sin_clave():
    def caido(request):
        raise httpx.ConnectError("sin conexión")
    assert gw(caido).post("/api/chat", json={"model": "m", "messages": []}, headers={"X-API-Key": "g" * 32}).status_code == 502
    with pytest.raises(RuntimeError, match="GATEWAY_API_KEY"):
        crear_gateway(clave="")
