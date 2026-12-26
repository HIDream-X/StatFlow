from pathlib import Path
from tempfile import TemporaryDirectory
import os,subprocess as sp,csv,json,sys
base=Path(__file__).resolve().parents[1]
dist=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else base/'dist'
core=dist/'core'
def check(text,want,engines):
 with TemporaryDirectory(prefix='实验 副本 ') as t:
  p=Path(t)
  (p/'input.csv').write_bytes(text)
  data=list(csv.reader((p/'input.csv').open(encoding='utf-8-sig',newline='')))
  for e in engines:
   py=core/'python/python.exe' if e=='D' else core/'pandas/python.exe'
   r=sp.run([core/'Reader.exe',e,'2','20','100','apply'],env=dict(os.environ,STATFLOW_PYTHON=str(py)),cwd=p,capture_output=True,timeout=45)
   assert r.returncode==0,r
   v=json.loads((p/'result.json').read_bytes())
   print(e,v.get('ok'),v.get('error'),v.get('n'),v.get('child'),v.get('evidence',{}).get('worker_impl',{}),flush=True)
   if v.get('ok'):
    assert e in want and data==json.loads((p/'rows.json').read_bytes())
   else:assert e not in want
check(b'ID,age,amount\n0001,24,15\n0002,26,13\n','ABCDEF','ABCDEF')
check((base.parent/'core/p1/fixtures/simulated/ai_survey_500.csv').read_bytes(),'BCDEF','ABCDEF')
check(b'id,tag\n1,"a,\nb"\n2,"xx""f"\n','BCDEF','ABCDEF')
print('PASS')

