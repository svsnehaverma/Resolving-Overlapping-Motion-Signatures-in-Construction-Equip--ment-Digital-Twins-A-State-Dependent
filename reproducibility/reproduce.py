"""Aquila manuscript reproducibility using the public relative-time CSV export.
Adapted from 10_Publication_Grade_Hybrid_Validation.py and supplementary reanalyse.py.
Only Round 1 calibrates the models. Round 2 is held out across sessions; window choice
was exploratory. Stable-state preprocessing uses reference boundaries; causal replay does not.
"""
from pathlib import Path
import argparse, json
import numpy as np
import pandas as pd
from scipy.signal import butter, filtfilt, sosfilt, sosfilt_zi
from scipy.optimize import linear_sum_assignment
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, confusion_matrix, precision_recall_fscore_support
from threadpoolctl import threadpool_limits

HERE=Path(__file__).resolve().parent
RECORDINGS=['round1-pixel1-10hz','round2-pixel1-20hz-recovered']
STATES=['off','idle','working']
ACC=['acc_mean','acc_std','acc_energy','acc_median','acc_max','acc_min','acc_ptp']
GYRO=['gyro_mean_filtered','gyro_std_filtered','gyro_energy_filtered','gyro_median_filtered','gyro_max_filtered','gyro_min_filtered','gyro_ptp_filtered']
FEAT=ACC+GYRO
AXES=[['worldXms2','worldYms2','worldZms2'],['worldXRads','worldYRads','worldZRads']]
GATE='gyro_median_raw'
SEGMENTS=[['R1_working','R1_idle','R1_off'],['R2_idle_1','R2_working','R2_idle_2','R2_off']]
READ=lambda p: pd.read_csv(p,float_precision='round_trip')

def stats(x):
    return [np.mean(x),np.std(x,ddof=1),np.sum(x**2),np.median(x),np.max(x),np.min(x),np.ptp(x)]

def read_session(root,round_idx):
    record=RECORDINGS[round_idx]
    ref=READ(root/'reference_intervals.csv').query('recording == @record').copy()
    # All labelled boundaries are multiples of 15 s in the original series.
    # Align to first reference boundary, retaining the archived 100 ms / 15 s bin phase.
    anchor=int(ref.start_elapsed_ms.iloc[0])
    intervals=[(pd.to_datetime(int(r.start_elapsed_ms)-anchor,unit='ms'),
                pd.to_datetime(int(r.end_elapsed_ms)-anchor,unit='ms'),r.reference_state)
               for r in ref.itertuples()]
    sensors=[]
    for table,cols in zip(['accelerometer','gyroscope'],AXES):
        d=READ(root/record/(table+'.csv'))[['elapsed_ms',*cols]]
        d['timestamp']=pd.to_datetime(d.elapsed_ms.astype('int64')-anchor,unit='ms')
        d=d[['timestamp',*cols]].sort_values('timestamp').drop_duplicates('timestamp').reset_index(drop=True)
        sensors.append(d)
    return sensors,intervals,anchor

