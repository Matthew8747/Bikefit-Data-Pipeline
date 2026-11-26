import json, shutil, hashlib
p=r'C:\Users\HCI\Desktop\Bikefit-Data-Pipeline\notebooks_rerun\05_site_data.ipynb'
shutil.copy2(p, p.replace('.ipynb','.before_fix_2026-11-26.ipynb.bak'))
j=json.load(open(p,encoding='utf-8'))
old="p_loc_cols = [c for c in p_cols if int(c.split('_')[2]) < ncols]"
new="p_loc_cols = [c for c in p_cols if int(c.split('_')[1]) < nrows and int(c.split('_')[2]) < ncols]  # rerun fix 26 Nov 2026: limit rows too (v1 bug; figure only)"
n=0
for c in j['cells']:
    if c['cell_type']!='code': continue
    src=''.join(c['source'])
    if old in src:
        n+=src.count(old); src=src.replace(old,new)
        c['source']=src.splitlines(keepends=True)
assert n==1, n
json.dump(j,open(p,'w',encoding='utf-8'),indent=1,ensure_ascii=False)
print('patched',n,'line; sha',hashlib.sha256(open(p,'rb').read()).hexdigest()[:16])
