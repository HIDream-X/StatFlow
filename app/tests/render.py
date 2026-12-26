import subprocess,tempfile
from pathlib import Path
p=Path(__file__).resolve().parents[1]
html=(p/'dist/StatFlow.html').read_text(encoding='utf8')
test=(p/'dist/core/verify.js').read_text(encoding='utf-8-sig').split('let v=await nativeRead')[0]+"""
 go(1);check(document.querySelector('td[data-r]'),'no grid')
 document.body.setAttribute('data-result','PASS')
 }catch(e){document.body.setAttribute('data-result','FAIL '+e.message+' '+log)}
})()
"""
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
 fp=Path(d)/'verify.html'
 fp.write_text(html.replace('/*DESKTOP_TEST*/',test),encoding='utf8')
 t=subprocess.run([r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe','--headless','--disable-gpu','--no-first-run','--disable-background-networking','--user-data-dir='+d+'/profile','--dump-dom',fp.as_uri()],capture_output=True,timeout=40,creationflags=subprocess.CREATE_NO_WINDOW)
 print(t.returncode,t.stderr[:380])
 print(t.stdout.split(b'<body')[1][:120] if b'<body' in t.stdout else 'no DOM')
