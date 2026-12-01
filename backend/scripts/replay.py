import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from app.agent import Agente, _fecha
from app.baselines import comprar_y_mantener
from app.config import cargar_settings
from app.db import Store
from app.llm import LLMClient
from app.market import CsvFeed, MexcFeed
from app.model import Forecaster

FILAS = [("modelo", "Modelo sin LLM"), ("llm", "Agente con LLM"), ("bh", "Comprar y mantener")]


def ms(fecha: str) -> int:
    return int(datetime.strptime(fecha, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)


def historial(args, cfg):
    if args.fuente == "csv":
        return CsvFeed(cfg.csv_path).df
    feed = MexcFeed(cfg.mexc_base, cfg.symbol, cfg.interval)
    return feed.cerradas(limite=1000)


def correr(estrategia, df, desde, hasta, cfg, db, modelo, llm, run_id):
    a = Agente(cfg, db, None, modelo, llm, run_id=run_id, modo="replay", estrategia=estrategia)
    a.iniciar()
    rango = df[(df.open_time >= ms(desde)) & (df.open_time <= ms(hasta))]
    for ot in rango.open_time:
        res = a.procesar(df[df.open_time <= ot].reset_index(drop=True), (ot + 86_400_000) / 1000)
        if "error" in res:
            raise SystemExit(f"Replay detenido en {_fecha(int(ot))}: {res['error']}")
    ult = rango.iloc[-1]
    a.liquidar(float(ult.close), int(ult.open_time), "liquidación al último cierre del periodo")
    return a.resumen()


def main():
    p = argparse.ArgumentParser(description="Replay histórico (identificado como replay, separado de la conexión en vivo).")
    p.add_argument("--desde", required=True)
    p.add_argument("--hasta", required=True)
    p.add_argument("--fuente", choices=["csv", "mexc"], default="mexc")
    p.add_argument("--con-llm", action="store_true", help="incluye el agente con LLM (requiere gateway y Ollama activos)")
    p.add_argument("--db", default="replay.db")
    p.add_argument("--salida", default="../docs")
    args = p.parse_args()
    cfg = cargar_settings()
    df = historial(args, cfg)
    db, modelo = Store(args.db), Forecaster(cfg.artifacts_dir)
    resultados = {}
    sufijo = f"{args.desde}_{args.hasta}"
    resultados["Modelo sin LLM"] = correr("modelo", df, args.desde, args.hasta, cfg, db, modelo, None, f"replay-modelo-{sufijo}")
    if args.con_llm:
        llm = LLMClient(cfg.llm_gateway_url, cfg.llm_gateway_key, cfg.llm_model, cfg.llm_timeout)
        resultados["Agente con LLM"] = correr("llm", df, args.desde, args.hasta, cfg, db, modelo, llm, f"replay-llm-{sufijo}")
    rango = df[(df.open_time >= ms(args.desde)) & (df.open_time <= ms(args.hasta))].reset_index(drop=True)
    resultados["Comprar y mantener"] = comprar_y_mantener(rango, cfg)
    tabla = pd.DataFrame(resultados).T
    tabla.insert(0, "periodo", f"{args.desde} a {args.hasta} (replay, {len(rango)} velas)")
    destino = Path(args.salida)
    destino.mkdir(parents=True, exist_ok=True)
    tabla.to_csv(destino / f"comparacion_{sufijo}.csv")
    (destino / f"comparacion_{sufijo}.json").write_text(json.dumps(resultados, indent=1, default=str), encoding="utf-8")
    print(tabla.round(4).to_string())


if __name__ == "__main__":
    main()
