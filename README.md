# Agente IA de trading (modo Paper)

Proyecto final de Deep Learning para Finanzas. Autor: Julián Pérez Ortega.

El agente observa velas diarias cerradas de BTCUSDT (API pública de MEXC), calcula las variables con la misma definición del entrenamiento, consulta el MLP aprobado en la práctica, pide una propuesta a un LLM local (Ollama), la pasa por controles de riesgo deterministas y la ejecuta solo en un simulador Paper. No existe ninguna ruta de órdenes reales.

```
React + TypeScript ─► Backend FastAPI (X-API-Key) ─► MLP (NumPy) + indicadores
                                   │                        │
                                   ├─► Gateway (X-API-Key) ─► Ollama local
                                   ├─► Controles de riesgo ─► Motor Paper ─► SQLite
                                   └─► MEXC (solo GET /api/v3/klines)
```

## Estructura

- `backend/app`: agente, riesgo, motor Paper, cliente MEXC, cliente LLM, API.
- `backend/gateway`: proxy autenticado que protege a Ollama (Ollama no exige clave por defecto).
- `backend/artifacts`: pesos del MLP (3 semillas), `escalador.json` y `model_card.json` con versión, contrato de variables y huellas SHA-256.
- `backend/scripts/replay.py`: replay histórico y comparación modelo sin LLM / agente con LLM / comprar y mantener.
- `backend/tests`: pruebas automatizadas de controles y de los nueve errores.
- `frontend`: interfaz React + TypeScript.
- `docs/evidencia_t4`: salidas de `nvidia-smi` del entrenamiento en Tesla T4 (capítulos 8, 9 y 10).

## Instalación

Requisitos: Python 3.11+, Node 20+, Ollama.

```bash
cp .env.example backend/.env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Genere tres claves y complete `BACKEND_API_KEY`, `GATEWAY_API_KEY` y `LLM_GATEWAY_KEY` (las dos últimas deben ser iguales). No suba `.env`.

```bash
ollama pull llama3.2:3b
ollama serve

cd backend
pip install -r requirements.txt
uvicorn gateway.main:app --factory --host 127.0.0.1 --port 8001
uvicorn app.main:crear_app --factory --host 127.0.0.1 --port 8000

