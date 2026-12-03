import json

import httpx
import pytest

from app.errors import MarketUnavailable, RateLimited
from conftest import ahora_de, llm_con, llm_respuesta, velas_hasta

IDX = 1500


def n(db, tabla, run="t"):
    return db.una(f"SELECT COUNT(*) n FROM {tabla} WHERE run_id=?", (run,))["n"]


def codigos(db):
    return [e["codigo"] for e in db.filas("SELECT codigo FROM events")]


class FeedFalla:
    def __init__(self, exc):
        self.exc, self.llamadas = exc, 0

    def cerradas(self, limite=100):
        self.llamadas += 1
        raise self.exc


def test_1_api_sin_respuesta_reintenta_y_pausa(mk_agente, db):
    a = mk_agente()
    a.feed = FeedFalla(MarketUnavailable("MEXC no respondió"))
    a.iniciar()
    a.ciclo()
    assert a.feed.llamadas == 3 and a.estado()["estado"] == "ERROR"
    assert codigos(db).count("reintento_mexc") == 2 and "mexc_no_disponible" in codigos(db)
    assert n(db, "orders") == 0 and a.ciclo() == {"omitido": "ERROR"}


def test_1b_limite_de_solicitudes_429(mk_agente, db):
    a = mk_agente()
    a.feed = FeedFalla(RateLimited("429"))
    a.iniciar()
    a.ciclo()
    assert "mexc_limite_solicitudes" in codigos(db) and a.estado()["estado"] == "ERROR"


def test_2_dato_atrasado(mk_agente, db, csv_feed):
    a = mk_agente()
    a.iniciar()
    v = velas_hasta(csv_feed, IDX)
    r = a.procesar(v, ahora_de(v) + 3 * 86_400)
    assert "atrasado" in r["error"] and a.estado()["estado"] == "ERROR" and n(db, "orders") == 0 and n(db, "decisions") == 0


def test_3_ollama_detenido(mk_agente, db, csv_feed):
    def caido(request):
        return httpx.Response(502, json={"detail": "Ollama no responde"})
    a = mk_agente("llm", llm_con(caido))
    a.iniciar()
    v = velas_hasta(csv_feed, IDX)
    r = a.procesar(v, ahora_de(v))
    assert "Ollama" in r["error"] and a.estado()["estado"] == "ERROR" and n(db, "orders") == 0 and "llm_no_disponible" in codigos(db)


def test_4_json_invalido_se_rechaza_tras_reintentos_limitados(mk_agente, db, csv_feed):
    llamadas = []

    def basura(request):
        llamadas.append(1)
        return httpx.Response(200, json={"message": {"content": "compra todo ya"}})
    a = mk_agente("llm", llm_con(basura))
    a.iniciar()
    v = velas_hasta(csv_feed, IDX)
    r = a.procesar(v, ahora_de(v))
    assert len(llamadas) == 3 and "inválido" in r["error"] and n(db, "orders") == 0 and "llm_json_invalido" in codigos(db)


@pytest.mark.parametrize("cuerpo", [{"accion": "comprar", "simbolo": "ETHUSDT", "fecha_vela": "X", "justificacion": "x"}, {"accion": "apalancar", "simbolo": "BTCUSDT", "fecha_vela": "X", "justificacion": "x"},
                                    {"accion": "comprar", "simbolo": "BTCUSDT", "fecha_vela": "X", "justificacion": "x", "extra": 1}])
def test_4b_simbolo_accion_o_campos_no_permitidos(mk_agente, db, csv_feed, cuerpo):
    a = mk_agente("llm", llm_con(lambda r: httpx.Response(200, json={"message": {"content": json.dumps(cuerpo)}})))
    a.iniciar()
    v = velas_hasta(csv_feed, IDX)
    assert "error" in a.procesar(v, ahora_de(v)) and n(db, "orders") == 0


def test_5_clave_incorrecta_no_reintenta(mk_agente, db, csv_feed):
    llamadas = []

    def rechaza(request):
        llamadas.append(1)
        return httpx.Response(401, json={"detail": "API key ausente o incorrecta."})
    a = mk_agente("llm", llm_con(rechaza))
    a.iniciar()
    v = velas_hasta(csv_feed, IDX)
    r = a.procesar(v, ahora_de(v))
    assert len(llamadas) == 1 and "API key" in r["error"] and "llm_clave_incorrecta" in codigos(db) and n(db, "orders") == 0