def stable_features(sensors,intervals,round_idx,anchor):
    b,a=butter(4,[.2/5,3/5],btype='band')
    rows=[];si=0
    for start,end,state in intervals:
        if state not in STATES:continue
        segment=SEGMENTS[round_idx][si];si+=1
        processed=[]
        for d,cols in zip(sensors,AXES):
            f=d.loc[(d.timestamp>=start)&(d.timestamp<end)].set_index('timestamp').resample('100ms').mean()
            f=f.interpolate(method='time',limit=5,limit_direction='both').dropna()
            if len(f)<=3*max(len(a),len(b)):
                processed=[];break
            mag=np.sqrt(f[cols[0]]**2+f[cols[1]]**2+f[cols[2]]**2)
            processed.append(pd.DataFrame({'raw':mag,'filtered':filtfilt(b,a,mag.to_numpy())},index=f.index))
        if len(processed)!=2:continue
        m=processed[0].join(processed[1],lsuffix='_a',rsuffix='_g',how='inner')
        for i in range(0,len(m)-299,150):
            w=m.iloc[i:i+300]
            if abs((w.index[-1]-w.index[0]).total_seconds()-29.9)>.11:continue
            elapsed=int(w.index[150].value//1_000_000)+anchor
            rows.append(dict(elapsed_ms=elapsed,segment_id=segment,ground_truth=state,
                             gyro_median_raw=np.median(w.raw_g),**dict(zip(FEAT,stats(w.filtered_a.to_numpy())+stats(w.filtered_g.to_numpy())))))
    return pd.DataFrame(rows)

def causal_features(sensors,intervals,anchor):
    # Archived supplementary causal replay: past-only carry-forward up to five bins,
    # causal SOS filtering restarted after unresolved gaps, 30 s windows on 15 s grid.
    f=pd.concat([d.set_index('timestamp').resample('100ms').mean() for d in sensors],axis=1).ffill(limit=5)
    valid=f.notna().all(axis=1);segments=(~valid).cumsum()
    sos=butter(4,[.2,3],btype='bandpass',fs=10,output='sos')
    rows=[]
    for _,g in f[valid].groupby(segments[valid]):
        if len(g)<300:continue
        a=np.linalg.norm(g.iloc[:,:3],axis=1);w=np.linalg.norm(g.iloc[:,3:],axis=1)
        af=sosfilt(sos,a,zi=sosfilt_zi(sos)*a[0])[0];wf=sosfilt(sos,w,zi=sosfilt_zi(sos)*w[0])[0]
        for i in range(0,len(g)-299):
            start=g.index[i]
            if start.value%15_000_000_000:continue
            end=start+pd.Timedelta(seconds=30);sl=slice(i,i+300)
            lengths=[max(0,(min(end,y)-max(start,x)).total_seconds()) for x,y,_ in intervals]
            j=int(np.argmax(lengths));label=intervals[j][2] if lengths[j]>15 else 'unlabelled'
            rows.append(dict(window_start_elapsed_ms=int(start.value//1_000_000)+anchor,decision_elapsed_ms=int(end.value//1_000_000)+anchor,
                             gyro_median_raw=np.median(w[sl]),ground_truth=label,episode=j if lengths[j]>15 else -1,
                             **dict(zip(FEAT,stats(af[sl])+stats(wf[sl])))))
    return pd.DataFrame(rows)

def threshold_fit(tr):
    d=tr[tr.ground_truth.isin(['off','idle'])]
    v=np.sort(d[GATE].unique());cand=(v[:-1]+v[1:])/2
    scores=[balanced_accuracy_score(d.ground_truth,np.where(d[GATE]<t,'off','idle')) for t in cand]
    i=int(np.argmax(scores));return float(cand[i]),float(scores[i])

def train(tr,cols=FEAT,labels=STATES,rf=False):
    scaler=StandardScaler().fit(tr[cols]);X=scaler.transform(tr[cols])
    if rf:
        model=RandomForestClassifier(n_estimators=300,random_state=42,n_jobs=1).fit(X,tr.ground_truth)
        return lambda f:model.predict(scaler.transform(f[cols])),None,None,None
    model=KMeans(n_clusters=len(labels),n_init=20,init='k-means++',random_state=42).fit(X)
    contingency=pd.crosstab(model.labels_,tr.ground_truth).reindex(index=range(len(labels)),columns=labels,fill_value=0)
    rr,cc=linear_sum_assignment(-contingency.to_numpy());mapping={int(i):labels[j] for i,j in zip(rr,cc)}
    return lambda f:np.array([mapping[i] for i in model.predict(scaler.transform(f[cols]))]),contingency,model,scaler

def score(y,p):
    f=f1_score(y,p,labels=STATES,average=None,zero_division=0)
    return dict(n=len(y),accuracy=accuracy_score(y,p),balanced_accuracy=balanced_accuracy_score(y,p),macro_f1=f.mean(),**{s+'_f1':v for s,v in zip(STATES,f)})
def class_scores(y,p):
    pr,re,f,n=precision_recall_fscore_support(y,p,labels=STATES,zero_division=0)
    return pd.DataFrame({'state':STATES,'precision':pr,'recall':re,'f1':f,'support':n})

def durations(mode,y,p):
    return [dict(mode=mode,state=s,ground_truth_min=float((y==s).sum())/4,predicted_min=float((p==s).sum())/4) for s in STATES]+[
        dict(mode=mode,state='working_ratio',ground_truth_min=float((y=='working').sum())/np.isin(y,['working','idle']).sum(),predicted_min=float((p=='working').sum())/np.isin(p,['working','idle']).sum())]

def bootstrap(truth,pred,segments,timestamps,out):
    # Reference implementation of the two uncertainty analyses. Stratified samples
    # treat windows as independent; within-episode moving blocks preserve short-range dependence.
    truth=np.asarray(truth);pred=np.asarray(pred)
    rng=np.random.default_rng(42);strat=[];block=[]
    groups=[np.where(truth==s)[0] for s in STATES]
    for _ in range(2000):
        idx=np.concatenate([rng.choice(g,len(g),replace=True) for g in groups])
        strat.append(score(truth[idx],pred[idx]))
    rng=np.random.default_rng(42);blocks=[]
    for s in pd.unique(segments):
        ids=np.where(segments==s)[0]
        b=np.array([ids[i:i+4] for i in range(len(ids)-3) if np.all(np.diff(timestamps[ids[i:i+4]])==15000)])
        if not len(b):raise ValueError(f'No continuous four-window block: {s}')
        blocks.append((len(ids),b))
    # Archived supplementary code iterates segments in sorted, not chronological, order.
    ordered=sorted(range(len(blocks)),key=lambda j:str(pd.unique(segments)[j]))
    for _ in range(2000):
        idx=np.concatenate([blocks[j][1][rng.integers(len(blocks[j][1]),size=int(np.ceil(blocks[j][0]/4)))].ravel()[:blocks[j][0]] for j in ordered])
        block.append(score(truth[idx],pred[idx]))
    pd.DataFrame(strat).quantile([.025,.975]).to_csv(out/'stratified_bootstrap_ci.csv')
    pd.DataFrame(block).quantile([.025,.975]).to_csv(out/'block_bootstrap_ci.csv')

def sync(sensors,out):
    a,g=[d.timestamp.astype('int64')//1_000_000 for d in sensors]
    am=pd.DataFrame({'a_ms':a.to_numpy()});gm=pd.DataFrame({'g_ms':g.to_numpy()})
    m=pd.merge_asof(am,gm,left_on='a_ms',right_on='g_ms',direction='nearest',tolerance=100)
    e=(m.a_ms-m.g_ms).abs().dropna()
    result={'accelerometer_unique':len(a),'gyroscope_unique':len(g),'matched':len(e),'match_rate':len(e)/len(a),
            'median_ms':float(e.median()),'max_ms':float(e.max())}
    pd.DataFrame([result]).to_csv(out/'synchronisation.csv',index=False);e.value_counts().sort_index().rename_axis('sync_error_ms').rename('count').to_csv(out/'sync_offset_counts.csv')
    return result

def run(args):
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    expected_tr=READ(HERE/'reference/round1_features.csv');expected_te=READ(HERE/'reference/round2_predictions.csv')
    sensors2=intervals2=anchor2=None
    if args.data_dir:
        root=Path(args.data_dir)
        sensors1,intervals1,anchor1=read_session(root,0);sensors2,intervals2,anchor2=read_session(root,1)
        tr=stable_features(sensors1,intervals1,0,anchor1);te=stable_features(sensors2,intervals2,1,anchor2)
        for name,got,exp in [('Round 1',tr,expected_tr),('Round 2',te,expected_te)]:
            # CSV source is full resolution; exact decision rows and labels must match.
            for col in ['elapsed_ms','segment_id','ground_truth']:
                if not np.array_equal(got[col].to_numpy(),exp[col].to_numpy()):
                    raise AssertionError(f'{name}: mismatched {col} / row count')
            diff=np.max(np.abs(got[[GATE,*FEAT]].to_numpy()-exp[[GATE,*FEAT]].to_numpy()))
            print(name,'feature max absolute difference vs archived',diff)
    else:
        tr=expected_tr.copy();te=expected_te[['elapsed_ms','segment_id','ground_truth',GATE,*FEAT]].copy()
    th,cal=threshold_fit(tr);base,ct,km,sc=train(tr)
    # Recover Hungarian mapping for 3-centroid fallback using calibrated contingency.
    rr,cc=linear_sum_assignment(-ct.to_numpy());mp={int(i):STATES[j] for i,j in zip(rr,cc)}
    fallback={int(i):('working' if ct.loc[i,'working']>ct.loc[i,'idle'] else 'idle') for i in ct.index}
    def hybrid(f,t=th):
        c=km.predict(sc.transform(f[FEAT]))
        p=np.array([fallback[i] if mp[i]=='off' else mp[i] for i in c])
        return np.where(f[GATE]<t,'off',p)
    def gate(p,f):return np.where(f[GATE]<th,'off',p)
    non=tr[tr.ground_truth!='off']
    kacc,*_=train(non,ACC,['idle','working']);kg,*_=train(non,GYRO,['idle','working']);kf,*_=train(non,FEAT,['idle','working'])
    rf3,*_=train(tr,FEAT,STATES,True);rf2,*_=train(non,FEAT,['idle','working'],True)
    models={'B1_fusion_k3':base,'B2_fusion_RF3':rf3,'B3_gate_acc_k2':lambda f:gate(kacc(f),f),'B4_gate_gyro_k2':lambda f:gate(kg(f),f),'B5_gate_fusion_k2':lambda f:gate(kf(f),f),'B6_gate_fusion_RF2':lambda f:gate(rf2(f),f),'B7_archived_gate_k3_fallback':hybrid}
    results=[]
    for name,model in models.items():
        te[name]=model(te);results.append(dict(model=name,**score(te.ground_truth,te[name])))
    p=te['B7_archived_gate_k3_fallback'];y=te.ground_truth
    # Verification: archived labels, not merely rounded metrics.
    if not np.array_equal(te['B1_fusion_k3'],expected_te.fusion_only_prediction) or not np.array_equal(p,expected_te.hybrid_prediction):
        raise AssertionError('Reproduced stable predictions do not match the archived labels')
    assert len(tr)==140 and len(te)==122
    assert abs(th-0.345921768209247)<1e-9
    pd.DataFrame(results).to_csv(out/'benchmark.csv',index=False)
    tr.to_csv(out/'round1_features.csv',index=False);te.to_csv(out/'round2_predictions.csv',index=False)
    ct.to_csv(out/'calibration_contingency.csv');class_scores(y,p).to_csv(out/'stable_class_metrics.csv',index=False)
    pd.DataFrame(confusion_matrix(y,p,labels=STATES),index=STATES,columns=STATES).to_csv(out/'stable_confusion.csv')
    pd.DataFrame([dict(delta_pct=d,threshold=th*(1+d/100),**score(y,hybrid(te,th*(1+d/100)))) for d in range(-20,21,5)]).to_csv(out/'threshold_sensitivity.csv',index=False)
    dur=durations('stable',y,p)
    summary={'threshold_rad_s':th,'calibration_off_idle_balanced_accuracy':cal,'calibration_windows':len(tr),
             'stable_fusion':score(y,te['B1_fusion_k3']),'stable_hierarchy':score(y,p),'stable_labels_match_archive':True}
    if args.bootstrap:bootstrap(y,p,te.segment_id.to_numpy(),te.elapsed_ms.to_numpy(),out)
    if sensors2 is not None:
        causal=causal_features(sensors2,intervals2,anchor2);causal['prediction']=hybrid(causal)
        c=causal[causal.ground_truth.isin(STATES)]
        expected=READ(HERE/'reference/round2_causal_eligible.csv')
        assert len(c)==124
        assert np.array_equal(c.decision_elapsed_ms,expected.decision_elapsed_ms)
        assert np.array_equal(c.prediction,expected.prediction)
        assert np.array_equal(c.ground_truth,expected.ground_truth)
        causal.to_csv(out/'causal_predictions.csv',index=False)
        pd.DataFrame([score(c.ground_truth,c.prediction)]).to_csv(out/'causal_metrics.csv',index=False)
        class_scores(c.ground_truth,c.prediction).to_csv(out/'causal_class_metrics.csv',index=False)
        dur+=durations('continuous',c.ground_truth,c.prediction)
        summary['causal_hierarchy']=score(c.ground_truth,c.prediction);summary['causal_labels_match_archive']=True
        summary['timestamp_synchronisation']=sync(sensors2,out)
    pd.DataFrame(dur).to_csv(out/'duration_estimates.csv',index=False)
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
    print('PASS: archived stable labels matched'+(' and causal labels matched' if sensors2 is not None else ' (feature-only mode)'))
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--data-dir',help='Extracted Aquila_Public_Dataset folder; omit to reproduce classification from feature tables')
    ap.add_argument('--output',default='reproduction_results');ap.add_argument('--bootstrap',action='store_true',help='Run both 2,000-resample uncertainty checks')
    with threadpool_limits(limits=1):run(ap.parse_args())
