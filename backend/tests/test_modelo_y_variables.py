import json
import shutil

import numpy as np
import pandas as pd
import pytest

from app import features
from app.errors import DataError
from app.model import Forecaster
from conftest import RAIZ


def test_modelo_reproduce_rmse_de_va_del_avance_2(forecaster, csv_feed):
    d = csv_feed.df
    r = d.close.pct_change()
    filas = []
    for i in range(20, len(d) - 1):
        lags = r.iloc[i - 19:i + 1].to_numpy()[::-1]
        filas.append((d.open_time.iloc[i + 1], forecaster.predecir(lags), d.close.iloc[i + 1] / d.close.iloc[i] - 1))
    t = pd.DataFrame(filas, columns=["ot", "pred", "real"])
    n = len(t)
    va = t.iloc[int(n * 0.70):int(n * 0.85)]
    assert len(va) in (415, 416, 417)
    rmse = float(np.sqrt(np.mean((va.pred - va.real) ** 2)))
    assert rmse == pytest.approx(0.02405, abs=3e-4)


def test_forma_incorrecta_informa_esperada_y_recibida(forecaster):
    with pytest.raises(DataError, match=r"\(20,\).*\(19,\)"):
        forecaster.predecir(np.zeros(19))


def test_rezagos_no_finitos(forecaster):
    x = np.zeros(20)
    x[3] = np.nan
    with pytest.raises(DataError, match="no finitos"):
        forecaster.predecir(x)


def test_modelo_alterado_no_se_carga(tmp_path):
    for f in (RAIZ / "artifacts").iterdir():
        shutil.copy(f, tmp_path / f.name)
    p = tmp_path / "mlp_n16_s42.npz"
    p.write_bytes(p.read_bytes() + b"x")
    with pytest.raises(ValueError, match="huella"):
        Forecaster(str(tmp_path))


def test_variables_solo_usan_historia_hasta_t(csv_feed):
    v = csv_feed.df.iloc[:200].copy()
    a = features.construir(v)
    v2 = pd.concat([v, v.iloc[[-1]].assign(open_time=v.open_time.iloc[-1] + 86_400_000, close=v.close.iloc[-1] * 3)], ignore_index=True)
    assert np.allclose(features.construir(v2.iloc[:200])["lags"], a["lags"])
    assert a["lags"][0] == pytest.approx(v.close.iloc[-1] / v.close.iloc[-2] - 1)
    assert a["vol20"] == pytest.approx(np.std(np.diff(v.close.iloc[-21:]) / v.close.iloc[-21:-1].to_numpy(), ddof=1))


@pytest.mark.parametrize("caso,msg", [("vacio", "vacío"), ("duplicada", "duplicada"), ("invalido", "no positivos"), ("corta", "insuficiente"), ("hueco", "huecos")])
def test_validaciones_de_datos(csv_feed, caso, msg):
    v = csv_feed.df.iloc[:60].copy()
    if caso == "vacio":
        v = v.iloc[0:0]
    elif caso == "duplicada":
        v = pd.concat([v, v.iloc[[5]]], ignore_index=True)
    elif caso == "invalido":
        v.loc[10, "close"] = -1.0
    elif caso == "corta":
        v = v.iloc[:15]
    elif caso == "hueco":
        v = v.drop(index=30)
    with pytest.raises(DataError, match=msg):
        features.construir(v)


def test_csv_feed_usa_milisegundos_utc(csv_feed):
    assert csv_feed.df.open_time.iloc[0] == 1_553_126_400_000
    assert set(csv_feed.df.open_time.diff().dropna().astype("int64")) == {86_400_000}
