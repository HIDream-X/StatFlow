function teaCols(){
 const find=re=>H.findIndex(h=>re.test(h))
 let c={sex:find(/您的性别/),job:find(/职业类型/),time:find(/所用时间/),age:find(/年龄段/),att:find(/对茶咖混合类产品的态度/),buy:find(/购买过云南普洱/),price:find(/多少钱比较能接受/),pay:find(/支付额外费用/),adv:find(/混合类产品的优势/),channel:find(/通过哪些渠道/),taste:find(/风味比例/),form:find(/哪种形态/),use:find(/^茶咖混合产品$/),brand:find(/重复购买特定品牌/),rank:find(/重要程度.*产品产地/)}
 return Object.values(c).every(i=>i>=0)?c:null
}
const pct=(n,d)=>d?(n/d*100).toFixed(1)+'%':'—'
function freqSummary(R,j,sep){
 let skipped=0,blank=0,n=0,choices=[]
 for(let row of R){
 let vals=splitOptions(row[j],sep)
 if(blankKind(row[j])==='跳答'){skipped++;continue}
 if(!vals.length){blank++;continue}
 n++;choices.push(...vals)
 }
 return {skipped,blank,n,total:choices.length,c:count(choices)}
}
function questionStats(R,j,sep){
 let a=freqSummary(R,j,sep)
 check(a.c.length<=500,'类别超过 500，请选择分类题而非编号或开放回答')
 if(!sep){
 let cum=0,items=[...a.c].sort((x,y)=>compareCell(x[0],y[0]))
 return cards([['有效作答',a.n],['跳答',a.skipped],['空白',a.blank]])+box(H[j]+' · 单选频数',bars(a.c.slice(0,15))+table(['取值','人数','占纳入样本','有效百分比','累计有效百分比'],items.map(([v,n])=>[labelCell(j,v),n,pct(n,R.length),pct(n,a.n),pct(cum+=n,a.n)])))+note('依原始取值升序累计。无序类别的累计比例仅供核对。')
 }
 return cards([['有效作答',a.n],['总选择次数',a.total],['跳答',a.skipped],['空白',a.blank]])+
 box(H[j]+' · 人数',bars(a.c.slice(0,15))+table(['选项','人数','占作答者','占选择次数'],a.c.map(([s,n])=>[s,n,pct(n,a.n),pct(n,a.total)])))+note('分母为 '+a.n+' 位作答者或 '+a.total+' 次选择。多选题同一人的相同选项仅计一次，占作答者百分比合计可以超过 100%。')
}
function jumpAnalysis(m,j,k){
 delete settings[m];go(m);$('x').value=String(j)
 if(m===2)$('sep').value=delimiter(j)
 if(m===4)$('y').value=String(k)
 run()
}
function teaNumbers(R,c){
 let n=R.length,rows=R.filter(r=>blankKind(r[c.pay])==='有效')
 let yes=rows.filter(r=>/^[AB][.．]/.test(r[c.pay])).length
 let cross=unique(rows.map(r=>r[c.att])).filter(s=>blankKind(s)==='有效').sort().map(v=>{
 let b=rows.filter(r=>r[c.att]===v),w=b.filter(r=>/^[AB][.．]/.test(r[c.pay])).length
 return [v,b.length,w,pct(w,b.length)]})
 let price=freqSummary(R,c.price,''),validPrice=price.c.filter(([s])=>/^[AB][.．]/.test(s)).reduce((a,t)=>a+t[1],0)
 let conflict=R.filter(r=>matches({op:'互斥冲突',sep:'┋',a:'均未购买'})(r[c.buy])).length
 let never=R.filter(r=>r[c.use]==='从来不喝'&&splitOptions(r[c.buy],'┋').includes('茶咖混合产品')).length
 return {n,yes,answered:rows.length,cross,price,validPrice,conflict,never}
}
const scaleMaps=[['非常不认同','不认同','一般','认同','非常认同'],['非常不重要','不重要','一般','重要','非常重要']]
function numericScale(j){
 let v=unique(D.map(r=>r[j].trim()).filter(x=>blankKind(x)==='有效'))
 return scaleMaps.find(s=>v.length>1&&v.every(x=>s.includes(x)))
}
function brandItems(){return [/重复购买特定品牌/,/等待特定品牌/,/关注特定品牌/].map(re=>H.findIndex(h=>re.test(h)))}
function scoreItems(items,alphaNow){
 let additions=items.filter(j=>j>=0).map(j=>[j,numericScale(j)]).filter(([j,s])=>s)
 check(additions.length>0&&additions.length===items.length,'发现未识别的文字，请先检查题项的答案类别。')
 let labels=additions.map(([j])=>'评分 · '+H[j].split('—').at(-1))
 let values=additions.map(([j,s])=>D.map(r=>blankKind(r[j])==='有效'?String(s.indexOf(r[j].trim())+1):''))
 let newCount=labels.filter(v=>!H.includes(v)).length
 check(H.length+newCount<=512,'列数超限')
 labels.forEach((v,i)=>{let j=H.indexOf(v);check(j<0||D.every((r,k)=>r[j]===values[i][k]),'已存在同名且不一致的评分列，请核对原题和派生列。')})
 if(newCount){
 remember()
 additions.forEach(([j,s],i)=>{
 if(H.includes(labels[i]))return
 H.push(labels[i]);D.forEach((r,k)=>r.push(values[i][k]))
 metadata.push({label:labels[i],level:'有序',values:s.map((v,z)=>(z+1)+'='+v).join('，')})
 })
 trial=[];change('将文字量表按 1 至 5 编码，保留原题。新增 '+newCount+' 列。')
 }
 if(!alphaNow){go(17);return}
 let chosen=labels.map(s=>H.indexOf(s));delete settings[5];go(5)
 document.querySelectorAll('.var').forEach(el=>{el.checked=chosen.includes(+el.value);$('rev'+el.value).checked=false})
 run()
}
function scoreAll(){scoreItems(H.map((h,j)=>j).filter(j=>numericScale(j)),false)}
function teaSummary(R,c,plain=false){
 let {n,yes,answered,cross,price,validPrice,conflict,never}=teaNumbers(R,c)
 let button=(label,fn,main=false)=>plain?'':action(label,fn,main)
 let one=(label,j)=>button(label,'jumpAnalysis(2,'+j+')')
 let priceRows=price.c.slice().sort().map(([v,q])=>[v,q,pct(q,price.n)])
 let adv=freqSummary(R,c.adv,'┋'),channel=freqSummary(R,c.channel,'┋')
 let top=a=>table(['选项','人数','占作答者'],a.c.slice(0,6).map(([v,q])=>[v,q,pct(q,a.n)]))
 return button('导出茶咖问卷简报','safe(exportTea)',true)+cards([['当前纳入',n],['满意',R.filter(r=>r[c.att]==='A.满意').length],['价格题有效',price.n],['愿意支付额外费用',pct(yes,answered)]])+
 box('第一步　检查答卷，先别删数据',note('有 '+conflict+' 份同时选择“均未购买”和具体产品。另有 '+never+' 份回答从来不喝茶咖混合产品、但近 3 个月买过，可能用于送礼。两类记录都只提示复核。')+
 button('查看购买冲突','exampleRule(2)')+' '+button('筛选女性学生','exampleRule(0)')+' '+button('打开表格','go(1)'))+
 box('第二步　人们愿意在什么价位购买？',table(['可接受价格','人数','有效占比'],priceRows)+note('前两个价位选项合计 '+validPrice+' / '+price.n+'（'+pct(validPrice,price.n)+'）。跳答 '+price.skipped+' 份，空白 '+price.blank+' 份，均不进入本题分母。不能据此推断所有人的最高支付价格。')+
 one('看价格分布',c.price)+' '+one('看产品形态',c.form)+' '+one('看风味偏好',c.taste))+
 box('第三步　满意度和定制付费意愿有关吗？',table(['茶咖态度','作答者','愿意人数','组内愿意比例'],cross)+note('将 A 非常愿意和 B 愿意合并，得到 '+yes+' / '+answered+'。分组表只描述样本；下方检验保留原四档付费态度。')+
 button('打开态度 × 付费意愿','jumpAnalysis(4,'+c.att+','+c.pay+')',true)+' '+button('按年龄段比较','jumpAnalysis(4,'+c.age+','+c.pay+')'))+
 '<div class="panel">'+box('购买渠道 · '+channel.n+' 人作答',top(channel)+one('查看渠道多选',c.channel))+box('产品优势 · '+adv.n+' 人作答',top(adv)+one('查看优势多选',c.adv))+'</div>'+
 box('第四步　品牌题能合成一个量表吗？','<p>以重复购买、愿意等待补货、主动关注新品三道题为候选。按“非常不认同”到“非常认同”赋 1–5 分，保留原列，不做反向计分。先看 α 和题目含义，再决定是否合并。不要把购买因素重要性和品牌行为混在一起算信度。</p>'+
 button('编码三题并检验信度','safe(()=>scoreItems(brandItems(),true))',true)+' '+button('将可识别的文字量表转为数值','safe(scoreAll)'))
}
function routeSurvey(R){
 let c=teaCols()
 if(c)return teaSummary(R,c)
 let js=H.map((v,i)=>i),multi=js.filter(j=>delimiter(j)),scale=js.filter(j=>numericScale(j))
 let types=js.filter(j=>!multi.includes(j)&&!scale.includes(j)&&!/(序号|编号|IP|时间|来源|手机号|姓名|地址|电话|邮箱|微信|填空|总分)/i.test(H[j])&&unique(R.map(r=>r[j])).length<=30)
 let links=(arr)=>arr.slice(0,10).map(j=>action(H[j].slice(0,28),'jumpAnalysis(2,'+j+')')).join(' ')
 return box('从问题开始','<p>先检查异常答卷，再选一道题看分布。分析每道题时单独处理跳答，不必为了某一道题删掉整份问卷。</p>'+action('打开表头筛选','go(1)',true)+' '+action('选择分析方法','go(19)')+
 (multi.length?'<p>自动识别的多选题 · 可手动修改分隔符</p>'+links(multi):'')+
 (types.length?'<p>类别较少的变量 · 点击查看频数</p>'+links(types):'')+
 (scale.length?'<p>识别到 '+scale.length+' 个文字量表题，按重要性或认同度从低到高赋 1–5 分。</p>'+action('生成评分列，保留原题','safe(scoreAll)'):''))
}

