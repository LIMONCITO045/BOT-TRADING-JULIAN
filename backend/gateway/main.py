import hmac
import os

import httpx
from fastapi import FastAPI, Header, HTTPException, Request

from app.config import RAIZ, _cargar_env

CAMPOS = {"model", "messages", "stream", "format", "options", "tools"}


def crear_gateway(clave: str | None = None, ollama_url: str | None = None, modelos: set | None = None, http: httpx.Client | None = None) -> FastAPI:
    clave = clave if clave is not None else os.environ.get("GATEWAY_API_KEY", "")
    if len(clave) < 16:
        raise RuntimeError("GATEWAY_API_KEY no está definida o es demasiado corta (mínimo 16 caracteres). Ollama no se expone sin autenticación.")
    url = (ollama_url or os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")).rstrip("/")
    permitidos = modelos if modelos is not None else {m.strip() for m in os.environ.get("OLLAMA_ALLOWED_MODELS", os.environ.get("OLLAMA_MODEL", "llama3.2:3b")).split(",") if m.strip()}
    cliente = http or httpx.Client(timeout=float(os.environ.get("LLM_TIMEOUT_SECONDS", "120")))
    app = FastAPI(title="Gateway autenticado para Ollama local")

    def autenticar(x_api_key):
        if not x_api_key or not hmac.compare_digest(x_api_key.encode(), clave.encode()):
            raise HTTPException(401, "API key ausente o incorrecta.")

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/api/chat")
    async def chat(request: Request, x_api_key: str | None = Header(default=None)):
        autenticar(x_api_key)
        try:
            cuerpo = await request.json()
        except ValueError:
            raise HTTPException(400, "El cuerpo debe ser JSON.")
        if not isinstance(cuerpo, dict) or cuerpo.get("model") not in permitidos:
            raise HTTPException(403, f"Modelo no permitido; modelos autorizados: {sorted(permitidos)}.")
        limpio = {k: v for k, v in cuerpo.items() if k in CAMPOS}
        limpio["stream"] = False
        try:
            r = cliente.post(f"{url}/api/chat", json=limpio)
        except (httpx.TimeoutException, httpx.TransportError):
            raise HTTPException(502, "Ollama no responde. Inícielo con 'ollama serve' y verifique el modelo descargado.")
        if r.status_code != 200:
            raise HTTPException(502, f"Ollama devolvió HTTP {r.status_code}: {r.text[:120]}")
        return r.json()

    return app


def app():
    _cargar_env(RAIZ / ".env")
    return crear_gateway()
