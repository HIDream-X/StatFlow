// Workbook stores non-active sheets as independent projects; data never leaves the device.
const uid=()=>Date.now().toString(36)+'-'+Math.random().toString(36).slice(2)
let book=[],bookIndex=0,workId='',diskKey='',study={},nextTab=false
function freshStudy(){
 workId=uid();diskKey='';book=[];bookIndex=0;nextTab=false
 study={id:uid(),rev:uid(),filters:[],scales:[],review:{},rows:D.map((_,i)=>i+1),next:D.length+1}
 ensureKeys()
}
function ensureKeys(){for(let m of metadata)if(!m.key)m.key=uid()}
function validateStudy(p){
 if(!p.study)return
 let s=p.study
 check(typeof s.id==='string'&&typeof s.rev==='string'&&Array.isArray(s.rows)&&s.rows.length===p.D.length&&new Set(s.rows).size===p.D.length&&s.rows.every(Number.isSafeInteger)&&s.next>Math.max(...s.rows)&&Number.isSafeInteger(s.next)&&Array.isArray(s.filters)&&Array.isArray(s.scales)&&s.review&&typeof s.review==='object','工作表索引损坏')
 check(p.metadata.every(m=>typeof m.key==='string')&&new Set(p.metadata.map(m=>m.key)).size===p.H.length,'变量索引损坏')
}
function fromStudy(p){
 if(p.study)study=p.study
 else study={id:uid(),rev:uid(),filters:[],scales:[],review:{},rows:D.map((_,i)=>i+1),next:D.length+1}
 ensureKeys()
}
function sheetObject(){
 recordSettings()
 return {format:'statflow-4',versions,figures,chartState,name,sessionType,original,...snapshot(),isDemo,historyLog,reports,trial}
}
function workbookState(){
 let s=sheetObject()
 return {...s,workId,bookIndex,others:book}
}
function sheetList(){let l=book.slice();l.splice(bookIndex,0,sheetObject());return l}
function switchSheet(i){
 if(i===bookIndex||busy||filePending)return
 let l=sheetList(),next=l.splice(i,1)[0],key=diskKey,id=workId
 // Detach nested state before restoring to avoid accidental shared references.
 openProject({...next,others:l,workId:id,bookIndex:i})
 diskKey=key;touch()
}
function sheetTools(){
 let all=sheetList()
 modal('工作表',note('每张表保留独立的变量、筛选、图表与分析结果。整个工作簿保存在同一个项目内。')+
 '<div class="row">'+action('导入为新表','dismiss();addSheetFile()',true)+action('复制当前表','safe(()=>duplicateSheet(bookIndex))')+action('按选中样本拆分','safe(splitSheet)')+action('重命名','safe(()=>renameSheet(bookIndex))')+'</div>'+
 (book.length?box('合并至当前表','<p>追加要求列名相同。按键匹配以当前表为准，来源键必须唯一。不会修改来源表。</p><select id="fromSheet" onchange="refreshJoin()">'+book.map((s,i)=>'<option value="'+i+'">'+esc(s.name)+'</option>').join('')+'</select> '+action('追加全部行','safe(()=>combineSheet(true))')+'<div class="row"><label>本表键<select id="leftKey">'+opts(0)+'</select></label><label>来源键<select id="rightKey"></select></label>'+action('按键合并','safe(()=>combineSheet(false))')+'</div>'):'')+
 box('工作簿内容',table(['名称','行','列','分析','图表'],all.map(s=>[s.name,s.D.length,s.H.length,s.reports.length,s.figures.length])))+
 (book.length?action('删除当前工作表','safe(()=>removeSheet(bookIndex))'):''))
 if(book.length)refreshJoin()
}
function refreshJoin(){$('rightKey').innerHTML=book[+$('fromSheet').value].H.map((h,i)=>'<option value="'+i+'">'+esc(h)+'</option>').join('')}
function addSheetFile(){
 if(busy||filePending)return
 let e=document.createElement('input');e.type='file';e.accept='.csv,.xlsx'
 e.onchange=()=>{if(e.files.length)importAny(e,true)};e.click()
}
function attachSheet(a,label,meta){
 let old=sheetList(),id=workId,key=diskKey
 check(old.length<20&&JSON.stringify(old).length+JSON.stringify(a).length*2<48000000,'工作簿容量不足，请先另存或减少版本')
 init(a,label,false);newSession('import')
 if(meta)metadata=structuredClone(meta)
 book=old;bookIndex=old.length;workId=id;diskKey=key;reindex();touch();go(1)
}
function splitSheet(){
 let label=prompt('按当前纳入的 '+order.length+' 行新建数据表',name+' · 筛选')
 if(!label?.trim())return
 let m=metadata.map(v=>{let {formula,...rest}=v;return rest})
 attachSheet(structuredClone([H,...order.map(i=>D[i])]),label.trim(),m);dismiss()
}
function combineSheet(append){
 let s=book[+$('fromSheet').value],a=+$('leftKey').value,b=+$('rightKey').value
 if(append){
 let idx=H.map(h=>s.H.indexOf(h));check(idx.every(i=>i>=0)&&idx.length===s.H.length,'两表列名须一致')
 check(s.D.length+D.length<=50000&&(s.D.length+D.length+1)*H.length<=2000000,'合并超出容量')
 if(!confirm('追加 '+s.D.length+' 行？本表筛选条件继续生效。'))return
 dismiss();gridChange('追加表 '+s.name,()=>s.D.forEach(r=>{D.push(idx.map(j=>r[j]));study.rows.push(study.next++)}),true);return
 }
 let map=new Map(),ids=s.H.map((h,i)=>i).filter(i=>i!==b)
 for(let r of s.D){let v=r[b].trim();check(blankKind(v)==='有效'&&!map.has(v),'来源键空缺或重复，请选择唯一编号');map.set(v,r)}
 let hit=D.filter(r=>map.has(r[a].trim())).length
 check(hit&&ids.length&&ids.length+H.length<=512&&(ids.length+H.length)*(D.length+1)<=2000000,'没有匹配、来源列为空或超出容量')
 let names=ids.map(i=>s.name+' · '+s.H[i]);check(names.every(h=>!H.includes(h)),'生成列名重复')
 if(!confirm('匹配 '+hit+' / '+D.length+' 行。新增 '+ids.length+' 列，未匹配处留空。'))return
 dismiss();gridChange('合并 '+s.name+' · '+H[a],()=>{H.push(...names);metadata.push(...ids.map((j,i)=>({label:names[i],values:s.metadata[j].values,level:s.metadata[j].level,missing:s.metadata[j].missing||''})));D.forEach(r=>r.push(...ids.map(j=>map.get(r[a].trim())?.[j]??'')))},true)
}
function saveFilter(){
 let title=prompt('保存当前表头条件及排序。单独排除的样本不变。','筛选方案 '+(study.filters.length+1));if(!title?.trim())return
 study.filters.push({title:title.trim(),cols:Object.entries(filterState.cols).map(([i,v])=>[metadata[i].key,structuredClone(v)]),sort:metadata[filterState.sort]?.key,desc:filterState.desc,more:structuredClone(filterState.more||[])})
 touch();go(1)
}
function loadFilter(i){
 if(i==='')return
 if(i==='clear')return clearGrid()
 if(i==='save')return saveFilter()
 if(i==='remove'){if(confirm('清空本表已保存的筛选方案？')){study.filters=[];touch();go(1)}return}
 let f=study.filters[+i],cols={}
 for(let [key,v] of f.cols){let j=metadata.findIndex(m=>m.key===key);check(j>=0,'筛选变量已被移除');cols[j]=structuredClone(v)}
 gridChange('应用筛选 · '+f.title,()=>{filterState.cols=cols;filterState.sort=metadata.findIndex(m=>m.key===f.sort);filterState.desc=f.desc;filterState.more=structuredClone(f.more||[])},false,true)
}
function schemeMenu(){return '<select title="保存或切换条件" onchange="let v=this.value;this.selectedIndex=0;safe(()=>loadFilter(v))"><option value="">筛选方案</option>'+study.filters.map((f,i)=>'<option value="'+i+'">'+esc(f.title)+'</option>').join('')+'<option value="save">＋ 保存当前条件</option><option value="clear">清除当前筛选</option>'+(study.filters.length?'<option value="remove">移除全部方案…</option>':'')+'</select>'}
function sortRows(){
 let old=[[filterState.sort,filterState.desc],...(filterState.more||[]).map(([key,desc])=>[metadata.findIndex(m=>m.key===key),desc])]
 modal('多列排序',note('优先按第一列排序，同值记录再按下一列排序。仅改变表格显示顺序。')+[0,1,2].map(i=>'<div class="row"><label>第 '+(i+1)+' 级<select id="sortK'+i+'"><option value="-1">无</option>'+opts(old[i]?.[0]??-1)+'</select></label>'+selectLab('sortD'+i,['升序','降序'],old[i]?.[1]?'降序':'升序')+'</div>').join('')+action('应用','safe(applySort)',true))
}
function applySort(){
 let a=[0,1,2].map(i=>[+$('sortK'+i).value,!!$('sortD'+i).selectedIndex]).filter(([j])=>j>=0)
 check(new Set(a.map(r=>r[0])).size===a.length,'请勿重复指定同一列')
 dismiss();gridChange('多列排序',()=>{filterState.sort=a[0]?.[0]??-1;filterState.desc=a[0]?.[1]||false;filterState.more=a.slice(1).map(([j,d])=>[metadata[j].key,d])},false,true)
}
function compareRest(a,b){for(let [id,desc] of filterState.more||[]){let j=metadata.findIndex(m=>m.key===id);if(j>=0){let diff=compareCell(D[a][j],D[b][j]);if(diff)return diff*(desc?-1:1)}}return a-b}
function anonymousExport(){
 modal('导出去标识数据',note('仅导出勾选列和当前纳入行，默认取消勾选常见标识、文本与联系方式。请复核间接身份信息。导出不含项目历史及原表。')+
 '<div class="choices4">'+H.map((h,i)=>'<label><input type="checkbox" class="publicField" value="'+i+'" '+(!['标识','文本','日期'].includes(metadata[i].level)&&!/姓名|电话|手机|号码|住址|地址|邮箱|微信|账号|ip|编号|序号|学号|时间|联系|身份证|^id$/i.test(h)?'checked':'')+'>'+esc(h)+'</label>').join('')+'</div>'+action('导出 Excel','safe(publicSheet)',true))
}
function publicSheet(){
 let ids=[...document.querySelectorAll('.publicField:checked')].map(e=>+e.value)
 check(ids.length,'请至少选择一列');saveBlob(workbook([H,...active()].map(r=>ids.map(i=>r[i])),[]),'去标识工作表.xlsx');dismiss()
}
