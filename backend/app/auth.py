import hmac

from fastapi import Header, HTTPException, Request


def exigir_clave(request: Request, x_api_key: str | None = Header(default=None)):
    esperada = request.app.state.settings.api_key
    if not esperada or not x_api_key or not hmac.compare_digest(x_api_key.encode(), esperada.encode()):
        request.app.state.store.evento("live", "warn", "auth_rechazada", f"Acceso rechazado a {request.url.path}: API key ausente o incorrecta.")
        raise HTTPException(status_code=401, detail="API key ausente o incorrecta. Envíe la cabecera X-API-Key.")
