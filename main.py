import csv, io, json, os, secrets
from urllib.parse import urlsplit, quote
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
from fastapi import FastAPI, Request, Form, UploadFile, File, HTTPException, Body
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from .db import connect, init_db
from .ml import anomaly, forecast, MIN_ROWS
from .telemetry import evaluate, key_hash, clean_values, clean_stamp
from .security import hash_password, verify_password
from .analytics import analyse_readings, canonical_measurement_name, DISPLAY

BASE=Path(__file__).resolve().parents[1]
@asynccontextmanager
async def lifespan(app):
    init_db()
    seed_demo(); seed_extra()
    yield

app=FastAPI(title='PredictAI', version='1.0.0', description='Educational predictive-maintenance analytics platform', lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=os.getenv('PREDICTAI_SECRET') or secrets.token_hex(32), same_site='lax', https_only=False)
app.mount('/static', StaticFiles(directory=Path(__file__).parent/'static'), name='static')
templates=Jinja2Templates(directory=Path(__file__).parent/'templates')

@app.middleware('http')
async def same_origin(request, call_next):
    origin=request.headers.get('origin')
    if request.method=='POST' and origin and urlsplit(origin).netloc!=request.headers.get('host'):
        return JSONResponse({'detail':'Cross-site request blocked.'},status_code=403)
    return await call_next(request)

def seed_demo():
    with connect() as c:
        if c.execute('SELECT COUNT(*) FROM companies').fetchone()[0]: return
        cid=c.execute('INSERT INTO companies(name) VALUES(?)',('Demo Factory',)).lastrowid
        c.execute('INSERT INTO users(company_id,name,email,password_hash,role) VALUES(?,?,?,?,?)',(cid,'Factory Manager','manager@predictai.local',hash_password('PredictAI123!'),'manager'))
        c.execute('INSERT INTO users(company_id,name,email,password_hash,role) VALUES(?,?,?,?,?)',(cid,'Maintenance Engineer','engineer@predictai.local',hash_password('PredictAI123!'),'engineer'))
        samples=[('Main Motor','MTR-001','Electric Motor','Production Line A'),('Air Compressor','CMP-002','Compressor','Utilities Room'),('Cooling Pump','PMP-003','Pump','Cooling Section'),('Conveyor Unit','CNV-004','Conveyor','Packaging')]
        for name,tag,typ,loc in samples: c.execute('INSERT INTO machines(company_id,name,asset_tag,machine_type,location) VALUES(?,?,?,?,?)',(cid,name,tag,typ,loc))
        import random
        random.seed(7)
        now=datetime.now(timezone.utc)
        for mid in range(1,5):
            for i in range(45):
                vals={'temperature_c':round(random.gauss(65+mid*2,3),2),'vibration_mm_s':round(random.gauss(2.2,0.35),3),'rpm':round(random.gauss(1450,25),1),'current_a':round(random.gauss(3.4,0.25),2),'pressure_bar':round(random.gauss(5.2,0.18),2)}
                if mid==1 and i in (38,41,43): vals['vibration_mm_s']*=3.2; vals['temperature_c']+=18
                c.execute('INSERT INTO readings(company_id,machine_id,recorded_at,values_json,source) VALUES(?,?,?,?,?)',(cid,mid,(now-pd.Timedelta(minutes=(44-i)*10)).isoformat(),json.dumps(vals),'demo'))

def current_user(request):
    uid=request.session.get('uid')
    if not uid: return None
    with connect() as c: row=c.execute('SELECT id,company_id,name,email,role FROM users WHERE id=?',(uid,)).fetchone()
    return dict(row) if row else None

def page(request, name, **kwargs):
    user=current_user(request)
    return templates.TemplateResponse(request, name, {'user':user,**kwargs})

def require_user(request):
    user=current_user(request)
    if not user: raise HTTPException(401,'Please sign in.')
    return user

def require_engineer(user):
    if user['role']!='engineer': raise HTTPException(403,'Engineer role required.')

def get_machine(c, machine_id, company_id):
    m=c.execute('SELECT * FROM machines WHERE id=? AND company_id=?',(machine_id,company_id)).fetchone()
    if not m: raise HTTPException(404,'Machine not found.')
    return m

@app.get('/health')
def health(): return {'status':'ok','service':'PredictAI','version':'1.0.0'}

@app.get('/login',response_class=HTMLResponse)
def login_page(request:Request): return page(request,'login.html',error=None)

@app.post('/login')
def login(request:Request,email:str=Form(...),password:str=Form(...)):
    with connect() as c: u=c.execute('SELECT * FROM users WHERE email=?',(email.strip().lower(),)).fetchone()
    if not u or not verify_password(password,u['password_hash']): return page(request,'login.html',error='Invalid email or password.')
    request.session['uid']=u['id']
    return RedirectResponse('/',status_code=303)

