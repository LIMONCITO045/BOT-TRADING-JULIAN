import hashlib
import json
from pathlib import Path

import numpy as np

from .errors import DataError
from .features import VENTANA


class Forecaster:
    def __init__(self, directorio: str):
        d = Path(directorio)
        self.card = json.loads((d / "model_card.json").read_text(encoding="utf-8"))
        esc = json.loads((d / "escalador.json").read_text(encoding="utf-8"))
        self.mu, self.sd = float(esc["media"]), float(esc["desviacion"])
        self.pesos = []
        for nombre, sha in self.card["archivos_sha256"].items():
            contenido = (d / nombre).read_bytes()
            if hashlib.sha256(contenido).hexdigest() != sha:
                raise ValueError(f"El archivo {nombre} no coincide con la huella registrada en model_card.json; no se carga un modelo alterado.")
            self.pesos.append(dict(np.load(d / nombre)))
        if not self.pesos:
            raise ValueError("model_card.json no lista pesos del modelo.")
        self.version = self.card["version"]
        self.umbral_aprobado = float(self.card["umbral_aprobado"])

    def predecir(self, lags) -> float:
        x = np.asarray(lags, dtype="float32")
        if x.shape != (VENTANA,):
            raise DataError(f"Forma incorrecta: se esperaba ({VENTANA},) y se recibió {x.shape}.")
        if not np.isfinite(x).all():
            raise DataError("Los rezagos contienen valores no finitos.")
        z = ((x - self.mu) / self.sd).astype("float32")[None, :]
        salidas = []
        for w in self.pesos:
            h = np.maximum(z @ w["w0"].T + w["b0"], 0)
            h = np.maximum(h @ w["w1"].T + w["b1"], 0)
            salidas.append(float((h @ w["w2"].T + w["b2"])[0, 0]))
        pred = float(np.mean(salidas)) * self.sd + self.mu
        if not np.isfinite(pred):
            raise DataError("El pronóstico no es finito.")
        return pred
