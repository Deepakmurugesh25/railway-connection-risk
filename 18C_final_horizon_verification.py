"""Phase 18C: verify matched predictions and draw explicit zero AP markers.
Read-only inputs; no training or threshold tuning; new output directory only.
"""
from pathlib import Path
import hashlib
import json
import tempfile
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

KEY = ['eva','arrival_event_id','departure_event_id','feature_group','algorithm']
GROUPS = ['A_baseline','C_upstream_schedule']
ALGS = ['Logistic_Regression','Random_Forest','XGBoost']
TOL = 1e-12

def require(ok, msg):
    if not bool(ok):
        raise ValueError(msg)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def audit(p, expected={30:(21978,1),45:(3114,0)}):
    summaries, changed = [], []
    for h,(n,expected_changed) in expected.items():
        q=p[p.cohort.eq(f'matched_{h}')]
        x=q[q.horizon_minutes.eq(h)].merge(q[q.horizon_minutes.eq(15)],on=KEY,suffixes=('_early','_15'),validate='one_to_one')
        require(len(x)==n and len(q)==2*n,f'{h}: incomplete matched cohort')
        for suffix in ['_early','_15']:
            scores=x['risk_score'+suffix].to_numpy(float)
            thresholds=x['threshold'+suffix].to_numpy(float)
            require(np.isfinite(scores).all() and np.isfinite(thresholds).all(), 'Nonfinite scores or thresholds')
            require(np.array_equal((scores>=thresholds).astype(int),x['predicted_label'+suffix].to_numpy()), 'Saved classifications do not match saved thresholds')
        score_diff=(x.risk_score_early-x.risk_score_15).abs()
        threshold_diff=(x.threshold_early-x.threshold_15).abs()
        mismatch=x[x.predicted_label_early.ne(x.predicted_label_15)].copy()
        require(score_diff.max()<=TOL and len(mismatch)==expected_changed,f'{h}: unexpected score or classification differences')
        cols=KEY+['risk_score_early','risk_score_15','threshold_early','threshold_15','predicted_label_early','predicted_label_15']
        m=mismatch[cols].copy()
        m.insert(0,'earlier_horizon',h)
        m['margin_early']=m.risk_score_early-m.threshold_early
        m['margin_15']=m.risk_score_15-m.threshold_15
        m['both_margins_within_tolerance']=(m.margin_early.abs()<=TOL)&(m.margin_15.abs()<=TOL)
        changed.append(m)
        summaries.append(dict(horizon=h,matched_predictions=len(x),max_score_difference=float(score_diff.max()),max_threshold_difference=float(threshold_diff.max()),classification_differences=len(m),near_threshold_differences=int(m.both_margins_within_tolerance.sum())))
    return pd.DataFrame(summaries),pd.concat(changed,ignore_index=True)

def plot_delta(d,path):
    require(len(d)==12 and not d.duplicated(['earlier_horizon','feature_group','algorithm']).any(),'Expected 12 unique matched AP comparisons')
    require(np.isfinite(d.delta_ap_earlier_minus_15).all() and (d.delta_ap_earlier_minus_15==0).all(),'Expected the original twelve exact zero AP differences')
    fig, axes=plt.subplots(2,2,figsize=(10,6.6),sharey=True)
    for i,group in enumerate(GROUPS):
        for j,h in enumerate([30,45]):
            ax=axes[i,j]
            q=d[(d.earlier_horizon==h)&(d.feature_group==group)].set_index('algorithm').loc[ALGS]
            require(q.test_connections.nunique()==1,'Inconsistent matched cohort sizes')
            y=q.delta_ap_earlier_minus_15.to_numpy()
            ax.axhline(0,color='#737373',lw=0.9)
            ax.scatter(range(3),y,color='#245b87',s=55,zorder=3)
            for k,v in enumerate(y): ax.annotate(f'{v:.3f}',(k,v),xytext=(0,10),textcoords='offset points',ha='center',fontsize=10)
            ax.set(xticks=range(3),xticklabels=['Logistic\nregression','Random\nforest','XGBoost'],ylim=(-.01,.01),yticks=[-.01,0,.01],title=f'{"Baseline" if i==0 else "Upstream schedule"} | 15 vs {h} min (n={int(q.test_connections.iloc[0]):,})')
            ax.grid(axis='y',alpha=.2)
            if j==0: ax.set_ylabel('AP difference')
    fig.suptitle('Matched prediction horizons: average precision differences',fontsize=14,fontweight='bold')
    fig.text(.5,.015,'Earlier horizon minus 15 minutes; matched training, validation and test cohorts.\nZero differences are descriptive, not evidence of population-wide equivalence.',ha='center',fontsize=10)
    fig.tight_layout(rect=(0,.08,1,.93)); fig.savefig(path,dpi=300,bbox_inches='tight'); plt.close(fig)

def main():
    root=Path(__file__).resolve().parent
    src=root/'PHASE_18B_HORIZON_MODELS'
    pred=src/'horizon_test_predictions.parquet'; delta=src/'matched_horizon_comparison.csv'; original=src/'FIGURES'/'18B_02_matched_horizon_ap.png'
    inputs=[pred,delta,original]
    before={str(p.relative_to(root)):sha(p) for p in inputs}
    out=root/'PHASE_18C_VERIFICATION'
    require(not out.exists(),f'{out.name} already exists; preserve or rename it before rerunning')
    summary,changed=audit(pd.read_parquet(pred))
    print(summary.to_string(index=False),flush=True)
    print('\nCLASSIFICATION DIFFERENCES\n'+changed.to_string(index=False,float_format=lambda x:format(x,'.17g')),flush=True)
    require(len(changed)==1,'Expected one classification difference')
    require(changed.both_margins_within_tolerance.all(),'Classification difference not explained by near-threshold values; investigate before closing Phase 18')
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage=Path(tmp)/'verified';stage.mkdir()
        summary.to_csv(stage/'prediction_verification.csv',index=False)
        changed.to_csv(stage/'classification_difference.csv',index=False,float_format='%.17g')
        plot_delta(pd.read_csv(delta),stage/'18B_02_matched_horizon_ap_REVISED.png')
        require(before=={str(p.relative_to(root)):sha(p) for p in inputs},'Source files changed')
        (stage/'verification_summary.json').write_text(json.dumps({'source_sha256':before,'tolerance':TOL,'classification_difference_near_threshold':True,'ap_differences_all_zero':True,'interpretation':'Near-threshold numerical difference consistent with floating-point rounding; no operational or population equivalence claim.','original_files_modified':False,'model_retraining':False},indent=2),encoding='utf-8')
        stage.rename(out)
    print('\nPHASE 18C COMPLETED - ORIGINAL FILES UNCHANGED',flush=True)

if __name__=='__main__':main()
