{
 // Worksheet operations use only in-memory demo workbooks.
 swap(1);go(1)
 const original=JSON.stringify(D),id=study.id,prevConfirm=global.confirm
 attachSheet([['编号','答案'],['001','甲'],['002','乙']],'调查表')
 attachSheet([['编号','答案'],['003','丙']],'复查表')
 assert.equal(sheetList().length,3);assert($('sheetTabs').innerHTML.includes('oncontextmenu'))
 const activeId=study.id
 global.prompt=()=>'已改名';renameSheet(0);assert.equal(book[0].name,'已改名')
 moveSheet(1,0);assert.equal(bookIndex,2);assert.equal(study.id,activeId)
 moveSheet(2,1);assert.equal(bookIndex,1);assert.equal(study.id,activeId)
 global.confirm=()=>false;removeSheet(0);assert.equal(sheetList().length,3)
 global.confirm=()=>true;removeSheet(0);assert.equal(bookIndex,0);assert.equal(study.id,activeId)
 global.prompt=()=>'副表';duplicateSheet(1);assert.equal(name,'副表');assert.equal(JSON.stringify(D),original)
 removeSheet();assert.equal(study.id,id);assert.equal(JSON.stringify(D),original)
 removeSheet(0);assert.equal(study.id,id);assert.equal(book.length,0)
 let wb=encodeSession();openProject(JSON.parse(wb));assert.equal(JSON.stringify(D),original)
 const menu=$('tabMenu');menu.querySelector=()=>({focus(){}});menu.offsetWidth=190;menu.offsetHeight=230
 global.innerWidth=990;global.innerHeight=700
 let prevented=false
 tabContext({preventDefault(){prevented=true},stopPropagation(){},clientX:950,clientY:660,currentTarget:{getBoundingClientRect(){return {}}}},0)
 assert(prevented&&menu.innerHTML.includes('删除工作表')&&menu.innerHTML.includes('disabled')&&parseInt(menu.style.top)<470)
 closeTabs();assert(menu.hidden)
 global.confirm=prevConfirm
 console.log('PASS rename, move, copy, cancel, active/inactive tab deletion, menu placement and last sheet protection')
 swap(1);go(20);assert($('undoGraph').disabled&&$('redoGraph').disabled)
 assert(!/重置图表|放大|还原/.test($('stylePanel').innerHTML+$('actions').innerHTML))
 $('picker').open=true;setKind(5);assert($('picker').open)
 addPlotField(36);assert.equal(currentJob.t,5);assert.equal(currentJob.outliers,3)
 let shape=()=>plot().match(/<rect [^>]+fill-opacity="[^"]+"[^>]+>/)[0]
 let widths=[0,1,2].map(i=>{$('boxWidth').selectedIndex=i;return +shape().match(/height="([^"]+)"/)[1]})
 assert(widths[2]>widths[1]&&widths[1]>widths[0]);console.log('PASS three widths',widths)
 $('boxFill').value='#cc3366';$('edgeInk').value='#321234';$('boxOpacity').value='80';updateChart()
 assert(shape().includes('fill="#cc3366" fill-opacity="0.8" stroke="#321234"'));assert($('inkBox').hidden)
 let orig=plot()
 $('transparent').checked=true;updateChart()
 assert($('figure').innerHTML.includes('checker'));assert(!plot().includes('fill="white"/></svg>')&&!plot().includes('width="920" height="518" fill="white"'))
 chartBack();assert.equal(plot(),orig);assert(!$('redoGraph').disabled)
 chartBack(true);assert($('transparent').checked&&$('redoGraph').disabled)
 go(1);go(20);assert($('transparent').checked);chartBack();assert.equal(plot(),orig)
 $('boxPoints').checked=true;updateChart();assert($('redoGraph').disabled)
 let xml=[plot()]
 for(let [id,val] of Object.entries({outInk:'#123456',outSize:'7',outShape:'菱形',boxWidth:'窄',meanSize:'7',meanShape:'圆形',meanInk:'#aa00ff',medianInk:'#888999',whiskerInk:'#555666',whiskerDash:'虚线',medianWeight:'4',rawRadius:'4',pointAlpha:'0.8',pointInk:'#899999'})){
 let before=plot();$(id).value=val;assert.notEqual(plot(),before,id)
 }
 $('outShow').checked=false;draw();assert($('outDetails').hidden)
 $('boxPoints').checked=false;$('outShow').checked=true
 console.log('PASS independent box settings, undo/redo, transparent preview and SVG background')
 function select(type,ids){changeSelection([]);setKind(type);for(let i of ids)addPlotField(i);assert(currentJob,'no chart '+type+' '+$('figure').innerHTML.slice(-160))}
 for(let [type,ids] of [[5,[12,13,14]],[1,[12,13]],[7,[12,13]],[3,[4,12,13]],[17,[12,13]],[15,[12,13]],[20,[12,13,14]],[0,[12,13]],[9,[12,13]],[16,[12,13]]]){
 select(type,ids);assert.equal(rendered.length,1);assert(currentJob.combine);xml.push(plot())
 }
 select(5,[4,5,7,12]);assert.equal(rendered.length,4)
 select(5,[4,5,6,7]);assert.equal(rendered.length,4);assert(rendered.some(r=>r.t===8))
 select(5,[36,2,1]);assert.equal(rendered.length,4);assert(rendered.every(p=>p.t===18&&p.facet))
 let allSamples=rendered.reduce((n,r)=>n+r.table.slice(1).reduce((s,v)=>s+v[1],0),0);assert.equal(allSamples,720)
 assert(hits.every(h=>h.ids.every(i=>i>=0&&i<720)))
 $('boxFill').value='#a91181';updateChart();choosePanel(1);$('boxFill').value='#fad415';updateChart()
 assert.equal(rendered[0].style.boxFill,'#a91181');assert.equal(rendered[1].style.boxFill,'#fad415')
 copyAllStyles();assert(rendered.every(p=>p.style.boxFill==='#fad415'));chartBack();assert.equal(rendered[0].style.boxFill,'#a91181')
 let key=rendered[0].key;movePanel(0,3);assert.equal(rendered[3].key,key)
 let saved=plot();xml.push(saved);let data=encodeSession();openProject(JSON.parse(data));go(20);assert.equal(plot(),saved)
 select(5,[12,13,14]);$('composeMode').selectedIndex=2;changeBoard();assert.equal(rendered.length,3)
 $('composeMode').selectedIndex=3;changeBoard();assert.equal(rendered.length,3);assert(rendered.every(p=>!p.extent))
 $('composeMode').selectedIndex=1;changeBoard();assert.equal(rendered.length,1)
 swapChips(1,0);assert.deepEqual(selectedFields,[13,12,14]);removeVariable(2);assert.deepEqual(selectedFields,[13,12])
 select(19,[4,7,5]);let s=plot();$('maxBubble').value=34;assert.notEqual(plot(),s);assert($('regularPoint').hidden)
 select(4,[1]);let a=plot();$('fontSize').value=20;assert.notEqual(plot(),a)
 for(let svg of xml)assert(!/NaN|undefined|Infinity/.test(svg))
 select(5,[12,13,14]);let prev=plot();$('topColor').value='#e32001';$('seriesInk').value='#010204';assert.equal(plot(),prev)
 assert(plotNote.includes('去重有效样本 n = 720 / 720')&&plotted.slice(1).every(row=>row[1]===720))
 $('boxPoints').checked=true;updateChart();const middle=hits.find(v=>v.column===13);assert(middle);selectHits([middle],false);assert($('plotExtras').innerHTML.includes('locateRow('+middle.ids[0]+',13)'));selectHits([],false)
 $('transparent').checked=true;updateChart();xml.push(plot())
 fs.writeFileSync(path.join(__dirname,'plots41.json'),JSON.stringify(xml))
 console.log('PASS overlays, units, mixed types, facets, style isolation, panel order, persisted SVG, bubble and font controls')
}
