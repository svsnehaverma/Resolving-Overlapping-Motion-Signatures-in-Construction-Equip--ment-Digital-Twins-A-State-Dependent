"""Create the public, data-minimised Round-2 replay from the research archive.
Usage: python scripts/build_demo_data.py Data/Pixel1_second_round_20Hz-recovered.db continuous_predictions.csv docs/field-data.js
The predictions must be the archived causal replay from the paper supplement.
No coordinates, exact timestamps, identifiers or SQLite database are exported.
"""
import sys, sqlite3, json, hashlib
from pathlib import Path
import numpy as np
import pandas as pd

db, prediction_csv, dest = map(Path, sys.argv[1:4])
start = pd.Timestamp('2025-05-08 13:00:00')
end = start + pd.Timedelta(minutes=40)
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()
def rounded(x, places=4):
    return round(float(x), places) if pd.notna(x) and np.isfinite(x) else None
def read(table, cols):
    f=pd.read_sql_query('SELECT timestamp,'+','.join(cols)+' FROM '+table,con)
    f['ts']=pd.to_datetime(f.timestamp.astype('int64'),unit='ms')
    return f.sort_values('ts').drop_duplicates('ts').set_index('ts').loc[start:end-pd.Timedelta(milliseconds=1),cols]
def seconds(f): return (f.index-start).total_seconds().astype(int)
def finite_list(row): return [rounded(v) for v in row]
con=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)
a=read('accelerometer',['worldXms2','worldYms2','worldZms2'])
g=read('gyroscope',['worldXRads','worldYRads','worldZRads'])
gps=read('location',['latitude','longitude']).dropna()
con.close()
# Aggregated measured magnitudes: median of individual vector norms within each second.
traces=[]
for f in [a,g]:
    magnitude=pd.Series(np.linalg.norm(f.to_numpy(),axis=1),index=f.index)
    series=magnitude.groupby(seconds(f)).median().reindex(range(2400))
    traces.append([rounded(v) for v in series])
# Measured axis medians and counts, each completed 15-s display interval.
a15=a.groupby(seconds(a)//15).median().reindex(range(160))
g15=g.groupby(seconds(g)//15).median().reindex(range(160))
ac=a.groupby(seconds(a)//15).size().reindex(range(160),fill_value=0)
gc=g.groupby(seconds(g)//15).size().reindex(range(160),fill_value=0)
# Location observations are anonymised, projected relative to the first valid bin,
# and quantised to a 5-m grid. Raw latitude/longitude are never exported.
p15=gps.groupby(seconds(gps)//15).median().reindex(range(160))
pc=gps.groupby(seconds(gps)//15).size().reindex(range(160),fill_value=0)
valid=p15.loc[pc>=5].dropna()
origin=valid.iloc[0]
east=(p15.longitude-origin.longitude)*111320*np.cos(np.radians(origin.latitude))
north=(p15.latitude-origin.latitude)*110540
p=pd.read_csv(prediction_csv,parse_dates=['decision_time'])
p=p[(p.decision_time>start)&(p.decision_time<=end)].copy()
p['step']=((p.decision_time-start).dt.total_seconds()/15).astype(int)
assert p.step.is_unique and np.all((p.decision_time-start).dt.total_seconds()%15==0)
p=p.set_index('step')
rows=[]
for i in range(160):
    k=i+1
    row=p.loc[k] if k in p.index else None
    pos=[int(round(east.iloc[i]/5)*5),int(round(north.iloc[i]/5)*5)] if pc.iloc[i]>=5 and pd.notna(east.iloc[i]) and pd.notna(north.iloc[i]) else None
    rows.append(dict(t=k*15,pred=None if row is None else str(row.prediction),ref=None if row is None else str(row.ground_truth),
        gate=None if row is None else rounded(row.gyro_median_raw),
        axes=finite_list(a15.iloc[i])+finite_list(g15.iloc[i]),n=[int(ac.iloc[i]),int(gc.iloc[i])],pos=pos,gps_n=int(pc.iloc[i])))
states={'off','idle','working'}
scored=[x for x in rows if x['ref'] in states]
assert len(scored)==124, len(scored)
assert {s:sum(x['pred']==s for x in scored) for s in states}=={'off':22,'idle':45,'working':57}
assert sum(x['pred'] is None for x in rows)==4
out=dict(version=1,session='Round 2 · 8 May 2025',duration=2400,interval=15,threshold=0.345921768209247,
    source=dict(database=db.name,database_sha256=digest(db),prediction_file=prediction_csv.name,prediction_sha256=digest(prediction_csv)),
    rows=rows,acc=traces[0],gyro=traces[1])
dest.write_text('/* Public derived data only. See README.md. */\nconst FIELD_DATA='+json.dumps(out,separators=(',',':'),allow_nan=False)+';\n')
print('160 intervals,',len(scored),'eligible predictions, 4 missing; data bytes:',dest.stat().st_size)
