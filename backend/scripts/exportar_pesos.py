import collections
import hashlib
import json
import pickle
import sys
import zipfile
from pathlib import Path

import numpy as np

DTIPOS = {"FloatStorage": np.float32, "DoubleStorage": np.float64, "LongStorage": np.int64}


def _reconstruir(almacen, offset, size, stride, *_):
    arr = almacen
    if not size:
        return arr[offset:offset + 1].reshape(())
    return np.lib.stride_tricks.as_strided(arr[offset:], shape=size, strides=[s * arr.itemsize for s in stride]).copy()


def cargar_pt(ruta):
    z = zipfile.ZipFile(ruta)
    base = [n for n in z.namelist() if n.endswith("data.pkl")][0][:-8]

    class U(pickle.Unpickler):
        def find_class(self, mod, name):
            if name == "_rebuild_tensor_v2":
                return _reconstruir
            if name == "OrderedDict":
                return collections.OrderedDict
            if name.endswith("Storage"):
                return name
            return super().find_class(mod, name)

        def persistent_load(self, pid):
            _, tipo, clave = pid[0], pid[1], pid[2]
            nombre = tipo if isinstance(tipo, str) else tipo.__name__
            return np.frombuffer(z.read(f"{base}data/{clave}"), dtype=DTIPOS[nombre])

    return U(z.open(base + "data.pkl")).load()


def main(origen, destino, semillas=(42, 7, 2026)):
    origen, destino = Path(origen), Path(destino)
    huellas = {}
    for s in semillas:
        w = cargar_pt(origen / f"C8-MLP-n16-s{s}.pt")
        nombre = f"mlp_n16_s{s}.npz"
        np.savez(destino / nombre, w0=w["red.0.weight"], b0=w["red.0.bias"], w1=w["red.3.weight"], b1=w["red.3.bias"], w2=w["red.5.weight"], b2=w["red.5.bias"])
        huellas[nombre] = hashlib.sha256((destino / nombre).read_bytes()).hexdigest()
    print(json.dumps(huellas, indent=1))
    return huellas


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
