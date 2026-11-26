"""Convert two XML tests (38-3, 6-3) whose rider link needs Matthew's confirmation into a separate folder."""
import sys,os,glob,datetime as dt,openpyxl,hashlib
sys.path.insert(0,r'C:\Users\HCI\Desktop\Bikefit-Data-Pipeline\pipeline_v2\cosmed_xml'); import cosmed_xml as C, xml_to_xlsx as W
COS=r'C:\Users\HCI\Desktop\Bikefit-Data-Pipeline\cosmed'; OUT=r'E:\bikefit_cosmed_from_xml\needs_confirmation'; os.makedirs(OUT,exist_ok=True)
JOBS={(38,3):(dt.datetime(2026,6,2,13,9,54),'participant-38-session-2.xlsx','only XML test on 2 Jun 2026; sits in the OMNIA subject that also holds 42-2, 38-2 and 42-3'),
      (6,3):(dt.datetime(2026,5,6,8,57,18),'participant-7-session-2.xlsx','XML test on 6 May 2026 08:57 sits in the OMNIA subject of rider 7 (7-2, 7-3); rider 7 has no ride on 6 May; 6-3 ride is that day. Visit weight and height in the XML are rider 7s, so weight, height, VO2/kg and METS are left blank')}
def w(f):
    ws=openpyxl.load_workbook(f,read_only=True,data_only=True)['Data']
    for r in ws.iter_rows(min_row=1,max_row=12,values_only=True):
        if r[0]=='Weight (kg)': return r[1]
found={}
for d in [r'F:\4TB_Drive_T+J_Final_Participants\bikefit study']:
    for xf in sorted(glob.glob(d+r'\*.xml')):
        for s,tests in C.subjects(xf):
            for t in tests:
                for k,(st,tpl,why) in JOBS.items():
                    if t['start']==st and t['has_breaths']: found[k]=t
for (rid,ses),(st,tpl,why) in JOBS.items():
    t=found.get((rid,ses))
    if not t: print(rid,ses,'test not found'); continue
    if rid==6: t=dict(t); t['weight']=None; t['height']=None
    inf=C.info(t); d=C.derive(C.breaths(t),inf['STPD'],t['weight'])
    others={os.path.basename(f):w(f) for f in glob.glob(COS+rf'\participant-{rid}-session-*.xlsx')}
    print(f'{rid}-{ses}: test {st} dur {t["dur"]} breaths {len(d)} incomplete {sum(1 for o in d if o.get("incomplete"))} | XML visit weight {t["weight"]} | this rider\'s other COSMED file weights {others}')
    out=os.path.join(OUT,f'participant-{rid}-session-{ses}.xlsx')
    if os.path.exists(out): print('  exists, not overwritten'); continue
    tplf=os.path.join(COS,'participant-20-session-2.xlsx')
    W.write(tplf,out,t,d,inf,{'source':'COSMED OMNIA XML export, decoded by pipeline_v2/cosmed_xml','test start (local)':st,'rider link':'NEEDS CONFIRMATION: '+why,'layout template':os.path.basename(tplf),'made':dt.datetime.now().isoformat(timespec='seconds')})
    print('  written',out,hashlib.sha256(open(out,'rb').read()).hexdigest()[:16])
