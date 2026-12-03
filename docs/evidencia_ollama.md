# Evidencia: LLM local con Ollama

Fecha de la medición: 2026-12-03 (UTC).

## Software y modelo

| Elemento | Valor |
|---|---|
| Ollama | 0.40.19 (`ollama --version`) |
| Modelo | `llama3.2:3b` (ID `a80c4f17acd5`) |
| Parámetros / cuantización | 3.2B, Q4_K_M |
| Tamaño en disco | 2.0 GB (`ollama list`) |
| Tamaño cargado | 2.6 GB, 100% GPU, contexto 4096 (`ollama ps`) |
| Capacidades | completion, tools |

## Hardware

| Componente | Valor |
|---|---|
| CPU | AMD Ryzen 7 7445HS (12 hilos lógicos) |
| GPU usada por Ollama | NVIDIA GeForce RTX 4050 Laptop GPU, 6141 MiB (`nvidia-smi`) |
| GPU integrada | AMD Radeon 740M (no usada por Ollama) |
| RAM | 15.2 GB |
| Sistema | Windows 11 Home |

## Inferencia local

Todas las consultas se hicieron contra servicios en `127.0.0.1`: el backend llama al gateway autenticado en `http://127.0.0.1:8001`, y el gateway reenvía a Ollama en `http://127.0.0.1:11434`. `curl http://127.0.0.1:11434` devolvió `Ollama is running`. Ninguna consulta al LLM sale de la máquina; la única conexión externa es la lectura pública de velas en MEXC (`GET /api/v3/klines`).

Controles del gateway verificados con los servicios en ejecución:

| Prueba | Resultado |
|---|---|
| `GET /health` (gateway 8001 y backend 8000) | 200 `{"ok":true}` |
| `POST /api/chat` al gateway sin `X-API-Key` | 401 `API key ausente o incorrecta.` |
| `POST /api/chat` al gateway con clave incorrecta | 401 `API key ausente o incorrecta.` |
| `GET /api/estado` al backend sin clave o con clave incorrecta | 401 `API key ausente o incorrecta. Envíe la cabecera X-API-Key.` |

## Tiempo de respuesta (5 consultas)

Cada consulta usa el cliente `LLMClient` del backend, con el mismo prompt, herramientas de solo lectura, `format` con el esquema JSON y `temperature=0`. El contexto se construyó con velas reales de MEXC y el pronóstico del MLP. La latencia incluye backend → gateway → Ollama y la validación estricta del esquema (`accion`, `simbolo`, `fecha_vela`, `justificacion`).

| # | Vela | Esquema válido | Latencia (ms) | Acción propuesta |
|---|---|---|---|---|
| 1 | 2026-11-28 | sí | 70 527 | comprar |
| 2 | 2026-11-29 | sí | 1 646 | comprar |
| 3 | 2026-11-30 | sí | 1 747 | comprar |
| 4 | 2026-12-01 | sí | 1 728 | comprar |
| 5 | 2026-12-02 | sí | 1 629 | comprar |

- Cumplimiento del esquema: 5 de 5.
- La primera consulta incluye la carga del modelo en la GPU (arranque en frío). Con el modelo cargado, la mediana es 1 728 ms (consultas 2 a 5: media 1 688 ms).

Observación cualitativa: el modelo propuso `comprar` en las cinco velas, incluso cuando el pronóstico (p. ej. 0.00153) estaba por debajo del umbral 0.002, y una justificación es incoherente ("pronóstico muy bajo … por lo que se decide comprar"). El esquema se cumple, pero el razonamiento de un modelo de 3B no es confiable; por eso las propuestas pasan siempre por el control de riesgo determinista.
