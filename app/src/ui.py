from pathlib import Path
from guide import manual_data
import json,csv,random,math
base=Path(__file__).resolve().parents[1];src=base/'src';
def read(f):return f.read_text(encoding='utf-8-sig')
def table(f):return list(csv.reader(f.open(encoding='utf-8-sig',newline='')))
def make():
 sample=table(base/'dist/core/survey.csv')
 st=base.parent/'experiments/stage6'
 bench,product=[table(next(st.glob(n+'*.csv')))[1:] for n in ('02','03')]
 threads=table(st/'_src_03v2/thread_formal_speedup.csv')[1:]
 # 4.1 已发布界面中的两项模拟数据汇总指标，仅供复核。
 ref={'alpha': 0.7699404972336626, 'n_used': 499}
 dims=['感知有用性','易用性','感知风险','价格敏感度','满意度','持续使用意愿']
 heads=['编号','年级','性别','专业','月生活费','每周使用天数','常用工具','单次分钟','使用月数','尝试工具数','是否会员','了解渠道']
 items=['提高效率','改善质量','没有帮助','拓展思路','界面易懂','容易上手','学习困难','操作便捷','担忧隐私','担忧错误','完全放心','担忧依赖','关注价格','重视优惠','不在意价格','比较成本','功能满意','体验满意','经常失望','符合预期','继续使用','愿意推荐','打算停用','形成习惯']
 heads+=['Q%d %s'%(i+12,v) for i,v in enumerate(items)]+['可接受月费','是否愿意付费']
 rng=random.Random(12252026);pick=rng.choice;rand=rng.randint;normal=lambda:rng.gauss(0,1)
 extended=[heads]
 for i in range(720):
  u,e,r,p=[normal() for _ in range(4)];s=.55*u+.35*e+.75*normal();c=.7*s+.65*normal()
  pay=1.2*s+.6*c-.45*r-.8*p+normal()
  z=[str(i+1).zfill(4),pick(['大一','大二','大三','大四']),pick(['女','男']),pick(['理工','人文','商科']),rand(12,35)*100,rand(1,7),'|'.join(rng.sample(['豆包','Kimi','文心一言','其他'],rand(1,3))),rand(5,75),rand(1,25),rand(1,6),rand(0,1),pick(['同学','网络','课堂'])]
  for latent in [u,e,r,p,s,c]:
   for j in range(4):
    score=max(1,min(5,round(3+latent+.65*normal())))
    z.append(6-score if j==2 else score)
  z.extend([round(max(0,20+6*pay+normal()*4),2),int(rng.random()<1/(1+math.exp(-pay)))])
  extended.append(list(map(str,z)))
 with (base/'dist/AI-Survey-38.csv').open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(extended)
 data='const [sample,bench,product,threads,reference,dims,extended]='+json.dumps([sample,bench,product,threads,{k:ref[k] for k in ['alpha','n_used']},dims,extended],ensure_ascii=False).replace('<',r'\u003c')+';'
 data+='\n'+manual_data(base/'dist/使用说明.md')
 s=read(src/'head.html')+read(src/'shell.html').replace('/*STYLES*/',read(src/'grid.css')+read(src/'main.css')+read(src/'guide.css'))+'\n<script>\n'
 js='\n'.join([data,read(src/'math.js'),read(src/'io.js'),read(src/'analysis.js')]+[read(src/(i+'.js')) for i in ['models','ooxml','project','workspace','lab','filters','grid','navigation','survey','teaReport','app','workbench','studio','design','graphics','diagnostics','about','session','editor','inference','pro','book','plotui','explore','advanced','research','publication','sheets','layers','combined']])

 
 js+='\n'+read(src/'guide.js')+'\ngo(1);\n/*NATIVE_PAYLOAD*/\n/*DESKTOP_TEST*/\n'
 assert '</script>' not in js
 (base/'dist/StatFlow.html').write_text(s+js+'</script></html>',encoding='utf-8')
if __name__=='__main__':make()




