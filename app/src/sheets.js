// Tab actions always target the tab under the pointer, not the currently selected sheet.
let sheetClick,menuTarget=-1
function closeTabs(){
 clearTimeout(sheetClick)
 if($('tabMenu'))$('tabMenu').hidden=true
 menuTarget=-1
}
function sheetBar(){
 let el=$('sheetTabs');if(!el)return
 el.innerHTML=sheetList().map((s,i)=>'<button class="'+(i===bookIndex?'selected':'')+'" aria-pressed="'+(bookIndex===i)+'" title="'+attr(s.name+' · 双击重命名，右键管理，拖动排序')+'" draggable="true" data-tab="'+i+'" onclick="tabClick(event,'+i+')" ondblclick="event.preventDefault();closeTabs();safe(()=>renameSheet('+i+'))" oncontextmenu="tabContext(event,'+i+')" ondragstart="event.dataTransfer.setData(\'sf-sheet\',\''+i+'\')" ondragover="event.preventDefault()" ondrop="dropSheet(event,'+i+')">'+esc(s.name)+'</button>').join('')+action('＋ 工作表','sheetTools()')
 el.querySelector?.('.selected')?.scrollIntoView?.({block:'nearest',inline:'nearest'})
}
function tabClick(e,i){
 closeTabs();if(i===bookIndex)return
 if(!e.detail)return safe(()=>switchSheet(i))
 if(e.detail===1)sheetClick=setTimeout(()=>safe(()=>switchSheet(i)),280)
}
function tabContext(e,i){
 e.preventDefault();e.stopPropagation();closeTabs()
 if(busy||filePending)return
 let menu=$('tabMenu'),s=sheetList()[i];menuTarget=i
 let items=[['重命名','rename'],['复制工作表','copy'],['移动工作表…','move'],['导出工作表…','export'],['删除工作表…','delete']]
 menu.innerHTML='<div class="tabLabel">'+esc(s.name)+'</div>'+items.map(([label,key])=>'<button role="menuitem" '+(!book.length&&['move','delete'].includes(key)?'disabled title="至少保留一张工作表"':'')+' class="'+(key==='delete'?'danger':'')+'" onclick="safe(()=>tabAction(\''+key+'\'))">'+label+'</button>').join('')
 menu.hidden=false
 let r=e.currentTarget.getBoundingClientRect(),x=e.clientX||r.left,y=e.clientY||r.bottom
 menu.style.left=Math.max(4,Math.min(x,innerWidth-menu.offsetWidth-7))+'px'
 menu.style.top=Math.max(4,Math.min(y,innerHeight-menu.offsetHeight-7))+'px'
 menu.querySelector('button').focus({preventScroll:true})
}
function tabAction(key){
 let i=menuTarget;closeTabs();check(i>=0&&i<=book.length&&!busy&&!filePending,'请重新选择工作表')
 ;({rename:renameSheet,copy:duplicateSheet,move:chooseSheetPosition,export:exportSheet,delete:removeSheet})[key](i)
}
function nonActive(i){return i<bookIndex?i:i-1}
function finishSheets(){
 if($('modal').open)dismiss()
 closeTabs();touch();sheetBar()
}
function renameSheet(i=bookIndex){
 let s=sheetList()[i],v=prompt('工作表名称',s.name)?.trim()
 if(!v||v===s.name)return
 check(!sheetList().some((a,k)=>k!==i&&a.name===v),'已存在同名工作表')
 if(i===bookIndex)name=v;else book[nonActive(i)].name=v
 finishSheets()
}
function duplicateSheet(i=bookIndex){
 let l=sheetList(),s=l[i];check(l.length<20,'每个项目最多 20 张表')
 let label=s.name+' · 副本',n=1;while(l.some(x=>x.name===label))label=s.name+' · 副本 '+(++n)
 let title=prompt('新工作表名称',label)?.trim();if(!title)return
 check(!l.some(x=>x.name===title),'已存在同名工作表')
 let cp=structuredClone(s);cp.study.id=uid();cp.name=title
 check(JSON.stringify([...l,cp]).length<48000000,'工作簿容量不足')
 if($('modal').open)dismiss()
 book.push(cp);switchSheet(l.length)
}
function chooseSheetPosition(i){
 modal('移动「'+sheetList()[i].name+'」',lab('移至', '<select id="moveTab">'+sheetList().map((s,k)=>'<option value="'+k+'" '+(k===i?'selected':'')+'>第 '+(k+1)+' 位 · '+esc(s.name)+'</option>').join('')+'</select>')+action('移动',"safe(()=>moveSheet("+i+",+$('moveTab').value))",true))
}
function moveSheet(i,j){
 let list=sheetList(),active=list[bookIndex]
 check(Number.isInteger(i)&&Number.isInteger(j)&&list[i]&&list[j]&&!filePending&&!busy,'无法移动工作表')
 list.splice(j,0,list.splice(i,1)[0])
 bookIndex=list.indexOf(active);list.splice(bookIndex,1);book=list;finishSheets()
}
function dropSheet(e,j){
 let v=e.dataTransfer.getData('sf-sheet');if(!v)return
 e.preventDefault();e.stopPropagation();closeTabs();safe(()=>moveSheet(+v,j))
}
function exportSheet(i){
 let s=sheetList()[i],filename=s.name.replace(/\.(csv|xlsx)$/i,'').replace(/[\\/:*?"<>|]/g,'_')
 if(!confirm('将「'+s.name+'」全部 '+s.D.length+' 行导出到 Excel，包含筛选隐藏的行。继续吗？'))return
 let numeric=s.metadata.flatMap((m,j)=>m.level==='连续'?[j]:[])
 saveBlob(workbook([s.H,...s.D],numeric),filename+'.xlsx')
}
function removeSheet(i=bookIndex){
 check(!busy&&!filePending,'请等待正在进行的操作完成')
 if(!book.length)return tell('至少保留一张工作表')
 let s=sheetList()[i]
 if(!s||!confirm('删除工作表「'+s.name+'」？\n同时删除 '+s.D.length+' 行数据、'+s.figures.length+' 张图表和 '+s.reports.length+' 份分析结果。无法撤销。'))return
 if(i!==bookIndex){book.splice(nonActive(i),1);if(i<bookIndex)bookIndex--;finishSheets();return}
 let id=workId,key=diskKey,l=book.slice(),j=Math.min(i,l.length-1),p=l.splice(j,1)[0]
 if($('modal').open)dismiss()
 openProject({...p,others:l,workId:id,bookIndex:j});diskKey=key;finishSheets()
}
window.addEventListener('contextmenu',e=>{
 if(!e.target.closest?.('input,textarea,[contenteditable="true"]'))e.preventDefault()
 if(menuTarget>=0)closeTabs()
})
window.addEventListener('pointerdown',e=>{if(menuTarget>=0&&!e.target.closest('#tabMenu'))closeTabs()})
window.addEventListener('blur',closeTabs)
window.addEventListener('resize',closeTabs)
window.addEventListener('keydown',e=>{
 if(menuTarget<0)return
 if(['Escape','Tab'].includes(e.key))return closeTabs()
 if(!['ArrowUp','ArrowDown'].includes(e.key))return
 e.preventDefault();let items=[...$('tabMenu').querySelectorAll('button:not(:disabled)')],j=items.indexOf(document.activeElement)
 items[(j+(e.key==='ArrowDown'?1:-1)+items.length)%items.length].focus()
})

