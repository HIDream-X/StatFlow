{
 swap(1);go(20)
 for(let i=0;i<kinds.length;i++){
 $('chartType').selectedIndex=i
 $('plotX').value=String([0,2,4,9,10,11,12,14,15,18,20].includes(i)?1:i===8?6:i===16?12:4)
 $('plotY').value=String(i===26?37:[10,11,12].includes(i)?2:7)
 $('plotZ').value='5'
 let s=plot();assert(!/NaN|undefined|Infinity/.test(s)&&s.endsWith('</svg>'),kinds[i])
 }
 console.log('PASS '+kinds.length+' SVG chart types')
 for(let i of [0,1,2,3,4,5]){about(i);dismiss()}
 go(1);showVersions();$('vname').value='清洗前';saveVersion();dismiss()
 let n=H.length;special('多选拆分');$('sourceCol').value='6';$('separator').value=delimiter(6);derive('多选拆分');assert(H.length>n)
 let p=JSON.parse(encodeSession());openProject(p);assert(H.length>n);restoreVersion(1);assert(H.length===n)
 metadata[1].missing=D[0][1];assert.equal(analysisRows()[0][1],'');assert(D[0][1])
 for(let m of [0,1,17,18,19,20,...methodFolders.flatMap(x=>x[1])]){
 go(m)
 for(let id of ['nav','top','commands','records','out','config','fields','actions','stylePanel','viewport']){
 let s=$(id)?.innerHTML||''
 for(let attr of s.matchAll(/on\w+="([^"]*)"/g))new Function(attr[1])
 }
 }
 assert.equal(chooseNative(),'C')
 console.log('PASS version persistence, restoration, split, missing values, handlers, historical policy')
}
{
 assert(teamPage().includes('StatFlow 项目组 · 2026年秋季 C++结课项目')&&!teamPage().includes('工作分工')&&teamPage().includes('由 ChatGPT 构建'))
 assert(overview().includes('统计分析软件')&&story.length===8)
 swap(1);go(20);$('chartType').selectedIndex=3;$('plotX').value='4';$('plotY').value='7'
 $('xlabel').value='时长 <秒>';$('ylabel').value='评分';$('gridLines').checked=true;$('strokeW').value='3'
 let svg=plot()
 assert(svg.includes('时长 &lt;秒&gt;')&&svg.includes('评分')&&svg.includes('#dfe6ee')&&svg.includes('stroke-width="3"'))
 let fig=plotConfig();assert.equal(fig.xlabel,'时长 <秒>');assert(fig.gridLines)
 init([['组别','数值'],['a','1'],['a','3'],['a','99'],['b','7'],['b',''],['b','(跳过)'],['c','']],'group.csv',false)
 newSession('import');go(1);metadata[1].missing='99'
 let plan=imputePlan(1,'均值','',0)
 assert.deepEqual([...plan.edits],[[2,'2'],[4,'7']]);assert.equal(plan.skipped,1);assert.equal(plan.unresolved,1)
 assert.equal(imputePlan(1,'众数','',0).edits.size,1)
 gridTool('填补');$('toolCol').value='1';$('fillGroup').value='0';$('fillTarget').selectedIndex=1;gridImpute(1,'均值','')
 assert.deepEqual(D[2],['a','99','2']);assert.equal(D[5][2],'(跳过)');rollback(undoList,redoList);assert.equal(H.length,2)
 let seq=editGeneration;touch();markSaved(seq);assert(dirty);markSaved(editGeneration);assert(!dirty)
 let f=path.join(__dirname,'../dist/verified.statflow')
 if(fs.existsSync(f)){let p=JSON.parse(fs.readFileSync(f,'utf8'));openProject(p);assert.equal(D.length,500);assert.deepEqual([H,...D],p.rows);console.log('PASS desktop project -> 500 rows in workspace')}
 console.log('PASS about, chart settings, grouped imputation, skip, custom missing, undo and save acknowledgements')
}
