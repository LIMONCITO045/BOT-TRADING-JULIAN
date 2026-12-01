import time


def con_reintentos(fn, excepciones, intentos=3, espera=1.0, dormir=time.sleep, al_reintentar=None):
    ultimo = None
    for i in range(max(1, intentos)):
        try:
            return fn()
        except excepciones as exc:
            ultimo = exc
            if i < intentos - 1:
                if al_reintentar:
                    al_reintentar(i + 1, exc)
                dormir(espera * (2 ** i))
    raise ultimo
