// A chart selection is ordered. Roles are inferred for grouped plots, otherwise they follow the chip order.
let selectedFields=[],panelStyles={},panelOrder=[],activePanel='',rendered=[],currentJob=null,layoutTip='',lockedType=false
let graphHistory=new Map(),historyKey='',renderJob=null
const configControls=['iqrRule','metric','binCount','errType','smooth','multiSep','valueMode','pStat','pSort','catLimit','xlabel','ylabel','xLow','xHigh','yLow','yHigh','xStep','yStep']
const styleIds=plotIds.filter(i=>!['autoPlot','plotX','plotY','plotZ','chartType',...configControls].includes(i))
const captureStyle=()=>Object.fromEntries(styleIds.map(id=>[id,boolIds.includes(id)?$(id).checked:$(id).value]))
function loadStyle(value){
 if(!value)return
 for(let id of styleIds)if(value[id]!=null){if(boolIds.includes(id))$(id).checked=!!value[id];else $(id).value=value[id]}
}
function applyFieldOrder(order,auto=true){
 selectedFields=unique(order.map(Number).filter(j=>Number.isInteger(j)&&j>=0&&j<H.length))
 let [a=-1,b=-1,z=-1]=selectedFields
 let t=$('chartType').selectedIndex
 if(auto&&!lockedType){
  t=suggestions(a,b)[0]
  if(selectedFields.length>2&&selectedFields.filter(validNum).length===1&&selectedFields.some(j=>!validNum(j)))t=18
  $('chartType').selectedIndex=t
 }
 if([2,15,18].includes(t)&&b>=0&&validNum(a)&&!validNum(b))[a,b]=[b,a]
 $('plotX').value=String(a);$('plotY').value=String(matrixKind(t)||hasTwo(t)?b:-1);$('plotZ').value=String(t===19?z:-1)
 $('autoPlot').selectedIndex=+lockedType
 modelColumns=matrixKind(t)?selectedFields.slice():[]
}
function addPlotField(j,target){
 j=+j;if(!H[j]||metadata[j].level==='标识')return tell('标识列仅用于定位记录')
 let fields=sourceLink&&sourceLink.m!==7?[]:[...selectedFields]
 let index=typeof target==='number'?target:['plotX','plotY','plotZ'].indexOf(target)
 if(fields.includes(j)){
 if(index>=0&&index<fields.length)return swapChips(fields.indexOf(j),index)
 return tell('已经选择该变量，拖动标签可调整顺序')
 }
 if(index>=0&&index<fields.length)fields[index]=j;else fields.push(j)
 if(fields.length>12)return tell('每次最多选择 12 个绘图变量')
 changeSelection(fields)
}
function changeSelection(fields){
 sourceLink=null;chosenCases.clear();panelOrder=[];activePanel='';panelStyles={}
 if(!fields.length){lockedType=false;$('composeMode').selectedIndex=0}
 applyFieldOrder(fields);updateChart()
}
function swapChips(i,j){
 if(i===j||i<0||j<0)return
 let v=[...selectedFields];v.splice(j,0,v.splice(i,1)[0]);changeSelection(v)
}
function dropVariable(e){
 e.preventDefault();let el=e.target.closest?.('[data-chip]'),i=el?+el.dataset.chip:-1,src=e.dataTransfer.getData('sf-chip'),field=e.dataTransfer.getData('sf')
 if(src!=='')return swapChips(+src,i<0?selectedFields.length-1:i)
 if(field!=='')addPlotField(+field,i)
}
function removeVariable(i){changeSelection(selectedFields.filter((_,k)=>k!==i))}
function smartPlot(push=true){
 sourceLink=null;chosenCases.clear();lockedType=!!$('autoPlot').selectedIndex
 applyFieldOrder(['plotX','plotY','plotZ'].map(id=>+$(id).value))
 push?updateChart():draw()
}
function setKind(i){
 let t=$('chartType').selectedIndex
 if(sourceLink&&sourceLink.m!==7&&t!==i)selectedFields=[]
 if(t!==i){sourceLink=null;activePanel='';panelStyles={};panelOrder=[];chosenCases.clear();$('composeMode').selectedIndex=0}
 lockedType=true;$('chartType').selectedIndex=i;applyFieldOrder(selectedFields,false)
 updateChart()
}
function roleChips(t){
 let ids=selectedFields,nums=ids.filter(validNum),cats=ids.filter(i=>!validNum(i))
 if(sourceLink&&sourceLink.m!==7)return '<span class="linked">'+esc(sourceLink.name)+'</span>'+action('解除关联','changeSelection([])')
 let group=[5,18,15,2].includes(t)&&cats.length&&nums.length&&cats.every(j=>!delimiter(j))
 let labels=roleNames(t)
 return ids.map((j,i)=>{
 let label=''
 if(group)label=validNum(j)?'数值':cats.indexOf(j)===0?'分组':'分面'
 else if(t===19)label=['横轴','纵轴','大小'][i]||'纵轴'
 else if(hasTwo(t))label=i===0?labels[0]:labels[1]
 else if(matrixKind(t))label='变量'
 let name=metadata[j].label||H[j]
 return '<div class="varTag" draggable="true" data-chip="'+i+'" ondragstart="event.dataTransfer.setData(\'sf-chip\',\''+i+'\')" title="'+attr(name+' · 拖动排序，可拖入新变量替换')+'">'+(label?'<small>'+esc(label)+'</small>':'')+'<span>'+esc(name)+'</span><button title="移除变量" aria-label="移除 '+attr(name)+'" onclick="removeVariable('+i+')">×</button></div>'
 }).join('')+(ids.length<12?'<span class="dropHint">'+(ids.length?'＋ 拖入变量':'单击左侧变量或拖到这里')+'</span>':'')
}
function units(j,R){
 let h=H[j],a=R.map(r=>r[j]).filter(number).map(Number)
 if(!a.length)return ''
 let min=Math.min(...a),max=Math.max(...a)
 let name=h.match(/(?:[（(【[]\s*)(元|万元|分钟|秒|小时|天|月|岁|米|cm|kg|g|%|分|次)[\]）)】]/i)?.[1]
 if(!name)name=/金额|费用|生活费|月费|花费|价格.*元|收入|支出|元$/.test(h)?'元':h.match(/分钟|小时|秒|天数|月数|次数|年龄|千克|厘米|%/)?.[0]
 if(name)return 'unit:'+name.toLowerCase()
 if((metadata[j].level==='有序'||min===1&&[4,5,7].includes(max))&&min>=0&&max<=11&&a.every(Number.isInteger))return 'scale:'+min+':'+max
 return ''
}
function buildJobs(R){
 let t=$('chartType').selectedIndex,fields=selectedFields.slice(),m=$('composeMode').selectedIndex
 let jobs=[],suggested='',force=m===1,splitting=m>1
 function add(type,ids,extra={}){
 let key=JSON.stringify([type,ids,extra.facet??null])
 jobs.push({t:type,ids,key,...extra})
 }
 function same(ids){
 if(force||ids.length<=1)return true
 let u=ids.map(j=>units(j,R));return !!u[0]&&u.every(v=>v===u[0])
 }
 function collect(type,ids,ok,prefix=[],extra={}){
 let together=ids.length>1&&ok&&!splitting
 if(together)add(type,[...prefix,...ids],{...extra,combine:true})
 else for(let j of ids)add(type,[...prefix,j],extra)
 }
 let [a,b,z]=fields,values=fields.filter(validNum),cats=fields.filter(i=>!validNum(i))
 let groupable=cats.every(j=>!delimiter(j)&&unique(R.map(r=>r[j]).filter(v=>blankKind(v)==='有效')).length<=12)
 let own=j=>delimiter(j)?8:validNum(j)?5:0
 if(!fields.length||sourceLink&&sourceLink.m!==7||matrixKind(t))add(t,fields)
 else if([5,18,2,15].includes(t)&&values.length&&cats.length&&(!groupable||m===3)){
 for(let j of fields)add(own(j),[j])
 }else if([5,18,2,15].includes(t)&&values.length&&cats.length&&m!==3){
 let [group,...facets]=cats
 if(facets.length){
 let subsets=new Map()
 for(let r of R)if(facets.every(j=>blankKind(r[j])==='有效')){let tuple=facets.map(j=>r[j]);subsets.set(JSON.stringify(tuple),tuple)}
 check(subsets.size&&subsets.size<=12,'分面组合需在 1 至 12 组之间，请先筛选样本')
 for(let tuple of subsets.values()){
 let label=tuple.map((v,i)=>H[facets[i]]+' · '+labelCell(facets[i],v)).join(' / ')
 for(let j of values)add(t===5?18:t,[group,j],{facet:[facets,tuple],label})
 }
 suggested='按 '+facets.map(i=>H[i]).join('、')+' 分面'
 }else for(let j of values)add(t===5?18:t,[group,j])
 }else if([2,15,18].includes(t)&&fields.length>=2&&(!cats.length&&t!==15||t===18)){
 for(let y of fields.slice(1))add(t,[a,y])
 }else if(t===20&&values.length>=3&&values.length===fields.length){
 check(same(values),'雷达图需要同量纲指标。确认可比后可选择合并绘制。')
 add(20,values,{scores:true,combine:true})
 }else if([1,5,7,17,15,20].includes(t)&&fields.length>1){
 if(values.length)collect(t,values,same(values),[],{scores:t===15||t===20})
 for(let j of cats)add(own(j),[j])
 }else if([0,9,16].includes(t)&&fields.length>1){
 let sets=fields.map(i=>new Set(R.map(r=>r[i]).filter(v=>blankKind(v)==='有效')))
 let comparable=sets.every(s=>s.size<=40&&[...s].some(v=>sets[0].has(v)))
 collect(t,fields,comparable||force)
 }else if(hasTwo(t)){
 let prefix=t===19?[a,b]:[a],rest=fields.slice(prefix.length)
 if(!rest.length)add(t,fields)
 else if(t===3&&rest.length>1){
 let ys=rest.filter(validNum)
 if(ys.length)collect(3,ys,same(ys),prefix)
 for(let j of rest.filter(j=>!validNum(j)))add(own(j),[j])
 }
 else for(let j of rest)add(t,[...prefix,j])
 }else for(let j of fields)add(t,[j])
 check(jobs.length<=12,'最多并列 12 张图，请减少分面或变量')
 let shared=jobs.length>1&&(m===2||m===0&&jobs.some(j=>j.facet))&&jobs.every(s=>s.t===jobs[0].t)&&[1,5,7,17,18,3].includes(jobs[0].t)
 if(shared){
 let yids=unique(jobs.map(s=>s.ids.at(-1)))
 if(same(yids)){
 let lo=Infinity,hi=-Infinity
 for(let j of yids)for(let r of R)if(number(r[j])){lo=Math.min(lo,+r[j]);hi=Math.max(hi,+r[j])}
 if(hi>lo){
 if(t===17){let padding=Math.max(...yids.map(j=>{let a=R.map(r=>r[j]).filter(number).map(Number);return (3.18*(+$('smooth').value||1)*sd(a)*a.length**(-.2))||0}));lo-=padding;hi+=padding}
 jobs.forEach(j=>j.extent=[lo,hi])
 }
 suggested=(suggested?suggested+' · ':'')+'分面使用共同的数值范围'
 }else suggested='量纲未确认，使用独立刻度'
 }
 if(jobs.length>1&&!suggested)suggested=force?'当前变量或图形不适合合并，已分开绘制。':m===3?'每幅图独立显示':'分别绘制，点击子图编辑外观。'
 if(jobs.some(j=>j.combine)&&jobs.length===1)suggested='同图比较 · '+(force?'请确认量纲与取值范围可比':'共用数值轴')
 layoutTip=suggested
 let index=k=>panelOrder.includes(k)?panelOrder.indexOf(k):100
 return jobs.sort((a,b)=>index(a.key)-index(b.key))
}
function changeBoard(){
 panelOrder=[];panelStyles={};activePanel='';chosenCases.clear();updateChart()
}
function movePanel(from,to){
 if(from===to||!rendered[from]||!rendered[to])return
 let a=rendered.map(r=>r.key);a.splice(to,0,a.splice(from,1)[0]);panelOrder=a;updateChart()
}
function choosePanel(i){
 let r=rendered[i];if(!r||r.key===activePanel)return
 activePanel=r.key;loadStyle(panelStyles[r.key]||r.style);draw()
}
function copyAllStyles(){
 let {chartName,caption,subTitle,...style}=captureStyle()
 for(let p of rendered)panelStyles[p.key]={...p.style,...style}
 updateChart()
}
function changeActive(e){
 let idx=e.target.closest?.('[data-panel]')?.dataset.panel
 if(idx!=null&&+idx!==rendered.findIndex(r=>r.key===activePanel)){
 let h=e.target.closest?.('[data-hit]'),item=h?hits[+h.dataset.hit]:null
 choosePanel(+idx);if(item)selectHits([item],e.ctrlKey||e.metaKey);return
 }
 hitClick(e)
}
function reorderDrop(e){
 let v=e.dataTransfer.getData('sf-panel'),p=e.target.closest?.('[data-panel]')
 if(v===''||!p)return
 e.preventDefault();e.stopPropagation();movePanel(+v,+p.dataset.panel)
}


