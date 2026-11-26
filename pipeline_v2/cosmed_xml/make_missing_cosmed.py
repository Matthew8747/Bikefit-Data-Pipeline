"""Build OMNIA-layout xlsx files for COSMED tests that exist only in the OMNIA XML export.

Rider identity: an XML subject is linked to rider N when one of its tests starts within 1 s of an
existing OMNIA xlsx for rider N (names and dates of birth in the XML are encrypted; none are read).
A missing ride (N, S) is filled only if the linked subject has exactly ONE test with breath data on
the ride's date (labels_v3 trial_created). Anything else is reported and nothing is written.
Writes new files only; refuses to overwrite. Log: cosmed_from_xml_log.csv in the output folder.
"""
import sys, os, glob, csv, hashlib, datetime as dt, openpyxl
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
import cosmed_xml as C, xml_to_xlsx as W
XML_DIRS=sys.argv[1].split(';'); COSMED=sys.argv[2]; LABELS=sys.argv[3]; PERSTREAM=sys.argv[4]; OUT=sys.argv[5]
TARGETS=[tuple(map(int,t.split('-'))) for t in sys.argv[6].split(',')]
TEMPLATE=sys.argv[7]   # one OMNIA xlsx with the standard column layout; all personal cells are blanked in the output
os.makedirs(OUT,exist_ok=True)
def hdr(f):
    ws=openpyxl.load_workbook(f,read_only=True,data_only=True)['Data']; h={}
    for r in ws.iter_rows(min_row=1,max_row=12,values_only=True):
        for c in (0,3,6):
            if isinstance(r[c],str): h[r[c].strip()]=r[c+1]
    return h
xl={}   # start -> (rider, session, file)
for f in glob.glob(os.path.join(COSMED,'participant-*-session-*.xlsx')):
    b=os.path.basename(f)
    if 'defo' in b or b.startswith('participant-99'): continue
    p=b.replace('.xlsx','').split('-'); h=hdr(f)
    xl[dt.datetime.strptime(h['Test date']+' '+str(h['Test Time']),'%d/%m/%Y %H:%M:%S')]=(int(p[1]),p[3],f)
# site ride dates and first packet time (UTC) per rider/session
lab={}
for r in csv.DictReader(open(LABELS,encoding='utf-8-sig')):
    if r['session'] in ('2','3','2.0','3.0'): lab[(int(float(r['participant'])),int(float(r['session'])))]=r
first={}
for r in csv.DictReader(open(PERSTREAM,encoding='utf-8-sig')):
    t=r.get('first_ts_utc') or ''
    if t: first[r['trial_id']]=min(first.get(r['trial_id'],t),t)
# all subjects/tests from all XML files (dedupe tests by start time)
subjects=[]; seen=set()
for d in XML_DIRS:
    for xf in sorted(glob.glob(os.path.join(d,'*.xml'))):
        for subj,tests in C.subjects(xf):
            ts=[t for t in tests if t['start'] not in seen]
            for t in ts: seen.add(t['start'])
            riders={xl[k][0] for t in tests for k in xl if abs((k-t['start']).total_seconds())<1}
            subjects.append({'riders':riders,'tests':tests})
print('unlinked subjects with breath tests, by test date:', sorted({str(t['start'].date()) for s in subjects if not s['riders'] for t in s['tests'] if t['has_breaths']}))
print('XML subjects:',len(subjects),'| tests:',sum(len(s['tests']) for s in subjects),
      '| subjects linked to exactly one rider:',sum(1 for s in subjects if len(s['riders'])==1),
      '| linked to >1 rider:',sum(1 for s in subjects if len(s['riders'])>1))
