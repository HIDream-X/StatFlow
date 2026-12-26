function chosenScale(){
 let a=scaleFields(),title=$('scaleName').value.trim(),lo=+$('low').value,hi=+$('high').value
 check(title&&number($('low').value)&&number($('high').value)&&lo<hi,'请检查名称及计分上下限')
 check(a.every(validNum),'量表题项需要有序或连续数值变量')
 return {title,lo,hi,op:$('aggregate').value,ids:a.map(j=>metadata[j].key),reverse:a.filter(j=>$('reverse'+j).checked).map(j=>metadata[j].key)}
}
function registerScale(){
 let s=chosenScale(),i=study.scales.findIndex(v=>v.title===s.title)
 if(i>=0&&!confirm('更新同名量表定义？已有得分列仍使用生成时的公式。'))return
 remember();if(i<0)study.scales.push(s);else study.scales[i]=s
 touch();trace('保存量表定义 · '+s.title);go(18);loadScale(i<0?study.scales.length-1:i)
}
function resolveScale(s){
 let a=s.ids.map(k=>metadata.findIndex(m=>m.key===k));check(a.length>=2&&a.every(validNum),'源题项已删除或类型发生变化，请重建量表')
 return a
}
function loadScale(i){
 let s=study.scales[i],a=resolveScale(s)
 $('scaleName').value=s.title;$('aggregate').value=s.op;$('low').value=s.lo;$('high').value=s.hi
 document.querySelectorAll('.scale').forEach(el=>{let j=+el.value;el.checked=a.includes(j);$('reverse'+j).checked=s.reverse.includes(metadata[j].key)})
}
function scaleLibrary(){
 let items=metadata.flatMap((m,j)=>m.formula?[j]:[])
 return (study.scales.length?box('已保存量表',study.scales.map((s,i)=>'<div class="row">'+action(s.title+' · '+s.ids.length+' 题','safe(()=>loadScale('+i+'))')+action('移除定义','dropScale('+i+')')+'</div>').join('')):'')+(items.length?box('可重新计算的得分列',items.map(j=>'<div class="row">'+action('重算 '+H[j],'safe(()=>renewScore('+j+'))')+'<small>'+esc(metadata[j].values)+(metadata[j].formula.rev!==study.rev?' · 数据版本有变动，请核对':'')+'</small></div>').join('')):'')
}
function dropScale(i){remember();study.scales.splice(i,1);touch();go(18)}
function valuesFor(s){
 let a=resolveScale(s)
 return cleanRows().map((row,i)=>{
 if(excluded.has(i)||a.some(j=>!number(row[j])))return ''
 let b=a.map(j=>{let x=+row[j];check(x>=s.lo&&x<=s.hi,'数据行 '+(i+1)+' · '+H[j]+' 超出范围');return s.reverse.includes(metadata[j].key)?s.lo+s.hi-x:x})
 return String(s.op==='均值'?mean(b):sum(b))
 })
}
function renewScore(j){
 let s=metadata[j].formula,v=valuesFor(s),diff=v.filter((x,i)=>D[i][j]!==x).length
 if(diff&&!confirm('将更新 '+diff+' 行。未纳入分析或含缺失的样本会留空。确定重算？'))return
 remember();D.forEach((r,i)=>r[j]=v[i]);syncRows();change('重算得分 · '+H[j]+' · '+diff+' 行');s.rev=study.rev;go(18)
}
function scoreScale(){
 let s=chosenScale(),v=valuesFor(s),desc=s.op+' '+resolveScale(s).map(j=>H[j]+(s.reverse.includes(metadata[j].key)?'（反）':'')).join('、')+'，范围 '+s.lo+'～'+s.hi
 appendCol(s.title,v,desc);metadata.at(-1).formula={...s,rev:study.rev}
 if(!study.scales.some(a=>a.title===s.title))study.scales.push(s)
}
function reviewCases(limit=60){
 let duration=H.findIndex(h=>/所用时间|作答时长|答题时长/.test(h)),id=metadata.findIndex(m=>m.level==='标识'),values=cleanRows(),dupes=new Map(),out=[]
 if(id>=0)for(let row of values)dupes.set(row[id],(dupes.get(row[id])||0)+1)
 let ordered=metadata.flatMap((m,j)=>m.level==='有序'?[j]:[])
 values.forEach((r,i)=>{
 let status=study.review[study.rows[i]]||'',why=[]
 if(status==='待复核')why.push('已标记')
 if(duration>=0&&durationValue(r[duration])<limit)why.push('用时不足 '+limit+' 秒')
 if(id>=0&&blankKind(r[id])==='有效'&&dupes.get(r[id])>1)why.push('标识重复')
 if(r.filter(v=>blankKind(v)==='空白').length/r.length>=.3)why.push('空白达 30%')
 if(ordered.length>=5&&ordered.every(j=>r[j]===r[ordered[0]]&&number(r[j])))why.push('全部有序题同值')
 if(isDemo&&number(r[6])&&+r[6]<0)why.push('金额为负')
 if(why.length||status)out.push([i,id>=0?r[id]:'',why.join('、')||'人工记录',status||'未处理'])
 })
 return out
}
let reviewLimit=60,reviewPage=0,onlyPending=true
function quality(reset=true){
 if(reset){reviewPage=0;onlyPending=true}
 let pending=reviewCases(reviewLimit),a=pending.filter(r=>!onlyPending||['待复核','未处理'].includes(r[3])),n=Math.ceil(a.length/40)
 reviewPage=Math.max(0,Math.min(reviewPage,n-1))
 let page=a.slice(reviewPage*40,reviewPage*40+40)
 modal('问卷质量复核',note('工作表共 '+D.length+' 条，命中规则或人工标记 '+pending.length+' 条。提示仅供核对，不自动删除数据。')+
 '<div class="row"><label>最低作答秒数 <input id="reviewTime" type="number" min="0" value="'+reviewLimit+'" style="width:82px"></label>'+action('更新','reviewLimit=Math.max(0,+$(\'reviewTime\').value||0);reviewPage=0;quality(false)')+action(onlyPending?'查看全部':'仅待处理','onlyPending=!onlyPending;reviewPage=0;quality(false)')+action('缺失概览','dismiss();missingDialog()')+'</div>'+
 '<table><tr><th>数据行</th><th>标识</th><th>复核原因</th><th>处理</th></tr>'+page.map(([i,id,why,s])=>'<tr><td>'+action((i+1)+(excluded.has(i)?' · 已排除':''),'reviewRow('+i+')')+'</td><td>'+esc(id)+'</td><td>'+esc(why)+'</td><td><select onchange="reviewStatus('+i+',this.value)">'+['未处理','待复核','已核对','排除'].map(v=>'<option '+(v===s?'selected':'')+'>'+v+'</option>').join('')+'</select></td></tr>').join('')+'</table>'+
 (n?'<div class="row">'+(reviewPage?action('上一页','reviewPage--;quality(false)'):'')+(reviewPage+1)+' / '+n+(reviewPage+1<n?action('下一页','reviewPage++;quality(false)'):'')+'</div>':'<p>当前没有待复核记录。</p>'))
}
function reviewRow(i){modal('数据行 '+(i+1),action('返回复核','quality(false)')+(!excluded.has(i)?action('在表中定位','dismiss();locateRow('+i+',0)'):'')+table(['变量','原始值'],H.map((h,j)=>[h,D[i][j]])))}
function reviewStatus(i,s){
 let key=study.rows[i],was=study.review[key]
 if(s==='排除'||was==='排除'){
 if(s==='排除'&&(!confirm('单独排除数据行 '+(i+1)+'？原始记录将保留。')||filterState.base.includes(i)))return quality(false)
 gridChange('复核数据行 '+(i+1)+' · '+s,()=>{filterState.base=s==='排除'?[...filterState.base,i]:filterState.base.filter(v=>v!==i);study.review[key]=s})
 }else{remember();study.review[key]=s;touch();trace('复核数据行 '+(i+1)+' · '+s)}
 quality(false)
}
