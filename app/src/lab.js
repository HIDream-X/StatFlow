let waiting=null,requestNo=0
if(desktop)window.chrome.webview.addEventListener('message',event=>{
 let a=event.data;if(waiting&&waiting.id===a.id){let w=waiting;waiting=null;clearTimeout(w.timeout);w.resolve(a.value)}
})
function nativeRead(cfg,raw){
 return new Promise((resolve,reject)=>{
 check(desktop,'请使用 StatFlow.exe 运行实时读取')
 check(!waiting,'正在执行另一项读取')
 let id=String(++requestNo),s=raw
 check(s.length<=16000000,'规范化后的 CSV 过大')
 let timeout=setTimeout(()=>{waiting=null;reject(Error('读取超时，请重试'))},100000)
 waiting={id,resolve,reject,timeout}
 window.chrome.webview.postMessage([id,cfg.e,cfg.t,cfg.mb,cfg.chunk,'apply'].join(' ')+'\n'+s)
 })
}
function stringCSV(a){return a.map(r=>r.map(x=>/[",\r\n]/.test(x)?'"'+x.replaceAll('"','""')+'"':x).join(',')).join('\r\n')+'\r\n'}
function mesh(a){check(a.length===D.length+1&&a.every((r,i)=>r.length===H.length&&r.every((v,j)=>v===(i?D[i-1]:H)[j])),'单元格与当前数据不同，已停止应用')}
function versionInfo(v){let impl=v.evidence?.worker_impl;return impl?.pandas?'pandas '+impl.pandas:impl?.python?'Python '+impl.python:'C++17'}
function fromDesktop(base64){
 let v=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(base64),c=>c.charCodeAt(0))))
 let same=JSON.stringify(v.rows)===JSON.stringify(sample)
 init(v.rows,same?'大学生 AI 使用调查 · 模拟数据':'独立窗口 · '+v.engine+' 引擎读取',same);newSession(same?'sample':'import')
 trial=v.trials||[];delete v.trials
 delete v.rows;applied=v;trace('从独立窗口接收 '+v.engine+' '+versionInfo(v));go(1)
}
function controls(e){return {e,t:+$('threads').value,mb:+$('buffers').value,chunk:+$('chunk').value}}
function selectLab(id,arr,def){return '<select id="'+id+'">'+arr.map(v=>'<option '+(v===def?'selected':'')+'>'+v+'</option>').join('')+'</select>'}
function quant(x,p){let a=[...x].sort((a,b)=>a-b),u=p*(a.length-1),i=Math.floor(u);return a[i]+(a[Math.ceil(u)]-a[i])*(u-i)}
function threadResults(){return box('固定总缓冲 20 MB · 独立线程实验',table(['输入','方案','线程','中位 ms','相对同步 B 倍速'],threads.map(r=>[r[0].split('_')[1],r[1][0],r[2],r[3],r[4]||'基线']))+note('线程实验与规模实验来自不同批次，应在同一张表内比较。100 MB 下，C 从 2 线程升至 8 线程没有继续提速。'))}
