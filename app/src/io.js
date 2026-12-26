function csv(s,sep=','){
 let rows=[],r=[],v='',inside=false
 for(let i=0;i<s.length;i++){let c=s[i]
 if(c==='"'){if(inside&&s[i+1]==='"'){v+='"';i++}else inside=!inside}
 else if(!inside&&c===sep){r.push(v);check(r.length<=512,'列数超过限制');v=''}
 else if(!inside&&/[\r\n]/.test(c)){r.push(v);rows.push(r);check(rows.length<50003,'文件超过行数限制');r=[];v='';if(c==='\r'&&s[i+1]==='\n')i++}
 else v+=c}
 check(!inside,'CSV 引号未闭合');if(v||r.length)rows.push([...r,v]);return rows
}
async function xlsx(buf){
 let d=new DataView(buf),u=i=>d.getUint16(i,true),l=i=>d.getUint32(i,true),files=new Map(),dec=new TextDecoder()
 let p=buf.byteLength-22;while(p>=0&&l(p)!==0x06054b50)p--
 check(p>=0,'请导入未加密的标准 XLSX')
 let n=u(p+10),budget=32000000;p=l(p+16)
 for(let i=0;i<n;i++){
 let name=dec.decode(buf.slice(p+46,p+46+u(p+28))),s=l(p+42),start=s+30+u(s+26)+u(s+28)
 files.set(name,[start,l(p+20),u(p+10)]);p+=46+u(p+28)+u(p+30)+u(p+32)}
 async function xml(name){
 check(files.has(name),'工作簿缺少 '+name)
 let [s,len,m]=files.get(name),stream=new Blob([buf.slice(s,s+len)]).stream()
 if(m===8)stream=stream.pipeThrough(new DecompressionStream('deflate-raw'));else check(!m,'不支持的压缩方式')
 let reader=stream.getReader(),txt=''
 while(true){let {done,value}=await reader.read();if(cancelLoad){await reader.cancel();throw Error('已取消读取')}if(done)break;budget-=value.length;check(budget>=0,'解压后工作表过大');txt+=dec.decode(value,{stream:true})}
 let doc=new DOMParser().parseFromString(txt+dec.decode(),'application/xml');check(!doc.querySelector('parsererror'),'无法读取工作表');return doc}
 let sheets=[...(await xml('xl/workbook.xml')).querySelectorAll('sheet')]
 let choice=sheets.length>1?Number(prompt('请输入工作表序号\n'+sheets.map((s,i)=>(i+1)+' · '+s.getAttribute('name')).join('\n'),'1')):1
 check(Number.isInteger(choice)&&choice>=1&&choice<=sheets.length,'未选择有效工作表')
 let sheet=sheets[choice-1],id=sheet.getAttribute('r:id')
 let path=[...(await xml('xl/_rels/workbook.xml.rels')).querySelectorAll('Relationship')].find(e=>e.id===id||e.getAttribute('Id')===id).getAttribute('Target')
 let strings=files.has('xl/sharedStrings.xml')?[...(await xml('xl/sharedStrings.xml')).querySelectorAll('si')].map(e=>e.textContent):[]
 let doc=await xml(path.startsWith('/')?path.slice(1):'xl/'+path),rows=[]
 for(let row of doc.querySelectorAll('sheetData row')){
 let rowNum=+(row.getAttribute('r')||rows.length+1);check(rowNum<=50001&&rowNum>rows.length,'工作表行号不连续或超出范围');while(rows.length+1<rowNum)rows.push([]);let r=[];for(let c of row.querySelectorAll('c')){
 let j=0;for(let ch of c.getAttribute('r').match(/^[A-Z]+/)[0])j=j*26+ch.charCodeAt(0)-64
 check(j<=512,'仅支持前 512 列以内的数据表');let t=c.getAttribute('t'),v=c.querySelector('v')?.textContent??''
 check(t!=='e'&&(!c.querySelector('f')||v!==''),'请先把公式和错误值处理为普通值')
 r[j-1]=t==='s'?strings[+v]:t==='inlineStr'?c.querySelector('is')?.textContent:v}
 rows.push(r)}
 return headerChoice(rows)
}
function chooseNative(){
 // P4 measures different distributions. Use the most frequent winner, no speculative byte cutoff.
 let n=product.filter(r=>r[7]==='C').length
 return n>product.length/2?'C':'B'
}
async function parseCSV(s){
 if(!desktop)return csv(s)
 let e=prefs.engine==='auto'?chooseNative():prefs.engine
 try{
 check(/^[A-F]$/.test(e),'无效引擎')
 check(e!=='A'||!s.includes('"'),'原生流式方案不支持引号')
 let a=await nativeRead({e,t:2,mb:20,chunk:50000},s)
 check(a.ok&&validMatrix(a.rows),a.error||'返回的数据格式不完整')
 return a.rows
 }catch(err){
 if(cancelLoad)throw Error('已取消，本次未替换工作表');if(!prefs.fallback)throw err
 tell('读取失败，已切换至本地兼容解析 · '+err.message);return csv(s)
 }
}
let cancelLoad=false
function stopLoad(){
 cancelLoad=true
 if(desktop&&waiting)window.chrome.webview.postMessage('CANCEL')
 $('size').textContent='正在取消…'
}
function loadStatus(text){
 if(cancelLoad)throw Error('已取消，本次未替换工作表')
 $('size').innerHTML=esc(text)+' '+action('取消','stopLoad()')
}
async function importAny(input,attach=false){
 let f=input.files[0];input.value=''
 if(!f||busy||filePending||(!attach&&!leave()))return
 busy=true;cancelLoad=false;let layout=$('layout');layout.inert=true;loadStatus('正在打开文件…')
 try{
 if(/\.statflow$/i.test(f.name)){
 check(f.size<160000000,'项目体积超限')
 let str=await f.text();loadStatus('正在检查项目…');let p=JSON.parse(str);busy=false;openProject(p)
 }else{
 check(f.size<=10000000,'工作台支持 10 MB 以内的文件')
 let buf=await f.arrayBuffer(),a;loadStatus('正在解析数据…')
 if(/\.xlsx$/i.test(f.name))a=await xlsx(buf)
 else{
 check(/\.csv$/i.test(f.name),'请使用 XLSX、CSV 或 .statflow')
 let s
 if(prefs.encoding==='auto'){try{s=new TextDecoder('utf-8',{fatal:true}).decode(buf)}catch{s=new TextDecoder('gb18030',{fatal:true}).decode(buf)}}
 else s=new TextDecoder(prefs.encoding,{fatal:true}).decode(buf)
 a=await parseCSV(s)
 }
 loadStatus('正在核对列数与表头…');await new Promise(resolve=>setTimeout(resolve,10));loadStatus('正在核对列数与表头…');check(a.length>1,'没有有效记录')
 let keep=a[0].map((v,j)=>j).filter(j=>a.some(r=>String(r[j]??'').trim()))
 if(keep.length!==a[0].length&&a.every(r=>r.length===a[0].length))a=a.map(r=>keep.map(j=>r[j]))
 check(a.length*a[0].length<=2000000,'最多 200 万单元格')
 busy=false;if(attach)attachSheet(a,f.name);else{init(a,f.name,false);newSession('import');go(1)}
 }
 rememberFile(f.name)
 }catch(e){tell('导入失败 · '+e.message)}finally{busy=false;cancelLoad=false;layout.inert=false;updateBar()}
}

function download(name,text,type){
 let a=document.createElement('a');a.download=name;a.href=URL.createObjectURL(new Blob(['\ufeff',text],{type}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
function saveReport(){
 let body=$('out').cloneNode(true);body.querySelectorAll('button,input,select').forEach(b=>b.remove())
 download('StatFlow-'+$('title').textContent+'.html','<!doctype html><meta charset="utf-8"><title>StatFlow 分析报告</title><style>'+[...document.querySelectorAll('style')].map(e=>e.textContent).join(' ')+'</style><article><h1>StatFlow · '+esc($('title').textContent)+'</h1>'+esc($('subtitle').textContent)+body.innerHTML+'</article>','text/html')
}
function exportCSV(a,name){
 download(name+'.csv',a.map(r=>r.map(v=>'"'+String(v).replace(/^\s*[=+@-].*/,s=>Number.isFinite(+s)?s:"'"+s).replaceAll('"','""')+'"').join(',')).join('\r\n'),'text/csv')
}
