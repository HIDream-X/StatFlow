{
 swap(1)
 let x=D.map(r=>[+r[37],...[12,16,20,24,28,32].map(j=>+r[j])]),fit=logistic(x)
 let audit={classOut:classMetrics(x,fit.coef)}
 go(12)
 audit.labels=projection.fields[0][1]
 audit.sil=sil(D.map(r=>[12,13,14,15].map(j=>+r[j])),audit.labels.map(v=>v-1),3)
 go(11)
 audit.pc=projection.fields.map(x=>x[1])
 go(10)
 audit.ols=projection.fields.map(x=>x[1])
 prefs.confidence=99
 audit.ci99=ci95(2,.8,1)
 prefs.confidence=95
 go(8);$('method').selectedIndex=2;$('x').value='12';$('y').value='2';tables=[];run();audit.two=tables
 go(20)
 let svgs=[]
 for(let i=0;i<kinds.length;i++){
 $('chartType').selectedIndex=i
 $('plotX').value=String([0,2,4,9,10,11,12,14,15,18,20].includes(i)?1:i===8?6:i===16?12:4)
 $('plotY').value=String(i===26?37:[10,11,12].includes(i)?2:7)
 $('plotZ').value='5'
 $('chartName').value='问卷 <调查> & 样本'
 $('subTitle').value='2026 · 观察'
 $('keyLocation').selectedIndex=1;$('seriesScheme').selectedIndex=1
 svgs.push(plot())
 }
 $('xLow').value='100';$('xHigh').value='10';assert.throws(()=>axisScale('x',0,50))
 audit.svg=svgs
 fs.writeFileSync(path.join(__dirname,'audit.json'),JSON.stringify(audit))
 go(1);setCol(1,{op:'等于',a:D[0][1],b:'',values:[],sep:''});gridSort(4,true)
 let idx=D.map((r,i)=>i).filter(i=>!excluded.has(i))
 go(10);let predicted=projection.fields[0][1];scoreDialog();$('scoreIndex').value='0';$('scoreTitle').value='预测检查';commitScore()
 assert.equal(idx.length,predicted.length)
 idx.forEach((id,i)=>assert.equal(+D[id].at(-1),predicted[i]))
 assert(D.every((r,i)=>!excluded.has(i)||r.at(-1)===''))
 rollback(undoList,redoList);assert.equal(H.length,38)
 let data=encodeSession(),broken=JSON.parse(data);broken.metadata[0].missing={}
 assert.throws(()=>openProject(broken));assert.equal(encodeSession(),data)
 let first=H[1];variableTools();$('moveFrom').value='1';$('movePos').value='5';$('columnName').value='新年级';moveColumn()
 assert.equal(H[4],'新年级');assert.deepEqual(order.slice().sort((a,b)=>a-b),idx)
 rollback(undoList,redoList);assert.equal(H[1],first);assert.equal(filterState.sort,4)
 swap(1);metadata[12].missing=D[0][12];go(18);preset(0);scoreScale();assert.equal(D[0][38],'')
 swap(1);repeatBlock([0,1,1,2],4);assert.deepEqual(D[4].slice(1,3),D[0].slice(1,3));rollback(undoList,redoList)
 console.log('PASS writeback after sort/filter, rollback, invalid dictionary, reorder, scale missing codes, fill')
}
