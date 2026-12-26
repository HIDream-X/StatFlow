function resultTools(){
 let root=$('out')
 if(!root.querySelector)return
 let list=[...root.querySelectorAll('section')].filter(s=>s.querySelector('table'))
 if(!list.length)return
 let line=document.createElement('div');line.className='outputHead'
 line.innerHTML='<small>纳入 '+(D.length-excluded.size)+' 份　·　α = '+sig()+'　·　置信水平 '+conf()+'%</small>'
 if(list.length>1)line.innerHTML+=action('展开全部','expandOutput(this)')
 root.prepend(line)
 list.forEach((s,i)=>{
 let heading=s.querySelector('h2'),t=s.querySelector('table')
 if(!heading)return
 let wrap=document.createElement('details'),label=document.createElement('summary')
 wrap.className='resultDetail';wrap.open=i===0||!!prefs.expand
 label.textContent=heading.textContent;heading.remove()
 s.before(wrap);wrap.append(label,s)
 let row=document.createElement('div')
 row.className='row tableButtons';row.innerHTML=action('复制表格','safe(()=>copyOne('+i+'))')+action('导出此表','safe(()=>exportOne('+i+'))')
 s.prepend(row)
 })
 let btn=line.querySelector('button')
 if(btn&&prefs.expand)btn.textContent='收起明细'
}
function expandOutput(btn){
 let all=btn.textContent==='展开全部'
 document.querySelectorAll('#out .resultDetail').forEach((s,i)=>s.open=all||i===0)
 btn.textContent=all?'收起明细':'展开全部'
}
function oneOutput(i){
 let d=document.querySelectorAll('#out .resultDetail')[i],t=d.querySelector('table')
 return {title:d.querySelector('summary').textContent,t,content:[...t.rows].map(r=>[...r.cells].map(c=>c.textContent))}
}
async function copyOne(i){
 let {content,t}=oneOutput(i)
 try{await navigator.clipboard.write([new ClipboardItem({'text/plain':new Blob([content.map(r=>r.join('\t')).join('\n')],{type:'text/plain'}),'text/html':new Blob([t.outerHTML],{type:'text/html'})})]);tell('已复制表格')}
 catch{let r=document.createRange();r.selectNode(t);let s=getSelection();s.removeAllRanges();s.addRange(r);tell('已选中表格，请按 Ctrl+C 复制')}
}
function exportOne(i){
 let {content,title}=oneOutput(i)
 showResult({title,m:mode,revision:revNo,n:D.length-excluded.size,stamp:new Date().toLocaleString(),tables:[content],notes:[name+' · 置信水平 '+conf()+'%']},-1)
}
function cleanRows(){
 let codes=metadata.map(v=>new Set((v.missing||'').split(/[,，;；]/).map(x=>x.trim()).filter(Boolean)))
 if(!codes.some(s=>s.size))return D
 return D.map(r=>r.map((x,j)=>codes[j]?.has(x.trim())&&blankKind(x)!=='跳答'?'':x))
}
function missingDialog(){
 let a=cleanRows(),items=order.map(i=>[i+1,a[i].filter(v=>blankKind(v)==='空白').length,a[i].filter(v=>blankKind(v)==='跳答').length]).sort((a,b)=>b[1]-a[1])
 modal('缺失情况与样本筛选',note('按当前纳入记录计算，含自定义缺失码。结构性跳答单独列示。排除后可撤销，原始记录保留。')+
 '<div class="row"><select id="missingField"><option value="-1">全部变量</option>'+opts(-1)+'</select><label>普通缺失至少 <input type="number" min="1" value="1" id="missingLimit" style="width:70px"> 格</label>'+action('预览','safe(()=>missingPreview(false))')+'</div><div id="missingPreview"></div>'+
 box('缺失较多的记录 · 前 20 行',table(['原行号','普通缺失','跳答'],items.slice(0,20)))+
 box('变量汇总',table(['变量','缺失','跳答','有效','缺失率（不含跳答）'],H.map((h,j)=>{
 let b=order.map(i=>blankKind(a[i][j])),n=b.filter(t=>t==='空白').length,s=b.filter(t=>t==='跳答').length
 return [h,n,s,b.length-s-n,b.length>s?pct(n,b.length-s):'—']
 }))))
}
function missingPreview(commit){
 let j=+$('missingField').value,n=+$('missingLimit').value
 check(Number.isInteger(n)&&n>=1&&n<=(j<0?H.length:1),'缺失格数超出选择范围')
 let a=cleanRows(),skip=order.filter(i=>(j<0?a[i]:[a[i][j]]).filter(v=>blankKind(v)==='空白').length>=n)
 let title=(j<0?'全表':H[j])+' 缺失 ≥ '+n+' 格'
 if(!commit){
 $('missingPreview').innerHTML='<p>'+esc(title)+'　排除 '+skip.length+' 份，保留 '+(order.length-skip.length)+' 份</p>'+(skip.length&&skip.length<order.length?action('排除匹配样本','safe(()=>missingPreview(true))',true):'')
 return
 }
 check(skip.length&&skip.length<order.length,'排除数量无效')
 if(!confirm(title+'，排除 '+skip.length+' 份，保留 '+(order.length-skip.length)+' 份？'))return
 dismiss();gridChange('排除 '+skip.length+' 份 · '+title,()=>filterState.base=[...new Set([...filterState.base,...skip])],false,true)
}
function variableTools(){
 modal('变量管理','<div class="row">变量<select id="moveFrom" onchange="loadVariable()">'+opts(0)+'</select></div><p>修改原始列名与位置，旧分析记录仍保留，列结构发生变化的图表需重新配置。</p><div class="row"><input id="columnName" placeholder="新列名">移至第 <input type="number" id="movePos" min="1" max="'+H.length+'" style="width:76px"> 列 '+action('应用','safe(moveColumn)',true)+'</div>'+
 box('批量设置变量属性','<div class="row">从第 <input type="number" id="batchFrom" min="1" value="1" style="width:70px"> 列到第 <input type="number" id="batchTo" value="'+H.length+'" style="width:70px"> 列</div><p>'+selectLab('batchLevel',['保持尺度','名义','有序','连续','多选','文本','标识','日期'])+' <input id="batchCode" placeholder="缺失码，留空保持原值"> '+action('批量应用','safe(batchMeta)')+'</p>'))
 loadVariable()
}
function loadVariable(){let j=+$('moveFrom').value;$('columnName').value=H[j];$('movePos').value=j+1}
function moveColumn(){
 let a=+$('moveFrom').value,b=+$('movePos').value-1,s=$('columnName').value.trim()
 check(s&&Number.isInteger(b)&&b>=0&&b<H.length&&(!H.includes(s)||s===H[a]),'请检查列号或重复列名')
 let perm=H.map((_,i)=>i),move=row=>row.splice(b,0,row.splice(a,1)[0])
 dismiss();gridChange('变量 '+H[a]+' → '+s+' · 第 '+(b+1)+' 列',()=>{
 if(metadata[a].label===H[a])metadata[a].label=s
 H[a]=s;[perm,H,metadata,...D].forEach(move)
 let f=filterState
 for(let key of ['cols','widths'])f[key]=Object.fromEntries(Object.entries(f[key]).map(([k,q])=>[perm.indexOf(+k),q]))
 f.sort=perm.indexOf(f.sort);sessionType='import';isDemo=false;chartState=null
 },true)
}
function batchMeta(){
 let a=+$('batchFrom').value,b=+$('batchTo').value,level=$('batchLevel'),s=$('batchCode').value.trim()
 check(Number.isInteger(a)&&Number.isInteger(b)&&a>0&&a<=b&&b<=H.length&&(s||level.selectedIndex),'请检查列范围并设置至少一项属性')
 if(!confirm('更新第 '+a+' 至 '+b+' 列的字典设置？'))return
 dismiss();gridChange('批量更新变量 '+a+'–'+b,()=>{for(let i=a-1;i<b;i++){if(level.selectedIndex)metadata[i].level=level.value;if(s)metadata[i].missing=s}})
}
function headerChoice(rows){
 check(rows.length>1,'没有可导入的数据')
 return new Promise((resolve,reject)=>{
 let d=$('modal'),done=false
 function show(){
 let i=+$('firstRow').value-1
 $('headPreview').innerHTML=Number.isInteger(i)&&i>=0&&i<rows.length-1?table(rows[i].slice(0,8),rows.slice(i+1,i+6).map(r=>r.slice(0,8))):note('请指定有效表头行',true)
 }
 modal('选择表头行','<p>预览前 8 列及 5 条记录。表头前的说明行会被忽略。</p><label>表头所在行 <input type="number" min="1" max="'+(rows.length-1)+'" value="1" id="firstRow"></label><div id="headPreview"></div><button id="acceptHead" class="primary">导入工作表</button>')
 $('firstRow').oninput=show;show()
 $('acceptHead').onclick=()=>{
 let i=+$('firstRow').value-1
 if(!Number.isInteger(i)||i<0||i>=rows.length-1)return
 let a=rows.slice(i),w=Math.max(...a.map(r=>r.length))
 if(!w||w*a.length>2000000){$('problem').textContent='工作表过大，请缩小范围';return}
 done=true;dismiss();resolve(a.map(r=>Array.from({length:w},(_,j)=>r[j]??'')))
 }
 d.addEventListener('close',()=>{if(!done)reject(Error('已取消导入'))},{once:true})
 })
}

