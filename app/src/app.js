let loaded=false,dirty=false,versions=[],figures=[],labelMode=true,chartState=null,currentVersion='原始数据',prefs={engine:'auto',fallback:true,encoding:'auto'},firstLoad=true
const typeName={'名义':'定类','连续':'定量','有序':'定序'}
function readLocal(k,d){try{return JSON.parse(localStorage.getItem('sf3.'+k))??d}catch{return d}}
function writeLocal(k,v){try{localStorage.setItem('sf3.'+k,JSON.stringify(v))}catch{}}
Object.assign(prefs,readLocal('prefs',{}))
function touch(){markModified();updateBar()}
function updateBar(){
 if(desktop)window.chrome.webview.postMessage(dirty?'DIRTY':'SAVED')
 $('file').textContent=loaded?name+(dirty?' *':''):'未打开数据'
 $('size').textContent=loaded?(D.length-excluded.size)+' / '+D.length+' 条记录　·　'+H.length+' 个变量'+(Object.keys(filterState.cols).length?'　·　已筛选 '+Object.keys(filterState.cols).length+' 列':''):''
 $('version').textContent=loaded?currentVersion+'　·　修订 '+revNo+(dirty?'　·　未保存':''):'本地离线工作区'
}
function leave(){if(mode===17&&loaded&&metaDirty())storeMeta();return !filePending&&!busy&&(!dirty||confirm('当前有未保存的修改。确定放弃并切换项目？'))}
function projectStart(){
 editGeneration++;clearTimeout(recoveryTimer)
 modelColumns=[];
 mode=undefined;loaded=true;dirty=false;versions=[];figures=[];chartState=null;currentVersion='原始数据';labelMode=true
 metadata.forEach((v,j)=>{
 if(v.level==='标识')return
 if(delimiter(j))v.level='多选'
 else if(/提交答卷时间|日期/.test(H[j]))v.level='日期'
 else if(v.level==='名义'&&unique(D.map(r=>r[j])).length>80)v.level='文本'
 else if(/性别|职业|地区|是否/.test(H[j]))v.level='名义'
 })
}
function startPage(){
 return '<div class="start"><svg width="66" height="66" viewBox="0 0 64 64" fill="none" stroke="#226cdd" stroke-width="2.5"><rect x="8" y="9" width="48" height="44" rx="5" fill="#edf5ff"/><path d="M8 22h48M24 22v31M8 37h48M39 22v31"/></svg><h1>打开数据，开始分析</h1><p>拖放 Excel、CSV 或 StatFlow 项目文件到此处</p>'+action('导入数据','chooseFile(false)',true)+action('打开项目','chooseFile(true)')+'<div>'+action('使用示例数据','examples()')+'</div></div>'
}
function chooseFile(project){let e=$('upload');e.accept=project?'.statflow':'.csv,.xlsx';e.value='';e.click()}
function commands(){
 return action('新建项目','if(leave()){loaded=dirty=false;go(1)}')+action('打开项目　 Ctrl+O','chooseFile(true)')+action('导入数据　 Ctrl+I','chooseFile(false)')+action('示例与最近使用','examples()')+(loaded?action('保存项目　 Ctrl+S','safe(saveProject)')+action('项目另存为','safe(()=>saveProject(true))')+'<hr>'+action('数据版本管理','showVersions()')+action('操作历史','historyView()')+action('项目信息','projectInfo()')+action('导出去标识数据','anonymousExport()'):'')+'<hr>'+action('恢复项目草稿','restoreDraft()')+action('软件设置','preferences()')+action('使用说明','helpPage()')+action('关于 StatFlow','about(0)')
}
function modal(title,s){let d=$('modal');d.innerHTML='<div class="row"><h1>'+esc(title)+'</h1><button class="push" aria-label="关闭" onclick="dismiss()">×</button></div><hr>'+s+'<div id="problem"></div>';if(!d.open)d.showModal()}
function dismiss(){$('modal').close()}
function examples(){modal('示例与最近使用',action('AI 工具使用调查 · 500 份','dismiss();swap(0)')+' '+action('AI 付费意愿 · 720 份','dismiss();swap(1)')+'<h3>最近使用 · 仅记录文件名，重新打开需选择本地文件</h3>'+readLocal('recent',[]).map(s=>'<p>'+esc(s)+'</p>').join('')+action('选择文件','dismiss();chooseFile(true)'))}
function rememberFile(s){writeLocal('recent',unique([s,...readLocal('recent',[])]).slice(0,6))}
function projectInfo(){modal('项目信息',table(['项目','当前值'],[['名称',name],['原始行数',original.length-1],['纳入行数',active().length],['变量数',H.length],['统计结果',reports.length],['图表配置',figures.length],['数据版本',versions.length+1]]))}
function historyView(){modal('操作历史',action('导出 CSV',"exportCSV([['时间','操作'],...historyLog],'操作历史')")+table(['时间','操作'],[...historyLog].reverse()))}
function about(i){
 let tabs=['软件概览','项目历程','技术架构','性能实验室','开发团队','开源许可']
 let pane=[
 overview,journey,
 ()=>table(['模块','实现'],[['桌面窗口','C# · Windows Forms / WebView2'],['CSV','C++17 与 Python 读取进程'],['数据工作台','JavaScript 本地内存表、可恢复项目'],['统计与绘图','本地统计函数与 SVG 渲染']]),
 ()=>'<h3>历史实验 · 与当前问卷独立</h3>'+selectLab('mb',[10,100,200,500],100)+' MB<div id="evidence"></div>'+threadResults()+box('六种读取方案',table(['编号','实现'],engineNames.map((n,j)=>['ABCDEF'[j],n])))+'<small>数据源为 CsvBench 03_v2、固定缓冲区线程实验和 P4 正式验证。各批次独立比较。</small>',
 teamPage,
 ()=>'<p>CSV Parser、CPython、pandas、NumPy 和 Microsoft WebView2 等组件随桌面版使用。许可证及组件声明见发行包 core 目录。</p>'
 ]
 modal('关于 StatFlow','<div class="row aboutTabs">'+tabs.map((x,k)=>action(x,'about('+k+')',k===i)).join('')+'</div>'+pane[i]());$('modal').scrollTop=0
 if(i===3){let drawEvidence=()=>{$('evidence').innerHTML=analyze(14,[])+bars(bench.filter(r=>r[0].startsWith('plain_'+$('mb').value+'mb')).map(r=>[r[4],+r[9]]))};$('mb').onchange=drawEvidence;drawEvidence()}
}
function showVersions(){
 modal('数据版本管理','<p>原表只读保留。恢复前可保存当前版本，恢复后仍可撤销。</p><input id="vname" placeholder="例如 完成清洗"> '+action('保存版本','safe(saveVersion)',true)+
 ['原始数据',...versions.map(v=>v.title)].map((s,i)=>'<div class="row"><p>'+esc(s)+' · '+(i?versions[i-1].state.D.length:original.length-1)+' 条</p><span class="push"></span>'+action('查看','peekVersion('+i+')')+action('恢复','safe(()=>restoreVersion('+i+'))')+(i?action('移除','if(confirm(\'移除此版本？\')){versions.splice('+(i-1)+',1);touch();showVersions()}'):'')+'</div>').join(''))
}
function versionRows(i){let v=versions[i-1]?.state;return i?[v.H,...v.D]:original}
function peekVersion(i){let a=versionRows(i);modal('版本预览 · 前 20 条',action('返回','showVersions()')+' '+action('导出全部行','exportCSV(versionRows('+i+'),\'数据版本\')')+table(a[0],a.slice(1,21)))}
function saveVersion(){
 let title=$('vname').value.trim();check(title&&!versions.some(v=>v.title===title)&&title!=='原始数据','请填写不同的版本名')
 let v={title,state:structuredClone(snapshot())}
 check(JSON.stringify([...versions,v]).length+JSON.stringify([original,H,D]).length<44000000,'项目容量不足，请另存项目')
 versions.push(v);currentVersion=title;trace('保存版本 '+title);touch();showVersions()
}
function restoreVersion(i){
 if(!confirm('恢复该数据版本？将替换当前工作表。'))return
 let s=versions[i-1]?.state
 remember();dismiss()
 if(i){let a=structuredClone(s);H=a.H;D=a.D;metadata=a.metadata;excluded=new Set(a.excluded);sessionType=a.sessionType;isDemo=a.isDemo;fromStudy(a);fload(a.filters)}
 else{[H,...D]=structuredClone(original);excluded=new Set();filterState=emptyFilter();metadata=[];reindex();metadata=H.map((label,j)=>({label,level:nums.includes(j)?'连续':'名义',values:''}));isDemo=false;sessionType='import';fromStudy({})}
 currentVersion=i?versions[i-1].title:'原始数据';change('恢复版本 '+currentVersion);go(1)
}
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}})
window.addEventListener('keydown',e=>{
 if(e.key==='Escape')$('menu').open=false
 if(busy){if(e.key==='Escape'&&!$('modal').open)stopLoad();return}
 if($('modal').open||$('gridDialog')?.open)return
 if(e.key==='F1'){e.preventDefault();helpPage()}
 if(!e.ctrlKey)return
 if(mode===20&&!e.target.closest?.('input,textarea,[contenteditable="true"]')&&['z','y'].includes(e.key.toLowerCase())){
 e.preventDefault();chartBack(e.key.toLowerCase()==='y'||e.shiftKey);return
 }
 if(editBox&&['s','o','i','n','f','h'].includes(e.key.toLowerCase()))editBox.blur()
 let cb={s:()=>saveProject(e.shiftKey),i:()=>chooseFile(false),o:()=>chooseFile(true),n:()=>{if(leave()){loaded=dirty=false;go(1)}},f:()=>{if(mode===1)gridTool('替换')},h:()=>{if(mode===1)gridTool('替换')}}[e.key.toLowerCase()]
 if(cb){e.preventDefault();safe(cb)}
})
window.addEventListener('dragover',e=>e.preventDefault())
window.addEventListener('drop',e=>{e.preventDefault();if(e.dataTransfer.files.length&&!$('modal').open&&!$('gridDialog')?.open)importAny({files:e.dataTransfer.files})})
window.addEventListener('click',e=>{if(!e.target.closest('#menu summary'))$('menu').open=false})

