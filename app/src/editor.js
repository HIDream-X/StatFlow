let editBox=null
function pickRange(a,b,r,c){
 if(!order.length)return
 pick={a,b,r,c};$('viewport').focus({preventScroll:true});markGrid()
}
function goCell(r,c){
 if(!order.length)return
 r=Math.max(0,Math.min(order.length-1,r));c=Math.max(0,Math.min(H.length-1,c))
 let grid=$('viewport'),key='td[data-r="'+r+'"][data-c="'+c+'"]'
 if(!grid.querySelector(key)){grid.scrollTop=r*34;preview(false)}
 pickRange(r,c,r,c);grid.querySelector(key)?.scrollIntoView({block:'nearest',inline:'nearest'})
}
function inlineEdit(seed){
 if(!pick||editBox)return
 let {r,c}=pick,i=order[r],el=$('viewport').querySelector('td[data-r="'+r+'"][data-c="'+c+'"]')
 if(!el)return
 let before=D[i][c],input=document.createElement('textarea')
 input.value=seed??before;input.className='cellEntry';editBox=input
 let pos=el.getBoundingClientRect(),zoom=(prefs.zoom||100)/100
 input.style.left=pos.x/zoom+'px';input.style.top=pos.y/zoom+'px'
 input.style.width=Math.min((innerWidth-pos.x)/zoom-5,Math.max(pos.width/zoom,180))+'px'
 input.style.height=(input.value.includes('\n')?78:36)+'px'
 document.body.append(input)
 function done(save,dr=0,dc=0){
 if(editBox!==input)return
 let val=input.value;editBox=null;input.remove()
 if(mode!==1)return
 if(save&&val!==before){gridChange('编辑行 '+(i+1)+' · '+H[c],()=>D[i][c]=val,true)}
 let dest=order.indexOf(i)
 if(dr||dc||!save)goCell((dest<0?r:dest)+dr,c+dc)
 else if(save&&val!==before)tell('修改已保存至工作表 · Ctrl+Z 撤销')
 }
 input.onkeydown=e=>{
 if(e.isComposing)return
 if(e.key==='Escape'||e.key==='Tab'||e.key==='Enter'&&!e.altKey&&!e.shiftKey){
 e.preventDefault();e.stopPropagation()
 done(e.key!=='Escape',e.key==='Enter'?1:0,e.key==='Tab'?(e.shiftKey?-1:1):0)
 }}
 input.onblur=()=>done(true);input.focus()
 if(seed==null)input.select();else input.setSelectionRange(seed.length,seed.length)
}
function fillDown(){
 let [a,b,c,d]=rect();check(a<b,'请先选中包含多行的区域')
 let values=D[order[a]].slice(c,d+1)
 if(confirm('将第一行选中的值向下填入 '+(b-a)+' 行？'))gridChange('向下填充 '+(b-a)+' 行',()=>order.slice(a+1,b+1).forEach(i=>values.forEach((v,k)=>D[i][c+k]=v)),true)
}
function findNext(dir){
 let s=$('toolFind').value,exact=$('toolExact').checked,m=$('toolMode').value,j=+$('toolCol').value
 check(s,'请输入查找内容')
 let [a,b,c,d]=m==='选中区域'?rect():[0,order.length-1,m==='当前列'?j:0,m==='当前列'?j:H.length-1]
 let w=d-c+1,total=(b-a+1)*w,start=pick&&pick.r>=a&&pick.r<=b&&pick.c>=c&&pick.c<=d?(pick.r-a)*w+pick.c-c:dir>0?-1:0
 for(let z=1;z<=total;z++){
 let k=(start+dir*z+total)%total,r=a+Math.floor(k/w),col=c+k%w,x=D[order[r]][col]
 if(exact?x===s:x.includes(s)){closeGrid();goCell(r,col);lastSearch=s;return}
 }
 throw Error('未找到匹配内容')
}
let lastSearch=''
function imputePlan(j,m,v,group=-1){
 let sets=new Map(),edits=new Map(),all=analysisRows(),working=new Map()
 let t=0;D.forEach((_,i)=>{if(!excluded.has(i))working.set(i,all[t++])})
 let skipped=0,unresolved=0
 for(let i of order){
 let r=working.get(i),g=group<0?'全部':r[group],kind=blankKind(D[i][j])==='跳答'?'跳答':blankKind(r[j])
 if(kind==='跳答'){skipped++;continue}
 if(group>=0&&blankKind(g)!=='有效'){if(kind==='空白')unresolved++;continue}
 if(!sets.has(g))sets.set(g,{vals:[],ids:[]})
 if(kind==='有效')sets.get(g).vals.push(r[j]);else sets.get(g).ids.push(i)
 }
 let preview=[]
 for(let [g,{vals,ids}] of sets){
 if(!ids.length)continue
 let value=v
 if(m==='众数'){let ranked=count(vals);if(!ranked.length||ranked[0][1]===ranked[1]?.[1]){unresolved+=ids.length;continue}value=ranked[0][0]}
 else if(m!=='固定值'){
 if(!vals.length){unresolved+=ids.length;continue}
 check(vals.every(number),'含文字回答，请选择众数或固定值')
 let numbers=vals.map(Number);value=String(m==='均值'?mean(numbers):quant(numbers,.5))
 }
 check(blankKind(value)==='有效'&&!(metadata[j].missing||'').split(/[,，;；]/).some(x=>x.trim()===value.trim()),'填充值为空、跳答或与缺失码相同，请核对')
 ids.forEach(i=>edits.set(i,value));preview.push([g,vals.length,ids.length,value])
 }
 return {edits,preview,skipped,unresolved}
}
function previewFill(){
 let j=+$('toolCol').value,m=$('toolMode').value
 let p=imputePlan(j,m,$('toolValue').value,+$('fillGroup').value)
 $('fillPreview').innerHTML='<p>可填 '+p.edits.size+' 格 · 保留跳答 '+p.skipped+' · 无法确定 '+p.unresolved+'</p>'+table(['分组','有效','待填','填充值'],p.preview.slice(0,15))
}
function gridImpute(j,m,v){
 let g=+$('fillGroup')?.value
 if(!Number.isInteger(g))g=-1
 let p=imputePlan(j,m,v,g)
 check(p.edits.size,'没有可填补的空白，或缺少有效回答、众数不唯一')
 let target=$('fillTarget')?.selectedIndex===1
 let msg=(target?'生成新列':'更新原列')+'「'+H[j]+'」 · '+m+'填补 '+p.edits.size+' 格，保留 '+p.skipped+' 份跳答，另有 '+p.unresolved+' 格未填。继续？'
 if(!confirm(msg))return
 let title=H[j]+' · 填补'
 if(target)check(!H.includes(title)&&H.length<512&&(H.length+1)*(D.length+1)<=2000000,'列名重复或数据表已满')
 gridChange('填补 '+H[j]+' · '+m+' · '+p.edits.size+' 格',()=>{
 if(target){H.push(title);metadata.push({level:metadata[j].level,values:metadata[j].values,missing:metadata[j].missing||'',label:title});D.forEach((r,i)=>r.push(p.edits.get(i)??r[j]))}
 else p.edits.forEach((value,i)=>D[i][j]=value)
 },true)
}