cd frontend
npm install
npm run dev
```

Abra http://localhost:5173 e ingrese `BACKEND_API_KEY`. La clave vive solo en `sessionStorage`; no se incluye en el build ni en variables VITE. Para usar otro modelo de Ollama, cámbielo en `OLLAMA_MODEL`; debe soportar salida JSON (y herramientas, si se desea que las use).

## Pruebas

```bash
cd backend
pip install -r requirements-dev.txt
pytest -v
```

La salida de referencia está en `docs/evidencia_pruebas.txt`. Las pruebas usan clientes simulados para MEXC y Ollama; no sustituyen la demostración con servicios reales.

## Ciclo del agente

1. Consulta velas cerradas (descarta la vela abierta) y valida activo, orden, duplicados, huecos y antigüedad.
2. Calcula `lag_0..lag_19`, distancia a SMA20 y volatilidad de 20 rendimientos; el MLP estima el rendimiento del siguiente día.
3. El LLM recibe datos estructurados (tratados como información, nunca como instrucciones) y herramientas de solo lectura; responde un JSON con `accion`, `simbolo`, `fecha_vela` y `justificacion`.
4. Se valida el esquema estricto; símbolo, acción o fecha no permitidos se rechazan.
5. Riesgo determinista: estado del agente, antigüedad del dato, pérdida diaria, sin ventas en corto ni recompra.
6. Motor Paper: saldo, tamaño mínimo, precisión de cantidad, comisión y deslizamiento. Una vela se procesa una sola vez (restricción única en SQLite).
7. La UI muestra el resultado y el agente espera la siguiente vela.

## Supuestos documentados

- Capital inicial 50,000 USDT; comisión 0.0%; deslizamiento 5 pb por lado (`SLIPPAGE_BPS`).
- Ejecución al cierre de la vela decidida más el deslizamiento (en cripto el cierre de t coincide con la apertura de t+1).
- Exposición máxima 90% del patrimonio, pérdida diaria máxima 5%, antigüedad máxima del dato 30 h. Se guardan en configuración (`PUT /api/config/riesgo`, protegido); el LLM no puede modificarlos.
- Al alcanzar la pérdida diaria se bloquean compras ese día; vender sigue permitido porque reduce riesgo.
- Detener bloquea nuevas órdenes y conserva la posición; liquidar es explícito (casilla en la UI o `STOP_LIQUIDATES=true`).
- Tras reiniciar el backend, el estado se recupera de SQLite y el agente queda en PAUSADO hasta que el usuario lo reanude.
- Con error de MEXC, del LLM o dato atrasado: reintentos limitados con espera creciente; si fallan, el agente pasa a ERROR y no decide hasta que el usuario lo reanude.

## Replay y comparación

```bash
cd backend
python -m scripts.replay --desde 2026-11-10 --hasta 2026-12-02 --fuente mexc --con-llm
```

Compara, con el mismo periodo y costos, el modelo sin LLM, el agente con LLM y comprar y mantener (rendimiento neto, drawdown, win rate, operaciones, latencia, acciones rechazadas) y escribe CSV/JSON en `docs/`. Los resultados de replay se identifican como `replay` y no se mezclan con la corrida en vivo.

## Los nueve errores

| Escenario | Prueba |
|---|---|
| API sin respuesta / límite 429 | `test_1_*`, `test_1b_*` |
| Dato atrasado | `test_2_dato_atrasado` |
| Ollama detenido | `test_3_ollama_detenido` |
| JSON inválido | `test_4_*`, `test_4b_*` |
| Clave incorrecta | `test_5_*` y `test_api_rechaza_sin_clave...` |
| Saldo insuficiente | `test_6_saldo_insuficiente` |
| Evento duplicado | `test_7_*` |
| Reinicio del backend | `test_8_*` |
| Botón de detención | `test_9_*`, `test_9b_*` |

Para la demostración con servicios reales, provoque cada caso (apague Ollama, use una clave errónea, desconecte la red) y capture la UI y la tabla `events` de SQLite.

## Evidencia

Corridas con servicios reales (MEXC, Ollama `llama3.2:3b` local, gateway autenticado) del 2026-12-03 UTC:

- [Informe de comparación y límites](docs/informe.md)
- [Replay 2026-11-10 a 2026-12-02: nota](docs/replay_nota.md), [CSV](docs/comparacion_2026-11-10_2026-12-02.csv), [JSON](docs/comparacion_2026-11-10_2026-12-02.json)
- [Corrida en vivo (run `live`)](docs/evidencia_vivo/): [decisions](docs/evidencia_vivo/decisions.csv), [orders](docs/evidencia_vivo/orders.csv), [equity](docs/evidencia_vivo/equity.csv), [events](docs/evidencia_vivo/events.csv)
- [Los nueve errores con servicios reales](docs/evidencia_errores.md)
- [Ollama: versión, hardware y latencia](docs/evidencia_ollama.md)
- [Salida de las pruebas automatizadas](docs/evidencia_pruebas.txt) y [entrenamiento en Tesla T4](docs/evidencia_t4)

## Modelo

MLP 20→16→16→1, ensamble de 3 semillas, entrenado en Google Colab con Tesla T4 (evidencia en `docs/evidencia_t4`). Regla de señal: comprar si el pronóstico supera 0.002; en otro caso, efectivo (umbral elegido con VA en el Avance 3). La inferencia usa NumPy; `scripts/exportar_pesos.py` convierte los checkpoints `.pt`, y la equivalencia se verificó contra el RMSE de VA del Avance 2.
