const CLAVE = "agente_api_key";

export const guardarClave = (k: string) => sessionStorage.setItem(CLAVE, k);
export const leerClave = () => sessionStorage.getItem(CLAVE) ?? "";
export const borrarClave = () => sessionStorage.removeItem(CLAVE);

export class ErrorApi extends Error {
  constructor(public estado: number, mensaje: string) {
    super(mensaje);
  }
}

export async function api<T>(ruta: string, metodo = "GET", cuerpo?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(ruta, {
      method: metodo,
      headers: { "X-API-Key": leerClave(), "Content-Type": "application/json" },
      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
    });
  } catch {
    throw new ErrorApi(0, "No se pudo contactar al backend. Verifique que esté en ejecución en el puerto 8000.");
  }
  if (!r.ok) {
    const d = await r.json().catch(() => ({ detail: r.statusText }));
    throw new ErrorApi(r.status, typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail));
  }
  return r.json() as Promise<T>;
}
