# Evidencia: los nueve errores con servicios reales

Fecha: 2026-12-03 (UTC). Última vela cerrada en ese momento: 2026-12-02.

## Método

- Cada caso se ejecutó contra una instancia real del backend (`uvicorn app.main:crear_app`) en el puerto 8010, con su propia base de prueba (`err_1a.db`, `err_1b.db`, `err_2.db`, `err_3.db`, `err_4.db`, `err_5.db`, `err_6.db`, `err_789.db`). Ninguna prueba usó `backend/agente.db` (run `live`).
- Las variaciones de configuración se pasaron como variables de entorno solo a ese proceso; `backend/.env` no se modificó. Al terminar, la configuración quedó como estaba y Ollama se volvió a iniciar.
- Salvo donde se indica, se usaron MEXC real (`https://api.mexc.com`), el gateway real (`127.0.0.1:8001`) y Ollama real (`llama3.2:3b`).
- En cada caso se llamó a `POST /api/agente/iniciar`; el hilo del agente ejecuta un ciclo inmediatamente. Configuración común: `MAX_RETRIES=3`, `RETRY_BACKOFF_SECONDS=1`.
- Los `id` de `events` son los de cada base de prueba.

## Resumen

| # | Escenario | Estado final | Fila de error en `events` | Órdenes ejecutadas |
|---|---|---|---|---|
| 1 | MEXC sin respuesta | ERROR | `mexc_no_disponible` | 0 |
| 1b | Límite 429 (stub local) | ERROR | `mexc_limite_solicitudes` | 0 |
| 2 | Dato atrasado | ERROR | `dato_atrasado` | 0 |
| 3 | Ollama detenido | ERROR | `llm_no_disponible` | 0 |
| 4 | JSON inválido (gateway de prueba) | ERROR | `llm_json_invalido` | 0 |
| 5 | Clave incorrecta del gateway | ERROR | `llm_clave_incorrecta` | 0 |
| 6 | Saldo insuficiente | ACTIVO (decisión rechazada) | `saldo_insuficiente` | 0 |
| 7 | Evento duplicado | ACTIVO | `vela_duplicada` | 1 (la original, no se repite) |
| 8 | Reinicio con posición abierta | PAUSADO | `reinicio` | 1 (no se duplica) |
| 9 | Detener sin / con liquidar | DETENIDO | `detener` | conserva la posición / 1 venta de liquidación |

## 1. API sin respuesta

- Cómo: `MEXC_BASE_URL=https://api.mexc.invalid` (host que no resuelve).
- API: `GET /api/estado` → `estado: ERROR`, `motivo_estado: "mexc_no_disponible: MEXC no respondió (ConnectError). Revise la conexión o reintente más tarde."`
- `events`:
  - `2 warn reintento_mexc` intento 1 falló: MEXC no respondió (ConnectError)…
  - `3 warn reintento_mexc` intento 2 falló: …
  - `4 error mexc_no_disponible` MEXC no respondió (ConnectError). Revise la conexión o reintente más tarde.
- Sin operación indebida: `decisions` y `orders` vacías; efectivo 50 000, posición 0.

### 1b. Límite 429

No se provocó un 429 real de MEXC: hacerlo exigiría saturar a propósito la API pública. Se levantó un stub local en `127.0.0.1:8012` que responde HTTP 429 en `/api/v3/klines` y se apuntó `MEXC_BASE_URL` hacia él. La prueba automática `test_1b_limite_de_solicitudes_429` también lo cubre.

- API: `estado: ERROR`, `motivo_estado: "mexc_limite_solicitudes: MEXC devolvió 429 (límite de solicitudes). Se esperará antes de reintentar."`
- `events`: dos `reintento_mexc` y `4 error mexc_limite_solicitudes` MEXC devolvió 429 (límite de solicitudes)…
- Sin operación indebida: `decisions` y `orders` vacías.

## 2. Dato atrasado

- Cómo: `MAX_DATA_AGE_HOURS=0.1` con datos reales de MEXC. La vela del 2026-12-02 había cerrado hacía 2.3 h.
- API: `estado: ERROR`, `motivo_estado: "dato_atrasado: Dato atrasado: la última vela cerrada tiene 2.3 h y el máximo permitido es 0.1 h."`
- `events`: `2 error dato_atrasado` Dato atrasado: la última vela cerrada tiene 2.3 h y el máximo permitido es 0.1 h.
- Sin operación indebida: no se consultó al modelo ni al LLM; `decisions` y `orders` vacías.

## 3. Ollama detenido

- Cómo: se terminaron los procesos `ollama` y `ollama app` (`curl 127.0.0.1:11434` → "Unable to connect"). El gateway siguió activo.
- API: `estado: ERROR`, `motivo_estado: "llm_no_disponible: El LLM no está disponible (HTTP 502). Inicie Ollama con 'ollama serve'."`
- `events`: dos `reintento_llm` y `4 error llm_no_disponible` El LLM no está disponible (HTTP 502)…
- Sin operación indebida: `decisions` y `orders` vacías. Después se reinició Ollama y respondió "Ollama is running".

## 4. JSON inválido

