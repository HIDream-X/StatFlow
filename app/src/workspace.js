const desktop=!!window.chrome?.webview
const titles=[...menus,'工作空间','读取实验室','变量视图','量表与维度','方法助手','图表工作室','项目记录','项目历程','二元 Logistic 回归','探索性因子分析','报告中心','分布与正态性','Kruskal–Wallis 检验','读取原理','分组描述统计','Mann–Whitney U 检验','Wilcoxon 符号秩检验','中介效应分析','调节效应分析','分层线性回归','IPA 四象限分析']
const groups=[['首页',15,22],['性能实验室',16,14,28],['数据工作台',0,1,17,18],['统计分析',19,2,3,4,5,6,24,7,26,8,9,27,10,23,11,12,13,29,30,31,32,33,34,35],['图表与报告',20,25],['项目管理',21]]
const engineNames=['原生流式','同步解析','并行解析','Python csv','pandas 全量','pandas 分块']
let applied=null,historyLog=[],undoList=[],redoList=[],metadata=[],reports=[],settings={},original=[],sessionType='',revNo=0,trial=[],busy=false,stopLab=false,toastTimer
function tell(s){$('toast').textContent=s;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').textContent='',4200)}
window.addEventListener('unhandledrejection',e=>tell(e.reason.message||String(e.reason)))
function safe(fn){try{return fn()}catch(e){if($('modal')?.open)$('problem').textContent=e.message;else tell(e.message)}}
function action(label,click,main=false){return '<button class="'+(main?'primary':'')+'" onclick="'+click+'">'+esc(label)+'</button>'}
function item(tag,title,sub,click,label='进入'){return '<div class="item"><span class="tag green">'+tag+'</span><div><b>'+esc(title)+'</b><small>'+esc(sub)+'</small></div>'+action(label,click)+'</div>'}
function isMethod(m){return (m>=2&&m<=13)||[23,24,26,27].includes(m)||(m>=29&&m<=35)}
function guide(){return box('你想研究什么？',[
 [2,'哪些工具最常用？','单选或多选，区分个案百分比和响应百分比。'],[3,'平均每月付费多少？','勾选数值列，检查跳答和缺失值。'],[4,'年级和是否付费有关吗？','两个分类变量。留意小期望频数。'],[5,'同一维度的题项是否一致？','勾选同一维度的题项，确认反向题上下限。'],[6,'数据适合提取公共因子吗？','KMO 和 Bartlett 是适用性检查，不能直接证明效度。'],[24,'量表可能包含哪些潜在维度？','选择至少三个非恒定量表题，检查共同度与载荷。'],[8,'两组均值有差异吗？','独立两组用 Welch，同一批人的前后测用配对 t。'],[9,'多个年级的得分是否存在差异？','确认独立性，检查分布、方差齐性和事后比较。'],[27,'有序评分在不同组是否有差异？','Kruskal–Wallis 秩和检验，适合独立样本。'],[7,'两个维度是否一起变化？','连续线性关系用 Pearson，秩次关系用 Spearman。'],[10,'哪些因素能解释连续得分？','OLS 回归。避免把编号当作连续变量，分类变量需先编码。'],[23,'哪些因素与是否付费有关？','因变量只能是 0 / 1，报告优势比而非概率比。'],[12,'能否找到特征相近的消费者？','选择多个量化特征，聚类标签只作探索。']
 ].map(([i,t,d])=>item('→',t,d,'go('+i+')',titles[i])).join(''))}
function reindex(){
 let cleaned=cleanRows();nums=H.map((_,j)=>j).filter(j=>cleaned.some(r=>number(r[j]))&&cleaned.every(r=>blankKind(r[j])!=='有效'||number(r[j])))
}
function snapshot(){return {study,currentVersion,isDemo,sessionType,filters:fsave(),H,D,excluded:[...excluded],metadata,log,applied,settings,revision:revNo}}
function remember(){undoList.push(structuredClone(snapshot()));while(undoList.length>Math.min(10,Math.max(1,Math.floor(1200000/H.length/D.length))))undoList.shift();redoList=[]}
function trace(s){historyLog.push([new Date().toLocaleString(),s]);updateBar();}
function change(s,clear=true){ensureKeys();study.rev=uid();markModified();log.push(s);revNo=Math.max(revNo,...reports.map(r=>Number.isInteger(r.revision)?r.revision:0))+1;if(clear)applied=null;settings={};if(clear)chartState=null;reindex();trace(s)}
function rollback(a,b){
 chartState=null;
 if(!a.length)return tell('没有更多步骤')
 b.push(structuredClone(snapshot()));let p=a.pop()
 isDemo=p.isDemo;sessionType=p.sessionType;H=p.H;D=p.D;excluded=new Set(p.excluded);metadata=p.metadata;log=p.log;applied=p.applied;settings=p.settings;revNo=p.revision
 fromStudy(p);currentVersion=p.currentVersion;markModified();fload(p.filters);reindex();trial=[];trace(a===undoList?'撤销上一步':'恢复上一步');go(mode)
}
function newSession(kind){
 filterState=emptyFilter()
 original=structuredClone([H,...D]);sessionType=kind;settings={};trial=[];applied=null;undoList=[];redoList=[];reports=[];historyLog=[];revNo=0
 metadata=H.map((h,i)=>({label:h,level:nums.includes(i)?'连续':'名义',values:''}))
 metadata.forEach((v,j)=>{if(/编号|序号|^id$|^来自IP$|^总分$/i.test(H[j]))v.level='标识';if(/年级|频率|依赖程度|意愿|^Q/.test(H[j]))v.level='有序'})
 freshStudy();projectStart();trace('打开 '+name+' · '+D.length+' 条记录')
}
function swap(n){
 if(!leave())return
 if(n){init(structuredClone(extended),'AI 付费意愿 · 38 题模拟数据',false);newSession('extended')}
 else{init(structuredClone(sample),'大学生 AI 使用调查 · 模拟数据',true);newSession('sample')}
 go(1)
}
function varsView(){
 return box('变量字典 · 设置变量类型与编码含义','<p>标签供项目成员阅读，原列名用于计算。标识列默认不作为连续变量推荐。</p>'+'<small>修改后自动应用到当前项目</small>'+
 '<table><tr><th>原列</th><th>标签</th><th>测量尺度</th><th>值标签</th><th>缺失码</th><th>空白数</th></tr>'+metadata.map((v,i)=>'<tr><td>'+esc(H[i])+'</td><td><input id="label'+i+'" value="'+attr(v.label)+'"></td><td><select id="level'+i+'">'+['标识','名义','有序','连续','日期','多选','文本'].map(l=>'<option '+'value="'+l+'" '+(v.level===l?'selected':'')+'>'+(typeName[l]||l)+'</option>').join('')+'</select></td><td><input placeholder="1=是，0=否" id="values'+i+'" value="'+attr(v.values)+'"></td><td><input id="missing'+i+'" placeholder="例 99,999" value="'+attr(v.missing||'')+'"></td><td>'+D.filter(r=>!r[i].trim()).length+'</td></tr>').join('')+'</table>')
}
const attr=v=>esc(v).replaceAll('"','&quot;')
function metaDirty(){return metadata.some((v,i)=>$('label'+i)&&($('label'+i).value!==v.label||$('level'+i).value!==v.level||$('values'+i).value!==v.values||$('missing'+i).value!==(v.missing||'')))}
function storeMeta(){remember();metadata=metadata.map((v,i)=>({...v,label:$('label'+i).value||H[i],level:$('level'+i).value,values:$('values'+i).value,missing:$('missing'+i).value}));change('更新变量字典',false);tell('字典已更新')}
function editCell(el,i,j){let v=el.innerText;if(v===D[i][j])return;remember();D[i][j]=v;change('编辑数据行 '+(i+1)+' · '+H[j]);trial=[];tell('已保存，可撤销。已有派生列请按需重新生成。');return true}
function scaleView(){
 return scaleLibrary()+box('计算量表维度','<p>选择同一量表的题项。反向题按上下限之和减原值，有任何缺失的记录不生成得分。</p><div class="row"><input placeholder="维度名称" id="scaleName" value="新维度"><select id="aggregate"><option>均值</option><option>合计</option></select>范围<input type="number" id="low" value="1">至<input type="number" id="high" value="5"></div><div class="board">'+nums.map(j=>'<div class="row"><label style="min-width:220px"><input type="checkbox" class="scale" value="'+j+'">'+esc(H[j])+'</label><label><input type="checkbox" id="reverse'+j+'">反向</label></div>').join('')+'</div>'+action('保存量表','safe(registerScale)')+action('生成得分列','safe(scoreScale)',true)+action('用所选题项检验信度','safe(scaleAlpha)'))+
 (sessionType==='extended'?box('样例预设 · 第三题为反向题',dims.map((d,i)=>action(d,'preset('+i+')')).join('')):'')+
 box('单列变换','<select id="transform">'+opts(nums[0])+'</select> <select id="op"><option>Z 标准化</option><option>极差归一化</option><option>均值填补空白</option><option>分类转 0 / 1</option></select> <input id="yes" placeholder="编码为 1 的取值">'+action('生成新列','safe(transformColumn)')+'<p>保留原列。变换参数只用已纳入样本计算。</p>')
}
function preset(i){$('scaleName').value=dims[i];document.querySelectorAll('.scale').forEach(el=>{let j=+el.value;el.checked=j>=12+i*4&&j<16+i*4;$('reverse'+j).checked=j===14+i*4});window.scrollTo(0,0)}
function scaleFields(){let a=[...document.querySelectorAll('.scale:checked')].map(el=>+el.value);check(a.length>=2,'请至少选择两项');return a}
function scaleAlpha(){let a=scaleFields(),r=a.filter(j=>$('reverse'+j).checked),l=$('low').value,h=$('high').value;go(5);document.querySelectorAll('.var').forEach(el=>{el.checked=a.includes(+el.value);$('rev'+el.value).checked=r.includes(+el.value)});$('lo').value=l;$('hi').value=h;run()}
function appendCol(title,values,description){
 check((D.length+1)*(H.length+1)<=2000000&&H.length<512&&!H.includes(title)&&title.trim(),'列名重复、为空或列数超限')
 remember();H.push(title);D.forEach((r,i)=>r.push(String(values[i])));metadata.push({level:'连续',label:title,values:description});change('新增 '+title+' · '+description);trial=[];go(17)
}
function transformColumn(){
 let j=+$('transform').value,k=$('op').selectedIndex,v=analysisRows().map(r=>r[j]).filter(number).map(Number),yes=$('yes').value
 if(k!==3)check(nums.includes(j)&&v.length>1&&sd(v)>0,'需要非常数数值列')
 else check(yes&&D.some(r=>r[j]===yes),'请输入列中已有类别')
 let a=mean(v),s=sd(v),lo=Math.min(...v),hi=Math.max(...v)
 appendCol(H[j]+'_'+$('op').value,cleanRows().map((r,i)=>{if(excluded.has(i))return '';let x=r[j];return blankKind(x)!=='有效'?(k===2&&blankKind(x)==='空白'?a:''):k===3?+(x===yes):k===2?x:k===0?(x-a)/s:(x-lo)/(hi-lo)}),$('op').value+(k===3?' 1='+yes:'，基于已纳入样本'))
}
