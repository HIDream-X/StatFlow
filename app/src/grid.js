
const chunk=100
function filterPanel(){
 pick=null
 return '<div class="row tools">'+'<button class="toolsButton" onclick="labelMode=true;preview(false)">标签视图</button><button class="toolsButton" onclick="labelMode=false;preview(false)">编码视图</button>'+action('冻结列','freezeCols()')+schemeMenu()+action('多列排序','sortRows()')+action('批量填入',"gridTool('填入')")+action('查找替换',"gridTool('替换')")+action('增删行列',"gridTool('结构')")+
 '<select aria-label="跳转到列" onchange="jumpCol(+this.value)"><option value="-1">定位到列…</option>'+opts(-1)+'</select></div><div id="gridInfo" class="row tools"></div>'+
 '<div id="viewport" tabindex="0" onkeydown="gridKey(event)" oncopy="gridCopy(event)" onpaste="gridPaste(event)" onmouseup="dragging=false"></div><div id="gridFoot" class="row tools"></div><div id="sheetTabs"></div><dialog id="gridDialog"></dialog>'
}
function jumpCol(j){if(j>=0)$('viewport').scrollLeft=$('gh'+j).offsetLeft-62}
function preview(reset=true){
 if(mode!==1)return
 let f=filterState,j=f.sort,box=$('viewport'),x=box.scrollLeft||0,y=box.scrollTop||0
 order=D.map((_,i)=>i).filter(i=>!excluded.has(i))
 if(j>=0)order.sort((a,b)=>compareCell(D[a][j],D[b][j])*(f.desc?-1:1)||compareRest(a,b))
 let n=order.length,total=Math.max(1,Math.ceil(n/chunk)),cols=Object.keys(f.cols)
 page=reset?0:Math.min(total-1,Math.max(0,page))
 $('gridInfo').innerHTML='<b>纳入 '+n+' / '+D.length+' 份 · '+pct(n,D.length)+'</b>'+
 (f.base.length?action('恢复全部（含另排除的 '+f.base.length+' 行）','clearGrid(true)'):'')+
 cols.map(k=>action(H[k].slice(0,14)+' ×','setCol('+k+',null)')).join('')+
 '<span class="push"></span>'+action('导出 Excel','safe(exportBook)')+action('导出 CSV',"exportCSV([H,...order.map(i=>D[i])],'筛选数据')")
 let widths=H.map((v,k)=>f.widths[k]||Math.min(243,Math.max(128,60+v.length*14)))
 box.innerHTML='<table style="width:'+(sum(widths)+62)+'px"><colgroup><col style="width:62px">'+widths.map((w,k)=>'<col id="gw'+k+'" style="width:'+w+'px">').join('')+'</colgroup><thead><tr><th>行号</th>'+
 H.map((v,k)=>'<th id="gh'+k+'" class="'+(f.cols[k]?'filtered':'')+'"><button onclick="colPopup('+k+',this)" title="'+attr(v)+'"><span><b class="letter" title="选择整列" onclick="event.stopPropagation();pickRange(0,'+k+',order.length-1,'+k+')">'+colLetter(k)+'</b>　'+esc(labelMode?metadata[k].label:v)+'</span>'+(j===k?(f.desc?'↓':'↑'):'')+(f.cols[k]?'<svg width="14" height="14" viewBox="0 0 16 16"><path fill="currentColor" d="M1 2H15L10 9V13L6 15V9Z"/></svg>':'▾')+'</button><i onmousedown="widthDrag(event,'+k+')"></i></th>').join('')+'</tr></thead><tbody>'+
 order.slice(page*chunk,(page+1)*chunk).map((i,z)=>'<tr><td>'+(i+1)+'</td>'+D[i].map((v,k)=>'<td data-r="'+(page*chunk+z)+'" data-c="'+k+'" title="'+attr(v)+'" >'+esc(labelCell(k,v))+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+(n?'':note('当前没有匹配记录，可修改表头条件或清除筛选。'))
 sheetBar();box.onscroll=null;box.scrollLeft=x;box.scrollTop=y;applyFrozen()
 if(box.querySelector?.('tbody')?.rows&&order.length>chunk)virtualRows(box,y)
 for(let button of document.querySelectorAll('.toolsButton'))button.classList.toggle('on',button.textContent===(labelMode?'标签视图':'编码视图'))
 box.querySelectorAll('th i').forEach(el=>el.ondblclick=()=>{let j=+el.parentElement.id.slice(2);filterState.widths[j]=Math.min(700,Math.max(110,...D.slice(0,200).map(r=>r[j].length*13+28)));preview(false)})
 box.onmousedown=e=>{
 if(e.target.classList.contains('dragFill')&&pick){e.preventDefault();dragging=true;dragSeed=rect();return}
 if(e.button===0&&e.target.matches('tbody td:first-child')&&e.target.nextElementSibling?.dataset.r!==undefined){e.preventDefault();let r=+e.target.nextElementSibling.dataset.r;return pickRange(r,0,r,H.length-1)}
 if(e.button!==0||e.target.dataset.r===undefined)return
 e.preventDefault();box.focus({preventScroll:true});let r=+e.target.dataset.r,c=+e.target.dataset.c
 dragging=true;pick=e.shiftKey&&pick?{...pick,r,c}:{a:r,b:c,r,c};markGrid()}
 box.onmouseover=e=>{if(dragging&&e.buttons===1&&e.target.dataset.r!==undefined){if(!pick)return;if(dragSeed){let [a,b,c,d]=dragSeed;pick={a,b:c,r:Math.max(b,+e.target.dataset.r),c:d};markGrid();return}pick.r=+e.target.dataset.r;pick.c=+e.target.dataset.c;markGrid()}}
 box.oncontextmenu=e=>{if(e.target.dataset.r===undefined)return;e.preventDefault()
 let r=+e.target.dataset.r,c=+e.target.dataset.c
 if(!pick||r<rect()[0]||r>rect()[1]||c<rect()[2]||c>rect()[3])pick={a:r,b:c,r,c}
 markGrid();selectionMenu()}
 box.ondblclick=e=>{if(e.target.dataset.r!==undefined)inlineEdit()}
 $('gridFoot').innerHTML='<small id="gridPick">拖选单元格 · 双击编辑 · Ctrl+C / V 复制粘贴 · Delete 清空</small>'
 updateBar()
}
function turnGrid(d){pick=null;let box=$('viewport');box.scrollTop=Math.max(0,Math.min(order.length-1,Math.floor(box.scrollTop/34)+d*chunk))*34;preview(false)}
function widthDrag(e,j){
 e.preventDefault();let x=e.clientX,el=$('gw'+j),w=parseInt(el.style.width),table=el.closest('table'),old=parseInt(table.style.width)
 function move(ev){let n=Math.max(90,Math.min(700,w+ev.clientX-x));filterState.widths[j]=n;el.style.width=n+'px';table.style.width=old+n-w+'px'}
 window.addEventListener('mousemove',move);window.addEventListener('mouseup',()=>{window.removeEventListener('mousemove',move);touch()},{once:true})
}
function rect(){
 check(pick,'请先在表格中选中单元格')
 return [Math.min(pick.r,pick.a),Math.max(pick.r,pick.a),Math.min(pick.c,pick.b),Math.max(pick.c,pick.b)]
}
function markGrid(){
 let [a,b,c,d]=rect()
 for(let td of $('viewport').querySelectorAll('td[data-r]')){let {r,c:k}=td.dataset;td.classList.toggle('chosen',r>=a&&r<=b&&k>=c&&k<=d)}
 let container=$('viewport')
 if(container.querySelector){
 container.querySelector('.dragFill')?.remove()
 let cell=container.querySelector('td[data-r="'+b+'"][data-c="'+d+'"]')
 if(cell&&!dragSeed&&b<order.length-1)cell.insertAdjacentHTML('beforeend','<i class="dragFill" title="向下拖动，重复填充选区"></i>')
 }
 let values=order.slice(a,b+1).flatMap(i=>D[i].slice(c,d+1)).filter(number).map(Number)
 $('gridPick').textContent=(values.length?'数值 '+values.length+' · 均值 '+fmt(mean(values))+' · 合计 '+fmt(sum(values))+' · 范围 '+fmt(values.reduce((a,b)=>Math.min(a,b)))+' – '+fmt(values.reduce((a,b)=>Math.max(a,b)))+'　':'')+(b-a+1)+' 行 × '+(d-c+1)+' 列　'+H[c]+'　'+D[order[a]][c].slice(0,80)
}
function gridCopy(e){
 if(!pick)return
 let [a,b,c,d]=rect()
 e.preventDefault();e.clipboardData.setData('text/plain',order.slice(a,b+1).map(i=>D[i].slice(c,d+1).map(x=>/[\t\n\r"]/.test(x)?'"'+x.replaceAll('"','""')+'"':x).join('\t')).join('\r\n'))
}
function gridPaste(e){
 if(!pick)return
 e.preventDefault();safe(()=>pasteBlock(csv(e.clipboardData.getData('text/plain'),'\t')))
}
function pasteBlock(rows){
 let [a,b,c,d]=rect()
 check(rows.length&&rows.every(r=>r.length===rows[0].length),'粘贴区域格式不一致')
 if(rows.length===1&&rows[0].length===1){if((a===b&&c===d)||confirm('覆盖选中的 '+(b-a+1)*(d-c+1)+' 格？'))fillBlock(rows[0][0]);return}
 check(a+rows.length<=order.length&&c+rows[0].length<=H.length,'粘贴超出当前可见数据范围，请先增加行列')
 if(!confirm('从行号 '+(order[a]+1)+' 的「'+H[c]+'」开始，按当前排序覆盖 '+rows.length+' 行 × '+rows[0].length+' 列，跳过隐藏行。继续？'))return
 gridChange('粘贴 '+rows.length+' 行数据',()=>rows.forEach((r,t)=>r.forEach((v,j)=>D[order[a+t]][c+j]=v)),true)
}
function fillBlock(v){
 let [a,b,c,d]=rect()
 gridChange('填入 '+(b-a+1)*(d-c+1)+' 格',()=>order.slice(a,b+1).forEach(i=>D[i].fill(v,c,d+1)),true)
}
function gridKey(e){
 if((e.ctrlKey||e.metaKey)&&['z','y'].includes(e.key.toLowerCase())){e.preventDefault();return e.key==='y'||e.shiftKey?rollback(redoList,undoList):rollback(undoList,redoList)}
 if(!pick)return
 if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){
 e.preventDefault();let r=Math.min(order.length-1,Math.max(0,pick.r+(e.key==='ArrowDown')-(e.key==='ArrowUp'))),c=Math.min(H.length-1,Math.max(0,pick.c+(e.key==='ArrowRight')-(e.key==='ArrowLeft')))
 if(!$('viewport').querySelector('[data-r="'+r+'"]')){$('viewport').scrollTop=r*34;preview(false)}
 pick=e.shiftKey?{...pick,r,c}:{a:r,b:c,r,c};markGrid()
 $('viewport').querySelector('[data-r="'+r+'"][data-c="'+c+'"]').scrollIntoView({block:'nearest',inline:'nearest'});return}
 if(e.key==='Delete'&&confirm('清空选区内容？'))fillBlock('')
 if(e.key==='Enter'||e.key==='F2'){e.preventDefault();inlineEdit();return}
 if(e.key==='Tab'){e.preventDefault();return goCell(pick.r,pick.c+(e.shiftKey?-1:1))}
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='d'){e.preventDefault();return safe(fillDown)}
 if(!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.isComposing&&e.key.length===1){e.preventDefault();inlineEdit(e.key)}
}
function gridTool(t){
 let j=pick?.c??0,field='<select id="toolCol">'+opts(j)+'</select>',target='<input id="toolName" placeholder="新列名">',area='<textarea id="toolText" rows="4"></textarea>'
 let choices=(a)=>'<select id="toolMode">'+a.split(' ').map(x=>'<option>'+x+'</option>').join('')+'</select>'
 let scope='<p>仅处理当前纳入的 '+order.length+' 行，按表格顺序操作。可撤销。</p>'
 let h=''
 if(t==='填入'){
 if(!pick)return tell('请先拖选区域或双击一个单元格')
 let [a,b,c,d]=rect()
 h='<p>修改 '+(b-a+1)+' 行 × '+(d-c+1)+' 列</p>'+area
 }else if(t==='替换')h=scope+choices('选中区域 当前列 全部纳入行')+field+'<input id="toolFind" placeholder="查找文本"><input id="toolValue" placeholder="替换为，留空则删除匹配文本"><label><input id="toolExact" type="checkbox">整格匹配</label>'
 else if(t==='结构')h=choices('追加行 删除选中行 追加列 删除列')+'<p>追加行数</p><input id="toolN" type="number" min="1" value="1"><p>追加列名 / 要删除的列</p>'+target+field+'<p>删除列影响整张表。删除行只影响选区内的可见行。</p>'
 else if(t==='计算')h=scope+target+choices('均值 合计 最小值 最大值 相减 相除')+'<p>按列表顺序计算，减法和除法选两列。非数值或除数为零时留空。</p><div class="toolVars">'+H.map((v,k)=>'<label><input class="calcCol" value="'+k+'" type="checkbox">'+esc(v)+'</label>').join('')+'</div>'
 else if(t==='编码')h=scope+field+target+'<p>每行一条规则，如 女=1。未匹配的值保留，原列不变。</p>'+area
 else if(t==='填补')h=scope+'待填变量'+field+choices('均值 中位数 众数 固定值')+'<input id="toolValue" placeholder="固定值"><label>分组<select id="fillGroup"><option value="-1">不分组</option>'+opts(-1)+'</select></label><select id="fillTarget"><option>填入原列</option><option>生成新列</option></select>'+action('预览','gridSubmit(previewFill)')+'<div id="fillPreview"></div><small>跳答不填。含自定义缺失码，分组无有效值或无唯一众数时保留空缺。</small>'
 else h=scope+choices('连续相同作答 互斥冲突')+'<p>从下列开始检查连续相同的量表回答，或选择多选题列。</p>'+field+'<input id="toolN" type="number" min="2" value="5"><input id="toolValue" value="均未购买"><p>连续相同检查从起始列起指定题数。互斥冲突按关键词匹配。结果新增为复核标记列，可在表头筛选。</p>'+target
 if(t==='替换')h+=action('上一项','gridSubmit(()=>findNext(-1))')+action('下一项','gridSubmit(()=>findNext(1))')+'<small>确定将批量替换</small>'
 popup(t,h,'submitTool')
 if(t==='填入'){$('toolText').value=pick.a===pick.r&&pick.b===pick.c?D[order[pick.a]][pick.b]:'';$('toolText').select()}
 if(t==='替换'){$('toolFind').value=lastSearch;if(!pick||pick.a===pick.r&&pick.b===pick.c)$('toolMode').selectedIndex=2}
 if(t==='复核')$('toolName').value='复核标记'
 pop={tool:t}
}


function addVariable(label,get,desc){
 check(label&&!H.includes(label),'请输入不重复的新列名')
 check(H.length<512&&(H.length+1)*(D.length+1)<=2000000,'超出列数或项目容量')
 let values=cleanRows().map((r,i)=>excluded.has(i)?'':String(get(r)))
 gridChange(desc+' · '+label,()=>{
 H.push(label);D.forEach((r,i)=>r.push(values[i]))
 metadata.push({label,level:values.some(number)&&values.every(x=>!x||number(x))?'连续':'名义',values:''})
 },true)
 if($('gh'+(H.length-1)))jumpCol(H.length-1)
}
function gridStructure(m,n,label,j){
 if(m==='追加列')return addVariable(label,()=>'',m)
 if(m==='追加行'){
 check(n>0&&Number.isInteger(n)&&D.length+n<=50000&&(D.length+n+1)*H.length<=2000000,'行数无效或超过项目容量')
 check(!Object.keys(filterState.cols).length,'请先清除筛选，避免新增空行被隐藏')
 gridChange('追加 '+n+' 行',()=>{for(let i=0;i<n;i++){D.push(H.map(()=>''));study.rows.push(study.next++)};filterState.sort=-1;page=Math.floor(order.length/chunk)},true)
 $('viewport').scrollTop=(order.length-n)*34
 return
 }
 if(m==='删除选中行'){
 let [a,b]=rect(),drop=new Set(order.slice(a,b+1))
 check(drop.size<D.length,'至少保留一行')
 if(confirm('从工作表删除选中的 '+drop.size+' 整行？'))gridChange('删除 '+drop.size+' 行',()=>{
 let base=new Set(filterState.base),next=[]
 study.rows=study.rows.filter((_,i)=>!drop.has(i));D=D.filter((r,i)=>!drop.has(i)&&(!base.has(i)||next.push(i)))
 filterState.base=next.map(i=>i-[...drop].filter(k=>k<i).length)
 },true)
 return
 }
 check(H.length>1,'至少保留一列')
 if(confirm('删除「'+H[j]+'」整列，包括隐藏行？已有分析记录的列位置可能改变。'))gridChange('删除列 '+H[j],()=>{
 H.splice(j,1);metadata.splice(j,1);D.forEach(r=>r.splice(j,1))
 let f=filterState
 for(let key of ['cols','widths'])f[key]=Object.fromEntries(Object.entries(f[key]).filter(([k])=>+k!==j).map(([k,q])=>[k>j?k-1:k,q]))
 if(f.sort===j)f.sort=-1;else if(f.sort>j)f.sort--
 isDemo=false;sessionType='import'
 },true)
}
function gridCompute(label,m,js){
 check(js.length&&(!['相减','相除'].includes(m)||js.length===2),'请选择正确数量的变量')
 let fn={'均值':mean,'合计':sum,'最小值':a=>Math.min(...a),'最大值':a=>Math.max(...a),'相减':a=>a[0]-a[1],'相除':a=>a[0]/a[1]}[m]
 addVariable(label,r=>{let a=js.map(j=>r[j]);if(!a.every(number))return ''
 let x=fn(a.map(Number));return Number.isFinite(x)?x:''},m+' · '+js.map(j=>H[j]).join('、'))
}
function gridRecode(label,j,s){
 let map=new Map()
 for(let line of s.trim().split(/\r?\n/)){
 let k=line.indexOf('='),v=line.slice(0,k).trim()
 check(k>0&&v&&!map.has(v),'每行填写 原值=新值，原值不可重复')
 map.set(v,line.slice(k+1).trim())
 }
 addVariable(label,r=>map.get(r[j].trim())??r[j],'重编码 '+H[j])
}
function replaceGrid(m,j,s,v,exact){
 check(s,'请输入查找文本')
 let [a,b,c,d]=m==='选中区域'?rect():[0,order.length-1,m==='当前列'?j:0,m==='当前列'?j:H.length-1],ids=[]
 for(let i=a;i<=b;i++)for(let k=c;k<=d;k++){
 let x=D[order[i]][k]
 if(exact?x===s:x.includes(s))ids.push([order[i],k])
 }
 check(ids.length,'没有匹配项')
 if(confirm('在'+m+'中替换 '+ids.length+' 格？'))gridChange('替换 '+ids.length+' 格',()=>ids.forEach(([i,k])=>D[i][k]=D[i][k].split(s).join(v)),true)
}
function submitTool(){
 let get=id=>$('tool'+id)?.value||'',m=get('Mode'),j=+get('Col'),n=+get('N'),label=get('Name').trim(),v=get('Value'),s=get('Text'),t=pop.tool
 if(t==='填入'){let [a,b,c,d]=rect();if((a!==b||c!==d)&&!confirm('覆盖所选 '+(b-a+1)*(d-c+1)+' 格？'))return;fillBlock(s)}
 if(t==='替换')replaceGrid(m,j,get('Find'),v,$('toolExact').checked)
 if(t==='结构')gridStructure(m,n,label,j)
 if(t==='编码')gridRecode(label,j,s)
 if(t==='计算')gridCompute(label,m,[...document.querySelectorAll('.calcCol:checked')].map(el=>+el.value))
 if(t==='填补')gridImpute(j,m,v)
 if(t==='复核'){
 let sep=delimiter(j)
 check(m==='互斥冲突'?sep&&v.trim():Number.isInteger(n)&&n>=2&&j+n<=H.length,'请核对起始列、连续题数或互斥关键词')
 let test=matches({op:'互斥冲突',sep,a:v})
 addVariable(label,r=>(m==='互斥冲突'?test(r[j]):blankKind(r[j])==='有效'&&r.slice(j,j+n).every(x=>x===r[j]))?'待复核':'未命中',m)
 }
 closeGrid()
}


function freezeCols(){
 let f=filterState,v=prompt('从左侧冻结几列？填 0 取消冻结，最多 5 列。',f.frozen||1)
 if(v===null)return
 if(!Number.isInteger(+v)||+v<0||+v>Math.min(H.length,5))return tell('请填写有效列数')
 f.frozen=+v;touch();preview(false)
}
function applyFrozen(){
 let box=$('viewport'),left=62
 for(let j=0;j<Math.min(H.length,filterState.frozen||0);j++){
 let width=$('gw'+j).offsetWidth
 if(left+width>box.clientWidth*.8)break
 for(let cell of box.querySelectorAll('#gh'+j+',td[data-c="'+j+'"]')){
 cell.style.position='sticky';cell.style.left=left+'px';cell.style.zIndex=cell.tagName==='TH'?3:1
 if(cell.tagName==='TD')cell.classList.add('pinned')
 }
 left+=width
 }
}
function virtualRows(box,offset){
 let from=-1,body=box.querySelector('tbody')
 function render(top){
 let start=Math.max(0,Math.min(order.length-chunk,Math.floor(top/34/25)*25-25))
 if(start===from)return
 from=start;page=Math.floor(top/34/chunk)
 let space=n=>n?'<tr><td style="height:'+n*34+'px;padding:0;border:0" colspan="'+(H.length+1)+'"></td></tr>':''
 body.innerHTML=space(start)+order.slice(start,start+chunk).map((i,z)=>'<tr><td>'+(i+1)+'</td>'+D[i].map((v,k)=>'<td data-r="'+(start+z)+'" data-c="'+k+'" title="'+attr(v)+'">'+esc(labelCell(k,v))+'</td>').join('')+'</tr>').join('')+space(order.length-start-chunk)
 applyFrozen();if(pick)markGrid()
 }
 render(offset);box.scrollTop=offset
 box.onscroll=()=>render(box.scrollTop)
}
function analysisRows(){return cleanRows().filter((_,i)=>!excluded.has(i))}
function plotAnalysis(){
 let j=$('x')?.value,k=$('y')?.value,chosen=[...document.querySelectorAll('.var:checked')].map(e=>e.value)
 let type={2:delimiter(+j)?8:0,3:1,4:10,7:6,9:15,10:25,23:26,11:24,26:22,27:18,29:18,30:18,31:3,35:27}[mode]
 let link=mode===7?latestLink:null
 if(mode===10||mode===23){
 check(projection&&projection.rev===revNo,'请先重新运行模型')
 k=j;j=chosen[0]
 let [pred,res]=projection.fields
 link={m:mode,name:(mode===10?'OLS 残差':'Logistic 预测概率')+' · '+chosen.length+' 个自变量',rev:study.rev,points:pred[1].map((q,i)=>[q,mode===10?res[1][i]:+D[projection.index[i]][k]])}
 }
 j=j??chosen[0];k=k??chosen[1]
 go(20)
 panelStyles={};activePanel='';panelOrder=[];$('composeMode').selectedIndex=0;sourceLink=null;modelColumns=[];selectedFields=[]
 if(type===6||type===24){modelColumns=chosen.map(Number);if(modelColumns.length<2)modelColumns=[]}
 if(j!=null)$('plotX').value=j
 $('plotY').value=k??'-1'
 if(type!=null){
 $('chartType').selectedIndex=type;$('autoPlot').selectedIndex=1;sourceLink=link
 if(link?.m===7){$('metric').selectedIndex=link.metric;modelColumns=link.ids}
 if(!hasTwo(type)&&!matrixKind(type))$('plotY').value=-1
 lockedType=true;applyFieldOrder(matrixKind(type)?modelColumns:type===1&&chosen.length?chosen:[j,hasTwo(type)?k:-1],false)
 updateChart()
 }else smartPlot()
}


