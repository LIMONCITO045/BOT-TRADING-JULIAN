# Informe: modelo sin LLM, agente con LLM y comprar y mantener

## Periodo y condiciones

- Replay con velas diarias reales de BTCUSDT (MEXC) del 2026-11-10 al 2026-12-02: 23 velas, ejecutado el 2026-12-03 UTC. El periodo es posterior a TR, VA y TE e independiente de ellos.
- Las tres estrategias usan el mismo periodo, el mismo capital (50 000 USDT), la misma exposición máxima (90%), comisión 0%, deslizamiento de 5 pb por lado y los mismos controles de riesgo. Cualquier posición abierta se liquida al último cierre.
- Modelo: MLP 20→16→16→1, ensamble de 3 semillas, umbral 0.002, sin cambios. LLM: `llama3.2:3b` en Ollama local (RTX 4050 Laptop, ver `evidencia_ollama.md`).
- En el periodo, BTC cayó de 73 788 a 58 934 USDT (−20.1% cierre a cierre).
- Fuentes: `comparacion_2026-11-10_2026-12-02.csv/json` y `replay.db`. La corrida en vivo (`evidencia_vivo/`) se reporta aparte.

## Resultados

| Métrica | Modelo sin LLM | Agente con LLM | Comprar y mantener |
|---|---|---|---|
| Rendimiento neto | **−13.46%** | −18.19% | −18.19% |
| Máximo drawdown | −13.46% | −18.37% | −18.37% |
| Operaciones ejecutadas (cerradas) | 10 (5) | 2 (1) | 2 (1) |
| Win rate (operaciones cerradas) | 20% (1 de 5) | 0% (0 de 1) | 0% (0 de 1) |
| Costos (deslizamiento) | 202.13 USDT | 40.45 USDT | 40.45 USDT |
| Latencia media de decisión | no aplica (sin LLM) | 1 858 ms (mín. 1 591, máx. 2 737) | no aplica |
| Acciones rechazadas por riesgo | 1 | 22 | 0 |
| Patrimonio final | 43 270.32 | 40 905.33 | 40 905.33 |

## Interpretación

**El LLM no aportó valor en este periodo.** `llama3.2:3b` propuso `comprar` en las 23 velas, incluidas las 14 en que el modelo indicaba `efectivo` (pronóstico ≤ 0.002, y en dos casos negativo). Tras la primera compra, el control de riesgo rechazó las 22 propuestas siguientes: 21 por "ya hay una posición abierta; no se recompra" y una por pérdida diaria máxima. El agente con LLM quedó, en la práctica, como comprar y mantener, con el mismo resultado al centavo y sin aprovechar ninguna señal del modelo. Algunas justificaciones del LLM también fueron incoherentes (por ejemplo, "pronóstico muy bajo … por lo que se decide comprar"). El esquema JSON se cumplió siempre; lo que falló fue el criterio. Lo único útil que aportó la arquitectura fue la capa determinista de riesgo, que acotó la propuesta. El ciclo en vivo del 2026-12-02 repitió el patrón: el LLM propuso comprar con señal `efectivo` y se ejecutó la compra Paper.

**El modelo sin LLM perdió menos que comprar y mantener (−13.5% frente a −18.2%), pero eso no demuestra habilidad.** Con 5 operaciones cerradas y 1 ganadora, la diferencia se explica sobre todo por haber estado fuera del mercado parte de una caída del 20%. Un periodo bajista favorece a cualquier regla que pase tiempo en efectivo. Una tasa de aciertos del 20% sobre 5 operaciones no permite distinguir el resultado del azar. El modelo además pagó cinco veces más costos por rotación.

## Límites

- **Periodo corto.** 23 velas diarias y 5 operaciones cerradas son ruido estadístico. Estos resultados no prueban rentabilidad ni falta de ella, ni para el modelo ni para el agente.
- **Rendimiento positivo no demostrado.** Las tres estrategias perdieron dinero. El rendimiento positivo que exige la práctica no está demostrado ni en este periodo ni en la evaluación previa.
- **Comparación previa desfavorable al MLP.** En el Avance 3, la regresión lineal superó al MLP en el conjunto de validación (VA). El MLP se usa porque fue el modelo aprobado para el proyecto, no porque haya mostrado ser mejor.
- **Conjunto de prueba contaminado.** El conjunto TE ya se consultó una vez durante una verificación del pipeline. Debe declararse como contaminado en el Avance 5 y no usarse como evaluación limpia. El periodo del 2026-11-10 en adelante es independiente de TR, VA y TE y es la única evaluación fuera de muestra no contaminada, aunque sea muy corta.
- **Supuestos de ejecución.** Se ejecuta al cierre más el deslizamiento, sin comisión (0%) ni impacto de mercado. Con una comisión típica de mercado, la rotación del modelo sin LLM empeoraría su resultado.
- **Modelo de lenguaje pequeño.** Un modelo de 3B parámetros no razona de forma confiable sobre umbrales numéricos. Probar otro modelo de Ollama sería una línea futura, pero elegirlo con este mismo periodo sería ajustarlo con resultados de replay. Por eso no se hizo.

## Conclusión

El sistema funciona de punta a punta con servicios reales: datos de MEXC, MLP, LLM local tras un gateway autenticado, riesgo determinista, motor Paper y persistencia. Los nueve escenarios de error se comportan como se diseñó (`evidencia_errores.md`). Como estrategia de inversión, ni el modelo ni el agente con LLM tienen evidencia de valor. En este periodo, el LLM empeoró el resultado respecto del modelo solo y se comportó como comprar y mantener.
