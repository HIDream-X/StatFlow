let recoveryTimer=0,editGeneration=0,filePending=null
function markModified(){
 dirty=true;editGeneration++;scheduleDraft()
}
function scheduleDraft(){
 clearTimeout(recoveryTimer)
 if(!prefs.recover||!loaded||!dirty)return
 recoveryTimer=setTimeout(async()=>{try{if(loaded&&dirty&&prefs.recover)await draftIO('write',encodeSession())}catch{tell('自动备份失败，请手动保存项目')}},1000*(prefs.interval||2))
}
async function draftIO(op,data,key=workId){
 let label=name
 let db=await new Promise((resolve,reject)=>{
 let r=indexedDB.open('StatFlow-Local',1)
 r.onupgradeneeded=()=>r.result.createObjectStore('draft')
 r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)
 })
 return new Promise((resolve,reject)=>{
 let tx=db.transaction('draft',op==='get'?'readonly':'readwrite'),store=tx.objectStore('draft')
 let request
 if(op==='write'){store.put({key,label,time:Date.now()},'info/'+key);request=store.put(data,'data/'+key)}
 else if(op==='list')request=store.getAll(IDBKeyRange.bound('info/','info/\uffff'))
 else if(op==='clear')request=store.clear()
 else request=store.get(key==='legacy'?'project':'data/'+key)
 tx.oncomplete=()=>{db.close();resolve(request.result)}
 tx.onabort=()=>{db.close();reject(tx.error)}
 })
}
async function restoreDraft(key){
 try{
 check(!busy&&!filePending,'请等待正在进行的操作完成');if(!key){
 let entries=(await draftIO('list')).sort((a,b)=>b.time-a.time)
 if(entries.length)return modal('选择恢复草稿',entries.map(r=>'<div class="row">'+action(r.label,"restoreDraft('"+String(r.key).replace(/[^a-z0-9-]/g,'')+"')")+'<small>'+esc(new Date(r.time).toLocaleString())+'</small></div>').join(''))
 key='legacy'
 }
 let text=await draftIO('get',null,key);check(text,'没有可恢复的草稿')
 let p=JSON.parse(text)
 if(!confirm('恢复「'+p.name+'」的本机草稿？当前工作表将被替换。'))return
 dismiss();openProject(p);diskKey='';touch()
 }catch(e){tell('无法恢复 · '+e.message)}
}
async function deleteDraft(){
 if(!confirm('删除本机保存的全部工作草稿？'))return
 clearTimeout(recoveryTimer);try{await draftIO('clear');tell('已清除本机草稿')}catch{tell('当前环境不支持草稿存储')}
}
function markSaved(seq){
 if(seq===editGeneration){dirty=false;clearTimeout(recoveryTimer);updateBar();tell('项目已保存')}
 else tell('已保存之前的版本，新的修改仍需保存')
}
if(desktop)window.chrome.webview.addEventListener('message',e=>{
 let r=e.data
 if(!r||!filePending||r.save!==filePending.id)return
 let pending=filePending;filePending=null
 if(r.ok){diskKey=r.key||'';markSaved(pending.seq)}else tell(r.error||'取消保存，修改仍保留')
})
function saveProject(as=false){
 if(!loaded||filePending||busy)return
 if(editBox)editBox.blur();if(mode===17&&metaDirty())storeMeta()
 let base=name.replace(/\.\w+$/,''),file=as&&!desktop?prompt('文件名',base):base
 if(!file)return
 let data=encodeSession();check(data.length<50000000,'项目较大，请减少历史版本后重试')
 let seq=editGeneration
 if(desktop){
 filePending={seq,id:String(Date.now())}
 try{window.chrome.webview.postMessage('SAVE '+filePending.id+' '+(as?'':diskKey)+'\n'+file.replace(/[\\/:*?"<>|\r\n]/g,'_').slice(0,110)+'.statflow\n'+data)}
 catch(e){filePending=null;throw e}
 }else{
 download(file+'.statflow',data,'application/json')
 if(dirty)modal('确认项目已保存','<p>浏览器已收到下载请求。请在下载列表中确认项目文件已保存，再清除未保存标识。</p>'+action('稍后确认','dismiss()')+' '+action('文件已保存','dismiss();markSaved('+seq+')',true))
 else tell('请在浏览器中确认下载已完成')
 }
}
async function checkReader(){
 let el=$('readerResult'),btn=$('readerCheck');btn.disabled=true;el.textContent='正在核对模拟数据…'
 try{
 let e='ABCDEF'[$('engineChoice').selectedIndex-1]||chooseNative()
 let a=await nativeRead({e,t:2,mb:20,chunk:50000},'编号,城市,评分\r\n001,北京,5\r\n002,南京,2\r\n')
 check(a.ok&&a.engine===e&&JSON.stringify(a.rows)===JSON.stringify([['编号','城市','评分'],['001','北京','5'],['002','南京','2']]),a.error||'返回字段与示例不一致')
 el.textContent='通过 · '+e+' '+engineNames['ABCDEF'.indexOf(e)]+' 已实际调用，中文、前导零和数值逐格一致。'
 }catch(e){el.textContent='未通过 · '+e.message}finally{btn.disabled=false}
}
function preferences(){
 modal('软件设置',box('数据读取','<label>CSV 编码 '+selectLab('encoding',['auto','utf-8','gb18030'],prefs.encoding)+'</label><small>auto 先尝试 UTF-8，再尝试 GB18030。</small>'+
 (desktop?'<p><label>CSV 读取方式 '+selectLab('engineChoice',['自动选择',...engineNames],engineNames['ABCDEF'.indexOf(prefs.engine)])+'</label><label><input type="checkbox" id="fallback" '+(prefs.fallback?'checked':'')+'>失败时尝试兼容解析</label></p><button id="readerCheck" onclick="checkReader()">检查当前读取器</button><p id="readerResult">只读取两条内置示例，不接触工作表，也不启用备用解析。</p>':'<p>独立网页使用本地解析。桌面版可选择原生读取器。</p>'))+
 box('分析与绘图','<label><input type="checkbox" id="expand" '+(prefs.expand?'checked':'')+'>默认展开分析明细</label><label>置信水平 '+selectLab('confidence',[90,95,99],conf())+' %</label><label>统计表小数位上限 '+selectLab('places',[2,3,4,5,6],prefs.precision??4)+'</label><label>图表主题 '+selectLab('theme',['学术蓝','青绿','石墨','暖橙','紫藤','蓝橙'],prefs.theme||'学术蓝')+'</label><label>界面大小 '+selectLab('zoom',[90,100,110,125],prefs.zoom||100)+'%</label>')+
 box('项目恢复','<label>停止操作后等待 '+selectLab('interval',[2,5,15,30,60],prefs.interval||2)+' 秒</label><label><input type="checkbox" id="recover" '+(prefs.recover?'checked':'')+'>在此设备自动保留各项目的最新草稿</label><p>包含原始回答，保存在当前浏览器或内嵌窗口的本地存储。共享设备请谨慎开启。同一项目仅保留最新草稿。</p>'+action('删除本机草稿','dismiss();deleteDraft()'))+action('保存设置','storePrefs()',true))
}
function storePrefs(){
 prefs.expand=$('expand').checked;prefs.confidence=+$('confidence').value;prefs.interval=+$('interval').value;prefs.encoding=$('encoding').value;prefs.precision=+$('places').value;prefs.theme=$('theme').value;prefs.recover=$('recover').checked;prefs.zoom=+$('zoom').value
 if(desktop){prefs.engine='ABCDEF'[$('engineChoice').selectedIndex-1]||'auto';prefs.fallback=$('fallback').checked}
 writeLocal('prefs',prefs);scheduleDraft();dismiss();applyZoom();if(isMethod(mode))run()
}
function applyZoom(){if([90,100,110,125].includes(prefs.zoom))document.body.style.zoom=prefs.zoom+'%'}
applyZoom()

