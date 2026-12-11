import os, sqlite3
from pathlib import Path

DB_PATH = Path(os.getenv('PREDICTAI_DB', Path(__file__).resolve().parents[1] / 'predictai.db'))

def connect():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('manager','engineer')), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS machines(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), name TEXT NOT NULL, asset_tag TEXT NOT NULL, machine_type TEXT NOT NULL, location TEXT DEFAULT '', description TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(company_id, asset_tag));
        CREATE TABLE IF NOT EXISTS readings(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), machine_id INTEGER NOT NULL REFERENCES machines(id) ON DELETE CASCADE, recorded_at TEXT NOT NULL, values_json TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'manual', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS analyses(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), machine_id INTEGER NOT NULL REFERENCES machines(id) ON DELETE CASCADE, status TEXT NOT NULL, summary TEXT NOT NULL, details_json TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS maintenance_records(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), machine_id INTEGER NOT NULL REFERENCES machines(id) ON DELETE CASCADE, title TEXT NOT NULL, notes TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'open', created_by INTEGER REFERENCES users(id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS machine_thresholds(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), machine_id INTEGER NOT NULL REFERENCES machines(id) ON DELETE CASCADE, sensor_key TEXT NOT NULL, min_value REAL, max_value REAL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(machine_id, sensor_key));
        CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), machine_id INTEGER NOT NULL REFERENCES machines(id), title TEXT NOT NULL, description TEXT DEFAULT '', severity TEXT NOT NULL DEFAULT 'medium', sensor_key TEXT DEFAULT '', trigger_value REAL, threshold_value REAL, status TEXT NOT NULL DEFAULT 'open', notes TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP, acknowledged_at TEXT, resolved_at TEXT);
        CREATE TABLE IF NOT EXISTS work_orders(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), machine_id INTEGER NOT NULL REFERENCES machines(id), alert_id INTEGER REFERENCES alerts(id), title TEXT NOT NULL, description TEXT DEFAULT '', priority TEXT NOT NULL DEFAULT 'medium', assigned_to TEXT DEFAULT '', due_date TEXT, status TEXT NOT NULL DEFAULT 'open', created_by INTEGER REFERENCES users(id), created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS activity_log(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), user_id INTEGER, event_type TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS devices(machine_id INTEGER PRIMARY KEY REFERENCES machines(id) ON DELETE CASCADE, company_id INTEGER NOT NULL REFERENCES companies(id), key_hash TEXT NOT NULL UNIQUE);
        CREATE INDEX IF NOT EXISTS idx_readings_company_machine_time ON readings(company_id,machine_id,recorded_at);
        CREATE INDEX IF NOT EXISTS idx_alerts_company_status ON alerts(company_id,status,severity);
        CREATE INDEX IF NOT EXISTS idx_work_orders_company_status ON work_orders(company_id,status,due_date);
        """)
        # Backward-compatible additions for databases created by earlier releases.
        cols={r['name'] for r in c.execute("PRAGMA table_info(machines)")}
        if 'is_active' not in cols: c.execute("ALTER TABLE machines ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