@app.post('/logout')
def logout(request:Request): request.session.clear(); return RedirectResponse('/login',status_code=303)

@app.get('/',response_class=HTMLResponse)
def dashboard(request:Request):
    user=current_user(request)
    if not user: return RedirectResponse('/login',status_code=303)
    with connect() as c:
        machines=c.execute('SELECT m.*,COUNT(r.id) reading_count FROM machines m LEFT JOIN readings r ON r.machine_id=m.id WHERE m.company_id=? AND m.is_active=1 GROUP BY m.id ORDER BY m.name',(user['company_id'],)).fetchall()
        readings=c.execute('SELECT COUNT(*) FROM readings WHERE company_id=?',(user['company_id'],)).fetchone()[0]
        analyses=c.execute('SELECT COUNT(*) FROM analyses WHERE company_id=?',(user['company_id'],)).fetchone()[0]
        recent=c.execute('SELECT a.*,m.name machine_name FROM analyses a JOIN machines m ON m.id=a.machine_id WHERE a.company_id=? ORDER BY a.id DESC LIMIT 5',(user['company_id'],)).fetchall()
        alert_count=c.execute("SELECT COUNT(*) FROM alerts WHERE company_id=? AND status!='resolved'",(user['company_id'],)).fetchone()[0]
        open_orders=c.execute("SELECT COUNT(*) FROM work_orders WHERE company_id=? AND status IN ('open','in_progress')",(user['company_id'],)).fetchone()[0]
        orders=c.execute("SELECT status,COUNT(*) n FROM work_orders WHERE company_id=? GROUP BY status",(user['company_id'],)).fetchall()
        activity=c.execute("SELECT * FROM activity_log WHERE company_id=? ORDER BY id DESC LIMIT 8",(user['company_id'],)).fetchall()
        severity=c.execute("SELECT severity,COUNT(*) n FROM alerts WHERE company_id=? AND status!='resolved' GROUP BY severity",(user['company_id'],)).fetchall()
    return page(request,'dashboard.html',machines=machines,reading_count=readings,analysis_count=analyses,recent=recent,alert_count=alert_count,open_orders=open_orders,orders=orders,activity=activity,severity=severity)

@app.get('/machines',response_class=HTMLResponse)
def machines_page(request:Request):
    u=require_user(request)
    with connect() as c: rows=c.execute('SELECT m.*,COUNT(r.id) reading_count FROM machines m LEFT JOIN readings r ON r.machine_id=m.id WHERE m.company_id=? GROUP BY m.id ORDER BY m.id DESC',(u['company_id'],)).fetchall()
    return page(request,'machines.html',machines=rows)

@app.post('/machines')
def add_machine(request:Request,name:str=Form(...),asset_tag:str=Form(...),machine_type:str=Form(...),location:str=Form(''),description:str=Form('')):
    u=require_user(request); require_engineer(u)
    with connect() as c:
        try: c.execute('INSERT INTO machines(company_id,name,asset_tag,machine_type,location,description) VALUES(?,?,?,?,?,?)',(u['company_id'],name.strip(),asset_tag.strip(),machine_type.strip(),location.strip(),description.strip()))
        except Exception: raise HTTPException(400,'Could not add machine. Check that the asset tag is unique.')
    return RedirectResponse('/machines',status_code=303)


@app.post('/machines/{machine_id}/edit')
def edit_machine(request:Request,machine_id:int,name:str=Form(...),machine_type:str=Form(...),location:str=Form(''),description:str=Form('')):
    u=require_user(request); require_engineer(u)
    if not name.strip() or not machine_type.strip(): raise HTTPException(400,'Machine name and type are required.')
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        c.execute('UPDATE machines SET name=?,machine_type=?,location=?,description=? WHERE id=? AND company_id=?',(name.strip(),machine_type.strip(),location.strip(),description.strip(),machine_id,u['company_id']))
        log_activity(c,u,'machine_updated',f'Machine updated: {name.strip()}')
    return RedirectResponse(f'/machines/{machine_id}',status_code=303)

@app.post('/machines/{machine_id}/archive')
def archive_machine(request:Request,machine_id:int):
    u=require_user(request); require_engineer(u)
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        c.execute('UPDATE machines SET is_active=0 WHERE id=? AND company_id=?',(machine_id,u['company_id']))
        log_activity(c,u,'machine_archived',f'Machine archived: #{machine_id}')
    return RedirectResponse('/machines',status_code=303)

