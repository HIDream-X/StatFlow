// Inference, diagnostics and linked data columns
const conf=()=>[90,95,99].includes(prefs.confidence)?prefs.confidence:95
const sig=()=>(100-conf())/100
const zcrit=()=>({90:1.64485362695147,95:1.95996398454005,99:2.5758293035489})[conf()]
function shape(a){
 let m=mean(a),v=a.map(x=>x-m),s=mean(v.map(sq))
 return s>0?[mean(v.map(x=>x**3))/s**1.5,mean(v.map(x=>x**4))/sq(s)-3]:['—','—']
}
function fisherCI(r,n){
 if(n<4||!Number.isFinite(r))return ['—','—']
 if(Math.abs(r)>=1)return [Math.sign(r),Math.sign(r)]
 return [-1,1].map(s=>Math.tanh(Math.atanh(r)+s*zcrit()/Math.sqrt(n-3)))
}
function corrPairs(C,l,n,method,probs){
 let rows=C.flatMap((r,i)=>r.slice(0,i).map((v,j)=>{
 let p=method===2?probs[i][j]:tp(v*Math.sqrt((n-2)/Math.max(0,1-v*v)),n-2)
 return [l[i],l[j],v,pval(p),n,p<sig()?'是':'否',...(!method?fisherCI(v,n):[])]
 }))
 return box('双侧检验 · 未作多重校正',table(['变量一','变量二','系数',method?'近似 p':'p','n','显著',...(!method?[conf()+'% 下限','上限']:[])],rows))+
 note('各变量使用相同的完整样本。'+(method===2?'Kendall τ-b 已校正两侧并列，双侧 p 使用正态近似。':method?'Spearman 对相同值取平均秩，p 值使用大样本近似。':'Pearson 区间使用 Fisher z 近似，需至少 4 份。')+'相关不表示因果。')
}
function levene(gs){
 let d=gs.map(a=>{let m=quant(a,.5);return a.map(v=>Math.abs(v-m))}),k=d.length,n=d.flat().length,M=mean(d.flat())
 let f=sum(d.map(g=>g.length*sq(mean(g)-M)))/(k-1)/(sum(d.map(g=>variance(g)*(g.length-1)))/(n-k))
 return ['Levene（中位数）',f,k-1,n-k,Number.isFinite(f)?pval(fp(f,k-1,n-k)):'—']
}
function tEffect(method,a,x,y,A,diff){
 if(method!==2)return box('标准化均值差',table(['效应量','估计值','标准化依据'],[[method?'Cohen’s dz':'Cohen’s d',diff/sd(A),method?'配对差值的标准差':'样本标准差']]))
 let g=unique(a.map(r=>r[y])),gs=g.map(s=>a.filter(r=>r[y]===s).map(r=>+r[x]))
 let denominator=Math.sqrt(sum(gs.map(b=>variance(b)*(b.length-1)))/(a.length-2))
 return box('两组描述',table(['组别','n','均值','标准差'],gs.map((b,i)=>[g[i],b.length,mean(b),sd(b)])))+
 note('Cohen’s d = '+fmt(diff/denominator)+'，按合并标准差标准化。均值差仍按 Welch 方法检验。')+
 box('方差齐性',table(['方法','F','df₁','df₂','p'],[levene(gs)]))
}
function welch(gs){
 let k=gs.length,w=gs.map(g=>g.length/variance(g))
 if(!w.every(Number.isFinite))return null
 let W=sum(w),m=dot(w,gs.map(mean))/W,u=sum(w.map((x,i)=>sq(1-x/W)/(gs[i].length-1)))
 let df=(k*k-1)/(3*u),f=sum(gs.map((g,i)=>w[i]*sq(mean(g)-m)))/(k-1)/(1+2*(k-2)*u/(k*k-1))
 return [f,k-1,df,fp(f,k-1,df)]
}
function unequal(gs,l){
 let v=welch(gs)
 if(!v)return note('含零方差组，无法计算 Welch 方差分析。')
 let k=gs.length,rows=[]
 gs.forEach((a,i)=>gs.slice(0,i).forEach((b,j)=>{
 let x=variance(a)/a.length,y=variance(b)/b.length,df=sq(x+y)/(sq(x)/(a.length-1)+sq(y)/(b.length-1)),d=mean(a)-mean(b),t=d/Math.sqrt(x+y)
 rows.push([l[i],l[j],d,t,df,pval(Math.min(1,tp(t,df)*k*(k-1)/2))])
 }))
 return box('Welch 方差分析 · 无需方差齐性',table(['F','df₁','df₂','p'],[[...v.slice(0,3),pval(v[3])]]))+box('两两比较 · Welch t，Bonferroni 校正',table(['组一','组二','均值差','t','df','校正 p'],rows))
}
function dunn(gs,l,v){
 let a=gs.flat(),n=a.length,k=l.length,s=n*(n+1)/12-sum(count(a).map(([,t])=>t**3-t))/(12*(n-1)),rows=[]
 gs.forEach((g,i)=>gs.slice(0,i).forEach((b,j)=>{
 let z=(v.part[i]-v.part[j])/Math.sqrt(s*(1/g.length+1/b.length))
 rows.push([l[i],l[j],z,pval(Math.min(1,chi(z*z,1)*k*(k-1)/2))])
 }))
 return box('Dunn 两两比较 · 并列秩及 Bonferroni 校正',table(['组一','组二','z','校正 p'],rows))
}
let projection=null
function recordScores(rows,fields){
 let ids=D.map((r,i)=>i).filter(i=>!excluded.has(i))
 projection={fields,index:rows.map(r=>ids[r[1]-1]),rev:revNo,method:mode}
 return '<div class="scoreRow">'+action('写入工作表','safe(scoreDialog)')+'<small>生成新变量，未参与计算的记录留空</small></div>'
}
function scoreDialog(){
 check(projection&&projection.rev===revNo&&projection.method===mode,'请重新运行分析')
 let a=projection.fields
 modal('保存分析变量','<p>匹配原表中的 '+projection.index.length+' 行。不会覆盖原有数据。</p><select id="scoreIndex" onchange="$(\'scoreTitle\').value=projection.fields[+this.value][0]">'+a.map(([s],i)=>'<option value="'+i+'">'+esc(s)+'</option>').join('')+'</select> <input id="scoreTitle" value="'+attr(a[0][0])+'">'+action('生成新列','safe(commitScore)',true))
}
function commitScore(){
 let {index,fields,rev}=projection,[s,values,level]=fields[+$('scoreIndex').value],title=$('scoreTitle').value.trim()
 check(rev===revNo&&title&&!H.includes(title)&&H.length<512&&(D.length+1)*(H.length+1)<=2000000,'检查名称、数据版本或容量')
 let out=Array(D.length).fill('')
 index.forEach((id,i)=>{if(Number.isFinite(values[i]))out[id]=String(values[i])})
 dismiss();gridChange('保存 '+s+' 为 '+title,()=>{H.push(title);metadata.push({label:title,level:level||'连续',values:''});D.forEach((r,i)=>r.push(out[i]))},true);jumpCol(H.length-1)
}
function olsDetails(X,rows,B,M,a,b,rss,tss){
 let k=b.length,n=X.length,df=n-k-1,mse=rss/df,ss=Math.max(0,tss-rss),F=ss/k/mse,p=fp(F,k,df)
 let pred=X.map(r=>a+dot(b,r.slice(1))),res=X.map((r,i)=>r[0]-pred[i]),Z=tr(B)
 let influence=Z.map((r,i)=>{
 let h=1/n+dot(r,M.map(w=>dot(r,w)))/(n-1),t=h<1-1e-12?res[i]/Math.sqrt(mse*(1-h)):NaN
 return [rows[i][1],pred[i],res[i],h,t,sq(t)*h/(1-h)/(k+1)]
 })
 let largest=influence.filter(r=>Number.isFinite(r[5])).sort((a,b)=>b[5]-a[5]).slice(0,10)
 return note('整体检验 p '+(p<.001?'< 0.001':'= '+pval(p))+'，'+(p<sig()?'有证据表明至少一个斜率非零。':'未发现充分证据表明斜率整体非零。')+'残差标准误为 '+fmt(Math.sqrt(mse))+'。')+
 recordScores(rows,[['预测值',pred],['残差',res],['内部学生化残差',influence.map(r=>r[4])],['Cook 距离',influence.map(r=>r[5])]])+
 box('回归方差分析',table(['来源','平方和','df','均方','F','p'],[['回归',ss,k,ss/k,F,pval(p)],['残差',rss,df,mse,'—','—'],['总计',tss,n-1,'—','—','—']]))+
 box('影响诊断 · 按 Cook 距离列出前 10 项',table(['纳入序号','预测值','残差','杠杆值','内部学生化残差','Cook 距离'],largest))+
 note('序号按纳入记录原始顺序计算。高影响点需结合原始问卷复核。杠杆值为 1 时，学生化残差及 Cook 距离不可估计。')
}
function classMetrics(X,coef){
 let y=X.map(r=>r[0]),pr=X.map(r=>1/(1+Math.exp(-coef[0]-dot(r.slice(1),coef.slice(1))))),n=sum(y),m=y.length-n
 let auc=(dot(rank(pr),y)-n*(n+1)/2)/(m*n),cells=[[0,0],[0,0]]
 pr.forEach((v,i)=>cells[y[i]][+(v>=.5)]++)
 return {pr,auc,cells}
}
function classOutput(X,coef,rows){
 let {pr,auc,cells}=classMetrics(X,coef),[[tn,fp],[fn,tp]]=cells
 return cards([['训练集 AUC',auc],['准确率',(tp+tn)/X.length],['灵敏度',tp/(tp+fn)],['特异度',tn/(tn+fp)]])+
 recordScores(rows,[['预测概率',pr],['预测分类',pr.map(v=>+(v>=.5)),'名义']])+
 box('训练样本分类 · 概率 ≥ 0.5 判为 1',table(['实际值','预测为 0','预测为 1'],[['0',tn,fp],['1',fn,tp]]))+
 note('分类指标基于拟合样本，不能代表新样本预测表现。将预测概率写入工作表后，可与真实结局绘制 ROC 曲线。')
}
function sil(P,idx,k){
 let n=P.length,counts=Array(k).fill(0);idx.forEach(v=>counts[v]++)
 let size=Math.min(n,Math.max(30,Math.floor(12000000/n/P[0].length)))
 let scores=Array.from({length:size},(_,t)=>{
 let i=Math.floor(t*n/size),g=idx[i],s=Array(k).fill(0)
 if(counts[g]===1)return 0
 for(let j=0;j<n;j++){let d=0;for(let l=0;l<P[i].length;l++)d+=sq(P[i][l]-P[j][l]);s[idx[j]]+=Math.sqrt(d)}
 let a=s[g]/(counts[g]-1),b=Math.min(...s.map((v,h)=>h===g?Infinity:v/counts[h]))
 return (b-a)/Math.max(a,b,1e-20)
 })
 return [mean(scores),size]
}

