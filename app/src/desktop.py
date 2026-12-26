from pathlib import Path
import os,shutil,subprocess as sp,zipfile,sys
base=Path(__file__).resolve().parents[1]
out=base/'dist'
sdk=Path(os.getenv('WEBVIEW2_SDK',r'C:\Program Files\Microsoft Office\root\Office16\ADDINS\Microsoft Power Query for Excel Integrated\bin'))
refs=['Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll']
for f in refs+['WebView2Loader.dll']:shutil.copyfile(sdk/f,out/f)
sp.run([r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe','/nologo','/codepage:65001','/target:winexe','/platform:x64','/optimize+','/out:StatFlow.exe','/win32icon:'+str(base/'src/StatFlow.ico'),'/r:System.Web.Extensions.dll',*['/r:'+f for f in refs],str(base/'src/Host.cs'),str(base/'src/Compatibility.cs'),str(base/'src/Save.cs')],cwd=out,check=True)
d=out/'core/python'
d.mkdir(exist_ok=True)
py=Path(sys.base_prefix)
assert sys.version_info[:2]==(3,13)
for n in ['python.exe','python313.dll','python3.dll','LICENSE.txt','vcruntime140.dll','vcruntime140_1.dll']:
 shutil.copyfile(py/n,d/n)
with zipfile.ZipFile(d/'python313.zip','w',zipfile.ZIP_DEFLATED) as z:
 for f in (py/'Lib').rglob('*.py'):
  rel=f.relative_to(py/'Lib')
  if len(rel.parts)==1 or rel.parts[0] in ['encodings','re','collections','json','importlib','logging','urllib','concurrent']:
   z.write(f,rel.as_posix())
(d/'python313._pth').write_text('python313.zip\n.\n')

