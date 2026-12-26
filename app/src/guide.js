// Help uses the existing menu, F1 shortcut and modal. No network or document state is needed.
const helpIndex=helpManual.chapters.map(({name,tasks})=>tasks.map(task=>
 helpKey(name+' '+task.name+' '+task.html.replace(/<[^>]*>/g,' '))))
function helpKey(s){return s.normalize('NFKC').toLowerCase().replace(/[「」\s]/g,'')}
function helpPage(){
 const start=mode===20?'科研绘图':mode===19||isMethod(mode)?'统计分析':
  [17,18].includes(mode)?'问卷整理':mode===1&&loaded&&Object.keys(filterState?.cols||{}).length?'筛选与排序':'快速上手'
 const index=Math.max(0,helpManual.chapters.findIndex(c=>c.name===start))
 modal('使用说明',
  '<div id="helpDesk"><div class="helpSide">'+
  '<input id="helpQuery" type="search" aria-label="搜索使用说明" placeholder="搜索操作或按钮" autocomplete="off" oninput="helpShow()">'+
  '<div id="helpChapters" role="navigation" aria-label="使用说明目录"></div>'+
  '<button class="helpDownload" onclick="helpSave()"><svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2v10m-4-4 4 4 4-4M3 13v4h14v-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>保存 Markdown</button></div>'+
  '<div id="helpReading" role="region" aria-label="操作说明" tabindex="0"></div></div>')
 $('modal').scrollTop=0
 $('helpChapters').innerHTML=helpManual.chapters.map((c,i)=>'<button onclick="helpShow('+i+')"><span>'+String(i+1).padStart(2,'0')+'</span>'+esc(c.name)+'</button>').join('')
 helpShow(index)
 const input=$('helpQuery')
 input.onkeydown=e=>{
  if(e.key==='Escape'&&input.value){e.preventDefault();e.stopPropagation();input.value='';helpShow()}
 }
 input.focus?.({preventScroll:true})
}
function helpSave(){
 saveBlob(new Blob([helpManual.md],{type:'text/markdown;charset=utf-8'}),helpManual.title.replaceAll(' ','-')+'.md')
}
function helpShow(index){
 const input=$('helpQuery'),reader=$('helpReading'),list=$('helpChapters')
 if(index!==undefined){input.value='';reader.dataset.chapter=String(index)}
 const selected=Number(reader.dataset.chapter),q=input.value.trim()
 const words=q.split(/\s+/).map(helpKey).filter(Boolean),searching=words.length>0
 let matched=0,html=''
 const buttons=list.querySelectorAll('button')
 for(let [i,c] of helpManual.chapters.entries()){
  let on=!searching&&i===selected
  buttons[i]?.setAttribute?.('aria-current',on?'page':'false')
  if(!searching&&!on)continue
  const items=c.tasks.filter((t,j)=>words.every(w=>helpIndex[i][j].includes(w)))
  if(!items.length)continue
  matched+=items.length
  html+='<h2>'+esc(c.name)+'</h2>'
  if(i===0&&!searching)html+='<div class="helpIntro">'+helpManual.intro+'</div>'
  for(const task of items)html+='<div class="helpTask"><h3>'+esc(task.name)+'</h3>'+task.html+'</div>'
 }
 const label=searching?'找到 '+matched+' 个操作主题':helpManual.title
 reader.innerHTML='<div class="helpLabel" role="status">'+esc(label)+'</div>'+
  (html||'<h2>没有匹配的操作</h2><p>可以试试「筛选」「删除工作表」或「透明背景」。清空搜索词可返回原章节。</p>')
 reader.scrollTop=0
 if(!searching)buttons[selected]?.scrollIntoView?.({block:'nearest',inline:'nearest'})
}
