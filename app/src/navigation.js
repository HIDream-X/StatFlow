const methodFolders=[
 ['描述性分析',[2,3,26,29],'M3 3v18h18M7 16v-4m5 4V6m5 10V9'],
 ['问卷分析',[5,6,24],'M6 4h12v17H6zM9 2h6v4H9zM9 11h6m-6 5h4'],
 ['综合评价',[13,35],'M12 3a9 9 0 1 0 9 9H12zM15 2v7h7a9 9 0 0 0-7-7Z'],
 ['差异性分析',[8,9,27,30,31],'M2 19h20M3 17C8 17 6 4 10 4s3 13 11 13M9 17c4 0 4-8 7-8s2 8 6 8'],
 ['相关性分析',[4,7],'M10 7V4h10v10h-3M4 10h10v10H4zM9 15l6-6'],
 ['回归与预测',[10,23,32,33,34],'M3 19 20 4m-3 0h3v4M5 9h1v1H5zm7 7h1v1h-1zm6-3h1v1h-1z'],
 ['降维与聚类',[11,12],'M4 7a3 3 0 1 0 6 0 3 3 0 1 0-6 0M14 7a3 3 0 1 0 6 0 3 3 0 1 0-6 0M9 17a3 3 0 1 0 6 0 3 3 0 1 0-6 0']
]
function methodMenu(m){
 return '<div class="algoHead">选择算法<button aria-label="搜索分析方法" onclick="showMethodSearch()"><svg viewBox="0 0 24 24"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg></button></div><input type="search" hidden id="methodSearch" placeholder="搜索分析方法" oninput="searchMethods(this.value)"><div id="methodList">'+methodLinks(m,'')+'</div>'
}
function methodLinks(m,s){
 let links=methodFolders.map(([label,ids,path])=>{
 let items=ids.filter(i=>(label+titles[i]+({5:'alpha 克隆巴赫',4:'fisher 精确检验',7:'pearson spearman kendall',32:'bootstrap',9:'anova',11:'pca',12:'聚类',23:'逻辑回归'}[i]||'')).toLowerCase().includes(s))
 if(!items.length)return ''
 return '<details class="algo" '+(s||items.includes(m)?'open':'')+'><summary><svg viewBox="0 0 24 24"><path d="'+path+'"/></svg>'+label+'</summary>'+items.map(i=>'<button class="'+(i===m?'on':'')+'" onclick="go('+i+')">'+titles[i]+'</button>').join('')+'</details>'
 }).join('')
 return links||'<small>没有匹配的分析方法</small>'
}
function searchMethods(v){$('methodList').innerHTML=methodLinks(mode,v.trim().toLowerCase())}
function showMethodSearch(){let el=$('methodSearch');el.hidden=!el.hidden;if(el.hidden){el.value='';searchMethods('')}else el.focus()}

