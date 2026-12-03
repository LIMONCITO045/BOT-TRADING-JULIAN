# Replay 2026-11-10 a 2026-12-02 (identificado como replay)

Archivos: `comparacion_2026-11-10_2026-12-02.csv` y `comparacion_2026-11-10_2026-12-02.json`.

- Comando (desde `backend`, el 2026-12-03 UTC): `python -m scripts.replay --desde 2026-11-10 --hasta 2026-12-02 --fuente mexc --con-llm`
- Datos: velas diarias cerradas de BTCUSDT descargadas de MEXC (`GET /api/v3/klines`) en el momento de la corrida. La última vela cerrada en ese momento era la del 2026-12-02.
- Cobertura: 23 velas diarias (2026-11-10 a 2026-12-02, ambas incluidas), es decir, 23 ciclos de decisión por estrategia. Supera el mínimo de 20.
- LLM: `llama3.2:3b` en Ollama local, vía el gateway autenticado en `127.0.0.1:8001`.
- Base de datos: `backend/replay.db` (no versionada), con `run_id` `replay-modelo-2026-11-10_2026-12-02` y `replay-llm-2026-11-10_2026-12-02`. Estos runs están separados del run `live` (`backend/agente.db`), cuya evidencia está en `evidencia_vivo/`.
- Al final del periodo, cualquier posición abierta se liquida al cierre de la última vela para comparar con el mismo criterio que comprar y mantener.
- No se cambió el modelo, los pesos, el escalador ni el umbral 0.002, y nada se ajustó con estos resultados.

| Estrategia | Rendimiento neto | Máx. drawdown | Operaciones | Win rate | Acciones rechazadas | Latencia media LLM |
|---|---|---|---|---|---|---|
| Modelo sin LLM | −13.46% | −13.46% | 10 (5 cerradas) | 20% | 1 | — |
| Agente con LLM | −18.19% | −18.37% | 2 (1 cerrada) | 0% | 22 | 1 858 ms |
| Comprar y mantener | −18.19% | −18.37% | 2 (1 cerrada) | 0% | 0 | — |
