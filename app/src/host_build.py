from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
subprocess.run([r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe','/nologo','/codepage:65001','/target:winexe','/platform:x64','/optimize+','/out:StatFlow.exe','/win32icon:'+str(p/'StatFlow.ico'),'/r:System.Web.Extensions.dll','/r:Microsoft.Web.WebView2.Core.dll','/r:Microsoft.Web.WebView2.WinForms.dll',p/'Host.cs',p/'Compatibility.cs',p/'Save.cs'],cwd=p.parent/'dist',check=True)