function validateState(p){
 function validate(v){
 check(v&&Array.isArray(v.H)&&v.H.every(h=>typeof h==='string'&&h.trim())&&new Set(v.H).size===v.H.length&&Array.isArray(v.D)&&validMatrix([v.H,...v.D]),'工作表损坏或列名重复')
 check(Array.isArray(v.metadata)&&v.metadata.length===v.H.length&&v.metadata.every(m=>m&&typeof m.label==='string'&&typeof m.level==='string'&&typeof m.values==='string'&&(m.missing==null||typeof m.missing==='string')),'变量字典损坏')
 check(Array.isArray(v.excluded)&&v.excluded.every(i=>Number.isInteger(i)&&i>=0&&i<v.D.length),'排除列表无效')
 if(v.filters)check(v.filters.cols&&Array.isArray(v.filters.base)&&Object.values(v.filters.cols).every(q=>q&&typeof q.op==='string'&&Array.isArray(q.values)),'筛选状态损坏')
 }
 validate(p)
 check(!p.versions||Array.isArray(p.versions),'项目版本记录损坏')
 for(let v of p.versions||[]){check(typeof v.title==='string','版本名称损坏');validate(v.state)}
 check(!p.settings||Object.values(p.settings).every(Array.isArray),'设置格式错误')
 check(!p.figures||p.figures.every(f=>typeof f.title==='string'&&Array.isArray(f.columns)),'图表记录损坏')
}
function printFull(){
 let a=[...document.querySelectorAll('.resultDetail:not([open])')]
 a.forEach(s=>s.open=true)
 window.addEventListener('afterprint',()=>a.forEach(s=>s.open=false),{once:true})
 print()
}
