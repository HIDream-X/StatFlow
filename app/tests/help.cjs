{
 // Verify help against the same 720-row fixture offered by the start screen.
 const guideText=fs.readFileSync(path.join(__dirname,'../dist/使用说明.md'),'utf8').replaceAll('\r\n','\n')
 assert.equal(helpManual.md,guideText)
 assert.equal(helpManual.chapters.length,9)
 assert.equal(helpManual.chapters.flatMap(c=>c.tasks).length,37)
 assert.equal((commands().match(/helpPage\(\)/g)||[]).length,1)
 const read=()=>$('helpReading').innerHTML
 const find=text=>{$('helpQuery').value=text;helpShow();return read()}
 const verifyHelp=title=>{
  const state=loaded?encodeSession():'',changed=dirty
  helpPage()
  assert($('modal').open&&read().includes('<h2>'+title+'</h2>'),title)
  assert(find('透明背景').includes('字体与画布'))
  assert(find('箱体颜色').includes('箱体与标记'))
  assert(find('工作表 删除').includes('最后一张表'))
  assert(find('全选当前结果').includes('多项'))
  assert(find('Ｃｔｒｌ＋Ｓ').includes('保存项目'))
  assert(find('<img onerror>').includes('没有匹配')&&!read().includes('<img'))
  assert(find('').includes('<h2>'+title+'</h2>'))
  for(const [i,c] of helpManual.chapters.entries()){
   helpShow(i)
   for(const task of c.tasks)assert(read().includes(task.name)&&read().includes(task.html))
  }
  dismiss()
  assert(!$('modal').open)
  assert.equal(loaded?encodeSession():'',state);assert.equal(dirty,changed)
 }
 swap(1);go(1)
 verifyHelp('快速上手')
 const choose=(j,v)=>setCol(j,{op:'勾选',values:['='+v],sep:delimiter(j)})
 assert.equal(order.length,720)
 choose(1,'大一');assert.equal(order.length,192)
 choose(2,'女');assert.equal(order.length,101)
 verifyHelp('筛选与排序')
 go(2);addField(10)
 assert.equal(+$('x').value,10)
 assert.deepEqual(Object.fromEntries(freqSummary(analysisRows(),10,$('sep').value).c),{'0':46,'1':55})
 verifyHelp('统计分析')
 go(20);changeSelection([]);setKind(0);addPlotField(10)
 assert.equal(currentJob.t,0)
 assert.deepEqual(Object.fromEntries(plotted.slice(1)),{'0':46,'1':55})
 verifyHelp('科研绘图')
 go(1);loadFilter('clear');assert.equal(order.length,720)
 go(18);verifyHelp('问卷整理')
 go(1);assert.equal(active().length,720)
 console.log('PASS help contents and search, modal isolation, 720 -> 192 -> 101 -> 55 + 46 -> 720')
}
