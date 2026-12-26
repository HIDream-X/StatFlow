import subprocess as sp,shutil,tempfile
from pathlib import Path
base=Path(__file__).resolve().parents[1]
project=base.parent
dest=base/'dist/core'
dest.mkdir(exist_ok=True,parents=True)
src=project/'core/src'
csv=project/'third_party/csv-parser'
with tempfile.TemporaryDirectory() as temp:
 d=Path(temp)
 shutil.copytree(src,d/'src')
 shutil.copytree(csv,d/'third_party/csv-parser')
 shutil.copyfile(base/'src/reader.cpp',d/'src/reader.cpp')
 cm=(project/'core/CMakeLists.txt').read_text(encoding='utf-8').split('add_custom_command')[0]
 cm=cm[:cm.index('    src/main.cpp')]+'    src/reader.cpp\n    src/stats_math.cpp\n'+cm[cm.index('    src/engines.cpp'):]
 (d/'CMakeLists.txt').write_text(cm,encoding='utf-8')
 sp.run(['cmake','-G','Ninja','-S',str(d),'-B',str(d/'build'),'-DCMAKE_BUILD_TYPE=Release'],check=True)
 sp.run(['cmake','--build',str(d/'build'),'-j','4'],check=True)
 shutil.copyfile(d/'build/StatFlowCli.exe',dest/'Reader.exe')
shutil.copyfile(project/'core/python/statflow_worker.py',dest/'statflow_worker.py')
for f in (project/'third_party/licenses').glob('LICENSE*'):shutil.copyfile(f,dest/f.name)

