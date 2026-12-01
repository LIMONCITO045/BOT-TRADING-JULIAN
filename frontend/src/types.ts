export interface Decision {
  open_time: number;
  close: number;
  pronostico: number;
  senal_modelo: string;
  dist_sma20: number;
  vol20: number;
  accion_llm: string | null;
  motivo_llm: string | null;
  accion_final: string;
  estado: string;
  motivo_riesgo: string;
  latencia_ms: number | null;
}

export interface Resumen {
  rendimiento_neto: number;
  max_drawdown: number;
  operaciones: number;
  win_rate: number | null;
  costos_totales: number;
  latencia_media_ms: number | null;
  acciones_rechazadas: number;
  decisiones: number;
}

export interface Estado {
  activo: string;
  intervalo: string;
  modelo_version: string;
  llm_modelo: string;
  modo: string;
  estado: string;
  motivo_estado: string;
  efectivo: number;
  posicion_qty: number;
  patrimonio: number;
  capital_inicial: number;
  ultima_decision: Decision | null;
  riesgo: { max_exposure: number; max_daily_loss: number; max_data_age_hours: number; estado: string };
  resumen: Resumen;
}

export interface Orden {
  id: number;
  open_time: number;
  lado: string;
  qty: number;
  precio: number;
  monto: number;
  comision: number;
  estado: string;
  motivo: string;
}

export interface PuntoPatrimonio {
  open_time: number;
  close: number;
  equity: number;
}

export interface Evento {
  id: number;
  ts: number;
  nivel: string;
  codigo: string;
  mensaje: string;
}
