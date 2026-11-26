"""For every XML test that has an OMNIA xlsx (same start time to the second), rebuild the xlsx
from the XML and read both with notebook 03's own loader. Report differences per column."""
import sys, glob, json, os, re, tempfile, datetime as dt, openpyxl, pandas as pd, numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
import cosmed_xml as C, xml_to_xlsx as W
XD,CD,NB=sys.argv[1],sys.argv[2],sys.argv[3]
SL=sys.argv[4] if len(sys.argv)>4 else '0:999'; a0,a1=map(int,SL.split(':'))
OUTDIR=sys.argv[5] if len(sys.argv)>5 else '.'
nb=json.load(open(NB)); g={}
exec('import datetime, warnings\nimport numpy as np\nimport pandas as pd\n'+''.join(nb['cells'][3]['source']).replace("print('Helper functions defined.')",''),g)
load=g['load_cosmed_file']
def xhdr(f):
    ws=openpyxl.load_workbook(f,read_only=True,data_only=True)['Data']; h={}
    for r in ws.iter_rows(min_row=1,max_row=12,values_only=True):
        for c in (0,3,6):
            if isinstance(r[c],str): h[r[c].strip()]=r[c+1]
    return h
idx={}
for f in glob.glob(CD+'/participant-*-session-*.xlsx'):
    if 'defo' in f or '99' in os.path.basename(f) or 'xml' in os.path.basename(f): continue
    h=xhdr(f)
    try: idx[dt.datetime.strptime(h['Test date']+' '+str(h['Test Time']),'%d/%m/%Y %H:%M:%S')]=(f,h)
    except Exception: pass
TOL={'t_s':0,'VT':1e-9,'IV':1e-9,'O2exp':1e-9,'CO2exp':1e-9,'FetO2':1e-9,'FetCO2':1e-9,'FiO2':1e-9,'FiCO2':1e-9,
     'Rf':0.0051,'VE':0.0011,'VO2':1e-6,'VCO2':1e-6,'RQ':0.0051,'VO2/kg':0.0051,'METS':0.051,'FeO2':0.0051,'FeCO2':0.0051,'PetO2':0.51,'PetCO2':0.51}
REL={'VO2','VCO2'}
tot={k:[0,0,0.0] for k in TOL}; meta_bad=[]; n=0; skipped=[]; agecheck=[]
tmp=tempfile.mkdtemp()
seen=set()
for xf in sorted(glob.glob(XD+'/*.xml'))[a0:a1]:
    for subj,tests in C.subjects(xf):
        dob=subj.findtext('DayOfBirth')
        for T in tests:
            m=[k for k in idx if abs((k-T['start']).total_seconds())<1]
            if not m or m[0] in seen: continue
            seen.add(m[0]); f,h=idx[m[0]]
            if not T['has_breaths']: skipped.append((os.path.basename(f),'no breath data in XML')); continue
            inf=C.info(T); b=C.breaths(T); d=C.derive(b,inf['STPD'],T['weight'])
            if all(o.get('incomplete') for o in d): skipped.append((os.path.basename(f),'XML breaths lack VT/O2exp/CO2exp/Ti/Te')); continue
            age=h.get('Age')
            out=os.path.join(tmp,'x.xlsx')
            try: W.write(f,out,T,d,inf,{'source':'test'})
            except ValueError as e: skipped.append((os.path.basename(f),str(e)[:120])); continue
            m1,a=load(f); m2,bdf=load(out)
            for k in ('test_date','test_time','baro_mmhg','amb_temp_c','amb_rh_pct','stpd','weight_kg','height_cm'):
                if str(m1.get(k))!=str(m2.get(k)): meta_bad.append((os.path.basename(f),k))
            if len(a)!=len(bdf): skipped.append((os.path.basename(f),f'row count {len(a)} vs {len(bdf)}')); continue
            n+=1
            for k,tol in TOL.items():
                if k not in a.columns: continue
                x=pd.to_numeric(a[k],errors='coerce').to_numpy(float); y=pd.to_numeric(bdf[k],errors='coerce').to_numpy(float)
                ok=~np.isnan(x)
                diff=np.abs(x-y); lim=tol*np.maximum(1,np.abs(x)) if k in REL else np.full_like(x,tol)
                bad=ok&~(diff<=lim)
                tot[k][0]+=int(ok.sum()); tot[k][1]+=int(bad.sum()); tot[k][2]=max(tot[k][2],float(np.nanmax(np.where(ok,diff,0))) if ok.any() else 0)
import json as _j
_j.dump({'n':n,'skipped':skipped,'meta_bad':meta_bad,'tot':tot},open(os.path.join(OUTDIR,f'val_{a0}_{a1}.json'),'w'))
print('tests rebuilt and compared:',n)
for s in skipped: print('  not compared:',s)
print('header fields that differ (file, field):',meta_bad if meta_bad else 'none')
print(f"{'column':8s} {'breaths':>8s} {'outside rounding':>17s} {'max |diff|':>11s}")
for k,(c,bd,mx) in tot.items(): print(f'{k:8s} {c:8d} {bd:17d} {mx:11.4g}')
