import json
import sqlite3
import threading
import time

ESQUEMA = """
CREATE TABLE IF NOT EXISTS runs(run_id TEXT PRIMARY KEY, modo TEXT, estrategia TEXT, creado REAL, config TEXT);
CREATE TABLE IF NOT EXISTS state(run_id TEXT PRIMARY KEY, estado TEXT, cash REAL, qty REAL, costo_entrada REAL, comisiones REAL,
  deslizamiento REAL, equity REAL, dia TEXT, equity_inicio_dia REAL, actualizado REAL, motivo TEXT);
CREATE TABLE IF NOT EXISTS decisions(id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, open_time INTEGER, ts REAL, close REAL, pronostico REAL,
  senal_modelo TEXT, dist_sma20 REAL, vol20 REAL, accion_llm TEXT, motivo_llm TEXT, accion_final TEXT, estado TEXT, motivo_riesgo TEXT,
  latencia_ms REAL, UNIQUE(run_id, open_time));
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, open_time INTEGER, lado TEXT, qty REAL, precio REAL,
  monto REAL, comision REAL, deslizamiento REAL, estado TEXT, motivo TEXT, UNIQUE(run_id, open_time, lado, estado));
CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, entrada INTEGER, salida INTEGER, pnl_neto REAL);
CREATE TABLE IF NOT EXISTS equity(run_id TEXT, open_time INTEGER, close REAL, cash REAL, qty REAL, equity REAL, PRIMARY KEY(run_id, open_time));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, run_id TEXT, nivel TEXT, codigo TEXT, mensaje TEXT);
CREATE TABLE IF NOT EXISTS config(clave TEXT PRIMARY KEY, valor TEXT);
"""


class Store:
    def __init__(self, ruta: str):
        self.con = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.con.executescript(ESQUEMA)

    def ejecutar(self, sql, params=()):
        with self.lock:
            return self.con.execute(sql, params)

    def filas(self, sql, params=()):
        with self.lock:
            return [dict(r) for r in self.con.execute(sql, params).fetchall()]

    def una(self, sql, params=()):
        f = self.filas(sql, params)
        return f[0] if f else None

    def transaccion(self):
        return _Tx(self)

    def evento(self, run_id, nivel, codigo, mensaje):
        self.ejecutar("INSERT INTO events(ts,run_id,nivel,codigo,mensaje) VALUES(?,?,?,?,?)", (time.time(), run_id, nivel, codigo, str(mensaje)[:500]))

    def crear_run(self, run_id, modo, estrategia, config: dict, capital: float):
        with self.lock:
            if not self.una("SELECT 1 FROM runs WHERE run_id=?", (run_id,)):
                self.ejecutar("INSERT INTO runs VALUES(?,?,?,?,?)", (run_id, modo, estrategia, time.time(), json.dumps(config, default=str)))
                self.ejecutar("INSERT INTO state VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (run_id, "DETENIDO", capital, 0.0, 0.0, 0.0, 0.0, capital, "", capital, time.time(), "inicial"))

    def get_config(self, clave, defecto=None):
        f = self.una("SELECT valor FROM config WHERE clave=?", (clave,))
        return json.loads(f["valor"]) if f else defecto

    def set_config(self, clave, valor):
        self.ejecutar("INSERT INTO config VALUES(?,?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (clave, json.dumps(valor)))


class _Tx:
    def __init__(self, store):
        self.s = store

    def __enter__(self):
        self.s.lock.acquire()
        self.s.con.execute("BEGIN IMMEDIATE")
        return self.s

    def __exit__(self, tipo, exc, tb):
        try:
            self.s.con.execute("ROLLBACK" if tipo else "COMMIT")
        finally:
            self.s.lock.release()
        return False
