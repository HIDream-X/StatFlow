function recordSettings(){
 if(!isMethod(mode))return
 settings[mode]=[...$('config').querySelectorAll('select,input')].map(el=>el.type==='checkbox'?el.checked:el.value)
}
function restoreSettings(a){
 $('config').querySelectorAll('select,input').forEach((el,i)=>{if(el.type==='checkbox')el.checked=a[i]===true;else if(typeof a[i]==='string')el.value=a[i]})
}
function encodeSession(){return JSON.stringify(workbookState())}
function validMatrix(a){return Array.isArray(a)&&a.length>=2&&a.length<=50001&&a[0].length>0&&a[0].length<=512&&a.length*a[0].length<=2000000&&a.every(r=>Array.isArray(r)&&r.length===a[0].length&&r.every(x=>typeof x==='string'))}
function openProject(p){
 if(p.format==='statflow-import-1'){
 check(validMatrix(p.rows)&&typeof p.name==='string'&&/^[A-F]$/.test(p.engine),'不完整的导入项目')
 init(p.rows,p.name,false);newSession('import');trace('本机 CSV 读取完成 · '+p.engine);go(1);return
 }
 validateState(p);validateStudy(p)
 if(p.others!=null)check(Array.isArray(p.others)&&p.others.length<20&&Number.isInteger(p.bookIndex)&&p.bookIndex>=0&&p.bookIndex<=p.others.length,'工作簿索引错误')
 for(let w of p.others||[]){validateState(w);validateStudy(w);check(w.format==='statflow-4'&&validMatrix(w.original)&&typeof w.name==='string'&&Array.isArray(w.reports)&&Array.isArray(w.trial)&&Array.isArray(w.historyLog)&&Array.isArray(w.log),'项目中有损坏的工作表')}
 let a=[p.H,...p.D];check(['statflow-2','statflow-3','statflow-4'].includes(p.format)&&validMatrix(a)&&validMatrix(p.original)&&typeof p.name==='string'&&p.metadata.length===p.H.length&&p.metadata.every(v=>typeof v.label==='string'&&typeof v.values==='string')&&Number.isInteger(p.revision)&&p.excluded.every(v=>Number.isInteger(v)&&v>=0&&v<p.D.length),'不支持的项目格式')
 check(Array.isArray(p.log)&&Array.isArray(p.historyLog)&&p.historyLog.every(r=>Array.isArray(r)&&r.every(x=>typeof x==='string'))&&p.reports.every(r=>Number.isInteger(r.m)&&isMethod(r.m)&&Array.isArray(r.tables)&&r.tables.every(t=>t.length&&t.every(Array.isArray))&&Array.isArray(r.notes)&&Array.isArray(r.excluded)),'项目记录损坏')
 check(Array.isArray(p.trial)&&p.trial.every(t=>Array.isArray(t.times)&&Array.isArray(t.memory)&&/^[A-F]$/.test(t.cfg.e)),'实验记录无效')
 check(!p.versions||p.versions.every(v=>validMatrix([v.state.H,...v.state.D])&&v.state.metadata.length===v.state.H.length&&Array.isArray(v.state.excluded)),'版本数据不完整')
 check(!p.figures||p.figures.every(f=>f.config&&Array.isArray(f.columns)),'图表配置损坏')
 let d=p.isDemo===true&&JSON.stringify(p.original)===JSON.stringify(sample)
 init(structuredClone(p.original),p.name,d)
 H=p.H;D=p.D;metadata=p.metadata;reindex();newSession(p.sessionType);original=p.original;excluded=new Set(p.excluded);metadata=p.metadata;revNo=p.revision;log=p.log;reports=p.reports;historyLog=p.historyLog;settings=p.settings||{};trial=p.trial
 applied=p.applied?.engine&&/^[A-F]$/.test(p.applied.engine)&&Array.isArray(p.applied.profile)?p.applied:null
 diskKey='';fromStudy(p);book=p.others||[];bookIndex=p.bookIndex||0;workId=typeof p.workId==='string'&&/^[a-z0-9-]{1,70}$/.test(p.workId)?p.workId:uid();versions=p.versions||[];figures=p.figures||[];chartState=p.chartState||null;currentVersion=p.currentVersion||'原始数据';fload(p.filters);reindex();trace('恢复项目快照');go(1)
}
