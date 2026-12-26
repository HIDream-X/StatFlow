function go(m){
 if(busy)return
 closeTabs()
 if(mode===17&&loaded&&m!==17&&metaDirty())storeMeta()
 pick=null;dragging=false;dragSeed=null;projection=null
 if(!loaded)m=1
 if(loaded&&mode!==m&&isMethod(mode))recordSettings()
 mode=m;page=0
 let stats=isMethod(m)||m===19,chart=m===20
 $('layout').className=stats?'stats':chart?'graph':'data'
 $('top').innerHTML=['数据工作台','统计分析','科研绘图'].map((v,i)=>'<button class="'+(i===(stats?1:chart?2:0)?'on':'')+'" onclick="'+(loaded?'go('+[1,19,20][i]+')':i?'tell(\'请先导入数据或使用示例\')':'go(1)')+'">'+v+'</button>').join('')
 $('commands').innerHTML=commands()
 for(let id of ['nav','records','fields','stylePanel','out','config','actions','subtitle','title'])$(id).innerHTML=''
 $('out').onchange=null;$('records').hidden=false;$('nav').className='';updateBar()
 if(!loaded){$('out').innerHTML=startPage();return}
 $('title').textContent=m===19?'选择分析方法':m===20?'科研绘图':m===1?'数据工作台':titles[m]
 $('nav').innerHTML=stats?methodMenu(m):chart?'':dataTools()
 if(stats||chart)$('fields').innerHTML=fieldPanel()
 if(stats)renderRecords()
 if(chart){drawStudio();return}
 if(m===19){$('out').innerHTML=guide();return}
 if([1,17,18].includes(m))$('actions').innerHTML=action('撤销','rollback(undoList,redoList)')+action('重做','rollback(redoList,undoList)')
 if(m===17||m===18){$('out').innerHTML=m===17?varsView():scaleView()
 if(m===17)$('out').onchange=()=>{if(mode===17&&metaDirty())storeMeta()}
 return}
 if(stats){
 $('actions').innerHTML=([2,3,4,7,9,10,11,23,26,27,29,30,31,35].includes(m)?action('绘图','safe(plotAnalysis)'):'')+action('记录栏',"$('records').hidden=!$('records').hidden")+action('保存结果','safe(pin)',true)+action('导出','safe(exportCurrent)')
 $('config').ondragover=e=>e.preventDefault()
 $('config').ondrop=e=>{e.preventDefault();let v=e.dataTransfer.getData('sf');if(v!=='')safe(()=>addField(+v,e.target.id))}
 }
 configure(m)
 if(stats&&settings[m]){restoreSettings(settings[m]);run()}
 updateBar()
}
function dataTools(){
 const pair=a=>'<div class="pair">'+a.map(([s,f])=>action(s,f)).join('')+'</div>'
 const tool=t=>'go(1);gridTool(\''+t+'\')',more=t=>'go(1);special(\''+t+'\')'
 return action('☰　数据处理',"$('nav').classList.toggle('compact')")+
 '<h3>数据管理</h3>'+pair([['工作表','sheetTools()'],['操作历史','historyView()'],['变量视图','go(17)'],['问卷概览','go(0)'],['生成变量',tool('计算')],['重新编码',tool('编码')],['分组编码',more('分组编码')],['版本管理','showVersions()']])+
 '<h3>数据清洗</h3>'+pair([['缺失分析','go(1);missingDialog()'],['缺失填补',tool('填补')],['变量管理','go(1);variableTools()'],['异常值',more('异常值')],['重复检查',more('重复检查')],['规则标记',tool('复核')]])+
 '<h3>问卷处理</h3>'+pair([['多选拆分',more('多选拆分')],['量表编码','safe(scoreAll)'],['反向计分',more('反向计分')],['量表管理','go(18)'],['样本复核','quality()'],['虚拟变量',more('虚拟变量')]])+
 '<h3>数据变换</h3>'+pair(['标准化','归一化','中心化','对数','平方根','缩尾'].map(t=>[t,more(t)]))
}
function fieldPanel(){
 return '<h2>选择变量</h2><input type="search" placeholder="搜索变量" oninput="filterFields(this.value)"><div id="varList">'+fieldsHTML('')+'</div>'
}
function fieldsHTML(s){
 return H.map((h,j)=>{let v=metadata[j],label=v.label||h
 return (label+h).toLowerCase().includes(s.toLowerCase())?'<button class="field" title="'+attr(h+' · 单击添加或拖放')+'" draggable="true" ondragstart="event.dataTransfer.setData(\'sf\',\''+j+'\')" onclick="safe(()=>addField('+j+'))"><small class="'+(v.level==='连续'?'num':'')+'">'+esc(typeName[v.level]||v.level)+'</small>'+esc(label)+'</button>':''}).join('')
}
function filterFields(s){$('varList').innerHTML=fieldsHTML(s)}
function addField(j,target){
 if(mode===20)return addPlotField(j,target)
 check(isMethod(mode),'请先选择分析方法')
 let el=[...document.querySelectorAll('.var')].find(e=>+e.value===j)
 if(el&&target!=='x'&&target!=='y'){el.checked=!el.checked;run();return}
 let slot=$(target==='z'?'z':target==='y'?'y':'x')
 if(!target&&$('y')&&$('x')?.dataset.assigned)slot=$('z')&&$('y').dataset.assigned?$('z'):$('y')
 check(slot&&(![10,23].includes(mode)||target==='x'||!el),'请检查所选变量的测量尺度')
 slot.value=j;slot.dataset.assigned='1';if(slot===($('z')||$('y'))){delete $('x').dataset.assigned;delete $('y').dataset.assigned}
 if(mode===2)$('sep').value=delimiter(j)
 run()
}
function renderRecords(){
 $('records').innerHTML='<h2>分析记录</h2>'+(!reports.length?'<small>运行后点击「保存结果」可保留本次快照。</small>':reports.map((v,i)=>'<button title="'+attr(v.title)+'" onclick="viewResult('+i+')">'+esc(v.title)+'</button>').reverse().join(''))
}
function capture(){
 check($('out').querySelector('table')||$('out').querySelector('.card'),'请先生成有效的分析结果')
 recordSettings()
 return {title:titles[mode],schema:metadata.map(m=>[m.key,m.level]),rev:study.rev,m:mode,confidence:conf(),source:name,settings:settings[mode],notes:[...$('out').querySelectorAll('.notice,.card,h2,.resultDetail>summary')].map(e=>e.textContent),tables:[...$('out').querySelectorAll('table')].map(t=>[...t.rows].map(r=>[...r.cells].map(e=>e.textContent))),n:active().length,revision:revNo,stamp:new Date().toLocaleString(),excluded:[...excluded].map(i=>i+1),columns:[...H]}
}
function pin(){let result=capture();reports.push(result);touch();trace('保存结果 '+result.title);renderRecords();tell('已保存至分析记录')}
let shownResult
function exportCurrent(){showResult(capture(),-1)}
function viewResult(i){showResult(reports[i],i)}
function showResult(r,i){
 shownResult=r
 modal(r.title,'<p>'+esc(r.stamp)+' · 纳入 '+r.n+' 份 · 修订 '+r.revision+(r.confidence?' · 置信水平 '+r.confidence+'%':'')+((r.rev?r.rev===study.rev:r.revision===revNo)?'':' · 与当前版本不同')+'</p><div class="row">'+action('Word','saveBlob(wordFile(name,[shownResult]),\'StatFlow.docx\')',true)+action('Excel','resultExcel()')+action('复制表格','copyResult()')+
 (i>=0?action('重命名','renameResult('+i+')')+action('重算','safe(()=>rerun('+i+'))')+action('删除','if(confirm(\'移除记录？\')){reports.splice('+i+',1);touch();renderRecords();dismiss()}'):action('打印 / PDF','dismiss();printFull()'))+'</div><section id="resultTables">'+r.tables.map(t=>table(t[0],t.slice(1))).join('<br>')+'</section>'+r.notes.map(s=>'<p>'+esc(s)+'</p>').join(''))
}
function renameResult(i){let s=prompt('结果名称',reports[i].title);if(s?.trim()){reports[i].title=s.trim();touch();renderRecords();viewResult(i)}}
function rerun(i){let r=reports[i];check(!r.schema||JSON.stringify(r.schema)===JSON.stringify(metadata.map(m=>[m.key,m.level])),'变量或测量尺度已变更，请重新选择分析列');check(!r.columns||r.columns.every((h,j)=>H[j]===h),'原变量已移动，请重新选择');dismiss();settings[r.m]=r.settings;go(r.m);if(r.confidence&&r.confidence!==conf())tell('按当前置信水平 '+conf()+'% 重新计算')}
function resultExcel(){let a=[[shownResult.title],...shownResult.tables.flatMap(t=>[...t,[]]),...shownResult.notes.map(n=>[n])];saveBlob(workbook(a,[]),'统计结果.xlsx')}
async function copyResult(){
 let el=$('resultTables')
 try{await navigator.clipboard.write([new ClipboardItem({'text/html':new Blob([el.innerHTML.replaceAll('<table>','<table style="border-collapse:collapse;border-block:1.5pt solid black">').replaceAll('<th>','<th style="border-bottom:1pt solid black">')],{type:'text/html'}),'text/plain':new Blob([el.innerText],{type:'text/plain'})})]);$('problem').textContent='已复制'}catch{$('problem').textContent='剪贴板不可用，请选择表格后按 Ctrl+C'}
}
function labelCell(j,v){
 if(!labelMode)return v
 let a=metadata[j]?.values||''
 if(!a.includes('='))return v
 let m=a.split(/[，,；;]/).map(s=>s.split('=')).find(pair=>pair.length===2&&pair[0].trim()===v)
 return m?m[1].trim():v
}
function colLetter(j){let s='';for(++j;j;j=Math.floor((j-1)/26))s=String.fromCharCode(65+(j-1)%26)+s;return s}
function special(t){
 let hint={'多选拆分':'按分隔符生成 0/1 列。空白和跳答留空。','虚拟变量':'每个类别生成一列。回归时需留出参照组。','异常值':'按 1.5 倍四分位距标记，保留原始记录。','重复检查':'同一列的重复值全部标记，跳答和空白除外。','分组编码':'输入递增分界点，例如 18,25,35。右端点计入前组。','缩尾':'低于 P1 和高于 P99 的值分别替换为对应分位数。','反向计分':'填写量表上下限，例如 1,5。','对数':'取自然对数，非正数留空。','平方根':'负值留空。'}[t]||'使用样本标准差及当前纳入的有效值。'
 modal(t,'<p>'+hint+'</p><p>处理当前纳入的 '+order.length+' 条记录，生成新列。隐藏行在新列中留空。</p><select id="sourceCol" onchange="if($(\'separator\'))$(\'separator\').value=delimiter(+this.value)">'+opts(0)+'</select> '+
 (t==='多选拆分'?'<input id="separator" placeholder="分隔符" value="'+attr(delimiter(0))+'">':['分组编码','反向计分'].includes(t)?'<input id="limits" value="'+(t==='反向计分'?'1,5':'18,25,35')+'">':'')+' '+action('生成','safe(()=>derive(\''+t+'\'))',true))
}
function derive(t){
 let j=+$('sourceCol').value,values=analysisRows().map(r=>r[j]).filter(v=>blankKind(v)==='有效'),a=values.map(Number).sort((x,y)=>x-y)
 check(a.length,'没有有效值')
 let labels=[],fn,blank=v=>blankKind(v)!=='有效'
 if(['多选拆分','虚拟变量'].includes(t)){
 let sep=$('separator')?.value||''
 check(t!=='多选拆分'||sep,'请指定分隔符')
 labels=unique(values.flatMap(x=>splitOptions(x,sep)))
 check(labels.length>0&&labels.length<=80,'需 1–80 个选项')
 fn=x=>{let s=new Set(splitOptions(x,sep));return labels.map(k=>String(+s.has(k)))}
 }else if(t==='重复检查'){
 let seen=new Map(count(values));fn=x=>[seen.get(x)>1?'重复':'唯一']
 }else{
 check(values.every(number),'该变量含非数值回答')
 let l=quant(a,.25),u=quant(a,.75),span=1.5*(u-l),low=quant(a,.01),high=quant(a,.99),avg=mean(a),std=sd(a)
 let b=$('limits')?.value.split(/[,，]/).map(Number)
 if(b)check(b.length&&b.every((x,i)=>Number.isFinite(x)&&(!i||x>b[i-1])),'请输入递增的数值')
 if(t==='反向计分')check(b.length===2&&a[0]>=b[0]&&a.at(-1)<=b[1],'请检查量表上下限')
 if(['标准化','归一化'].includes(t))check(std>0,'至少需要两个不同的数值')
 fn=v=>{let x=+v,r={'标准化':()=>(x-avg)/std,'归一化':()=>(x-a[0])/(a.at(-1)-a[0]),'中心化':()=>x-avg,'对数':()=>x>0?Math.log(x):'','平方根':()=>x>=0?Math.sqrt(x):'','反向计分':()=>sum(b)-x,'缩尾':()=>Math.min(high,Math.max(low,x)),'异常值':()=>x<l-span||x>u+span?'待复核':'正常','分组编码':()=>1+b.filter(v=>x>v).length}[t]();return [String(r)]}
 }
 let names=(labels.length?labels:[t]).map(s=>H[j]+' · '+s)
 check(names.every(s=>!H.includes(s))&&H.length+names.length<=512&&(H.length+names.length)*(D.length+1)<=2000000,'列名重复或超出容量')
 let rows=cleanRows().map((r,i)=>excluded.has(i)||blank(r[j])?names.map(()=>''):fn(r[j]))
 let material=rows.filter(r=>r.some(x=>x!=='' )).length
 if(!confirm(t+' · '+H[j]+'\n纳入 '+order.length+' 行，生成 '+names.length+' 列，其中 '+material+' 行有结果。\n预览 '+rows.filter(r=>r.some(v=>v!=='')).slice(0,3).map(r=>r.join(' / ').slice(0,80)).join('，')+'\n保留原列，继续？'))return
 dismiss();gridChange(t+' · '+H[j],()=>{H.push(...names);names.forEach(label=>metadata.push({label,values:'',level:labels.length||['异常值','重复检查'].includes(t)?'名义':t==='分组编码'?'有序':'连续'}));D.forEach((r,i)=>r.push(...rows[i]))},true)
 jumpCol(H.length-names.length)
}
