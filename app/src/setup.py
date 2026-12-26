from pathlib import Path
import subprocess,hashlib,tempfile
src=Path(__file__).resolve().parent
out=src.parent/'dist'
skip={'verified.statflow','desktop-check.txt','check.html','Setup.exe','verified-input.json','独立读取.cmd'}
with tempfile.TemporaryDirectory() as temp:
 manifest=Path(temp)/'bundle.txt'
 files=[p for p in out.rglob('*') if p.is_file() and p.name not in skip and p.suffix not in ('.pyc','.lib','.obj','.whl') and '__pycache__' not in p.parts]
 lines=[hashlib.sha256(p.read_bytes()).hexdigest().upper()+' '+str(p.relative_to(out)) for p in sorted(files)]
 manifest.write_text('\n'.join(lines),encoding='utf8')
 subprocess.run([r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe','/nologo','/codepage:65001','/platform:x64','/target:winexe','/optimize+','/r:Microsoft.CSharp.dll','/out:Setup.exe','/win32icon:'+str(src/'StatFlow.ico'),'/resource:'+str(manifest)+',manifest',src/'Setup.cs'],cwd=out,check=True)
print('Bundled',len(lines),'verified files')
