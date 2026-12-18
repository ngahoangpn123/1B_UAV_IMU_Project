import sys,json,os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parent
import importlib.util
scorer=Path(os.environ['UAV_SCORER_ROOT']).resolve()
core_path=Path(os.environ['UAV_RPM_CORE']).resolve()
sys.path.insert(0,str(scorer))
from src.evaluator.score import _score_one, SUPPORTED_INTERFACE_VERSION
assert SUPPORTED_INTERFACE_VERSION == '0.2.4'
sp=importlib.util.spec_from_file_location('rpm_core',core_path)
core=importlib.util.module_from_spec(sp);sp.loader.exec_module(core)
METHODS=['B0','B1','B3','B3_degraded','Hybrid','Hybrid_degraded']

def one(p):
    p=Path(p);kind=p.parent.name;name=p.stem.removesuffix('_input')
    t=p.with_name(p.name.replace('_input','_truth'))
    with np.load(p,allow_pickle=False) as a,np.load(t,allow_pickle=False) as b:
        fs=json.loads(str(a['meta']))['fs']
        assert np.array_equal(a['t'],b['t'])
        err=max(float(np.max(np.abs(a[s+'_meas']-b[s+'_true']-b[s+'_vib']-b[s+'_noise']))) for s in ('gyro','acc'))
        assert err <1e-10
    rows=[]
    def score(y,m):
        o=ROOT/'outputs'/kind/m/(name+'.npz');o.parent.mkdir(parents=True,exist_ok=True)
        np.savez_compressed(o,gyro_filt=y[:,:3],acc_filt=y[:,3:],meta=json.dumps(dict(team='1B',method_name=m,uses_rpm=m not in ('B0','B1'),interface_version='0.2.4',q=30,h=3)))
        for row in _score_one(p,t,o,ROOT/'data'):
            row.update(suite=kind,name=name,variant=m,identity_max=err)
            rows.append(row)
    for m in METHODS[:4]:
        y=core.filter_input(p,30,3,m)
        score(y,m)
        if m.startswith('B3'):
            score(core.lowpass_causal(y,110,fs),'Hybrid_degraded' if m.endswith('degraded') else 'Hybrid')
    print(kind,name,[(r['variant'],r['eligible']) for r in rows if r['sensor']=='gyro'],flush=True)
    return rows
if __name__=='__main__':
    # Suite selected at launch; preserve separate outputs and tables.
    suite=sys.argv[1]
    paths=sorted((ROOT/'data'/suite).glob('*_input.npz'))
    assert len(paths)==(4 if suite=='common' else 8),len(paths)
    rows=[]
    with ProcessPoolExecutor(max_workers=min(5,len(paths))) as ex:
        for f in as_completed([ex.submit(one,p) for p in paths]):
            rows.extend(f.result())
            pd.DataFrame(rows).to_csv(ROOT/f'{suite}_scores.csv',index=False)
    assert len(rows)==len(paths)*12
    print('FINISHED',suite,len(rows),flush=True)
