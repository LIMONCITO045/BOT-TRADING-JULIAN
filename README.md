# Agente IA de trading (modo Paper)

![Modo](https://img.shields.io/badge/modo-Paper%20(sin%20órdenes%20reales)-orange)
![Activo](https://img.shields.io/badge/activo-BTCUSDT%201d-F7931A?logo=bitcoin&logoColor=white)
![Pruebas](https://img.shields.io/badge/pruebas-40%20pasan-brightgreen?logo=pytest&logoColor=white)

**Backend:**
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Uvicorn](https://img.shields.io/badge/Uvicorn-499848?logo=gunicorn&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?logo=pydantic&logoColor=white)
![HTTPX](https://img.shields.io/badge/HTTPX-1F5A96)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?logo=pytest&logoColor=white)

**Modelo y datos:**
![NumPy](https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-entrenamiento-EE4C2C?logo=pytorch&logoColor=white)
![Google Colab](https://img.shields.io/badge/Google%20Colab-F9AB00?logo=googlecolab&logoColor=white)
![Tesla T4](https://img.shields.io/badge/NVIDIA-Tesla%20T4-76B900?logo=nvidia&logoColor=white)
![MEXC](https://img.shields.io/badge/MEXC-API%20pública%20(klines)-1972F5)

**LLM local:**
![Ollama](https://img.shields.io/badge/Ollama-local-000000?logo=ollama&logoColor=white)
![Llama 3.2](https://img.shields.io/badge/Llama%203.2-3B-0467DF?logo=meta&logoColor=white)

**Frontend:**
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-5-646CFF?logo=vite&logoColor=white)
![Node.js](https://img.shields.io/badge/Node.js-20%2B-5FA04E?logo=nodedotjs&logoColor=white)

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
- Por defecto no se recompra con una posición abierta. Con `ALLOW_ADD_TO_POSITION=true` se puede aumentar la posición por tramos de `ORDER_FRACTION` del patrimonio, sin superar nunca la exposición máxima.
- Detener bloquea nuevas órdenes y conserva la posición; liquidar es explícito (casilla en la UI o `STOP_LIQUIDATES=true`).
- Tras reiniciar el backend, el estado se recupera de SQLite y el agente queda en PAUSADO hasta que el usuario lo reanude.
- Con error de MEXC, del LLM o dato atrasado: reintentos limitados con espera creciente; si fallan, el agente pasa a ERROR y no decide hasta que el usuario lo reanude.

## Modo intradía (5 minutos)

Las variables de entorno permiten que el agente decida en cada vela cerrada de 5 minutos en lugar de una vez al día, y que compre por tramos mientras haya efectivo y margen de exposición. Use otra base de datos para no mezclarlo con el run diario. En PowerShell, desde `backend`:

```powershell
$env:INTERVAL='5m'; $env:POLL_SECONDS='300'; $env:MAX_DATA_AGE_HOURS='0.25'; $env:ALLOW_ADD_TO_POSITION='true'; $env:ORDER_FRACTION='0.10'; $env:DB_PATH='agente_5m.db'
python -m uvicorn app.main:crear_app --factory --host 127.0.0.1 --port 8000
```

Advertencia: el MLP se entrenó con rendimientos diarios. Con velas de 5 minutos las variables quedan fuera del dominio de entrenamiento, así que el pronóstico no tiene validez estadística. Este modo sirve para demostrar el ciclo del agente, no para evaluar la estrategia. La evidencia y el informe corresponden al modo diario.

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


![alt text](image.png)
![alt text](image-1.png)