log=[]
for (rid,ses) in TARGETS:
    rec={'rider':rid,'session':ses,'status':'','reason':''}
    L=lab.get((rid,ses))
    if not L: rec.update(status='NOT DONE',reason='no site ride in labels_v3'); log.append(rec); continue
    day=dt.date.fromisoformat(L['trial_created'][:10]); rec['site_date']=str(day)
    fts=first.get(L['trial_id']); rec['site_first_packet_utc']=fts
    subs=[s for s in subjects if rid in s['riders']]
    if any(len(s['riders'])>1 for s in subs): rec.update(status='NOT DONE',reason='XML subject linked to more than one rider'); log.append(rec); continue
    cands=[t for s in subs for t in s['tests'] if t['start'].date()==day]
    rec['xml_subjects_linked']=len(subs); rec['tests_that_day']=len(cands)
    withb=[t for t in cands if t['has_breaths']]
    if not subs:
        un=[(i,t['start']) for i,s in enumerate(subjects) if not s['riders'] for t in s['tests'] if t['has_breaths'] and t['start'].date()==day]
        rec.update(status='NOT DONE',reason='rider not linked to any XML subject (no OMNIA xlsx to link through); unlinked subjects with a breath test that day: '+
                   '; '.join(f'subject#{i} test {st:%H:%M:%S}' for i,st in un)); log.append(rec); continue
    if len(withb)!=1: rec.update(status='NOT DONE',reason=f'{len(withb)} tests with breath data on {day} (need exactly 1)'); log.append(rec); continue
    T=withb[0]; inf=C.info(T); b=C.breaths(T); dd=C.derive(b,inf['STPD'],T['weight'])
    inc=sum(1 for o in dd if o.get('incomplete'))
    rec.update(xml_test_start_local=T['start'].isoformat(sep=' '),duration_s=T['dur'],breaths=len(dd),incomplete_breaths=inc,
               weight=T['weight'],STPD=inf['STPD'])
    if fts:
        try:
            ft=dt.datetime.fromisoformat(fts.replace('Z','')[:19]); rec['xml_start_minus_site_first_packet_min']=round((T['start']-ft).total_seconds()/60,1)
        except Exception: pass
    if inc==len(dd): rec.update(status='NOT DONE',reason='breaths lack VT/O2exp/CO2exp/Ti/Te'); log.append(rec); continue
    out=os.path.join(OUT,f'participant-{rid}-session-{ses}.xlsx')
    if os.path.exists(out): rec.update(status='NOT DONE',reason='output exists; not overwritten'); log.append(rec); continue
    prov={'source':'COSMED OMNIA XML export, Trial/Curve1 (breath by breath), decoded by pipeline_v2/cosmed_xml',
          'test start (local, from XML)':T['start'].isoformat(sep=' '),'test duration s':T['dur'],
          'rider link':'XML subject also holds a test matching an OMNIA xlsx of this rider to the second',
          'layout template':os.path.basename(TEMPLATE),'blank on purpose':'names, DOB, gender, age; VE/VO2, VE/VCO2, energy, Fat, CHO and other columns not reproduced',
          'validated':'validate_against_xlsx.py: rebuilt columns equal OMNIA xlsx to display rounding on all paired tests',
          'made':dt.datetime.now().isoformat(timespec='seconds')}
    W.write(TEMPLATE,out,T,dd,inf,prov)
    rec['template']=os.path.basename(TEMPLATE); rec['out_file']=out
    rec['out_sha256']=hashlib.sha256(open(out,'rb').read()).hexdigest()[:16]; rec['status']='WRITTEN'
    log.append(rec)
keys=['rider','session','status','reason','site_date','site_first_packet_utc','xml_subjects_linked','tests_that_day','xml_test_start_local',
      'xml_start_minus_site_first_packet_min','duration_s','breaths','incomplete_breaths','weight','STPD','template','out_file','out_sha256']
with open(os.path.join(OUT,'cosmed_from_xml_log.csv'),'w',newline='') as fh:
    w=csv.DictWriter(fh,fieldnames=keys,extrasaction='ignore'); w.writeheader(); w.writerows(log)
for r in log: print({k:r.get(k) for k in ['rider','session','status','reason','site_date','xml_test_start_local','xml_start_minus_site_first_packet_min','duration_s','breaths','incomplete_breaths']})
