const $=id=>document.getElementById(id),esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;'),
fmt=x=>typeof x==='number'?Number.isFinite(x)?+x.toFixed(prefs.precision??4):'—':x,
pval=x=>!Number.isFinite(x)?'—':x<.001?'<0.001':x.toFixed(4),
table=(h,a)=>'<table><thead><tr>'+h.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+a.map(r=>'<tr>'+r.map(x=>'<td>'+esc(fmt(x))+'</td>').join('')+'</tr>').join('')+'</tbody></table>',
box=(t,s)=>'<section><h2>'+esc(t)+'</h2>'+s+'</section>',
note=(s,b=false)=>'<div class="notice '+(b?'bad':'')+'">'+esc(s)+'</div>',
cards=a=>'<div class="grid">'+a.map(([x,v])=>'<div class="card"><small>'+esc(x)+'</small><b>'+esc(fmt(v))+'</b></div>').join('')+'</div>',
bars=a=>{let m=Math.max(...a.map(r=>Math.abs(r[1])))||1;return a.map(([x,v])=>'<div class="bar"><span>'+esc(x)+'</span><div><i style="width:'+100*Math.abs(v)/m+'%"></i></div><b>'+esc(fmt(v))+'</b></div>').join('')},
number=x=>String(x).trim()!==''&&Number.isFinite(+x),unique=a=>[...new Set(a)]
const menus=['问卷概览','数据与筛查','频数与多选','描述统计','交叉与卡方','量表信度','KMO 与 Bartlett','相关分析','均值检验','单因素方差','线性回归','主成分分析','K-means 聚类','熵权 TOPSIS','性能实验室']
let H,D,name,isDemo,excluded,page,mode,nums,log
const active=()=>D.filter((r,i)=>!excluded.has(i)),flag=r=>isDemo&&((number(r[8])&&+r[8]<30)||(number(r[6])&&+r[6]<0))
function init(a,n,d){
 a=a.filter(r=>r.some(x=>x.trim()));check(a.length>1&&a.length<=50001&&a.length*a[0].length<=2000000,'需要表头及 1 至 50000 条记录，且不超过 200 万格')
 let h=a[0].map(x=>x.trim());check(h.every(Boolean)&&new Set(h).size===h.length&&h.length<=512,'表头不可为空或重复，最多 512 列')
 check(a.every(r=>r.length===h.length),'有记录列数与表头不一致')
 H=h;D=a.slice(1);name=n;isDemo=d;excluded=new Set();log=[]
 if(d){D.forEach((r,i)=>{if(r[0]==='0088')excluded.add(i)});log.push('模拟样例沿用 P4 人工复核，初始排除编号 0088。')}
 nums=H.map((_,j)=>j).filter(j=>D.some(r=>number(r[j]))&&D.every(r=>blankKind(r[j])!=='有效'||number(r[j])))
}
function demo(){init(structuredClone(sample),'大学生 AI 使用调查 · 模拟数据',true)}
function opts(j){return H.map((v,i)=>'<option value="'+i+'" '+(i===j?'selected':'')+'>'+esc(v)+'</option>').join('')}
function configure(m){
 let defaults=isDemo?[3,4,5]:sessionType==='extended'?(m===24||m===6?[12,13,14,15,16,17,18,19]:[12,13,14,15]):nums.filter(i=>!['标识','名义','日期','多选','文本'].includes(metadata[i]?.level)).slice(0,3),first=1
 if(sessionType==='import')first=Math.max(0,H.findIndex((h,j)=>!nums.includes(j)&&!/(编号|序号|时间|IP|来源|邮箱|电话|姓名|手机号|地址)/i.test(h)))
 if(sessionType==='import'&&teaCols()&&m===4)first=teaCols().att
 let target=m===23?(sessionType==='extended'?37:nums.find(j=>D.every(r=>!r[j].trim()||['0','1'].includes(r[j])))??defaults.at(-1)):defaults.at(-1)
 if(m===23)defaults=nums.filter(j=>j!==target&&metadata[j]?.level!=='标识').slice(0,3)
 if(m===23&&sessionType==='extended')defaults=[12,16,20,24,28,32]
 let sel=(id,label,j)=>'<label>'+label+'<select id="'+id+'">'+opts(j)+'</select></label>'
 let c=''
 if([2,4,9,10,23,27].includes(m))c+=sel('x',[10,23].includes(m)?'因变量':[9,27].includes(m)?'分组':'变量',[10,23].includes(m)?target:m===2&&isDemo?2:m===2&&sessionType==='extended'?6:first)
 if(m===2)c+='<label>多选分隔符<input id="sep" size="3" value="|"></label>'
 if([4,9,27].includes(m))c+=sel('y',m===4?'列变量':'数值',isDemo?5:m===4&&sessionType==='import'&&teaCols()?teaCols().pay:sessionType==='extended'?(m===4?37:36):nums.find(j=>j!==first)??1)
 if(m===7)c+='<select id="method"><option>Pearson</option><option>Spearman</option><option>Kendall τ-b</option></select>'
 if(m===8)c+='<select id="method"><option>单样本 t</option><option>配对 t</option><option>独立样本 Welch t</option></select>'+sel('x','数值 A',defaults[0])+sel('y','配对 B / 分组列',defaults[1])+'<label>假设均值<input id="mu" type="number" value="3"></label>'
 if(m===12)c+='<label>分群数<input id="k" type="number" min="2" max="10" value="3"></label>'
 if(m===24)c+='<label>因子数<input type="number" id="factors" value="'+(sessionType==='extended'?2:1)+'" min="1" max="12"></label>'
 if([3,5,6,7,10,11,12,13,23,24,26].includes(m)){
 c+='<div id="choices"><small>'+([10,23].includes(m)?'选择自变量':'选择数值列')+'　'+([5,6,24].includes(m)?'勾选「反」按上下限之和减原始值计分':m===13?'默认越大越好，勾选「低」表示越小越好':'')+'</small><br>'
 for(let j of nums.filter(i=>!['标识','名义','日期','多选','文本'].includes(metadata[i]?.level)))c+='<label><input type="checkbox" class="var" value="'+j+'" '+(defaults.includes(j)&&(![10,23].includes(m)||j!==target)?'checked':'')+'>'+esc(H[j])+'</label>'+([5,6,13,24].includes(m)?'<label><input type="checkbox" id="rev'+j+'" '+((isDemo&&j===4||sessionType==='extended'&&j>=12&&j<36&&j%4===2)&&m!==13?'checked':'')+'>'+(m===13?'低':'反')+'</label>　':'')
 c+='</div>';if([5,6,24].includes(m))c+='计分下限 <input id="lo" type="number" value="1"> 上限 <input id="hi" type="number" value="5"> '
 }
 if(m===14)c='<select id="mb">'+[10,100,200,500].map(v=>'<option '+(v===100?'selected':'')+'>'+v+' MB</option>').join('')+'</select>'
 if(m>=29)c=advancedConfig(m,defaults)
 if(m===2)c+='<small>自动识别多选符号。删除分隔符可按整格统计。</small>'
 $('config').innerHTML=c?'<section onchange="run()">'+c+' <button class="primary" onclick="run()">运行分析</button></section>':''
 if(m===2){let field=$('x');$('sep').value=delimiter(+field.value);field.onchange=()=>{$('sep').value=delimiter(+field.value)}}
 run();if(m===1)preview(false);window.scrollTo(0,0)
}
function run(){
 let R=isMethod(mode)?analysisRows():active();$('size').textContent=R.length+' / '+D.length+' 份 · '+H.length+' 列'+(filterState&&Object.keys(filterState.cols).length?' · 筛选中':'')
 $('subtitle').textContent=mode===1?'':mode===14?'CsvBench 03_v2 与 StatFlow P4 · 历史封存结果，不随当前问卷变化':name+'　/　纳入 '+R.length+' 份，排除 '+excluded.size+' 份　/　频数与交叉分析按题排除空白和跳答'
 try{projection=null;latestLink=null;$('out').innerHTML=analyze(mode,R)+(mode===14?threadResults():'');if(isMethod(mode))resultTools()}
 catch(e){$('out').innerHTML=note(e.message,true)}
}
function toggle(i){
 remember();if(excluded.has(i))excluded.delete(i);else excluded.add(i)
 filterState.base=[...excluded];filterState.cols={}
 change('数据行 '+(i+1)+(excluded.has(i)?' 排除。':' 恢复。'),false)
 updateBar();if(mode===1)preview(false)
}
function analyze(m,R){
 if(m>=29)return advancedResult(m,R)
 if(m===14){
 let mb=parseInt($('mb').value),a=bench.filter(r=>r[0].startsWith('plain_'+mb+'mb')).map(r=>[r[4],+r[9],+r[12],+r[13],+r[6]])
 return box(mb+' MB · 六引擎核心耗时中位数（ms）',bars(a)+table(['读取方案','核心 ms','总耗时 ms','峰值 MB（最大）','次数'],a))+note('基准任务测量 CSV 读取和简单统计。下表另测问卷首个可用结果，推荐路径包含推荐开销，不含导出和界面绘制。')+box('问卷端到端 · 5 次中位数（ms）',table(['分布','行数','默认 C','建议后 F','手选 B','最快','建议 / 最快'],product.map(r=>[r[1]==='main'?'主分布':'留出',r[2],r[3],r[4],r[5],r[7],r[10]+' 倍'])))+note('8 组输入中，估计性建议 F 均慢于默认 C 和手选 B。三条路径归一化结果一致。该结论限于本次环境与配置。')
 }
 if(m===1)return filterPanel()
 check(R.length,'没有纳入记录，请到数据与筛查恢复。')
 let x=+$('x')?.value,y=+$('y')?.value,method=$('method')?.selectedIndex
 if(m===0){
 if(sessionType==='import'&&teaCols())return routeSurvey(R)
 let j=isDemo||sessionType==='extended'?1:H.findIndex((h,i)=>!/(编号|序号|时间|IP|来源|邮箱|电话|姓名|手机号|地址)/i.test(h)&&unique(R.map(r=>r[i])).length<=30)
 return cards([['导入问卷',D.length],['纳入分析',R.length],['已排除',excluded.size],[isDemo?'待复核 · 仍纳入':'数值列',isDemo?R.filter(flag).length:nums.length]])+
 (isDemo?note('模拟数据仅用于演示。作答不足 30 秒或月付费金额为负会触发复核，标记本身不删除样本。'):'')+
 (sessionType==='import'?routeSurvey(R):'')+(j>=0?box('样本分布 · '+H[j]+'（人数，前 10 类）',bars(count(R.map(r=>r[j]||'空白')).slice(0,10))):'')+
 box('变量概览 · XLSX 读取所选工作表的存储值，日期可能显示序号',table(['变量','推断类型','非空','空白','不同非空值'],H.map((h,i)=>{let a=R.map(r=>r[i]).filter(v=>v.trim());return [h,nums.includes(i)?'数值 / 编码':'文本',a.length,R.length-a.length,unique(a).length]})))
 }
 if(m===2)return questionStats(R,x,$('sep').value)
 if(m===4||m===9||m===27){
 if(m!==4)check(!['名义','标识'].includes(metadata[y]?.level),'请使用定量或有序响应变量')
 check(x!==y,'请选不同变量');let a=R.filter(r=>blankKind(r[x])==='有效'&&blankKind(r[y])==='有效'),g=unique(a.map(r=>r[x])),h=unique(a.map(r=>r[y]))
 check(g.length>=2&&g.length<=50&&a.length>g.length,'分组需有 2 至 50 类，且样本量须大于组数。')
 let groups=g.map(v=>a.filter(r=>r[x]===v).map(r=>r[y]))
 if(m===4){
 check(h.length>=2&&h.length<=50,'列变量需要 2 至 50 类')
 let total=h.map(v=>a.filter(r=>r[y]===v).length),z=0,low=0,min=Infinity
 let cells=groups.map(b=>h.map((v,j)=>{let e=b.length*total[j]/a.length,o=b.filter(w=>w===v).length;z+=sq(o-e)/e;low+=+(e<5);min=Math.min(min,e);return o}))
 let df=(g.length-1)*(h.length-1)
 return note('仅计入两题均有效的 '+a.length+' 份，另有 '+(R.length-a.length)+' 份跳答或空白。Cramér’s V = '+fmt(Math.sqrt(z/(a.length*Math.min(g.length-1,h.length-1)))))+note(low?'稀疏表请先检查期望频数，暂不自动判断关联。':chi(z,df)<sig()?'在 '+(100-conf())+'% 水平下有证据支持两变量存在关联，不代表因果。':'在 '+(100-conf())+'% 水平下，未发现两变量具有关联的充分证据。')+cards([['有效样本',a.length],['Pearson χ²',z],['自由度',df],['渐近 p',pval(chi(z,df))]])+box(H[x]+' × '+H[y],table(['组别',...h,'合计'],[...cells.map((c,i)=>[g[i],...c,sum(c)]),['合计',...total,a.length]]))+box('组内占比 · 每行以该组作答人数为分母',table(['组别',...h,'人数'],cells.map((c,i)=>[g[i],...c.map(v=>pct(v,sum(c))),sum(c)])))+box('列百分比 · 每列以该列合计为分母',table(['组别',...h],cells.map((c,i)=>[g[i],...c.map((v,j)=>pct(v,total[j]))])))+
 box('调整标准化残差',table(['组别',...h],cells.map((c,i)=>{let row=sum(c),n=a.length;return [g[i],...c.map((v,j)=>{let e=row*total[j]/n;return (v-e)/Math.sqrt(e*(1-row/n)*(1-total[j]/n))})]})))+
 (df===1?box('Fisher 精确检验',table(['双侧精确 p'],[[pval(fisher22(cells))]])): '')+note('期望频数小于 5 的单元格 '+low+' / '+g.length*h.length+'，最小期望频数 '+fmt(min)+'。未作连续性校正。'+(low?'存在稀疏单元格，谨慎解释渐近 p 值。':''),!!low)
 }
 check(a.every(r=>number(r[y]))&&groups.every(b=>b.length>1),'请选择数值响应，且每组至少 2 份')
 groups=groups.map(b=>b.map(Number));if(m===27){let v=kw(groups);return cards([['H',v.z],['自由度',g.length-1],['渐近 p',pval(v.p)]])+box(H[y]+' 按 '+H[x]+' 分组',table(['组别','n','中位数','平均秩'],groups.map((a,i)=>[g[i],a.length,quant(a,.5),v.part[i]])))+dunn(groups,g,v)+note('Kruskal–Wallis 独立样本秩检验，已校正并列秩。分布形态不同时不能仅解释为中位数差异。')}
 let avg=mean(groups.flat()),df=g.length-1,d=a.length-g.length,f=sum(groups.map(b=>b.length*sq(mean(b)-avg)))/df/(sum(groups.map(b=>(b.length-1)*variance(b)))/d)
 check(Number.isFinite(f));return note(fp(f,df,d)<sig()?'在 '+(100-conf())+'% 水平下有组间均值差异的统计证据，结合校正后的两两比较定位差异。':'在 '+(100-conf())+'% 水平下，尚无充分证据认为各组均值不同。')+cards([['F',f],['自由度',df+' / '+d],['p',pval(fp(f,df,d))],['η²',f*df/(f*df+d)]])+box(H[y]+' 按 '+H[x]+' 分组',table(['组别','n','均值','标准差'],groups.map((b,i)=>[g[i],b.length,mean(b),sd(b)])))+note('经典单因素方差分析假设独立、组内近似正态和方差齐性。总体检验不识别具体差异组。')+unequal(groups,g)+pairwise(groups,g)
 }
 if(m===8){
 if(method)check(x!==y,'请选择两个不同变量');check(!['名义','标识'].includes(metadata[x]?.level)&&(method!==1||!['名义','标识'].includes(metadata[y]?.level)),'均值检验需要有序或定量数据')
 let a=R.filter(r=>blankKind(r[x])==='有效'&&(!method||blankKind(r[y])==='有效'))
 check(a.every(r=>number(r[x])&&(method!==1||number(r[y])))&&a.length>1,'请检查数值列及有效样本')
 let A=a.map(r=>+r[x]),diff,df,se,desc=H[x]
 if(method===2){
 let g=unique(a.map(r=>r[y]));check(g.length===2,'分组变量必须恰好两个取值')
 let [b,c]=g.map(v=>a.filter(r=>r[y]===v).map(r=>+r[x]));check(b.length>1&&c.length>1)
 let u=variance(b)/b.length,v=variance(c)/c.length;diff=mean(b)-mean(c);df=sq(u+v)/(sq(u)/(b.length-1)+sq(v)/(c.length-1));se=Math.sqrt(u+v);desc+=' · '+g[0]+' − '+g[1]+'（n = '+b.length+' / '+c.length+'）'
 }else{
 let mu=+$('mu').value;if(method)A=a.map(r=>+r[x]-Number(r[y]));else check(number($('mu').value),'请输入假设均值')
 diff=mean(A)-(method?0:mu);df=A.length-1;se=sd(A)/Math.sqrt(A.length);desc+=' − '+(method?H[y]:mu)
 }
 check(se>0);return note(tp(diff/se,df)<sig()?'双侧检验在 '+(100-conf())+'% 水平下显著。请同时查看均值差的方向与大小。':'在 '+(100-conf())+'% 水平下未发现均值差异的充分证据，不能据此断言相等。')+box($('method').value+' · '+desc,table(['n','均值差','标准误','t','df','双侧 p','差值 '+conf()+'% 下限','差值 '+conf()+'% 上限'],[[a.length,diff,se,diff/se,df,pval(tp(diff/se,df)),...ci95(diff,se,df)]]))+tEffect(method,a,x,y,A,diff)+note('仅保留所需变量完整的记录。配对检验按同一行相减，独立样本使用 Welch 校正。')
}
let J=[...document.querySelectorAll('.var:checked')].map(e=>+e.value)
check(J.length>0&&J.length<=30,'请选择 1 至 30 个数值列')
if(m===26)return box('Jarque–Bera 正态性检验 · 渐近 p',table(['变量','n','偏度','超额峰度','JB','p'],J.map(j=>[H[j],...normCheck(R.map(r=>r[j]).filter(number).map(Number))])))+note('小样本或离散量表请谨慎解释。未拒绝正态性假设并非证明数据服从正态分布。')
 if(m===3)return box('按列排除空白 · 样本标准差',table(['变量','有效 n','缺失或跳答','均值','标准差','最小','中位数','最大','Q1','Q3','均值标准误','均值 '+conf()+'% 下限','均值 '+conf()+'% 上限','偏度','超额峰度'],J.map(j=>{
 let a=R.map(r=>r[j]).filter(number).map(Number).sort((a,b)=>a-b),n=a.length
 return [H[j],n,R.length-n,mean(a),sd(a),a[0]??'—',mean([a[Math.floor(n/2)],a[Math.ceil(n/2)-1]]),a.at(-1)??'—',quant(a,.25),quant(a,.75),sd(a)/Math.sqrt(n),...ci95(mean(a),sd(a)/Math.sqrt(n),n-1),...shape(a)]})))
if([10,23].includes(m)){check(metadata[x]?.level!=='标识'&&(m===23||metadata[x]?.level!=='名义'),'请核对因变量的测量尺度');check(nums.includes(x)&&!J.includes(x),'因变量须为数值，且不能同时作为自变量');J.unshift(x)}
let rev=J.map(j=>$('rev'+j)?.checked),labels=J.map((j,i)=>H[j]+(rev[i]?(m===13?'（低优）':'（反）'):'')),k=J.length
let rows=R.map((r,i)=>[r,i+1]).filter(([r])=>J.every(j=>number(r[j])))
let X=rows.map(([r])=>J.map((j,i)=>{
 let z=Number(r[j]);if(rev[i]&&m!==13){let l=+$('lo').value,h=+$('hi').value;check(h>l&&z>=l&&z<=h,'反向题存在越界值或上下限无效');return l+h-z}return z}))
let n=X.length;check(n>=3&&k>=2,'至少选两列并保留 3 条完整记录')
let A=tr(X),info=note('完整样本 '+n+' 份，剔除缺失 '+(R.length-n)+' 份。'+labels.join('、')+([5,6,24].includes(m)&&rev.some(Boolean)?'。反向计分为 '+(+$('lo').value + +$('hi').value)+' 减原值。':''))
check(A.every(a=>sd(a)>0),'存在常数列，请取消选择')
if(m===23||m===24)return modelResult(m,X,labels,info,rows)
if(m===5){
 let v=alpha(A);check(Number.isFinite(v))
 let same=isDemo&&JSON.stringify([H,...D])===JSON.stringify(sample)&&excluded.size===1&&D.find((_,i)=>excluded.has(i))[0]==='0088'&&J.join()==='3,4,5'&&rev.join()==='false,true,false'&&+$('lo').value+ +$('hi').value===6
 return cards([['有效样本',n],['题项数',k],['Cronbach’s α',v],['标准化 α',alpha(A.map(row=>{let m=mean(row),s=sd(row);return row.map(v=>(v-m)/s)}))]])+info+
 box('题项诊断',table(['题项','均值','标准差','CITC','删除后 α'],A.map((a,i)=>{let b=A.filter((_,j)=>i!==j);return [labels[i],mean(a),sd(a),corr(a,tr(b).map(sum)),k>2?alpha(b):'—']})))+
 note('α 衡量内部一致性，不直接证明量表效度。CITC 为题项与其余题项总分的相关。'+(v<0?' α 为负，请核对反向题和题项维度。':''))+
 (same?note('C++ 封存对照 · P4 默认 C 路径 α = '+reference.alpha.toFixed(9)+'，n = '+reference.n_used+'。'+(Math.abs(v-reference.alpha)<1e-9&&n===reference.n_used?'本次浏览器复算一致。':'核对未通过。'),Math.abs(v-reference.alpha)>=1e-9||n!==reference.n_used):'')
}
if(m===7){
 let B=method===1?A.map(rank):A,probs=B.map(()=>[]),C=B.map(()=>[])
 check(method!==2||k<=12,'Kendall 相关每次最多选择 12 列')
 for(let i=0;i<k;i++)for(let j=0;j<=i;j++){
 let [v,p]=i===j?[1,0]:method===2?tauTest(B[i],B[j]):[corr(B[i],B[j])]
 C[i][j]=C[j][i]=v;probs[i][j]=probs[j][i]=p
 }
 latestLink={m:7,name:$('method').value+' 相关',matrix:C,metric:method,rev:study.rev,ids:J.slice()}
 return info+box($('method').value+' 相关矩阵',table(['变量',...labels],C.map((r,i)=>[labels[i],...r])))+corrPairs(C,labels,n,method,probs)
}
let avg=A.map(mean),s=A.map(sd),Z=A.map((a,j)=>a.map(x=>(x-avg[j])/s[j])),C=Z.map(a=>Z.map(b=>dot(a,b)/(n-1)))
if(m===6){
 check(n>k);let {M,det}=inverse(C);check(det>0)
 let u=0,v=0;for(let i=0;i<k;i++)for(let j=0;j<i;j++){u+=sq(C[i][j]);v+=sq(M[i][j])/(M[i][i]*M[j][j])}
 let z=-(n-1-(2*k+5)/6)*Math.log(det),df=k*(k-1)/2
 return info+cards([['KMO',u/(u+v)],['Bartlett χ²',z],['df',df],['p',pval(chi(z,df))]])+note('检验变量间是否存在适合因子分析的相关结构。结果不能单独证明效度。')
}
if(m===10){
 check(n>k);let B=Z.slice(1),M=inverse(C.slice(1).map(r=>r.slice(1))).M,coef=M.map(r=>dot(r,C[0].slice(1))),b=coef.map((v,i)=>v*s[0]/s[i+1]),a=avg[0]-dot(b,avg.slice(1))
 let rss=sum(X.map(r=>sq(r[0]-a-dot(b,r.slice(1))))),df=n-k,r2=1-rss/((n-1)*sq(s[0])),err=rss/df
 check(err>1e-24,'完全拟合，无法估计常规标准误')
 let w=avg.slice(1).map((x,i)=>x/s[i+1]),se=[Math.sqrt(err*(1/n+dot(w,M.map(r=>dot(r,w)))/(n-1))),...M.map((r,i)=>Math.sqrt(err*r[i]/(n-1))/s[i+1])]
 return info+cards([['R²',r2],['调整 R²',1-(1-r2)*(n-1)/df],['残差自由度',df]])+box('OLS · 因变量 '+H[x],table(['自变量','B','标准误','t','双侧 p','VIF','标准化 β','B '+conf()+'% 下限','B '+conf()+'% 上限'],[a,...b].map((v,i)=>[i?labels[i]:'常数',v,se[i],v/se[i],pval(tp(v/se[i],df)),i?M[i-1][i-1]:'—',i?coef[i-1]:'—',...ci95(v,se[i],df)])))+olsDetails(X,rows,B,M,a,b,rss,(n-1)*sq(s[0]))+note('使用常规同方差标准误，解释前需检查线性关系、误差独立性及残差分布。')
}
if(m===11){
 let E=eigen(C),cum=0,q=E.map(([v],i)=>['PC'+(i+1),v,v*100/k,cum+=v*100/k])
 return info+recordScores(rows,E.map(([l,v],i)=>['PC'+(i+1)+' 得分',tr(Z).map(row=>dot(v,row))]))+box('标准化主成分 · 方差贡献',bars(q)+table(['成分','特征值','贡献 %','累计 %'],q))+box('成分载荷 · 未旋转',table(['变量',...q.map(r=>r[0])],labels.map((v,i)=>[v,...E.map(([l,r])=>r[i]*Math.sqrt(Math.max(0,l)))])))
}
if(m===12){
 let K=+$('k').value;check(Number.isInteger(K)&&K>=2&&K<=10&&n>K,'分群数需为 2 至 10 且小于样本数')
 let P=tr(Z),centers=[P[0]],dist=(a,b)=>sum(a.map((v,j)=>sq(v-b[j]))),idx=[],done=false
 while(centers.length<K){let d=P.map(a=>Math.min(...centers.map(b=>dist(a,b)))),v=Math.max(...d);check(v>0,'不同样本点不足');centers.push(P[d.indexOf(v)])}
 let groups
 for(let t=0;t<100;t++){
 let next=P.map(a=>{let d=centers.map(b=>dist(a,b));return d.indexOf(Math.min(...d))})
 if(next.every((v,i)=>v===idx[i])){done=true;break}
 idx=next;groups=centers.map((_,j)=>X.filter((r,i)=>idx[i]===j));check(groups.every(g=>g.length),'出现空簇，请调整分群数')
 centers=groups.map(g=>tr(g).map(mean).map((v,i)=>(v-avg[i])/s[i]))
 }
 check(done,'100 次迭代未收敛')
 let [sc,ns]=sil(P,idx,K);return info+cards([['平均轮廓系数'+(ns<n?'（抽样）':''),sc],['评价行数',ns]])+recordScores(rows,[['聚类分组',idx.map(v=>v+1),'名义']])+box('分群人数及原始均值',bars(groups.map((g,i)=>['群体 '+(i+1),g.length]))+table(['群体','人数',...labels],groups.map((g,i)=>[i+1,g.length,...tr(g).map(mean)])))+note('按标准分数计算欧氏距离，首行加最远点初始化，分群依赖样本及初始化。')
}
let L=A.map((a,i)=>{let l=Math.min(...a),h=Math.max(...a);return a.map(v=>(rev[i]?h-v:v-l)/(h-l))})
let weights=L.map(a=>{let t=sum(a);return 1+sum(a.map(x=>x?x/t*Math.log(x/t):0))/Math.log(n)}),total=sum(weights);weights=weights.map(v=>v/total)
let score=tr(L).map((r,i)=>{let d=Math.sqrt(sum(r.map((v,j)=>sq(v*weights[j])))),b=Math.sqrt(sum(r.map((v,j)=>sq((1-v)*weights[j]))));return [rows[i][1],d/(b+d)]}).sort((a,b)=>b[1]-a[1])
return info+box('极差标准化 · 熵权',bars(labels.map((h,i)=>[h,weights[i]])))+box('TOPSIS 相对接近度 · 前 20 个方案',table(['纳入序号','接近度'],score.slice(0,20)))+note('每行视为一个评价方案，序号从筛选后第一行起算。仅适用于可比较的评价对象。')


}
async function compareNative(el){
 let target=$('compare')
 try{
 let a=JSON.parse(await el.files[0].text()),r=a.results,v=r.reliability_alpha
 check(a.ok&&a.operation==='analyze'&&a.input.file_sha256==='552e45d92bd47a3dcd80e8f49f99e00bb2220d185f56bc5a0a6e9e56546a19ca'&&r.sample_flow.excluded_ids.join()==='0088'&&v.item_column_ids.join()==='col04,col05,col06'&&v.reverse_item_column_ids.join()==='col05','请选 Native 中本次演示生成的 analysis.json')
 let A=tr(active().map(r=>[+r[3],6-r[4],+r[5]])),diff=Math.abs(alpha(A)-v.alpha)
 check(Number.isFinite(v.alpha)&&v.n_used===A[0].length&&diff<1e-9,'样本量或 α 未通过核对')
 target.innerHTML=note('本机结果核对通过 · '+a.producer.name+' '+a.producer.version+'，有效 n = '+v.n_used+'，α = '+v.alpha.toFixed(9)+'，绝对差 '+diff.toExponential(2)+'。仅核对本项。')
 }catch(e){target.innerHTML=note(e.message,true)}
}
function count(a){let map=new Map();for(let v of a)map.set(v,(map.get(v)||0)+1);return [...map].sort((a,b)=>b[1]-a[1])}

function ci95(x,se,df){
 if(!(df>0&&Number.isFinite(se)))return ['—','—']
 let l=0,u=128
 for(let i=0;i<50;i++){let mid=(l+u)/2;if(tp(mid,df)>sig())l=mid;else u=mid}
 return [x-u*se,x+u*se]
}
