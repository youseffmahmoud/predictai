"""Anomaly detection with SHAP, short-range forecasting, and the AI4I benchmark."""
import json, sys
from datetime import datetime, timezone
from pathlib import Path
import joblib, numpy as np, pandas as pd, shap
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split

MIN_ROWS = 30

def anomaly(frame):
    """Train on the first 80% (baseline), then score and explain the latest reading."""
    frame = frame.dropna(axis=1, thresh=int(len(frame) * .8) or 1)
    if len(frame) < MIN_ROWS or frame.empty or frame.iloc[-1].isna().any():
        return None
    cut = int(len(frame) * .8)
    fill = frame.iloc[:cut].median()
    train, recent = frame.iloc[:cut].fillna(fill), frame.iloc[cut:].fillna(fill)
    model = IsolationForest(n_estimators=100, random_state=42).fit(train)
    latest = recent.iloc[[-1]]
    impact = np.asarray(shap.TreeExplainer(model).shap_values(latest))[0]
    # SHAP explains path length: negative values push toward "anomalous".
    factors = sorted(zip(frame.columns, latest.iloc[0], -impact, train.median()), key=lambda x: -abs(x[2]))
    return {'score': float(-model.score_samples(latest)[0]), 'cutoff': float(-model.offset_),
            'anomalous': bool(model.predict(latest)[0] == -1), 'trained_on': cut,
            'recent_flagged': int((model.predict(recent) == -1).sum()), 'recent': len(recent),
            'factors': [(n, float(v), float(i)) for n, v, i, u in factors],
            'usual': {n: float(u) for n, v, i, u in factors},
            'history': (-model.score_samples(recent)).round(4).tolist()}

def forecast(values, steps=10):
    """Linear trend or last value, whichever had the lower error on held-out readings."""
    y = np.asarray([v for v in values if pd.notna(v)], dtype=float)
    if len(y) < MIN_ROWS:
        return None
    def trend(h, n):
        window = h[-30:]
        slope, start = np.polyfit(np.arange(len(window)), window, 1)
        return start + slope * (len(window) + np.arange(n))
    def last(h, n):
        return np.repeat(h[-1], n)
    errors = {name: float(np.mean(np.abs(f(y[:-steps], steps) - y[-steps:])))
              for name, f in (('linear trend', trend), ('last value', last))}
    best = min(errors, key=errors.get)
    pred = (trend if best == 'linear trend' else last)(y, steps)
    return {'method': best, 'mae': errors[best], 'next': float(pred[0]), 'end': float(pred[-1]), 'steps': steps}

def train_ai4i(csv_path, out='models'):
    df = pd.read_csv(csv_path)
    cols = ['Air temperature [K]', 'Process temperature [K]', 'Rotational speed [rpm]', 'Torque [Nm]', 'Tool wear [min]']
    X, y = df[cols], df['Machine failure']  # failure-mode columns are excluded: they leak the label
    a, b, c, d = train_test_split(X, y, test_size=.2, stratify=y, random_state=42)
    model = RandomForestClassifier(n_estimators=200, class_weight='balanced', min_samples_leaf=3, random_state=42).fit(a, c)
    pred = model.predict(b)
    p, r, f, _ = precision_recall_fscore_support(d, pred, average='binary', zero_division=0)
    values = np.asarray(shap.TreeExplainer(model).shap_values(b.iloc[:300]))
    values = values[..., 1] if values.ndim == 3 else values
    info = {'trained_at': datetime.now(timezone.utc).isoformat(), 'dataset': Path(csv_path).name, 'rows': len(df),
            'precision': float(p), 'recall': float(r), 'f1': float(f), 'confusion_matrix': confusion_matrix(d, pred).tolist(),
            'shap_importance': dict(zip(cols, np.abs(values).mean(0).round(4).tolist()))}
    out = Path(out); out.mkdir(exist_ok=True)
    version = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
    joblib.dump(model, out / f'ai4i_{version}.joblib')
    (out / f'ai4i_{version}.json').write_text(json.dumps(info, indent=2))
    return info

if __name__ == '__main__':  # python -m predictai.ml ai4i2020.csv
    print(json.dumps(train_ai4i(sys.argv[1]), indent=2))