// Fill visibly selected rows only, repeat selected block; formula-free values.
let dragSeed=null
function releaseFill(e){
 let seed=dragSeed
 dragSeed=null;dragging=false
 if(!seed||!pick||mode!==1)return
 let end=pick.r
 if(end<=seed[1]||!e.target.closest?.('#viewport')){pickRange(seed[0],seed[2],seed[1],seed[3]);return}
 repeatBlock(seed,end)
}
window.addEventListener('mouseup',releaseFill)
function repeatBlock([a,b,c,d],end){
 let source=order.slice(a,b+1).map(i=>D[i].slice(c,d+1))
 if(!confirm('按当前行序重复填充 '+(end-b)+' 行、'+(d-c+1)+' 列？隐藏行不变。')){pickRange(a,c,b,d);return}
 gridChange('拖动填充 '+(end-b)+' 行',()=>{for(let i=b+1;i<=end;i++)source[(i-b-1)%source.length].forEach((x,j)=>D[order[i]][c+j]=x)},true)
}
async function copyBlock(){
 let text
 gridCopy({preventDefault(){},clipboardData:{setData:(k,v)=>text=v}})
 try{await navigator.clipboard.writeText(text);tell('选区已复制')}catch{tell('请在选区按 Ctrl+C')}
}
function insertRow(){
 let i=order[rect()[0]]
 check(filterState.sort<0&&!Object.keys(filterState.cols).length,'请先取消排序及表头筛选，保证插入位置可见')
 check(D.length<50000&&(D.length+2)*H.length<=2000000,'工作表已满')
 gridChange('在原第 '+(i+1)+' 行上方插入',()=>{
 study.rows.splice(i,0,study.next++);D.splice(i,0,H.map(()=>''));filterState.base=filterState.base.map(v=>v>=i?v+1:v)
 },true)
 goCell(order.indexOf(i),0)
}
function selectionMenu(){
 modal('选区操作','<div class="pairActions">'+action('复制选区','dismiss();copyBlock()')+action('向下填充','dismiss();safe(fillDown)')+action('上方插入行','dismiss();safe(insertRow)')+action('删除所选行',"dismiss();safe(()=>gridStructure('删除选中行'))")+['填入','替换','结构','编码','填补'].map(t=>action(t,"dismiss();gridTool('"+t+"')")).join('')+action('清空内容',"dismiss();if(confirm('清空选中单元格？'))fillBlock('')")+'</div>')
}
