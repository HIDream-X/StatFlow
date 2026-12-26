// Non-destructive questionnaire filters. Row positions are always original positions.
function blankKind(v){
 let t=String(v??'').trim()
 if(/^(?:\(跳过\)|（跳过）|\[跳过\])$/.test(t))return '跳答'
 return !t||/^(?:\(空\)|（空）|\(未填\)|（未填）)$/.test(t)?'空白':'有效'
}
function durationValue(s){
 let t=String(s).trim()
 if(number(t))return +t
 let m=t.match(/^(?:(\d+)分(?:钟)?)?(\d+(?:\.\d+)?)秒$/)
 return m?60*Number(m[1]||0)+Number(m[2]):NaN
}
function delimiter(j){
 for(let s of ['┋','|','┇','；',';'])if(D.some(r=>r[j]?.includes(s)))return s
 return ''
}
function splitOptions(s,sep){
 return blankKind(s)==='有效'?unique((sep?s.split(sep):[s]).map(t=>t.trim()).filter(t=>blankKind(t)==='有效')):[]
}

function emptyFilter(){return {cols:{},base:[...excluded],sort:-1,desc:false,widths:{},frozen:0}}
let filterState,order=[],pick=null,pop,dragging=false
function fsave(){return filterState}
function fload(p){
 filterState=emptyFilter()
 if(!p?.cols||!Array.isArray(p.base))return
 let valid=j=>Number.isInteger(+j)&&+j>=0&&+j<H.length
 filterState.more=Array.isArray(p.more)?p.more.filter(v=>Array.isArray(v)&&typeof v[0]==='string'):[];filterState.frozen=Number.isInteger(p.frozen)?Math.max(0,Math.min(p.frozen,H.length,5)):0
 filterState.base=p.base.filter(i=>Number.isInteger(i)&&i>=0&&i<D.length)
 for(let [j,q] of Object.entries(p.cols))if(valid(j)&&q&&typeof q.op==='string'&&Array.isArray(q.values)&&q.values.every(v=>typeof v==='string'))filterState.cols[+j]={op:q.op,a:String(q.a??''),b:String(q.b??''),sep:String(q.sep??''),values:q.values}
 if(valid(p.sort)){filterState.sort=+p.sort;filterState.desc=!!p.desc}
 for(let [j,w] of Object.entries(p.widths||{}))if(valid(j)&&w>=90&&w<=700)filterState.widths[+j]=+w
 syncRows()
}
function keysFor(v,sep){
 let k=blankKind(v)
 return k==='有效'?(sep?splitOptions(v,sep):[v]).map(x=>'='+x):[k]
}
function matches(q){
 let {op,a,b,sep}=q,S=new Set(q.values)
 if(op==='勾选')return v=>keysFor(v,sep).some(k=>S.has(k))
 return v=>{
 if(blankKind(v)!=='有效')return false
 if(op==='包含')return v.includes(a)
 if(op==='不包含')return !v.includes(a)
 if(op==='互斥冲突'){let t=splitOptions(v,sep);return t.length>1&&t.some(s=>s.includes(a))}
 let x=durationValue(v),y=durationValue(a)
 if(op==='等于'||op==='不等于')return (Number.isFinite(x)&&Number.isFinite(y)?x===y:v===a)===(op==='等于')
 return op==='大于'?x>y:op==='大于等于'?x>=y:op==='小于'?x<y:op==='小于等于'?x<=y:x>=y&&x<=durationValue(b)
 }
}
function excludedBy(skip=-1){
 let out=new Set(filterState.base)
 for(let [j,q] of Object.entries(filterState.cols))if(+j!==skip){
 let ok=matches(q);D.forEach((r,i)=>{if(!out.has(i)&&!ok(r[j]))out.add(i)})
 }
 return out
}
function syncRows(){excluded=excludedBy()}
function gridChange(s,fn,data=false,reset=false){
 remember();fn();syncRows();if(data)trial=[]
 change(s,data);pick=null;if(reset){page=0;if(mode===1)$('viewport').scrollTop=0}
 if(mode!==1)go(1);else preview(false)
}
function setCol(j,q){
 gridChange(q?'筛选 '+H[j]+' · '+q.op+' '+(q.op==='勾选'?q.values.length+' 项':[q.a,q.b].join(' ')):'清除筛选 · '+H[j],()=>{
 if(q)filterState.cols[j]=q;else delete filterState.cols[j]
 },false,true)
}
function clearGrid(all=false){gridChange(all?'恢复全部数据':'清除表头筛选',()=>{filterState.cols={};if(all)filterState.base=[]},false,true)}
function gridSort(j,desc){gridChange('调整显示顺序',()=>{filterState.more=[];filterState.sort=j;filterState.desc=desc},false,true)}
function compareCell(a,b){
 let x=durationValue(a),y=durationValue(b)
 if(Number.isFinite(x)&&Number.isFinite(y))return x-y
 if(Number.isFinite(x)!==Number.isFinite(y))return Number.isFinite(x)?-1:1
 return a.localeCompare(b,'zh-CN',{numeric:true})
}
function exampleRule(i){
 let c=teaCols()
 if(!c)return
 if(i===2)setCol(c.buy,{op:'互斥冲突',a:'均未购买',b:'',values:[],sep:delimiter(c.buy)})
 else gridChange('筛选女性学生',()=>{for(let [j,v] of [[c.sex,'B.女'],[c.job,'A.学生']])filterState.cols[j]={op:'勾选',sep:'',values:['='+v]}},false,true)
}
function popup(title,html,submit,anchor){
 let el=$('gridDialog')
 el.innerHTML='<h2>'+esc(title)+'</h2>'+html+'<div id="gridError"></div><div class="row foot">'+action('取消',"closeGrid()")+action('确定','gridSubmit('+submit+')',true)+'</div>'
 el.style.cssText='';el.showModal()
 if(anchor){
 let r=anchor.getBoundingClientRect()
 el.style.margin='0';el.style.left=Math.max(4,Math.min(innerWidth-el.offsetWidth-10,r.right-el.offsetWidth))+'px'
 el.style.top=Math.max(4,Math.min(innerHeight-el.offsetHeight-10,r.bottom+4))+'px'
 }
}
function closeGrid(){$('gridDialog').close()}
function colPopup(j,el){
 let q=filterState.cols[j],sep=delimiter(j),f=filterState
 pop={j,sep:q?q.sep:sep,allSep:sep,values:new Set(q?.values),skip:excludedBy(j)}
 let ops=['勾选','包含','不包含','等于','不等于','大于','大于等于','小于','小于等于','介于',...(sep?['互斥冲突']:[])]
 let click=s=>'closeGrid();'+s
 popup(H[j],'<div class="row">'+action('升序',click('gridSort('+j+',false)'))+action('降序',click('gridSort('+j+',true)'))+
 (f.sort===j?action('取消排序',click('gridSort(-1,false)')):'')+(q?action('清除此列',click('setCol('+j+',null)')):'')+'</div>'+
 '<div class="row"><select id="gridOp" onchange="showOp()">'+ops.map(x=>'<option '+(x===q?.op?'selected':'')+'>'+x+'</option>').join('')+'</select>'+
 (sep?'<label><input type="checkbox" '+(pop.sep?'checked':'')+' onchange="pop.sep=this.checked?pop.allSep:\'\';valueList(true)">拆分多选项</label>':'')+'</div>'+
 '<div id="gridChecks"><input id="gridQuery" type="search" placeholder="搜索后勾选，或全选搜索结果" oninput="paintValues()"><label><input id="gridAll" type="checkbox" onchange="checkShown(this.checked)">全选当前结果</label><button onclick="pop.values=new Set(pop.shown);paintValues()">仅选搜索结果</button><div id="gridList"></div><div id="gridCount"></div></div>'+
 '<div id="gridCompare"><input id="gridA" placeholder="输入条件值" value="'+attr(q?.a??'')+'"><input id="gridB" placeholder="上限（含）" value="'+attr(q?.b??'')+'"><small>时长按秒比较。互斥冲突请输入“均未购买”等排他项的关键词。</small></div>', 'acceptCol',el)
 valueList(q?.op!=='勾选');showOp()
}
function showOp(){
 let op=$('gridOp').value
 $('gridChecks').hidden=op!=='勾选';$('gridCompare').hidden=op==='勾选';$('gridB').hidden=op!=='介于'
}
function valueList(reset){
 let p=pop,counts=new Map()
 D.forEach((r,i)=>{for(let k of keysFor(r[p.j],p.sep))counts.set(k,(counts.get(k)||0)+Number(!p.skip.has(i)))})
 p.counts=counts;p.keys=[...counts.keys()].sort((a,b)=>compareCell(a.slice(1),b.slice(1)))
 if(reset)p.values=new Set(p.keys)
 paintValues()
}
function keyText(k){return k.startsWith('=')?k.slice(1):'（'+k+'）'}
function paintValues(start=0){
 let p=pop,s=$('gridQuery').value.toLowerCase()
 p.shown=p.keys.filter(k=>keyText(k).toLowerCase().includes(s))
 $('gridList').innerHTML=p.shown.slice(start,start+150).map((k,i)=>'<label><input type="checkbox" onchange="tickValue('+(start+i)+',this.checked)" '+(p.values.has(k)?'checked':'')+'><span>'+esc(keyText(k))+'</span><small>'+p.counts.get(k)+'</small></label>').join('')+
 (start?action('上一组','paintValues('+(start-150)+')'):'')+(p.shown.length>start+150?action('下一组','paintValues('+(start+150)+')'):'')
 $('gridList').scrollTop=0;updateChecks()
}
function tickValue(i,on){let k=pop.shown[i];if(on)pop.values.add(k);else pop.values.delete(k);updateChecks()}
function checkShown(on){for(let k of pop.shown)if(on)pop.values.add(k);else pop.values.delete(k);paintValues()}
function updateChecks(){
 let p=pop,n=p.shown.filter(k=>p.values.has(k)).length
 $('gridAll').checked=n>0&&n===p.shown.length;$('gridAll').indeterminate=n>0&&n<p.shown.length
 $('gridCount').textContent='已选 '+p.values.size+' / '+p.keys.length+' 项 · 搜索范围外保留勾选'
}
function acceptCol(){
 let {j,sep,values,keys}=pop,op=$('gridOp').value,a=$('gridA').value.trim(),b=$('gridB').value.trim()
 check(op==='勾选'?values.size>0:a,'请勾选至少一项或输入条件')
 if(op==='互斥冲突')check(sep,'请开启拆分多选项')
 if(['大于','小于','大于等于','小于等于','介于'].includes(op))check(Number.isFinite(durationValue(a))&&(op!=='介于'||durationValue(b)>=durationValue(a)),'请输入有效数值，上限不能小于下限')
 closeGrid();setCol(j,op==='勾选'&&keys.every(k=>values.has(k))?null:{op,a,b,sep,values:op==='勾选'?[...values]:[]})
}

function gridSubmit(fn){try{fn()}catch(e){if($('gridDialog')?.open)$('gridError').textContent=e.message;else tell(e.message)}}
