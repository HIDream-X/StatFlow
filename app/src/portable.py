from pathlib import Path
import os,shutil,subprocess,zipfile
base=Path(__file__).resolve().parents[1]
py=Path(os.getenv('STATFLOW_CONDA',str(Path.home()/'anaconda3')))
d=base/'dist/core/pandas'
d.mkdir(exist_ok=True)
def cp(p):
 if not p.exists():return
 dest=d/p.name
 if p.is_dir():shutil.copytree(p,dest,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','tests','test','*.whl','*.pyc','*.c','*.h','*.pxd','*.pyi','*.pyx','*.pdb'))
 else:shutil.copyfile(p,dest)
for name in ['python.exe','python314.dll','python3.dll','LICENSE_PYTHON.txt','vcruntime140.dll','vcruntime140_1.dll','msvcp140.dll','msvcp140_1.dll','msvcp140_2.dll','vcruntime140_threads.dll']:
 cp(py/name)
for name in ['_bz2','_lzma','_ctypes','_decimal','_hashlib','unicodedata','_socket','select','_queue','_uuid','_zoneinfo','_multiprocessing','_overlapped','_elementtree','pyexpat','_asyncio','_ssl','_wmi','_zstd']:
 cp(py/'DLLs'/(name+'.pyd'))
for name in ['libbz2','liblzma','ffi','ffi-7','ffi-8','libcrypto-3-x64','libssl-3-x64','zlib','libiomp5md','zstd','libexpat','expat']:
 cp(py/'Library/bin'/(name+'.dll'))
for f in (py/'Library/bin').glob('mkl_*.dll'):
 if not any(s in f.name for s in ['blacs','mpi','scalapack','tbb','cdft']):cp(f)
cp(py/'share/doc/mkl/licensing')
s=py/'Lib/site-packages'
for name in ['numpy','pandas','mkl','dateutil','six.py','pytz','tzdata']:
 cp(s/name)
for name in ['numpy','pandas','mkl_service','python_dateutil','pytz','tzdata','six']:
 for p in s.glob(name+'-*.*-info'):cp(p)
with zipfile.ZipFile(d/'python314.zip','w',zipfile.ZIP_DEFLATED) as z:
 for p in (py/'Lib').iterdir():
  if p.name in ('site-packages','test','turtledemo','tkinter','idlelib','ensurepip','venv','__pycache__'):continue
  for f in p.rglob('*.py') if p.is_dir() else [p]:
   if f.suffix=='.py':z.write(f,f.relative_to(py/'Lib').as_posix())
(d/'python314._pth').write_text('python314.zip\n.\n')
subprocess.run([d/'python.exe','-c','import sys,pandas,numpy;print(pandas.__version__,numpy.__version__,sys.path)'],env=dict(os.environ,PATH=str(d)+r';C:\Windows\System32'),check=True)
