{
 for(let m of [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,17,18,19,20,23,24,26,27]){
 go(m);assert(!$('nav').innerHTML.includes('常用操作'))
 if(isMethod(m))assert($('nav').innerHTML.includes('class="algo" open'))
 }
 assert(methodLinks(19,'回归').includes('线性回归')&&!methodLinks(19,'回归').includes('单因素方差'))
 assert.deepEqual(methodFolders.flatMap(x=>x[1]).sort(),groups[3].slice(2).sort())
 init([['组','题','时长','得分','值'],['A','X┋Y','1分20秒','2',''],['B','X','59秒','1','9'],['A','Y','82秒','4','(空)'],['A','Z','88秒','6','(跳过)']],'test.csv',false)
 newSession('import');go(1)
 const choose=(j,...vals)=>setCol(j,{op:'勾选',values:vals.map(v=>'='+v),sep:delimiter(j)})
 choose(1,'Y','X');assert.equal(active().length,3)
 choose(0,'A');assert.deepEqual(order,[0,2])
 setCol(2,{op:'介于',a:'80',b:'81',values:[]});assert.deepEqual(order,[0])
 go(2);assert($('size').textContent.includes('1 / 4'))
 go(1);rollback(undoList,redoList);assert.deepEqual(order,[0,2])
 gridSort(3,true);assert.deepEqual(order,[2,0])
 let save=encodeSession();clearGrid();openProject(JSON.parse(save));go(1);assert.deepEqual(order,[2,0])
 pick={a:0,b:3,r:1,c:3}
 pasteBlock(csv('8\r\n7\r\n','\t'));assert.deepEqual(D.map(r=>r[3]),['7','1','8','6'])
 rollback(undoList,redoList);assert.equal(D[0][3],'2')
 gridRecode('编码',0,'A=1\nB=2');assert.deepEqual(D.map(r=>r[5]),['1','','1',''])
 gridCompute('合计','合计',[3,5]);assert.deepEqual(D.map(r=>r[6]),['3','','5',''])
 gridImpute(4,'固定值','3');assert.deepEqual(D.map(r=>r[4]),['3','9','3','(跳过)'])
 clearGrid();gridStructure('删除列',0,'',0);assert.equal(H.length,6)
 rollback(undoList,redoList);assert.equal(H.length,7)
 choose(0,'A');pick={a:0,r:1,b:1,c:2};gridStructure('删除选中行');assert.equal(D.length,2);assert.equal(active().length,1)
 rollback(undoList,redoList);assert.equal(active().length,3)
 assert(matches({op:'互斥冲突',sep:'┋',a:'均未购买'})('均未购买┋A'))
 assert(!matches({op:'勾选',values:['跳答']})('(空)'))
 console.log('PASS all menus, header filters, linked statistics, save/load, sorted paste, undo, recode, compute, impute and deletion')
}
{
 clearGrid(true);colPopup(0)
 assert($('gridDialog').open)
 $('gridQuery').value='A';paintValues();pop.values=new Set(pop.shown);acceptCol()
 assert.equal(active().length,3)
 colPopup(2);$('gridOp').value='大于';$('gridA').value='80';acceptCol()
 assert.equal(active().length,2)
 let visibleFirst=order[0];pick={a:0,b:3,r:0,c:3};gridTool('填入');$('toolText').value='88';submitTool()
 assert.equal(D[visibleFirst][3],'88');assert.equal(D[2][3],'4')
 console.log('PASS dialog search, selection, time and edit')
}

