import { useCallback, useEffect, useState } from "react";
import { api, borrarClave, ErrorApi, guardarClave, leerClave } from "./api";
import type { Decision, Estado, Evento, Orden, PuntoPatrimonio } from "./types";

const fecha = (ms: number) => new Date(ms).toISOString().slice(0, 16).replace("T", " ") + " UTC";
const hora = (s: number) => new Date(s * 1000).toLocaleString();
const usd = (n: number) => n.toLocaleString("es-MX", { maximumFractionDigits: 2 });
const pct = (n: number | null | undefined) => (n === null || n === undefined ? "n/d" : `${(n * 100).toFixed(2)}%`);

function Curva({ datos }: { datos: PuntoPatrimonio[] }) {
  if (datos.length < 2) return <p className="nota">Aún no hay suficientes velas procesadas para graficar.</p>;
  const w = 640, h = 160, p = 8;
  const ys = datos.map((d) => d.equity);
  const min = Math.min(...ys), max = Math.max(...ys), rango = max - min || 1;
  const pts = datos.map((d, i) => `${p + (i / (datos.length - 1)) * (w - 2 * p)},${h - p - ((d.equity - min) / rango) * (h - 2 * p)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="curva" role="img" aria-label="Patrimonio en el tiempo">
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

function Login({ alEntrar }: { alEntrar: () => void }) {
  const [clave, setClave] = useState("");
  const [error, setError] = useState("");
  const entrar = async () => {
    guardarClave(clave.trim());
    try {
      await api<Estado>("/api/estado");
      alEntrar();
    } catch (e) {
      borrarClave();
      setError(e instanceof ErrorApi && e.estado === 401 ? "API key incorrecta." : (e as Error).message);
    }
  };
  return (
    <main className="login">
      <h1>Agente IA de trading</h1>
      <p className="nota">Modo Paper: no se envían órdenes reales. Ingrese la API key del backend; solo se guarda en esta pestaña.</p>
      <input type="password" value={clave} onChange={(e) => setClave(e.target.value)} placeholder="BACKEND_API_KEY" autoComplete="off" />
      <button onClick={entrar} disabled={!clave.trim()}>Entrar</button>
      {error && <p className="error" role="alert">{error}</p>}
    </main>
  );
}

function Panel({ salir }: { salir: () => void }) {
  const [estado, setEstado] = useState<Estado | null>(null);
  const [decisiones, setDecisiones] = useState<Decision[]>([]);
  const [ordenes, setOrdenes] = useState<Orden[]>([]);
  const [curva, setCurva] = useState<PuntoPatrimonio[]>([]);
  const [eventos, setEventos] = useState<Evento[]>([]);
  const [error, setError] = useState("");
  const [liquidar, setLiquidar] = useState(false);

  const cargar = useCallback(async () => {
    try {
      const [e, d, o, c, ev] = await Promise.all([
        api<Estado>("/api/estado"), api<Decision[]>("/api/decisiones?limite=20"), api<Orden[]>("/api/ordenes?limite=20"),
        api<PuntoPatrimonio[]>("/api/patrimonio"), api<Evento[]>("/api/eventos?limite=15"),
      ]);
      setEstado(e); setDecisiones(d); setOrdenes(o); setCurva(c); setEventos(ev); setError("");
    } catch (err) {
      if (err instanceof ErrorApi && err.estado === 401) { borrarClave(); salir(); return; }
      setError((err as Error).message);
    }
  }, [salir]);

  useEffect(() => {
    cargar();
    const t = setInterval(cargar, 5000);
    return () => clearInterval(t);
  }, [cargar]);

  const accion = async (ruta: string, cuerpo?: unknown) => {
    try { await api(ruta, "POST", cuerpo); await cargar(); } catch (err) { setError((err as Error).message); }
  };

  if (!estado) return <main><p>{error || "Cargando…"}</p></main>;
  const u = estado.ultima_decision;
  const enPosicion = estado.posicion_qty > 0;
  return (
    <main>
      <header>
        <div>
          <h1>Agente IA · {estado.activo} <span className="etiqueta">{estado.modo}</span></h1>
          <p className="nota">Modelo {estado.modelo_version} · LLM local {estado.llm_modelo} · velas {estado.intervalo}</p>
        </div>
        <button className="sec" onClick={() => { borrarClave(); salir(); }}>Salir</button>
      </header>
      {error && <p className="error" role="alert">{error}</p>}

      <section className="control">
        <span className={`estado e-${estado.estado}`}>{estado.estado}</span>
        <button onClick={() => accion("/api/agente/iniciar")} disabled={estado.estado === "ACTIVO"}>Iniciar</button>
        <button onClick={() => accion("/api/agente/pausar")} disabled={estado.estado !== "ACTIVO"}>Pausar</button>
        <button className="peligro" onClick={() => accion("/api/agente/detener", { liquidar })} disabled={estado.estado === "DETENIDO"}>Detener</button>
        <label><input type="checkbox" checked={liquidar} onChange={(e) => setLiquidar(e.target.checked)} /> Al detener, liquidar la posición</label>
        <span className="nota">{estado.motivo_estado}</span>
      </section>

      <section className="tarjetas">
        <div><h3>Fecha del dato</h3><p>{u ? fecha(u.open_time) : "sin datos"}</p></div>
        <div><h3>Pronóstico (siguiente día)</h3><p>{u ? pct(u.pronostico) : "n/d"}</p><small>señal del modelo: {u?.senal_modelo ?? "n/d"}</small></div>
        <div><h3>Indicadores</h3><p>SMA20: {u ? pct(u.dist_sma20) : "n/d"}</p><small>vol20: {u ? pct(u.vol20) : "n/d"}</small></div>
        <div><h3>Acción propuesta</h3><p>{u?.accion_llm ?? "n/d"} → {u?.accion_final ?? "n/d"}</p><small>{u?.motivo_llm ?? ""}</small></div>
        <div><h3>Estado de riesgo</h3><p className={estado.riesgo.estado !== "OK" ? "alerta" : ""}>{estado.riesgo.estado}</p><small>{u?.motivo_riesgo ?? ""}</small></div>
        <div><h3>Posición</h3><p>{enPosicion ? `${estado.posicion_qty.toFixed(6)} BTC` : "en efectivo"}</p><small>efectivo {usd(estado.efectivo)}</small></div>
        <div><h3>Patrimonio</h3><p>{usd(estado.patrimonio)}</p><small>capital inicial {usd(estado.capital_inicial)} · {pct(estado.resumen.rendimiento_neto)}</small></div>
        <div><h3>Resumen</h3><p>DD {pct(estado.resumen.max_drawdown)}</p><small>ops {estado.resumen.operaciones} · win rate {pct(estado.resumen.win_rate)} · rechazadas {estado.resumen.acciones_rechazadas}</small></div>
      </section>

      <section><h2>Patrimonio</h2><Curva datos={curva} /></section>

      <section>
        <h2>Decisiones recientes</h2>
        <div className="scroll"><table><thead><tr><th>Vela</th><th>Pronóstico</th><th>LLM</th><th>Final</th><th>Estado</th><th>Motivo</th><th>ms</th></tr></thead>
          <tbody>{decisiones.map((d) => (
            <tr key={d.open_time}><td>{fecha(d.open_time)}</td><td>{pct(d.pronostico)}</td><td>{d.accion_llm ?? "—"}</td><td>{d.accion_final}</td><td>{d.estado}</td>
              <td>{d.motivo_llm ?? d.motivo_riesgo}</td><td>{d.latencia_ms ? Math.round(d.latencia_ms) : "—"}</td></tr>))}</tbody></table></div>
      </section>

      <section>
        <h2>Órdenes Paper</h2>
        <div className="scroll"><table><thead><tr><th>Vela</th><th>Lado</th><th>Cantidad</th><th>Precio</th><th>Comisión</th><th>Estado</th><th>Motivo</th></tr></thead>
          <tbody>{ordenes.map((o) => (<tr key={o.id}><td>{fecha(o.open_time)}</td><td>{o.lado}</td><td>{o.qty.toFixed(6)}</td><td>{usd(o.precio)}</td><td>{usd(o.comision)}</td><td>{o.estado}</td><td>{o.motivo}</td></tr>))}</tbody></table></div>
      </section>

      <section>
        <h2>Eventos y errores</h2>
        <ul className="eventos">{eventos.map((e) => (<li key={e.id} className={`n-${e.nivel}`}><b>{hora(e.ts)}</b> · {e.codigo}: {e.mensaje}</li>))}</ul>
      </section>
    </main>
  );
}

export default function App() {
  const [dentro, setDentro] = useState(!!leerClave());
  return dentro ? <Panel salir={() => setDentro(false)} /> : <Login alEntrar={() => setDentro(true)} />;
}
