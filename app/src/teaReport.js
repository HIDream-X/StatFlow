function teaPaper(R,c){
 let z=teaNumbers(R,c),a=R.filter(r=>[c.att,c.pay].every(i=>blankKind(r[i])==='有效')),g=unique(a.map(r=>r[c.att])).sort(),h=unique(a.map(r=>r[c.pay])).sort()
 let cells=g.map(v=>h.map(w=>a.filter(r=>r[c.att]===v&&r[c.pay]===w).length)),df=(g.length-1)*(h.length-1)
 let chi2=0,min=Infinity
 for(let i=0;i<g.length;i++)for(let j=0;j<h.length;j++){
 let e=sum(cells[i])*sum(cells.map(row=>row[j]))/a.length;min=Math.min(min,e);chi2+=sq(cells[i][j]-e)/e}
 let test=df>0&&a.length?'Pearson χ²('+df+') = '+chi2.toFixed(2)+'，p '+(chi(chi2,df)<.001?'&lt; 0.001':'= '+pval(chi(chi2,df)))+'，Cramér’s V = '+Math.sqrt(chi2/(a.length*Math.min(g.length-1,h.length-1))).toFixed(3)+'。'+(min<5?'有小期望频数，渐近检验可能不可靠。':'若记录相互独立，可据此评估关联。'):'分组不足，无法检验。'
 let items=brandItems(),scores=items.map(j=>numericScale(j))
 let scale='原始选项不完整，需人工检查编码。'
 if(items.every(j=>j>=0)&&scores.every(Boolean)){
 let rows=R.filter(r=>items.every(j=>blankKind(r[j])==='有效'))
 if(rows.length>2){
 let A=items.map((j,k)=>rows.map(r=>scores[k].indexOf(r[j].trim())+1)),v=alpha(A)
 scale=table(['品牌行为','均值','认同或非常认同'],A.map((col,i)=>[['重复购买','愿意等补货','关注并尝试新品'][i],mean(col).toFixed(2),pct(col.filter(n=>n>=4).length,col.length)]))+'<p>从非常不认同到非常认同赋 1–5 分。三题均有回答的 '+rows.length+' 人中，Cronbach’s α = '+(Number.isFinite(v)?v.toFixed(3):'不可计算')+'。'+(v<.7?'内部一致性偏低，建议分别报告三种行为，暂不合成总分。':'合并前仍需检查题项是否测量同一概念。')+'</p>'
 }}
 let multi=(j,t)=>{let v=freqSummary(R,j,'┋');return '<h3>'+t+'　·　'+v.n+' 人有效</h3>'+table(['选项','人数','占作答者'],v.c.filter(([x])=>!x.includes('〖')).slice(0,8).map(([x,q])=>[x,q,pct(q,v.n)]))}
 let importance=H.slice(c.rank,c.rank+7).map((k,i)=>{
 let vals=R.map(r=>scaleMaps[1].indexOf(r[c.rank+i])+1).filter(x=>x>0)
 let high=vals.filter(x=>x>=4).length
 return [k.split('—').at(-1),vals.length,high,pct(high,vals.length)]
 }).sort((x,y)=>y[2]-x[2])
 let datej=H.findIndex(h=>h.includes('提交答卷时间'))
 let dates=datej<0?[]:R.map(r=>+r[datej]>30000&&+r[datej]<90000?new Date((Math.floor(+r[datej])-25569)*86400000).toISOString().slice(0,10):String(r[datej]).match(/^\d{4}[\/-]\d{1,2}[\/-]\d{1,2}/)?.[0]).filter(Boolean),peak=count(dates)[0]
 let demo=R.filter(r=>r[c.sex]==='B.女'&&r[c.job]==='A.学生'),w=demo.filter(r=>blankKind(r[c.pay])==='有效'),yes=w.filter(r=>/^[AB][.．]/.test(r[c.pay])).length
 return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>普洱茶咖 · 问卷读数</title><style>body{font:15px/1.8 "Microsoft YaHei",sans-serif;color:#163645;background:#f2f5f4;margin:0}main{max-width:960px;margin:auto;padding:28px}header,section{padding:24px 30px;border:1px solid #dbe6e4;background:white;margin:15px 0;border-radius:16px}header{background:#123c40;color:#f8ffff}header small{color:#89dfc6;letter-spacing:2px}h1,h2,h3,p{margin:10px 0}h2{font-size:21px}h3{font-size:16px;color:#087365}table{width:100%;border-collapse:collapse}td,th{padding:7px;text-align:right;border-bottom:1px solid #dce6e4}td:first-child,th:first-child{text-align:left}th{background:#eef6f4}strong{color:#087567}.metric{display:flex;gap:18px;flex-wrap:wrap}.metric b{font-size:26px;display:block;color:#9cf0ce}.metric span{flex:1;min-width:130px}.bar{display:grid;grid-template-columns:150px 1fr 52px;align-items:center;margin:9px 0;gap:8px}.bar div{background:#eef4f5}.bar i{display:block;background:#138c7b;height:16px;border-radius:4px}aside{background:#fff5db;padding:12px 16px}footer{font-size:13px;color:#566d77}@media print{body{background:white;font-size:12px;print-color-adjust:exact}section{break-inside:avoid}main{padding:0}}</style><main>'+
 '<header><small>STATFLOW　/　普洱茶咖问卷</small><h1>普洱茶咖：谁愿意为定制多付钱？</h1><div class="metric"><span><b>'+R.length+'</b>纳入记录</span><span><b>'+pct(z.yes,z.answered)+'</b>明确愿意加价</span><span><b>'+pct(z.validPrice,z.price.n)+'</b>选择前两档价格</span></div></header>'+
 box('01　从态度看定制意愿',table(['产品态度','作答人数','愿意加价','组内比例'],z.cross)+'<p>将“非常愿意”和“愿意（额外支付不超过5元）”合并，共 '+z.yes+' / '+z.answered+'。不能据此推断所有这些人都愿意多付 5 元。</p><p>'+test+' 检验按原始回答分类，使用 '+a.length+' 份完整记录，不是上表合并后的两档。不作因果推断。</p>')+
 box('02　定价应参考哪些回答？',bars(z.price.c.slice().sort())+'<p>横条表示人数。前两档合计 <strong>'+z.validPrice+' / '+z.price.n+'</strong>。另有 '+z.price.skipped+' 份跳答、'+z.price.blank+' 份空白。'+(z.price.skipped>0&&R.every(r=>r[c.att].startsWith('C.')===(blankKind(r[c.price])==='跳答'))?'本表价格题跳答恰好对应“不满意，不会再尝试”的人群。':'')+' 价格分布只代表实际回答者，不能据此确定最优价格。</p>')+
 box('03　购买渠道和产品卖点',multi(c.channel,'购买渠道')+multi(c.adv,'产品优势')+'<p>多选按“┋”拆分，同一人同一项只计一次，按各题作答人数计算占比。跳答不作否定回答。</p>')+
 box('04　哪些因素被认为重要？',table(['按人数排序','有效人数','重要或非常重要','占比'],importance)+'<p>各项分开比较。重要性评分反映主观评价，不能当作购买行为的实测驱动效应。</p>')+
 box('05　品牌行为是否适合合并？',scale)+
 box('06　复核与复现','<aside>'+z.conflict+' 份同时勾选“均未购买”和具体产品，建议先回查。'+z.never+' 份表示从来不喝却买过，购买可能用于送礼，未直接剔除。'+(peak?'提交最集中的日期为 '+peak[0]+'，共 '+peak[1]+' 份，建议核对招募渠道与投放安排。':'')+'</aside><p>分群示例：性别为女且职业为学生，共 '+demo.length+' 份，明确愿意加价 '+yes+' / '+w.length+'（'+pct(yes,w.length)+'）。这是当前样本内的探索性描述。</p>')+
 '<footer>来源为当前纳入的问卷记录，未做加权。报告不展示 IP、联系方式和开放回答原文。未核实抽样设计、回收过程及样本独立性。可用浏览器打印为 PDF。</footer></main></html>'
}
function exportTea(){download('普洱茶咖-问卷简报.html',teaPaper(active(),teaCols()),'text/html')}

