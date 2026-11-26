"""Write one COSMED test decoded from OMNIA XML into the same xlsx layout as OMNIA's own export.

Layout is taken from a template OMNIA xlsx. In the copy:
- layout comes from ONE standard OMNIA xlsx (checked column by column);
- names, date of birth, gender and age are blanked (the XML holds them encrypted);
  weight, height, test date/time, duration, environment and STPD/BTPS are set from the XML test;
- every breath row is rewritten; columns not reproduced (see cosmed_xml.py) are left blank;
- the Results sheet (OMNIA summary of the template test) is cleared;
- a 'Provenance' sheet says where the data came from.
"""
import datetime as dt, openpyxl
import cosmed_xml as C
EXPECT={9:'t',10:'Rf',11:'VT',12:'VE',13:'IV',14:'VO2',15:'VCO2',16:'RQ',17:'O2exp',18:'CO2exp',19:'VE/VO2',20:'VE/VCO2',21:'VO2/kg',22:'METS',23:'FeO2',24:'FeCO2',25:'FetO2',26:'FetCO2',27:'FiO2',28:'FiCO2',29:'PeO2',30:'PeCO2',31:'PetO2',32:'PetCO2'}
# 0-based column positions notebook 03 reads by position (COL_IDX); the template must have these names there
FILLED=['t','Rf','VT','VE','IV','VO2','VCO2','RQ','O2exp','CO2exp','VO2/kg','METS','FeO2','FeCO2','FetO2','FetCO2','FiO2','FiCO2','PetO2','PetCO2','Ti','Te','Ttot']
def _hms(s):
    s=int(round(s)); return dt.time(s//3600,(s%3600)//60,s%60)
def write(template, out, test, rows, inf, provenance):
    wb=openpyxl.load_workbook(template)
    ws=wb['Data']
    bad={i:ws.cell(1,i+1).value for i,n in EXPECT.items() if ws.cell(1,i+1).value!=n}
    if bad: raise ValueError(f'template {template} has a non-standard column layout: {bad}')
    lab={}
    for r in range(1,13):
        for c in (1,4,7):
            v=ws.cell(r,c).value
            if isinstance(v,str): lab[v.strip()]=(r,c+1)
    def setv(name,val):
        if name in lab: ws.cell(*lab[name]).value=val
    for nm in ('Last Name','First Name','D.O.B.','Gender','Age'): setv(nm,None)
    ws.cell(1,2).value=None           # A1 label is 'ID1'-type field holding a name in OMNIA exports
    setv('Weight (kg)',test['weight']); setv('Height (cm)',test['height'])
    st=test['start']
    setv('Test date',st.strftime('%d/%m/%Y')); setv('Test Time',st.time().replace(microsecond=0))
    last_t=rows[-1]['t'] if rows else 0
    setv('Test Duration',_hms(test['dur'] if test['dur'] is not None else last_t))
    setv('STPD',inf['STPD']); setv('BTPS Ins',inf['BTPSIns']); setv('BTPS Exp',inf['BTPSExp'])
    for nm,key in (('Barometric Pressure (mmHg)','EnvPress'),('Ambient Temperature (°C)','EnvTemp'),('Ambient Humidity (%)','EnvRH')):
        if nm in lab and test.get(key) not in (None,''): ws.cell(*lab[nm]).value=float(test[key]) if '.' in test[key] else int(test[key])
    names={ws.cell(1,c).value:c for c in range(10,ws.max_column+1) if ws.cell(1,c).value}
    for r in range(4,ws.max_row+1):
        for c in range(10,ws.max_column+1): ws.cell(r,c).value=None
    for i,o in enumerate(rows):
        r=4+i
        vals=dict(o); vals['t']=_hms(o['t'])
        if o.get('Ti') is not None and o.get('Te') is not None: vals['Ttot']=o['Ti']+o['Te']
        for nm in FILLED:
            if nm in names and vals.get(nm) is not None:
                ws.cell(r,names[nm]).value=vals[nm]
    if 'Results' in wb.sheetnames:
        rs=wb['Results']
        for row in rs.iter_rows():
            for cell in row: cell.value=None
        rs.cell(1,1).value='Cleared: OMNIA summary not available for tests decoded from XML.'
    p=wb.create_sheet('Provenance')
    for i,(k,v) in enumerate(provenance.items(),1): p.cell(i,1).value=k; p.cell(i,2).value=str(v)
    wb.save(out)