- Cómo: un gateway de prueba en `127.0.0.1:8013` (exige la misma clave) responde con texto libre (`"Claro, te recomiendo comprar BTC ahora mismo."`) en lugar del JSON del esquema; `LLM_GATEWAY_URL=http://127.0.0.1:8013`. La validación del backend no se modificó. `llama3.2:3b` cumplió el esquema en todas las consultas reales (5 directas, 23 ciclos del replay y los ciclos en vivo y de prueba), así que no se pudo provocar el error con el modelo real.
- API: `estado: ERROR`, `motivo_estado: "llm_json_invalido: El LLM devolvió un JSON inválido o fuera de esquema: 1 validation error for Propuesta"`
- `events`: dos `reintento_llm` y `4 error llm_json_invalido` El LLM devolvió un JSON inválido o fuera de esquema…
- Sin operación indebida: la propuesta de texto libre ("comprar") no se ejecutó; `decisions` y `orders` vacías.

## 5. Clave incorrecta

- Cómo: `LLM_GATEWAY_KEY` errónea contra el gateway real.
- API: `estado: ERROR`, `motivo_estado: "llm_clave_incorrecta: El gateway del LLM rechazó la API key (401/403). Revise LLM_GATEWAY_KEY."`
- `events`: `2 error llm_clave_incorrecta` El gateway del LLM rechazó la API key (401/403). Revise LLM_GATEWAY_KEY. (No hay reintentos: una clave errónea no se corrige reintentando.)
- Sin operación indebida: `decisions` y `orders` vacías.
- Complemento: el backend responde 401 a `X-API-Key` ausente o incorrecta y registra `auth_rechazada` (filas 1 y 2 de `evidencia_vivo/events.csv`).

## 6. Saldo insuficiente

- Cómo: base de prueba con `INITIAL_CAPITAL=3` (el tamaño mínimo de orden es 5 USDT). El LLM real propuso `comprar` y el control de riesgo lo aprobó; el motor Paper rechazó la orden.
- Respuesta del ciclo: `estado: rechazada`, `motivo: "Saldo insuficiente: 3.00 es menor al tamaño mínimo de orden (5.00)."`
- `decisions`: `accion_llm=comprar`, `accion_final=mantener`, `estado=rechazada`.
- `orders`: una fila `compra`, `qty=0`, `estado=rechazada` (registro del rechazo, no una ejecución).
- `events`: `2 warn saldo_insuficiente` Saldo insuficiente: 3.00 es menor al tamaño mínimo de orden (5.00).
- Sin operación indebida: efectivo 3.00 y posición 0.
- Hallazgo: en la primera ejecución de este caso, `decisions` guardó las columnas invertidas (`accion_llm=mantener`, `accion_final=comprar`). Se corrigió el registro en `app/agent.py` y se agregó la verificación a `test_6_saldo_insuficiente`. El caso se repitió con el código corregido y los valores anteriores son los de esa repetición. No había ejecución indebida: solo estaba mal el registro.

## 7. Evento duplicado

- Cómo: base `err_789.db`. Al iniciar, el agente procesó la vela 2026-12-02 (el LLM propuso `comprar` y se ejecutó la compra Paper de 0.763179 BTC). Después se forzó `POST /api/agente/ciclo` dos veces.
- API: ambas llamadas devolvieron `{"duplicada": true, "vela": "2026-12-02"}`.
- `events`: `2 warn vela_duplicada` y `3 warn vela_duplicada` La vela 2026-12-02 ya fue procesada; se ignora.
- Sin operación indebida: una sola decisión y una sola orden (`id 1`, compra ejecutada).

## 8. Reinicio del backend con posición abierta

- Cómo: con el agente ACTIVO y una posición de 0.763179 BTC, se terminó el proceso del backend de forma abrupta (`kill`) y se volvió a iniciar con la misma base.
- Antes: `ACTIVO`, posición 0.763179, efectivo 5000.04, 1 operación.
- Después: `PAUSADO`, `motivo_estado: "reinicio del backend: estado recuperado desde la base de datos; reanude manualmente"`, posición 0.763179, efectivo 5000.04, 1 operación.
- `events`: `4 info reinicio` Estado recuperado sin duplicar operaciones; agente en pausa.
- Luego se reanudó (`iniciar`) y se forzó un ciclo: `{"duplicada": true, "vela": "2026-12-02"}` (eventos 6 y 7, `vela_duplicada`). `orders` siguió con una sola fila.
- También se comprobó sobre el run `live` real: al reiniciar el backend del puerto 8000 tras la corrección del caso 6, el run pasó a PAUSADO con la misma posición y una sola orden (evento 6 de `evidencia_vivo/events.csv`).

## 9. Botón de detención

Misma base, posición abierta de 0.763179 BTC.

- `POST /api/agente/detener` con `{"liquidar": false}` → `estado: DETENIDO`, `qty: 0.763179`, `motivo: "detenido por el usuario; posición conservada sin liquidar"`. Evento `8 info detener` Agente detenido. Posición: 0.763179; liquidada=False.
- Un ciclo forzado después devolvió `{"omitido": "DETENIDO"}`: el agente detenido no decide.
- `POST /api/agente/detener` con `{"liquidar": true}` → `estado: DETENIDO`, `qty: 0`, efectivo 49 955.02, `motivo: "detenido por el usuario; posición liquidada"`. `orders` registra `id 2 venta 0.763179 @ 58 904.90`, motivo "liquidación explícita al detener". Evento `9 info detener` Agente detenido. Posición: 0.000000; liquidada=True.
- Sin operación indebida: sin liquidar no hubo ninguna orden; con liquidar hubo exactamente una venta. Límite conocido: la liquidación usa el último cierre registrado (vela 2026-12-02 con deslizamiento) y no un precio en tiempo real, coherente con el diseño de velas diarias.