@app.get('/machines/{machine_id}',response_class=HTMLResponse)
def machine_detail(request:Request,machine_id:int):
    u=require_user(request)
    with connect() as c:
        m=get_machine(c,machine_id,u['company_id'])
        readings=c.execute('SELECT * FROM readings WHERE machine_id=? AND company_id=? ORDER BY id DESC LIMIT 100',(machine_id,u['company_id'])).fetchall()
        analyses=c.execute('SELECT * FROM analyses WHERE machine_id=? AND company_id=? ORDER BY id DESC LIMIT 10',(machine_id,u['company_id'])).fetchall()
        maintenance=c.execute('SELECT * FROM maintenance_records WHERE machine_id=? AND company_id=? ORDER BY id DESC',(machine_id,u['company_id'])).fetchall()
        threshold_rows=c.execute('SELECT * FROM machine_thresholds WHERE machine_id=? AND company_id=?',(machine_id,u['company_id'])).fetchall()
    threshold_map={x['sensor_key']:dict(x) for x in threshold_rows}
    chart_rows=list(reversed(readings))
    chart_labels=[]; chart_series={key:[] for key in DISPLAY}
    for item in chart_rows:
        chart_labels.append(item['recorded_at'])
        try: values=json.loads(item['values_json'])
        except Exception: values={}
        normalized={canonical_measurement_name(k):v for k,v in values.items()}
        for key in chart_series:
            value=normalized.get(key)
            chart_series[key].append(float(value) if isinstance(value,(int,float)) else None)
    latest_values={}
    if readings:
        try: latest_values={canonical_measurement_name(k):v for k,v in json.loads(readings[0]['values_json']).items()}
        except Exception: pass
    alerts=[]
    for key,limit in threshold_map.items():
        value=latest_values.get(key)
        if value is None: continue
        if limit['min_value'] is not None and float(value)<limit['min_value']:
            alerts.append({'sensor':DISPLAY.get(key,key),'value':value,'limit':limit['min_value'],'kind':'Below minimum','severity':'warning'})
        if limit['max_value'] is not None and float(value)>limit['max_value']:
            alerts.append({'sensor':DISPLAY.get(key,key),'value':value,'limit':limit['max_value'],'kind':'Above maximum','severity':'danger'})
    return page(request,'machine_detail.html',machine=m,readings=readings,analyses=analyses,maintenance=maintenance,thresholds=threshold_map,chart_labels=chart_labels,chart_series=chart_series,alerts=alerts,display=DISPLAY)

@app.post('/machines/{machine_id}/readings')
def add_reading(request:Request,machine_id:int,recorded_at:str=Form(''),temperature_c:str=Form(''),vibration_mm_s:str=Form(''),rpm:str=Form(''),current_a:str=Form(''),pressure_bar:str=Form('')):
    u=require_user(request); require_engineer(u)
    raw={'temperature_c':temperature_c,'vibration_mm_s':vibration_mm_s,'rpm':rpm,'current_a':current_a,'pressure_bar':pressure_bar}
    try: vals={k:float(v) for k,v in raw.items() if v.strip()!=''}
    except ValueError: raise HTTPException(400,'All measurement values must be numeric.')
    if not vals: raise HTTPException(400,'Enter at least one measurement.')
    if any(not pd.notna(v) or abs(v)>1e9 for v in vals.values()): raise HTTPException(400,'Invalid measurement value.')
    stamp=recorded_at.strip() or datetime.now(timezone.utc).isoformat()
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        c.execute('INSERT INTO readings(company_id,machine_id,recorded_at,values_json,source) VALUES(?,?,?,?,?)',(u['company_id'],machine_id,stamp,json.dumps(vals),'manual'))
        evaluate(c,u['company_id'],machine_id,vals)
    return RedirectResponse(f'/machines/{machine_id}',status_code=303)

@app.post('/machines/{machine_id}/upload')
async def upload_readings(request:Request,machine_id:int,file:UploadFile=File(...)):
    u=require_user(request); require_engineer(u)
    content=await file.read()
    if len(content)>10*1024*1024: raise HTTPException(413,'Maximum upload size is 10 MB.')
    try:
        if file.filename.lower().endswith('.csv'): df=pd.read_csv(io.BytesIO(content))
        elif file.filename.lower().endswith('.xlsx'): df=pd.read_excel(io.BytesIO(content))
        else: raise HTTPException(400,'Upload a CSV or XLSX file.')
    except HTTPException: raise
    except Exception: raise HTTPException(400,'Could not read the file. Check its format.')
    if df.empty or len(df)>10000: raise HTTPException(400,'File must contain 1–10,000 rows.')
    df.columns=[str(x).strip() for x in df.columns]
    time_col=next((x for x in df.columns if x.lower() in ('timestamp','recorded_at','datetime','date','time')),None)
    numeric=df.select_dtypes(include='number')
    if numeric.empty: raise HTTPException(400,'No numeric measurement columns found.')
    renamed={col:canonical_measurement_name(col) for col in numeric.columns}
    if len(set(renamed.values())) != len(renamed): raise HTTPException(400,'Two or more columns refer to the same sensor after name normalization.')
    numeric=numeric.rename(columns=renamed).replace([float('inf'),float('-inf')],pd.NA)
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        for i,row in df.iterrows():
            vals={renamed[str(k)]:float(v) for k,v in row.items() if str(k) in renamed and pd.notna(v) and abs(float(v)) <= 1e9}
            if not vals: continue
            stamp=str(row[time_col]) if time_col and pd.notna(row[time_col]) else datetime.now(timezone.utc).isoformat()
            c.execute('INSERT INTO readings(company_id,machine_id,recorded_at,values_json,source) VALUES(?,?,?,?,?)',(u['company_id'],machine_id,stamp,json.dumps(vals),'upload'))
            evaluate(c,u['company_id'],machine_id,vals)
    return RedirectResponse(f'/machines/{machine_id}',status_code=303)

