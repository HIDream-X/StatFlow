import subprocess,os,time,sys
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'dist'
output=p/'desktop-check.txt'
t=time.time()
r=subprocess.Popen([p/'StatFlow.exe','--verify',*sys.argv[1:]],cwd=p)
try:r.wait(timeout=130)
except subprocess.TimeoutExpired:r.kill();print('WebView2 startup test timed out');sys.exit(1)
print('exit:',r.returncode)
if output.exists() and output.stat().st_mtime>=t-2:result=output.read_text(encoding='utf-8-sig');print(result[:1200]);sys.exit(0 if result.startswith('PASS') else 1)
else:sys.exit('no report')

