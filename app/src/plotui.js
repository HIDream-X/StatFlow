let sourceLink=null,latestLink=null,undoPlot=[],redoPlot=[],browseKinds=false,chosenCases=new Set(),hits=[],rowMap=[]
function drawStudio(){
 modelColumns=[];selectedFields=[];sourceLink=null;panelStyles={};activePanel='';panelOrder=[];lockedType=false;browseKinds=false;chosenCases.clear()
 historyKey=study.id+'-'+study.rev
 if(!graphHistory.has(historyKey))graphHistory.set(historyKey,{undo:[],redo:[]})
 while(graphHistory.size>12)graphHistory.delete(graphHistory.keys().next().value)
 let hist=graphHistory.get(historyKey);undoPlot=hist.undo;redoPlot=hist.redo
 let slot=id=>'<select id="'+id+'"><option value="-1" selected>选择变量</option>'+opts(-1)+'</select>'
 $('out').innerHTML='<div hidden>'+['plotX','plotY','plotZ'].map(slot).join('')+selectLab('autoPlot',['自动推荐','锁定图形'])+'</div><div id="plotDrop"><div id="modelTags"></div></div><section id="figure"></section><small id="plotNote"></small><div id="plotExtras"></div>'
 $('actions').innerHTML='<button id="undoGraph" class="graphIcon" title="撤销  Ctrl+Z" aria-label="撤销" onclick="chartBack()">↶</button><button id="redoGraph" class="graphIcon" title="重做  Ctrl+Y" aria-label="重做" onclick="chartBack(true)">↷</button>'+
 '<button id="tableGraph" class="graphIcon" title="查看绘图数据" aria-label="查看绘图数据" onclick="safe(chartData)"><svg width="17" height="17" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="2" y="2" width="14" height="14" rx="1"/><path d="M2 7h14M2 11h14M7 7v9"/></svg></button><button id="saveGraph" class="primary" onclick="safe(saveChart)">保存图表</button><button id="exportGraph" onclick="safe(figureExport)">导出</button>'
 $('stylePanel').innerHTML=panel4()
 // Keep the chart library next to variables, outside the inspector scroll area.
 let library=fold('graphLibrary','已保存的图表','<div id="myCharts"></div>',!!figures.length)
 if($('fields').insertAdjacentHTML)$('fields').insertAdjacentHTML('beforeend',library)
 else $('stylePanel').innerHTML+=library
 $('stylePanel').oninput=e=>{
 if(e.target.id==='typeSearch')return refreshKinds()
 if(e.target.tagName==='INPUT'&&!['checkbox','color'].includes(e.target.type))draw(false)
 }
 $('stylePanel').onchange=e=>safe(()=>{
 let id=e.target.id
 if(id==='composeMode')return changeBoard()
 if(['family','typeSearch'].includes(id))return refreshKinds()
 if(e.target.dataset.box!=null){let a=$('boxColors').value.split(',');a[+e.target.dataset.box]=e.target.value;$('boxColors').value=a.join(',')}
 updateInk(e)
 if(id==='colorList')$('seriesScheme').selectedIndex=e.target.value.trim()?3:0
 if(id==='metric')sourceLink=null
 if(id==='colorList'&&$('seriesScheme').selectedIndex===3){let v=e.target.value.trim().split(/[,，\s]+/);if(v.every(x=>/^#[a-f0-9]{6}$/i.test(x))){$('seriesInk').value=v[0];if(v[1])$('topColor').value=v[1]}}
 updateChart()
 })
 $('out').ondrop=e=>{if(mode===20)safe(()=>dropVariable(e))}
 $('out').ondragover=e=>e.preventDefault()
 $('figure').onclick=changeActive;$('figure').onpointerdown=beginBrush;$('figure').ondrop=reorderDrop
 savedList();graphTab(0);tabKinds(false)
 paintTheme(0,false)
 if(chartState)applyPlot(chartState);else smartPlot(false)
}
function flagTab(root,i){root?.querySelector?.(':scope > .switcher')?.querySelectorAll('button').forEach((e,j)=>e.classList.toggle('on',j===i))}
function graphTab(i){
 $('typePane').hidden=!!i;$('elementPane').hidden=!i;flagTab($('stylePanel'),i)
 if($('panelScroll'))$('panelScroll').scrollTop=0
}
function tabKinds(all){browseKinds=all;$('allKinds').hidden=!all;flagTab($('picker'),+all);refreshKinds()}
function refreshKinds(){
 let [a=-1,b=-1]=selectedFields,t=$('chartType').selectedIndex,rec=suggestions(a,b),g=$('family').selectedIndex,word=$('typeSearch').value.trim().toLowerCase()
 if(!rec.includes(t))rec.push(t)
 kinds.forEach((v,i)=>{let e=$('kind'+i);e.hidden=browseKinds?(g>0&&!families[g-1][1].includes(i)||!v.toLowerCase().includes(word)):!rec.includes(i);e.style.order=browseKinds?i:rec.indexOf(i);e.classList.toggle('on',i===t);e.setAttribute?.('aria-pressed',String(i===t))})
}
function plotConfig(){
 return {modelColumns:[...modelColumns],sourceLink,...Object.fromEntries(plotIds.map(id=>[id,boolIds.includes(id)?$(id).checked:$(id).value])),kind:$('chartType').selectedIndex,locked:+lockedType,fields:selectedFields.slice(),layout:$('composeMode').selectedIndex,order:panelOrder.slice(),panel:activePanel,styles:structuredClone(panelStyles)}
}
function applyPlot(config){
 sourceLink=config.sourceLink||null;lockedType=!!(config.locked??(config.autoPlot==='手动配置'))
 for(let id of plotIds)if(config[id]!=null){if(boolIds.includes(id))$(id).checked=!!config[id];else $(id).value=config[id]}
 if(!config.boxFill&&config.seriesInk)$('boxFill').value=config.seriesInk
 if(Number.isInteger(config.kind))$('chartType').selectedIndex=config.kind
 $('composeMode').selectedIndex=Number.isInteger(config.layout)?config.layout:0
 activePanel=config.panel||'';panelStyles=structuredClone(config.styles||{});panelOrder=config.order||[]
 let fields=Array.isArray(config.fields)?config.fields:config.modelColumns?.length?config.modelColumns:[config.plotX,config.plotY,config.plotZ]
 applyFieldOrder(fields,false)
 chosenCases.clear();draw()
}
function keepChartStep(prev){
 if(!prev)return
 undoPlot.push(prev);if(undoPlot.length>40)undoPlot.shift()
 redoPlot.length=0
}
function updateChart(){
 let prev=chartState;draw()
 if(prev&&JSON.stringify(prev)!==JSON.stringify(chartState)){keepChartStep(prev);touch();historyButtons()}
}
function chartBack(forward=false){
 let a=forward?redoPlot:undoPlot,b=forward?undoPlot:redoPlot
 if(a.length){b.push(chartState);applyPlot(a.pop());touch()}
}
function historyButtons(){
 $('undoGraph').disabled=!undoPlot.length;$('redoGraph').disabled=!redoPlot.length
 for(let id of ['tableGraph','saveGraph','exportGraph'])$(id).disabled=!currentJob
}
function draw(commit=true){
 let t=$('chartType').selectedIndex
 $('modelTags').innerHTML=roleChips(t)
 $('subtitle').textContent=({26:'预测分数和实际 0 / 1 结局',27:'每行一个指标，先选表现，再选重要性。',25:'直接选两列时按一元回归拟合。'}[t]||'')
 if(sourceLink)$('subtitle').textContent='已关联分析结果 · '+sourceLink.name
 refreshKinds();looks.forEach((_,i)=>$('look'+i)?.classList.toggle('on',+$('look').value===i))
 $('plotExtras').innerHTML='';currentJob=null;rendered=[];layoutTip=''
 try{
 plot();displayBoard()
 $('plotNote').textContent=(rendered.length>1?'当前图 · ':'')+plotNote+(hits.length?'　单击查看记录，Ctrl 追加，Shift 框选。':'')
 if(chosenCases.size)reportHits()
 }catch(e){
 currentJob=null;rendered=[];hits=[];$('figure').className=''
 $('figure').innerHTML='<div class="plotBlank">'+mini(t)+'<p>'+esc(!selectedFields.length?'从左侧选择变量，或在右侧选择图形':e.message)+'</p></div>';$('plotNote').textContent=''
 }
 adjustPanel(t)
 if(commit)chartState=plotConfig()
 historyButtons()
}
function adjustPanel(base){
 let t=currentJob?.t??base,box=t===5||t===18,mat=matrixKind(t),combined=currentJob?.combine,series=!!currentJob?.inks
 let many=[4,10,11,14,16].includes(t)||series,xy=[3,7,13,17,19,21].includes(t),freq=[0,9].includes(t)
 let n=currentJob?.categories??(currentJob?.table?.[0]?.length-1||0)
 let specials={whisker:box,bins:t===1,coeff:t===6,err:t===15,band:t===17,sepBox:t===8,groupValue:t===11||t===12}
 let lay=selectedFields.length>1&&!sourceLink&&!mat&&[0,1,3,5,7,9,15,16,17,18,20].includes(base)&&(base!==3||selectedFields.length>2)&&(base!==18||selectedFields.length>2)
 let dataOpts=[0,2,8,9,15,20].includes(t)&&!currentJob?.scores
 for(let [id,on] of Object.entries({...specials,layChoices:lay,copyLook:rendered.length>1,dataOpts,freqBox:freq,limitBox:n>8||+$('catLimit').value<n,paramBox:Object.values(specials).some(Boolean),heatOptions:t===6,boxOptions:box,cartesian:xy,scaleFields:xy,legendBox:[10,11,16].includes(t)||series,inkBox:!box&&t!==6,multiInk:many,lineBox:xy||t>=22||t===20||currentJob?.scores,pointBox:[3,13,19].includes(t)||[7,21].includes(t)&&isOn('linePoints'),regularPoint:t!==19,bubbleBox:t===19,fitBox:t===13,refBox:[22,23,25,26,27].includes(t),lineDots:t===7||t===21,markBox:!xy&&t<22,meanStyle:isOn('boxMean'),rawStyle:isOn('boxPoints'),outStyle:!!currentJob?.outliers,outDetails:isOn('outShow')}))showPanel(id,on)
 $('currentKind').textContent=kinds[t]
 $('paramTitle').textContent=kinds[t]+' · 专属参数'
 $('layNote').textContent=layoutTip
 $('otherBoxes').innerHTML=(currentJob?.boxes||[]).slice(1).map(([s,c],i)=>'<label class="setting"><span>'+esc(s)+'</span><input type="color" data-box="'+(i+1)+'" value="'+c+'"></label>').join('')
 let disableMerge=t===20&&selectedFields.length>=3
 let menu=$('composeMode');if(menu.options)for(let i of [2,3])menu.options[i].disabled=disableMerge
 if(currentJob)editInks(t)
 let primary=$('boxFill').closest?.('label')?.querySelector('span')
 if(primary)primary.textContent=currentJob?.boxes?.length>1?currentJob.boxes[0][0]+' · 填充色':'箱体填充色'
 for(let [i,id] of ['seriesInk','topColor'].entries()){
 let span=$(id).closest?.('label')?.querySelector('span')
 if(span)span.textContent=currentJob?.inks?.[i]??(i?'第二系列':'主色')
 }
}

function saveStyle(){
 let name=prompt('模板名称');if(!name?.trim())return
 let a=readLocal('templates',[]),config=plotConfig(),except='autoPlot chartType plotX plotY plotZ pSort pStat chartName caption subTitle xlabel ylabel metric iqrRule binCount errType catLimit smooth multiSep valueMode xLow xHigh yLow yHigh xStep yStep'.split(' ')
 a=a.filter(x=>x.name!==name);a.push({name,style:Object.fromEntries(plotIds.filter(i=>!except.includes(i)).map(i=>[i,config[i]]))});writeLocal('templates',a)
}
function userStyles(){
 let a=readLocal('templates',[]);modal('我的绘图模板',a.map((v,i)=>'<div class="row">'+action(v.name,'useStyle('+i+')')+action('移除','useStyle('+i+',true)')+'</div>').join('')||'<p>使用「存为模板」保存当前外观。</p>')
}
function useStyle(i,del=false){
 let a=readLocal('templates',[]);if(del){a.splice(i,1);writeLocal('templates',a);return userStyles()}
 $('modal').close();loadStyle(a[i].style);updateChart()
}
function saveChart(){
 plot();modal('保存图表','<label>图名 <input id="figTitle" value="'+attr($('chartName').value||kinds[$('chartType').selectedIndex]+' · '+H[+$('plotX').value])+'"></label><p>动态图按当前样本重新计算。固定图保存当时的图像，适合归档。</p>'+action('保存固定图','safe(()=>storeFigure(true))')+(!sourceLink||sourceLink.m===7?action('保存动态图','safe(()=>storeFigure(false))',true):''))
}
function storeFigure(fixed){
 let title=$('figTitle').value.trim();check(title,'请填写图名');let config=plotConfig();config.sourceLink=null
 figures.push({title,config,columns:[...H],svg:fixed?plot():undefined});savedList();$('graphLibrary').open=true;touch();$('modal').close()
}
function recall(i){
 let f=figures[i]
 if(f.svg)return modal(esc(f.title)+' · 固定图','<img style="width:100%" src="data:image/svg+xml;charset=utf-8,'+encodeURIComponent(f.svg)+'">'+action('导出 SVG','download("StatFlow.svg",figures['+i+'].svg,"image/svg+xml")'.replaceAll('"',"'")))
 check(f.columns.every((h,j)=>H[j]===h),'工作表列已变化，请重新选择变量');keepChartStep(chartState);applyPlot(f.config);touch()
}
function showPanel(id,on){if($(id))$(id).hidden=!on}
