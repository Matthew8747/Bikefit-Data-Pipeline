"""Read breath-by-breath data from COSMED OMNIA XML exports.

Each <Test> holds its breaths in Trial/Curve1: base64 -> 4-byte length -> gzip (nested) ->
.NET BinaryFormatter (MS-NRBF) object 'ErgoBaseSteps'. Each step = one breath: timeStamp (s)
and a dict {parameter GUID: value}. Trial/Data holds STPD, BTPS factors and PB.

Stored per breath (copied as is): t, VT, IV, O2exp, CO2exp, FetO2, FetCO2, FiO2, FiCO2, Ti, Te, PB.
Derived here (validated against OMNIA's own xlsx exports, see validate_against_xlsx.py):
  Rf = 60/(Ti+Te); VE = VT*Rf; FeO2 = O2exp/VT; FeCO2 = CO2exp/VT
  VI = VT*(1-FeO2-FeCO2)/(1-FiO2-FiCO2)                       (Haldane)
  VO2  = STPD*Rf*(VI*FiO2 - O2exp), set to 0 if negative        (mL/min)
  VCO2 = STPD*Rf*(CO2exp - VI*FiCO2), set to 0 if negative
  FeO2, FeCO2 = 0 when VT is 0 (as OMNIA shows)
  RQ = VCO2/VO2 before the 0-floor, then floored at 0 (as OMNIA shows); VO2/kg = VO2/weight; METS = VO2/kg/3.5
  PetO2 = FetO2/100*(PB-47); PetCO2 = FetCO2/100*(PB-47)
Not reproduced (left blank): VE/VO2, VE/VCO2, energy expenditure, Fat, CHO and the other columns.
"""
import base64, gzip, datetime as dt, xml.etree.ElementTree as ET
import nrbf
G={'VT':'10571e6a','IV':'3f0d9451','O2exp':'bb5747b7','CO2exp':'d4a931d0','FetO2':'7805d970','FetCO2':'f63b84aa',
   'FiO2':'3a4e0486','FiCO2':'62febb9c','Ti':'e844450e','Te':'7041f9a8','PB':'4a9a4823'}
INFO={'STPD':'29982b20','BTPSExp':'c440f1f0','BTPSIns':'d354eff9','PB':'4a9a4823'}
def _tag(e): return e.tag.split('}')[-1]
def tick(t): return dt.datetime(1,1,1)+dt.timedelta(microseconds=int(t)//10)
def dec(s):
    b=base64.b64decode(s.strip()); d=gzip.decompress(b[4:])
    while d[:2]==b'\x1f\x8b': d=gzip.decompress(d)
    return d
def subjects(path):
    """Yield (subject_element, [test dicts]) per subject. Personal fields are never returned."""
    root=ET.parse(path).getroot()
    for subj in root.iter():
        if _tag(subj)!='Subject': continue
        tests=[]
        for visit in subj:
            if _tag(visit)!='Visit': continue
            w=visit.find('Weight'); h=visit.find('Height')
            for test in visit:
                if _tag(test)!='Test' or test.find('Time') is None: continue
                tr=test.find('Trial')
                has=tr is not None and tr.find('Curve1') is not None and tr.find('Data') is not None
                tests.append({'start':tick(test.find('Time').text),
                              'dur':float(test.find('TestDuration').text) if test.find('TestDuration') is not None else None,
                              'weight':float(w.text) if w is not None and w.text else None,
                              'height':float(h.text) if h is not None and h.text else None,
                              'EnvTemp':test.findtext('EnvTemp'),'EnvRH':test.findtext('EnvRH'),'EnvPress':test.findtext('EnvPress'),
                              'has_breaths':has,'elem':test})
        yield subj, tests
def info(test):
    rd,root=nrbf.load(dec(test['elem'].find('Trial').find('Data').text)); r=nrbf.resolve(rd,root)
    kv={p['key'][:8]:p['value'] for p in r['info']['KeyValuePairs']}
    return {k:kv.get(v) for k,v in INFO.items()}
def breaths(test):
    rd,root=nrbf.load(dec(test['elem'].find('Trial').find('Curve1').text)); r=nrbf.resolve(rd,root)
    c=r['Collection`1+items']; out=[]
    for s in c['_items'][:c['_size']]:
        d={p['key'][:8]:p['value'] for p in s['data']['KeyValuePairs']}
        row={k:d.get(v) for k,v in G.items()}; row['t']=s['timeStamp']; out.append(row)
    return out
def derive(rows,stpd,weight):
    res=[]
    for v in rows:
        o=dict(v)
        need=(v['Ti'],v['Te'],v['VT'],v['O2exp'],v['CO2exp'],v['FiO2'],v['FiCO2'])
        if None in need or (v['Ti']+v['Te'])<=0:
            o['incomplete']=True; res.append(o); continue
        Rf=60/(v['Ti']+v['Te']); VT=v['VT']*1000
        FeO2=v['O2exp']/VT if VT else 0.0; FeCO2=v['CO2exp']/VT if VT else 0.0   # OMNIA shows 0 when VT is 0
        FiO2=v['FiO2']/100; FiCO2=v['FiCO2']/100
        vi=VT*(1-FeO2-FeCO2)/(1-FiO2-FiCO2)
        vo2=stpd*Rf*(vi*FiO2-v['O2exp']); vco2=stpd*Rf*(v['CO2exp']-vi*FiCO2)
        VO2=max(0.0,vo2); VCO2=max(0.0,vco2)
        rq=(vco2/vo2) if vo2 else 0.0
        o.update(Rf=Rf,VE=v['VT']*Rf,VO2=VO2,VCO2=VCO2,RQ=max(0.0,rq),FeO2=FeO2*100,FeCO2=FeCO2*100)
        o['VO2/kg']=VO2/weight if weight else None
        o['METS']=o['VO2/kg']/3.5 if o['VO2/kg'] is not None else None
        o['PetO2']=v['FetO2']/100*(v['PB']-47) if v['FetO2'] is not None and v['PB'] else None
        o['PetCO2']=v['FetCO2']/100*(v['PB']-47) if v['FetCO2'] is not None and v['PB'] else None
        res.append(o)
    return res
