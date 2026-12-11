"""Transparent descriptive and anomaly analytics for PredictAI's academic MVP."""
import json
import re
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

ALIASES = {
    'temperature': 'temperature_c', 'temperature c': 'temperature_c', 'temperature (c)': 'temperature_c',
    'temperature °c': 'temperature_c', 'temp c': 'temperature_c', 'temperature_c': 'temperature_c',
    'vibration': 'vibration_mm_s', 'vibration mm/s': 'vibration_mm_s', 'vibration (mm/s)': 'vibration_mm_s',
    'vibration_mm_s': 'vibration_mm_s', 'speed': 'rpm', 'speed rpm': 'rpm', 'speed (rpm)': 'rpm', 'rpm': 'rpm',
    'current': 'current_a', 'current a': 'current_a', 'current (a)': 'current_a', 'current_a': 'current_a',
    'pressure': 'pressure_bar', 'pressure bar': 'pressure_bar', 'pressure (bar)': 'pressure_bar', 'pressure_bar': 'pressure_bar',
}
DISPLAY = {'temperature_c':'Temperature (°C)','vibration_mm_s':'Vibration (mm/s)','rpm':'Speed (RPM)','current_a':'Current (A)','pressure_bar':'Pressure (bar)'}

def canonical_measurement_name(name):
    key = re.sub(r'\s+', ' ', str(name).strip().lower())
    return ALIASES.get(key, re.sub(r'[^a-z0-9]+', '_', key).strip('_'))

def _load_records(rows):
    records=[]
    for row in rows:
        try:
            item=json.loads(row['values_json'])
            if isinstance(item,dict):
                clean={}
                for key,value in item.items():
                    try:
                        number=float(value)
                        if np.isfinite(number): clean[canonical_measurement_name(key)]=number
                    except (TypeError,ValueError):
                        continue
                clean['_recorded_at']=row.get('recorded_at') if hasattr(row,'get') else None
                records.append(clean)
        except Exception:
            continue
    return records

def _explain_row(row, reference, columns):
    contributions=[]
    for col in columns:
        values=reference[col].dropna()
        if values.empty or pd.isna(row.get(col)): continue
        median=float(values.median())
        mad=float((values-median).abs().median())
        scale=max(1.4826*mad, float(values.std(ddof=0))*0.1, 1e-9)
        deviation=abs(float(row[col])-median)/scale
        contributions.append({'sensor':DISPLAY.get(col,col.replace('_',' ').title()),'key':col,'value':round(float(row[col]),3),'baseline_median':round(median,3),'deviation_score':round(deviation,2)})
    return sorted(contributions,key=lambda x:x['deviation_score'],reverse=True)[:5]

def analyse_readings(rows):
    if not rows:
        return {'status':'insufficient_data','summary':'No readings are available for analysis.','count':0,'features':[],'anomalies':[],'historical':[],'recommendations':['Add readings before running an analysis.'],'method':'No analysis'}
    records=_load_records(rows)
    if not records:
        return {'status':'insufficient_data','summary':'No valid numeric readings were found.','count':0,'features':[],'anomalies':[],'historical':[],'recommendations':['Check the uploaded file and numeric columns.'],'method':'No analysis'}
    df=pd.DataFrame(records)
    if '_recorded_at' in df.columns:
        parsed=pd.to_datetime(df['_recorded_at'],errors='coerce',utc=True)
        if parsed.notna().all():
            df=df.assign(_sort_time=parsed).sort_values('_sort_time',kind='stable').drop(columns=['_sort_time'])
        df=df.drop(columns=['_recorded_at'])
    numeric=df.select_dtypes(include='number').replace([np.inf,-np.inf],np.nan).dropna(axis=1,how='all')
    features=[]
    for col in numeric.columns:
        s=numeric[col].dropna()
        if s.empty: continue
        features.append({'name':DISPLAY.get(col,str(col)),'key':str(col),'latest':round(float(s.iloc[-1]),3),'mean':round(float(s.mean()),3),'min':round(float(s.min()),3),'max':round(float(s.max()),3),'std':round(float(s.std(ddof=0)),3)})
    anomalies=[]; method='Descriptive analytics only'
    if len(numeric)>=30 and numeric.shape[1]>=1:
        clean=numeric.fillna(numeric.median()).replace([np.inf,-np.inf],0)
        if clean.shape[1] and clean.nunique().sum()>1:
            model=IsolationForest(n_estimators=150,contamination='auto',random_state=42)
            labels=model.fit_predict(clean); scores=model.decision_function(clean)
            reference=clean.iloc[:max(1,int(len(clean)*0.8))]
            anomaly_idx=np.where(labels==-1)[0]
            for i in anomaly_idx[-20:]:
                anomalies.append({'row':int(i+1),'score':round(float(scores[i]),4),'contributors':_explain_row(clean.iloc[i],reference,clean.columns)})
            method='Isolation Forest (unsupervised anomaly detection) + robust sensor deviation explanation'
    historical=[]
    if len(numeric)>=10:
        split=max(1,int(len(numeric)*0.8)); previous=numeric.iloc[:split]; recent=numeric.iloc[split:]
        if recent.empty:
            recent=numeric.tail(max(1,min(10,len(numeric)//5))); previous=numeric.iloc[:-len(recent)]
        for col in numeric.columns:
            old=previous[col].dropna(); new=recent[col].dropna()
            if old.empty or new.empty: continue
            baseline=float(old.median()); current=float(new.mean()); delta=current-baseline
            pct=(delta/abs(baseline)*100) if abs(baseline)>1e-9 else None
            historical.append({'sensor':DISPLAY.get(col,col),'key':str(col),'baseline':round(baseline,3),'recent_mean':round(current,3),'change':round(delta,3),'change_percent':round(pct,1) if pct is not None else None,'direction':'increased' if delta>0 else 'decreased' if delta<0 else 'stable'})
    rec=[]
    if anomalies: rec.append(f'{len(anomalies)} unusual observation(s) were flagged. Review the sensor contributions and operating context.')
    else: rec.append('No unusual observations were flagged by the current analysis. This does not prove that the machine is fault-free.')
    rec.append('Historical comparison uses the earlier 80% of available rows as a baseline and compares it with the latest 20%; it is a trend indicator, not proof of degradation.')
    rec.append('Compare measurements with manufacturer limits and machine-specific engineering thresholds before taking maintenance action.')
    rec.append('An anomaly score is not a failure probability and does not identify a confirmed root cause.')
    status='review' if anomalies else 'no_anomaly_flagged'
    summary=(f'{len(anomalies)} unusual observation(s) flagged across {len(records)} readings.' if anomalies else f'No unusual observations flagged across {len(records)} readings.')
    return {'status':status,'summary':summary,'count':len(records),'features':features,'anomalies':anomalies,'historical':historical,'recommendations':rec,'method':method}
