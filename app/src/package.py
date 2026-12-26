from pathlib import Path
import zipfile,hashlib,os,sys
base=Path(__file__).resolve().parents[1]
out=base/'dist'
root=base.parent
def write_archive(file,files):
 with zipfile.ZipFile(base/file,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
  for p,n in files:
   if '__pycache__' in p.parts or p.suffix in ('.pyc','.lib','.obj','.whl') or '.git' in p.parts:continue
   z.write(p,n)
 with zipfile.ZipFile(base/file) as z:
  assert len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None
  print(file,len(z.namelist()),(base/file).stat().st_size,flush=True)
if 'app' in sys.argv:
 files=[(p,p.relative_to(out)) for p in out.rglob('*') if p.is_file() and p.name not in ('verified.statflow','独立读取.cmd','check.html','desktop-check.txt','verified-input.json')]
 write_archive('StatFlow-4.1-Win64-Guide.zip',files)
if 'source' in sys.argv:
 dirs=['app/src','app/tests','core/src','core/python','third_party/csv-parser']
 files=[(p,p.relative_to(root)) for path in dirs for p in (root/path).rglob('*') if p.is_file() and p.suffix not in ('.xlsx','.docx','.log') and p.name not in ('audit.json','plots41.json','four.json','results.json','AGENTS.md','LocalWindow.cs','adjust.py','import.js','render.py','verification.txt','configure.py','consolidate.py','desktop_fallback.cs','patch2.py','polish.py','tidy.py','upgrade.py','migrate22.py','CODECOV_AGENTS.md','CLAUDE.md')]
 for f in ['core/CMakeLists.txt','app/dist/core/verify.js','app/dist/core/survey.csv','app/BUILD.md','app/verify_release.py','app/dist/答辩演示路线.md','app/dist/验证记录.md','app/dist/使用说明.md','experiments/stage6/_src_03v2/thread_formal_speedup.csv']:
  files.append((root/f,Path(f)))
 for path in [*root.glob('experiments/stage6/0[23]*csv'),*root.glob('third_party/licenses/LICENSE*'),root/'core/p1/fixtures/simulated/ai_survey_500.csv']:
  files.append((path,path.relative_to(root)))
 write_archive('StatFlow-4.1-Source-Guide.zip',files)



