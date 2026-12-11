"""Device authentication and threshold-to-alert-to-work-order engine."""
import hashlib, json, math, secrets, sys
from datetime import datetime, timezone
from .db import connect, init_db

SENSORS = ('temperature_c','vibration_mm_s','rpm','current_a','pressure_bar','voltage_v','power_kw','frequency_hz','torque_nm','tool_wear_min')

def key_hash(key):
    return hashlib.sha256(key.encode()).hexdigest()

def issue_key(c, machine_id, company_id):
    """Create or rotate a machine's device key. Only the hash is stored."""
    key = secrets.token_urlsafe(32)
    c.execute('INSERT OR REPLACE INTO devices(machine_id,company_id,key_hash) VALUES(?,?,?)',
              (machine_id, company_id, key_hash(key)))
    return key

def clean_values(values):
    if not isinstance(values, dict) or not values:
        raise ValueError('values must be a non-empty object')
    out = {}
    for k, v in values.items():
        if k not in SENSORS:
            raise ValueError(f'unknown sensor: {k}')
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) <= 1e9 or not math.isfinite(v):
            raise ValueError(f'invalid value for {k}')
        out[k] = float(v)
    return out

def clean_stamp(stamp):
    if not stamp:
        return datetime.now(timezone.utc).isoformat()
    t = datetime.fromisoformat(str(stamp).replace('Z', '+00:00'))
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).isoformat()

def evaluate(c, company_id, machine_id, values):
    """Raise one open alert per sensor; a critical breach also opens a work order."""
    created = []
    limits = c.execute('SELECT sensor_key,min_value,max_value FROM machine_thresholds WHERE company_id=? AND machine_id=?',
                       (company_id, machine_id)).fetchall()
    for t in limits:
        key, v = t['sensor_key'], values.get(t['sensor_key'])
        if v is None:
            continue
        if t['max_value'] is not None and v > t['max_value']:
            limit = t['max_value']
        elif t['min_value'] is not None and v < t['min_value']:
            limit = t['min_value']
        else:
            continue
        severity = 'critical' if abs(v - limit) > 0.2 * max(abs(limit), 1) else 'high'
        old = c.execute("SELECT id,severity FROM alerts WHERE machine_id=? AND sensor_key=? AND status!='resolved'",
                        (machine_id, key)).fetchone()
        if old and (old['severity'] == 'critical' or severity != 'critical'):
            continue
        title = f'{key} outside limit'
        text = f'Measured {v:g}, limit {limit:g}.'
        if old:
            alert_id = old['id']
            c.execute("UPDATE alerts SET severity='critical',trigger_value=?,description=? WHERE id=?", (v, text, alert_id))
        else:
            alert_id = c.execute('INSERT INTO alerts(company_id,machine_id,title,description,severity,sensor_key,trigger_value,threshold_value) VALUES(?,?,?,?,?,?,?,?)',
                                 (company_id, machine_id, title, text, severity, key, v, limit)).lastrowid
        if severity == 'critical':
            c.execute("INSERT INTO work_orders(company_id,machine_id,alert_id,title,description,priority) VALUES(?,?,?,?,?,'high')",
                      (company_id, machine_id, alert_id, f'Inspect: {title}', text))
        created.append(alert_id)
    return created

if __name__ == '__main__':  # python -m predictai.telemetry ASSET_TAG
    init_db()
    with connect() as c:
        rows = c.execute('SELECT id,company_id FROM machines WHERE asset_tag=?', (sys.argv[1],)).fetchall()
        if len(rows) != 1:
            sys.exit('Asset tag not found, or used by more than one company.')
        print(issue_key(c, rows[0]['id'], rows[0]['company_id']))
