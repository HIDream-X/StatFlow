// Transform diagnostic plots to pairs. ROC ties advance at a single score threshold.
function diagSeries(t,j,k,R){
 if(t===25&&sourceLink?.m===10)return [sourceLink.points,['模型拟合值','模型残差'],sourceLink.points.length,false,sourceLink.name]
 let a=R.map(r=>r[j]).filter(number).map(Number).sort((x,y)=>x-y)
 if(t===22||t===23){
 check(a.length>=3&&sd(a)>0,'至少需要三个数值且方差非零')
 let m=mean(a),s=sd(a),cdf=z=>z<0?chi(z*z,1)/2:1-chi(z*z,1)/2
 let p=a.map((x,i)=>{
 let u=(i+.5)/a.length,z=(x-m)/s
 if(t===23)return [u,cdf(z)]
 let l=-9,h=9
 for(let n=0;n<32;n++){let v=(l+h)/2;if(cdf(v)<u)l=v;else h=v}
 return [(l+h)/2,z]
 })
 return [p,t===22?['理论正态分位数','样本标准分数']:['经验累积概率','理论累积概率'],a.length,true]
 }
 if(t===24){
 let ids=(modelColumns.length?modelColumns:unique([j,k])).filter(i=>nums.includes(i)&&['有序','连续'].includes(metadata[i]?.level)).slice(0,12)
 let rows=R.filter(r=>ids.every(i=>number(r[i]))),B=ids.map(i=>rows.map(r=>+r[i]))
 check(rows.length>2&&B.length>1&&B.every(v=>sd(v)>0),'至少两列非常量数值，三个完整样本')
 return [eigen(B.map(r=>B.map(v=>corr(r,v)))).map(([v],i)=>[i+1,v]),['主成分序号','相关矩阵特征值'],rows.length,false,'纳入 '+ids.map(i=>H[i]).join('、')]
 }
 check(k>=0&&j!==k,'请选择两个不同变量')
 let pairs=t===26&&sourceLink?.m===23?sourceLink.points.slice():R.filter(r=>number(r[j])&&number(r[k])).map(r=>[+r[j],+r[k]])
 check(pairs.length>=3,'有效数值对不足')
 let [x,y]=tr(pairs),n=x.length
 if(t===25){
 check(sd(x)>0&&sd(y)>0,'拟合需要非常量变量')
 let slope=corr(x,y)*sd(y)/sd(x),b=mean(y)-slope*mean(x)
 return [pairs.map(([a,v])=>[a*slope+b,v-a*slope-b]),['一元回归拟合值','残差'],n,false]
 }
 if(t===26){
 let pos=sum(y),neg=n-pos
 check(y.every(v=>v===0||v===1)&&pos&&neg,'X 为预测分数，Y 须同时包含 0 和 1')
 pairs.sort((a,b)=>b[0]-a[0])
 let p=[[0,0]],tp=0,fp=0,auc=0
 pairs.forEach(([score,v],i)=>{
 tp+=v;fp+=1-v
 if(pairs[i+1]?.[0]!==score){
 let [x0,y0]=p.at(-1);auc+=(fp/neg-x0)*(tp/pos+y0)/2;p.push([fp/neg,tp/pos])
 }
 })
 return [p,['假阳性率','真阳性率'],n,true,'AUC = '+fmt(auc)+'，分值越高越倾向阳性']
 }
 return [pairs,['表现 / 满意度','重要性'],n,false,'按 X、Y 均值划分四象限，每行代表一个评价对象']
}
function diagPlot(t,j,k,R,txt,path,line,dot,floor,c){
 let [p,head,n,diagonal,info]=diagSeries(t,j,k,R)
 check(p.length<=10000,'绘图最多 10000 点')
 let [X,Y]=tr(p),lo=Math.min(...X),hi=Math.max(...X),low=Math.min(...Y),high=Math.max(...Y)
 if(diagonal){lo=low=t===22?Math.min(lo,low):0;hi=high=t===22?Math.max(hi,high):1}
 let x=v=>114+(v-lo)/(hi-lo||1)*730,y=v=>floor-15-(v-low)/(high-low||1)*(floor-108)
 let s=line(104,80,104,floor,c)+line(104,floor,860,floor,c)
 if(diagonal)s+=line(x(lo),y(lo),x(hi),y(hi),rgb('refInk','#bbbdc3'))
 if(t===25)s+=line(104,y(0),860,y(0),rgb('refInk','#d26a42'))
 if(t===27)s+=line(x(mean(X)),80,x(mean(X)),floor,rgb('refInk','#cb732d'))+line(104,y(mean(Y)),860,y(mean(Y)),rgb('refInk','#cb732d'))
 if(t===24||t===26)s+=path(p.map(([u,v])=>[x(u),y(v)]))
 if(t!==26)s+=p.map(([u,v])=>dot(x(u),y(v),3)).join('')
 s+=txt(470,floor+39,head[0])+txt(104,73,head[1],'start')+txt(114,floor+20,fmt(lo))+txt(844,floor+20,fmt(hi))+txt(94,95,fmt(high),'end')+txt(94,floor-12,fmt(low),'end')
 return [s,[head,...p],n,info||'']
}