@app.post('/machines/{machine_id}/analyse')
def run_analysis(request:Request,machine_id:int):
    u=require_user(request); require_engineer(u)
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        rows=c.execute('SELECT * FROM readings WHERE machine_id=? AND company_id=? ORDER BY id',(machine_id,u['company_id'])).fetchall()
        result=analyse_readings(rows)
        c.execute('INSERT INTO analyses(company_id,machine_id,status,summary,details_json) VALUES(?,?,?,?,?)',(u['company_id'],machine_id,result['status'],result['summary'],json.dumps(result)))
    return RedirectResponse(f'/machines/{machine_id}?analysis=done',status_code=303)

@app.post('/machines/{machine_id}/thresholds')
def save_thresholds(request:Request,machine_id:int,
                    temperature_c_min:str=Form(''),temperature_c_max:str=Form(''),
                    vibration_mm_s_min:str=Form(''),vibration_mm_s_max:str=Form(''),
                    rpm_min:str=Form(''),rpm_max:str=Form(''),
                    current_a_min:str=Form(''),current_a_max:str=Form(''),
                    pressure_bar_min:str=Form(''),pressure_bar_max:str=Form('')):
    u=require_user(request); require_engineer(u)
    submitted={'temperature_c':(temperature_c_min,temperature_c_max),'vibration_mm_s':(vibration_mm_s_min,vibration_mm_s_max),'rpm':(rpm_min,rpm_max),'current_a':(current_a_min,current_a_max),'pressure_bar':(pressure_bar_min,pressure_bar_max)}
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        for key,(low,high) in submitted.items():
            try: minimum=float(low) if low.strip() else None; maximum=float(high) if high.strip() else None
            except ValueError: raise HTTPException(400,'Threshold values must be numeric.')
            if minimum is not None and maximum is not None and minimum >= maximum: raise HTTPException(400,f'Minimum must be lower than maximum for {DISPLAY[key]}.')
            if minimum is None and maximum is None:
                c.execute('DELETE FROM machine_thresholds WHERE machine_id=? AND sensor_key=?',(machine_id,key)); continue
            c.execute('INSERT INTO machine_thresholds(company_id,machine_id,sensor_key,min_value,max_value,updated_at) VALUES(?,?,?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(machine_id,sensor_key) DO UPDATE SET min_value=excluded.min_value,max_value=excluded.max_value,updated_at=CURRENT_TIMESTAMP',(u['company_id'],machine_id,key,minimum,maximum))
    return RedirectResponse(f'/machines/{machine_id}#thresholds',status_code=303)

@app.post('/machines/{machine_id}/maintenance')
def add_maintenance(request:Request,machine_id:int,title:str=Form(...),notes:str=Form('')):
    u=require_user(request); require_engineer(u)
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        c.execute('INSERT INTO maintenance_records(company_id,machine_id,title,notes,created_by) VALUES(?,?,?,?,?)',(u['company_id'],machine_id,title.strip(),notes.strip(),u['id']))
    return RedirectResponse(f'/machines/{machine_id}',status_code=303)

@app.get('/analyses/{analysis_id}',response_class=HTMLResponse)
def analysis_detail(request:Request,analysis_id:int):
    u=require_user(request)
    with connect() as c:
        row=c.execute('SELECT a.*,m.name machine_name,m.asset_tag FROM analyses a JOIN machines m ON m.id=a.machine_id WHERE a.id=? AND a.company_id=?',(analysis_id,u['company_id'])).fetchone()
    if not row: raise HTTPException(404,'Analysis not found.')
    return page(request,'analysis.html',analysis=row,details=json.loads(row['details_json']))

