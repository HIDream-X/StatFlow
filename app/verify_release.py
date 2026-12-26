from pathlib import Path
import subprocess as sp,tempfile,zipfile,sys
with tempfile.TemporaryDirectory(prefix='StatFlow-交付-') as t:
 root=Path(t)
 folder=root/'app'/'dist'
 with zipfile.ZipFile('StatFlow-4.1-Source-Guide.zip') as z:
  assert 'app/src/Setup.cs' in z.namelist()
  assert not any(Path(name).name in ('audit.json','results.json','verified.statflow') for name in z.namelist())
  for name in z.namelist():
   if name.startswith(('app/','experiments/stage6/','core/evidence_5_9/','core/p1/')):z.extract(name,root)
 sp.run([sys.executable,'-X','utf8','src/ui.py'],cwd=folder.parent,check=True)
 with zipfile.ZipFile('StatFlow-4.1-Win64-Guide.zip') as z:
  for f in ['StatFlow.exe','StatFlow.html','Setup.exe','core/Reader.exe','使用说明.md','验证记录.md']:
   assert z.read(f)==(Path('dist')/f).read_bytes()
  assert z.read('StatFlow.html')==(folder/'StatFlow.html').read_bytes()
  assert z.read('使用说明.md')==(folder/'使用说明.md').read_bytes()
  assert not any(n.endswith(('desktop-check.txt','verified.statflow','check.html')) for n in z.namelist())
  print('PASS version, package contents, repeatable HTML build',flush=True)
  z.extractall(folder)
 sp.run([str(folder/'Setup.exe'),'--verify-copy'],cwd=folder,timeout=400,check=True)
 print('PASS Setup temporary install and hash validation',flush=True)
 sp.run([sys.executable,'-X','utf8','tests/desktop_test.py','--compat'],cwd=folder.parent,timeout=150,check=True)
 sp.run(['node','tests/check.cjs'],cwd=folder.parent,timeout=150,check=True)
 print('PASS end to end archive recheck',flush=True)

