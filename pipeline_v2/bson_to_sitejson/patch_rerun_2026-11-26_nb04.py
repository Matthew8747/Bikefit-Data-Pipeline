import json, shutil, hashlib
p=r'C:\Users\HCI\Desktop\Bikefit-Data-Pipeline\notebooks_rerun\04_mocap.ipynb'
shutil.copy2(p, p.replace('.ipynb','.before_mocapv2_2026-11-26.ipynb.bak'))
j=json.load(open(p,encoding='utf-8'))
old="MOCAP_DIR = ROOT / 'mo-cap'"
new="MOCAP_DIR = ROOT / 'mo-cap_v2'  # rerun 26 Nov 2026: corrected set (8-3 capture was rider 18; see pipeline_v2/mocap_v2_build_log)"
n=0
for c in j['cells']:
    if c['cell_type']!='code': continue
    s=''.join(c['source'])
    if old in s and "'mo-cap_v2'" not in s:
        n+=s.count(old); c['source']=s.replace(old,new).splitlines(keepends=True)
assert n==1, n
json.dump(j,open(p,'w',encoding='utf-8'),indent=1,ensure_ascii=False)
print('patched 04:',n,hashlib.sha256(open(p,'rb').read()).hexdigest()[:16])