function jobTitle(j){
 if(j.label)return j.label+' · '+H[j.ids.at(-1)]
 if(j.combine||j.scores)return kinds[j.t]+' · '+j.ids.map(i=>H[i]).join('、')
 return ''
}
function plot(){
 let rows=analysisRows(),mapping=D.map((_,i)=>i).filter(i=>!excluded.has(i)),jobs=buildJobs(rows)
 let style=captureStyle(),active=jobs.some(j=>j.key===activePanel)?activePanel:jobs[0].key
 activePanel=active;hits=[];rendered=[];rowMap=mapping
 let base={...style,chartName:'',caption:'',subTitle:''}
 let stored={}
 try{
 for(let [i,job] of jobs.entries()){
 let props=job.key===active?style:panelStyles[job.key]||base
 if(jobs.length>1)stored[job.key]=props
 if(jobs.length>1)loadStyle(props)
 renderJob=job
 let R=rows;rowMap=mapping
 if(job.facet){
 let [cols,tuple]=job.facet,ix=[]
 rows.forEach((r,k)=>{if(cols.every((j,h)=>r[j]===tuple[h]))ix.push(k)})
 R=ix.map(k=>rows[k]);rowMap=ix.map(k=>mapping[k])
 }
 let svg=plotOne(job,R).replaceAll('plotBounds','bounds'+i)
 rendered.push({...job,style:props,svg,table:plotted,note:plotNote,white:!props.transparent,width:920,height:+svg.match(/height="(\d+)"/)[1]})
 }
 }finally{if(jobs.length>1)loadStyle(style);rowMap=mapping;renderJob=null}
 panelStyles=stored;currentJob=rendered.find(j=>j.key===active)
 plotNote=currentJob.note;plotted=currentJob.table
 if(rendered.length===1)return currentJob.svg
 let cols=2,pad=18,Ht=Math.max(...rendered.map(p=>p.height))+56,W=2*920+pad,V=Math.ceil(jobs.length/cols)*Ht
 return '<svg xmlns="http://www.w3.org/2000/svg" width="'+W+'" height="'+V+'" viewBox="0 0 '+W+' '+V+'">'+rendered.map(({svg},i)=>'<g transform="translate('+(i%cols*(920+pad))+' '+(Math.floor(i/cols)*Ht)+')"><text x="12" y="29" font-size="23" fill="#193551">('+String.fromCharCode(97+i)+')</text>'+svg.replace('<svg ','<svg y="40" ')+'</g>').join('')+'</svg>'
}
function displayBoard(){
 let multi=rendered.length>1
 $('figure').className=multi?'gallery':''
 $('figure').innerHTML=rendered.map((p,i)=>'<div data-panel="'+i+'" class="plate '+(multi&&p.key===activePanel?'focused':'')+'">'+(multi?'<div class="plateTab" title="点击选择，拖动排序" draggable="true" ondragstart="event.dataTransfer.setData(\'sf-panel\',\''+i+'\')">('+String.fromCharCode(97+i)+')　'+esc(p.label||H[p.ids.at(-1)])+'</div>':'')+'<div class="'+(p.white?'paper':'checker')+'">'+p.svg+'</div></div>').join('')
}
function allPanelsZIP(){
 check(rendered.length>1,'请先选择多幅图')
 let out={}
 rendered.forEach((p,i)=>out['StatFlow-'+String(i+1).padStart(2,'0')+'.svg']=p.svg)
 saveBlob(zipParts(out),'StatFlow-子图.zip')
}
let exportActive=false
function outputSVG(){let board=plot();return exportActive&&rendered.length>1?currentJob.svg:board}
function chooseExport(){
 exportActive=false
 return rendered.length>1?'<div class="row"><label>导出内容 <select onchange="exportActive=!!this.selectedIndex"><option>整个画布</option><option>所选子图</option></select></label>'+action('每幅图单独导出 SVG','safe(allPanelsZIP)')+'</div>':''
}
function exportTables(){
 let groups=exportActive?[currentJob]:rendered
 saveBlob(workbook(groups.flatMap((p,i)=>[...(groups.length>1?[[String.fromCharCode(97+i),p.note]]:[]),...p.table.map(r=>r.map(String))]),[]),'图表数据.xlsx')
}