@app.get('/reports/export.csv')
def export_csv(request:Request):
    u=require_user(request)
    with connect() as c: rows=c.execute('SELECT m.name machine,m.asset_tag,r.recorded_at,r.source,r.values_json FROM readings r JOIN machines m ON m.id=r.machine_id WHERE r.company_id=? ORDER BY r.id',(u['company_id'],)).fetchall()
    out=io.StringIO(); writer=csv.writer(out); writer.writerow(['machine','asset_tag','recorded_at','source','measurements_json'])
    for r in rows: writer.writerow([r['machine'],r['asset_tag'],r['recorded_at'],r['source'],r['values_json']])
    return StreamingResponse(iter([out.getvalue()]),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=predictai_readings.csv'})



def log_activity(c, user, event_type, message):
    c.execute('INSERT INTO activity_log(company_id,user_id,event_type,message) VALUES(?,?,?,?)',(user['company_id'],user['id'],event_type,message))

@app.get('/monitoring',response_class=HTMLResponse)
def monitoring(request:Request):
    u=require_user(request)
    with connect() as c:
        machines=c.execute('SELECT id,name,asset_tag FROM machines WHERE company_id=? AND is_active=1 ORDER BY name',(u['company_id'],)).fetchall()
        rows=c.execute('SELECT r.*,m.name machine_name FROM readings r JOIN machines m ON m.id=r.machine_id WHERE r.company_id=? ORDER BY r.id DESC LIMIT 100',(u['company_id'],)).fetchall()
    return page(request,'monitoring.html',machines=machines,readings=rows)

@app.get('/analytics',response_class=HTMLResponse)
def analytics_page(request:Request):
    u=require_user(request)
    with connect() as c:
        rows=c.execute('SELECT a.*,m.name machine_name,m.asset_tag FROM analyses a JOIN machines m ON m.id=a.machine_id WHERE a.company_id=? ORDER BY a.id DESC LIMIT 30',(u['company_id'],)).fetchall()
        machines=c.execute('SELECT id,name FROM machines WHERE company_id=? ORDER BY name',(u['company_id'],)).fetchall()
    return page(request,'analytics.html',analyses=rows,machines=machines)

@app.get('/maintenance',response_class=HTMLResponse)
def maintenance_page(request:Request):
    u=require_user(request)
    with connect() as c:
        orders=c.execute('SELECT w.*,m.name machine_name FROM work_orders w JOIN machines m ON m.id=w.machine_id WHERE w.company_id=? ORDER BY CASE w.status WHEN "open" THEN 0 WHEN "in_progress" THEN 1 ELSE 2 END,w.due_date',(u['company_id'],)).fetchall()
        machines=c.execute('SELECT id,name FROM machines WHERE company_id=? AND is_active=1 ORDER BY name',(u['company_id'],)).fetchall()
    return page(request,'maintenance.html',orders=orders,machines=machines)

@app.post('/work-orders')
def create_work_order(request:Request,machine_id:int=Form(...),title:str=Form(...),description:str=Form(''),priority:str=Form('medium'),assigned_to:str=Form(''),due_date:str=Form(''),alert_id:str=Form('')):
    u=require_user(request); require_engineer(u)
    if priority not in ('low','medium','high','critical'): raise HTTPException(400,'Invalid priority.')
    if not title.strip(): raise HTTPException(400,'A work order title is required.')
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        aid=int(alert_id) if alert_id.strip().isdigit() else None
        if aid and not c.execute('SELECT id FROM alerts WHERE id=? AND company_id=?',(aid,u['company_id'])).fetchone(): raise HTTPException(404,'Alert not found.')
        c.execute('INSERT INTO work_orders(company_id,machine_id,alert_id,title,description,priority,assigned_to,due_date,created_by) VALUES(?,?,?,?,?,?,?,?,?)',(u['company_id'],machine_id,aid,title.strip(),description.strip(),priority,assigned_to.strip(),due_date or None,u['id']))
        log_activity(c,u,'work_order_created',f'Work order created: {title.strip()}')
    return RedirectResponse('/maintenance',status_code=303)

@app.post('/work-orders/{order_id}/status')
def update_work_order(request:Request,order_id:int,status:str=Form(...)):
    u=require_user(request); require_engineer(u)
    if status not in ('open','in_progress','completed','cancelled'): raise HTTPException(400,'Invalid status.')
    with connect() as c:
        cur=c.execute('UPDATE work_orders SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND company_id=?',(status,order_id,u['company_id']))
        if not cur.rowcount: raise HTTPException(404,'Work order not found.')
        log_activity(c,u,'work_order_updated',f'Work order #{order_id} changed to {status}')
    return RedirectResponse('/maintenance',status_code=303)

@app.get('/alerts',response_class=HTMLResponse)
def alerts_page(request:Request):
    u=require_user(request)
    with connect() as c:
        alerts=c.execute('SELECT a.*,m.name machine_name,m.asset_tag FROM alerts a JOIN machines m ON m.id=a.machine_id WHERE a.company_id=? ORDER BY CASE a.severity WHEN "critical" THEN 0 WHEN "high" THEN 1 WHEN "medium" THEN 2 ELSE 3 END,a.id DESC',(u['company_id'],)).fetchall()
    return page(request,'alerts.html',alerts=alerts)

@app.post('/alerts/{alert_id}/status')
def alert_status(request:Request,alert_id:int,status:str=Form(...),notes:str=Form('')):
    u=require_user(request); require_engineer(u)
    if status not in ('open','acknowledged','resolved'): raise HTTPException(400,'Invalid alert status.')
    with connect() as c:
        cur=c.execute("UPDATE alerts SET status=?,notes=?,acknowledged_at=CASE WHEN ?='acknowledged' THEN CURRENT_TIMESTAMP ELSE acknowledged_at END,resolved_at=CASE WHEN ?='resolved' THEN CURRENT_TIMESTAMP ELSE resolved_at END WHERE id=? AND company_id=?",(status,notes.strip(),status,status,alert_id,u['company_id']))
        if not cur.rowcount: raise HTTPException(404,'Alert not found.')
        log_activity(c,u,'alert_updated',f'Alert #{alert_id} changed to {status}')
    return RedirectResponse('/alerts',status_code=303)

@app.get('/reports',response_class=HTMLResponse)
def reports_page(request:Request):
    u=require_user(request)
    with connect() as c:
        stats={
          'machines':c.execute('SELECT COUNT(*) FROM machines WHERE company_id=? AND is_active=1',(u['company_id'],)).fetchone()[0],
          'readings':c.execute('SELECT COUNT(*) FROM readings WHERE company_id=?',(u['company_id'],)).fetchone()[0],
          'analyses':c.execute('SELECT COUNT(*) FROM analyses WHERE company_id=?',(u['company_id'],)).fetchone()[0],
          'alerts':c.execute('SELECT COUNT(*) FROM alerts WHERE company_id=?',(u['company_id'],)).fetchone()[0],
          'work_orders':c.execute('SELECT COUNT(*) FROM work_orders WHERE company_id=?',(u['company_id'],)).fetchone()[0]}
    return page(request,'reports.html',stats=stats)

@app.get('/digital-twin',response_class=HTMLResponse)
def digital_twin(request:Request):
    u=require_user(request)
    with connect() as c:
        machines=c.execute('SELECT id,name,asset_tag,machine_type FROM machines WHERE company_id=? AND is_active=1 ORDER BY name',(u['company_id'],)).fetchall()
    return page(request,'digital_twin.html',machines=machines)

@app.get('/settings',response_class=HTMLResponse)
def settings_page(request:Request):
    u=require_user(request)
    with connect() as c:
        company=c.execute('SELECT name FROM companies WHERE id=?',(u['company_id'],)).fetchone()
    return page(request,'settings.html',company=company,message=request.query_params.get('m'))

@app.post('/settings')
def save_settings(request:Request,name:str=Form(...),email:str=Form(...),current_password:str=Form(...),new_password:str=Form(''),organization:str=Form('')):
    u=require_user(request); msg='Saved.'
    with connect() as c:
        row=c.execute('SELECT password_hash FROM users WHERE id=?',(u['id'],)).fetchone()
        email=email.strip().lower()
        if not verify_password(current_password,row['password_hash']): msg='Current password is wrong.'
        elif not name.strip() or (new_password and len(new_password)<10): msg='Enter a name, and use at least 10 characters for a new password.'
        elif c.execute('SELECT 1 FROM users WHERE email=? AND id!=?',(email,u['id'])).fetchone(): msg='That email is already used.'
        else:
            c.execute('UPDATE users SET name=?,email=?,password_hash=? WHERE id=?',(name.strip(),email,hash_password(new_password) if new_password else row['password_hash'],u['id']))
            if u['role']=='engineer' and organization.strip(): c.execute('UPDATE companies SET name=? WHERE id=?',(organization.strip(),u['company_id']))
    return RedirectResponse('/settings?m='+quote(msg),status_code=303)

@app.get('/api/machine/{machine_id}/readings')
def api_machine_readings(request:Request,machine_id:int,limit:int=100):
    u=require_user(request); limit=max(1,min(limit,500))
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        rows=c.execute('SELECT recorded_at,values_json,source FROM readings WHERE company_id=? AND machine_id=? ORDER BY id DESC LIMIT ?',(u['company_id'],machine_id,limit)).fetchall()
    return [{'recorded_at':r['recorded_at'],'values':json.loads(r['values_json']),'source':r['source']} for r in reversed(rows)]


@app.get('/api/machines')
def api_machines(request:Request):
    u=require_user(request)
    with connect() as c: rows=c.execute('SELECT id,name,asset_tag,machine_type,location FROM machines WHERE company_id=?',(u['company_id'],)).fetchall()
    return [dict(x) for x in rows]


@app.post('/api/v1/telemetry')
def ingest(request:Request,payload:dict=Body(...)):
    key=request.headers.get('x-device-key','')
    with connect() as c:
        d=c.execute('SELECT d.machine_id,d.company_id FROM devices d JOIN machines m ON m.id=d.machine_id WHERE d.key_hash=? AND m.is_active=1',(key_hash(key),)).fetchone()
        if not d: raise HTTPException(401,'Invalid device key.')
        try: vals=clean_values(payload.get('values')); stamp=clean_stamp(payload.get('recorded_at'))
        except (ValueError,TypeError) as e: raise HTTPException(422,str(e))
        c.execute('BEGIN IMMEDIATE')
        if c.execute("SELECT 1 FROM readings WHERE machine_id=? AND recorded_at=? AND source='device'",(d['machine_id'],stamp)).fetchone():
            return {'stored':False,'duplicate':True,'alerts':[]}
        c.execute("INSERT INTO readings(company_id,machine_id,recorded_at,values_json,source) VALUES(?,?,?,?,'device')",(d['company_id'],d['machine_id'],stamp,json.dumps(vals)))
        return {'stored':True,'duplicate':False,'alerts':evaluate(c,d['company_id'],d['machine_id'],vals)}


@app.get('/ai',response_class=HTMLResponse)
def ai_page(request:Request,machine_id:int=0):
    u=require_user(request); machine=result=None; forecasts=[]; count=0; origin=''
    with connect() as c:
        machines=c.execute('SELECT id,name FROM machines WHERE company_id=? AND is_active=1 ORDER BY name',(u['company_id'],)).fetchall()
        fleet=[]
        for m in ([] if machine_id else machines):
            rs=c.execute('SELECT values_json,source FROM readings WHERE company_id=? AND machine_id=? ORDER BY julianday(recorded_at) DESC,id DESC LIMIT 500',(u['company_id'],m['id'])).fetchall()[::-1]
            real=[r for r in rs if r['source']!='demo']; use=real if len(real)>=MIN_ROWS else rs
            fleet.append((m,anomaly(pd.DataFrame([json.loads(r['values_json']) for r in use])),any(r['source']=='demo' for r in use)))
        if machine_id:
            machine=get_machine(c,machine_id,u['company_id'])
            rows=c.execute('SELECT values_json,source FROM readings WHERE company_id=? AND machine_id=? ORDER BY julianday(recorded_at) DESC,id DESC LIMIT 2000',(u['company_id'],machine_id)).fetchall()[::-1]
            real=[r for r in rows if r['source']!='demo']
            origin='from recorded data' if len(real)>=MIN_ROWS else 'including DEMO data' if any(r['source']=='demo' for r in rows) else 'from recorded data'
            if len(real)>=MIN_ROWS: rows=real
            frame=pd.DataFrame([json.loads(r['values_json']) for r in rows]); count=len(frame)
            result=anomaly(frame)
            if result: forecasts=[(n,f) for n in frame.columns if (f:=forecast(frame[n]))]
    return page(request,'ai.html',machines=machines,machine=machine,result=result,forecasts=forecasts,count=count,origin=origin,fleet=fleet)

@app.get('/reports/export.xlsx')
def export_xlsx(request:Request):
    u=require_user(request); out=io.BytesIO()
    with connect() as c, pd.ExcelWriter(out,engine='openpyxl') as writer:
        for table in ('machines','readings','alerts','work_orders'):
            df=pd.read_sql_query(f'SELECT * FROM {table} WHERE company_id=?',c,params=(u['company_id'],)).drop(columns='company_id')
            df=df.map(lambda v:"'"+v if isinstance(v,str) and v[:1] in ('=','+','-','@') else v)
            df.to_excel(writer,sheet_name=table,index=False)
    out.seek(0)
    return StreamingResponse(out,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="predictai_report.xlsx"'})


def seed_extra():
    """Adds clearly-labelled DEMO data for the demo company only."""
    import random
    random.seed(11)
    with connect() as c:
        co=c.execute("SELECT id FROM companies WHERE name='Demo Factory'").fetchone()
        if not co or c.execute("SELECT 1 FROM machines WHERE asset_tag='CNC-005'").fetchone(): return
        cid=co['id']; now=datetime.now(timezone.utc)
        for name,tag,typ in (('CNC Mill','CNC-005','CNC Machine'),('Exhaust Fan','FAN-006','Industrial Fan')):
            mid=c.execute('INSERT INTO machines(company_id,name,asset_tag,machine_type,location) VALUES(?,?,?,?,?)',(cid,name,tag,typ,'Workshop')).lastrowid
            for i in range(45):
                v={'temperature_c':random.gauss(62,3),'vibration_mm_s':random.gauss(2,.3),'rpm':random.gauss(1450,25),'current_a':random.gauss(3.4,.2)}
                c.execute("INSERT INTO readings(company_id,machine_id,recorded_at,values_json,source) VALUES(?,?,?,?,'demo')",(cid,mid,(now-pd.Timedelta(minutes=(44-i)*10)).isoformat(),json.dumps({k:round(x,2) for k,x in v.items()})))
        for m in c.execute('SELECT id FROM machines WHERE company_id=?',(cid,)).fetchall():
            rows=c.execute("SELECT id,values_json FROM readings WHERE machine_id=? AND source='demo' ORDER BY julianday(recorded_at)",(m['id'],)).fetchall()
            for i,r in enumerate(rows):
                v=json.loads(r['values_json']); v.update(torque_nm=round(random.gauss(40,2),2),tool_wear_min=i*4)
                c.execute('UPDATE readings SET values_json=? WHERE id=?',(json.dumps(v),r['id']))
            for key,top in (('temperature_c',85),('vibration_mm_s',4.5)):
                c.execute('INSERT OR IGNORE INTO machine_thresholds(company_id,machine_id,sensor_key,max_value) VALUES(?,?,?,?)',(cid,m['id'],key,top))
            if rows: evaluate(c,cid,m['id'],max((json.loads(r['values_json']) for r in rows),key=lambda v:v.get('vibration_mm_s',0)))

@app.get('/api/twin/{machine_id}')
def twin_data(request:Request,machine_id:int):
    u=require_user(request); a=(machine_id,u['company_id'])
    with connect() as c:
        m=get_machine(c,machine_id,u['company_id'])
        q=lambda sql:[dict(r) for r in c.execute(sql,a).fetchall()]
        rows=q('SELECT recorded_at,values_json,source FROM readings WHERE machine_id=? AND company_id=? ORDER BY julianday(recorded_at) DESC,id DESC LIMIT 300')[::-1]
        limits={t['sensor_key']:[t['min_value'],t['max_value']] for t in q('SELECT * FROM machine_thresholds WHERE machine_id=? AND company_id=?')}
        alerts=q('SELECT id,title,description,severity,sensor_key,status FROM alerts WHERE machine_id=? AND company_id=? ORDER BY id DESC LIMIT 20')
        orders=q('SELECT id,title,status,priority,created_at FROM work_orders WHERE machine_id=? AND company_id=? ORDER BY id DESC LIMIT 20')
    readings=[{'time':r['recorded_at'],'source':r['source'],'values':json.loads(r['values_json'])} for r in rows]
    breaches=lambda v:[k for k,(lo,hi) in limits.items() if k in v and ((hi is not None and v[k]>hi) or (lo is not None and v[k]<lo))]
    for r in readings:
        r['breaches']=breaches(r['values']); r['health']=max(0,100-25*len(r['breaches'])) if limits else None
    ai=anomaly(pd.DataFrame([r['values'] for r in readings])) if readings else None
    health=None
    if readings and (limits or ai):
        health=100-25*len(readings[-1]['breaches'])-(20 if ai and ai['anomalous'] else 0)
        health=max(0,health-sum({'critical':20,'high':10}.get(x['severity'],5) for x in alerts if x['status']!='resolved'))
    risk=None if health is None else 'Low' if health>=80 else 'Medium' if health>=50 else 'High'
    return {'type':m['machine_type'],'readings':readings,'alerts':alerts,'orders':orders,'ai':ai,'health':health,'risk':risk}

@app.post('/twin/{machine_id}/work-order')
def twin_order(request:Request,machine_id:int,title:str=Form(...),alert_id:int=Form(0)):
    u=require_user(request); require_engineer(u)
    with connect() as c:
        get_machine(c,machine_id,u['company_id'])
        if alert_id and not c.execute('SELECT 1 FROM alerts WHERE id=? AND machine_id=? AND company_id=?',(alert_id,machine_id,u['company_id'])).fetchone(): raise HTTPException(404,'Alert not found.')
        if not (alert_id and c.execute("SELECT 1 FROM work_orders WHERE alert_id=? AND status NOT IN ('completed','cancelled')",(alert_id,)).fetchone()):
            c.execute('INSERT INTO work_orders(company_id,machine_id,alert_id,title,created_by) VALUES(?,?,?,?,?)',(u['company_id'],machine_id,alert_id or None,title[:120],u['id']))
    return RedirectResponse(f'/digital-twin?machine_id={machine_id}',status_code=303)