def test_6_saldo_insuficiente(mk_agente, db, csv_feed):
    a = mk_agente("llm", llm_con(llm_respuesta("comprar")))
    a.iniciar()
    db.ejecutar("UPDATE state SET cash=2.0, equity=2.0, equity_inicio_dia=2.0 WHERE run_id='t'")
    v = velas_hasta(csv_feed, IDX)
    a.procesar(v, ahora_de(v))
    d = db.una("SELECT * FROM decisions WHERE run_id='t'")
    assert d["estado"] == "rechazada" and "insuficiente" in d["motivo_riesgo"] and a.estado()["qty"] == 0
    assert d["accion_llm"] == "comprar" and d["accion_final"] == "mantener"
    assert db.una("SELECT estado FROM orders WHERE run_id='t'")["estado"] == "rechazada" and "saldo_insuficiente" in codigos(db)


def test_7_evento_duplicado_no_opera_dos_veces(mk_agente, db, csv_feed):
    a = mk_agente("llm", llm_con(llm_respuesta("comprar")))
    a.iniciar()
    v = velas_hasta(csv_feed, IDX)
    a.procesar(v, ahora_de(v))
    ordenes, estado = n(db, "orders"), a.estado()
    segundo = a.procesar(v, ahora_de(v))
    assert segundo["duplicada"] is True
    assert n(db, "orders") == ordenes == 1 and n(db, "decisions") == 1 and a.estado()["cash"] == estado["cash"] and "vela_duplicada" in codigos(db)


def test_8_reinicio_recupera_estado_sin_duplicar(mk_agente, db, cfg, forecaster, csv_feed):
    from app.agent import Agente
    a = mk_agente("llm", llm_con(llm_respuesta("comprar")), run_id="live", modo="live")
    a.iniciar()
    v = velas_hasta(csv_feed, IDX)
    a.procesar(v, ahora_de(v))
    antes = a.estado()
    b = Agente(cfg, db, csv_feed, forecaster, llm_con(llm_respuesta("comprar")), run_id="live", modo="live", estrategia="llm")
    despues = b.estado()
    assert despues["qty"] == antes["qty"] and despues["cash"] == antes["cash"] and despues["estado"] == "PAUSADO" and "reinicio" in codigos(db)
    b.iniciar()
    assert b.procesar(v, ahora_de(v)).get("duplicada") and n(db, "orders", "live") == 1


def test_9_detener_bloquea_ordenes_y_no_liquida_por_defecto(mk_agente, db, csv_feed):
    a = mk_agente("llm", llm_con(llm_respuesta("comprar")))
    a.iniciar()
    v = velas_hasta(csv_feed, IDX)
    a.procesar(v, ahora_de(v))
    qty = a.estado()["qty"]
    a.detener()
    s = a.estado()
    assert s["estado"] == "DETENIDO" and s["qty"] == qty > 0 and "sin liquidar" in s["motivo"]
    assert a.ciclo() == {"omitido": "DETENIDO"}
    v2 = velas_hasta(csv_feed, IDX + 1)
    assert a.procesar(v2, ahora_de(v2))["estado"] == "rechazada" and a.estado()["qty"] == qty


def test_9b_detener_con_liquidacion_explicita(mk_agente, db, csv_feed):
    a = mk_agente("llm", llm_con(llm_respuesta("comprar")))
    a.iniciar()
    v = velas_hasta(csv_feed, IDX)
    a.procesar(v, ahora_de(v))
    a.detener(liquidar=True)
    assert a.estado()["qty"] == 0 and n(db, "trades") == 1 and "liquidada" in a.estado()["motivo"]


def test_agente_aumenta_posicion_por_tramos(mk_agente, db, csv_feed):
    a = mk_agente("llm", llm_con(llm_respuesta("comprar")), order_fraction=0.3, allow_add_to_position=True)
    a.iniciar()
    for i in range(4):
        v = velas_hasta(csv_feed, IDX + i)
        a.procesar(v, ahora_de(v))
    s = a.estado()
    assert n(db, "orders") == 4 and s["qty"] > 0 and s["qty"] * float(v.close.iloc[-1]) <= 0.9 * s["equity"] + 1e-6
    montos = [o["monto"] for o in db.filas("SELECT monto FROM orders WHERE run_id='t' AND estado='ejecutada' ORDER BY id")]
    assert montos[0] == pytest.approx(0.3 * 50_000, rel=1e-3) and montos[-1] < montos[0]
