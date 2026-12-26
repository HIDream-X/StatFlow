function logistic(X){
 const y=X.map(r=>r[0]),n=y.length,k=X[0].length
 check(n>k&&unique(y).length===2&&y.every(v=>v===0||v===1),'需要同时包含 0 和 1 的二元因变量，样本量必须多于参数数目。')
 let cols=tr(X).slice(1),avg=cols.map(mean),s=cols.map(sd);check(s.every(x=>x>0))
 let Z=X.map(r=>[1,...s.map((v,j)=>(r[j+1]-avg[j])/v)]),zt=tr(Z),b=Array(k).fill(0)
 for(let iter=1;iter<=60;iter++){
  let p=Z.map(r=>1/(1+Math.exp(-dot(r,b)))),w=p.map(v=>v*(1-v))
  let cov=inverse(zt.map(a=>{let aw=a.map((v,i)=>v*w[i]);return zt.map(c=>dot(aw,c))})).M
  let residual=y.map((v,i)=>v-p[i]),grad=zt.map(a=>dot(a,residual)),step=cov.map(r=>dot(r,grad))
  b=b.map((v,i)=>v+step[i]);check(b.every(v=>Math.abs(v)<35),'系数发散，可能存在完全分离。')
  if(Math.max(...step.map(Math.abs))<1e-8){
   let T=b.map((_,i)=>i===0?[1,...avg.map((v,j)=>-v/s[j])]:b.map((_,j)=>i===j?1/s[i-1]:0))
   let coef=T.map(r=>dot(r,b)),se=T.map(r=>Math.sqrt(dot(r,cov.map(a=>dot(a,r)))))
   let ll=sum(y.map((v,i)=>Math.log(v?p[i]:1-p[i]))),m=mean(y),l0=n*(m*Math.log(m)+(1-m)*Math.log(1-m))
   return {coef,se,iter,ll,r2:1-ll/l0,lr:2*(ll-l0)}
  }
 }
 throw Error('迭代未收敛，请检查过多变量或分离问题')
}
// Iterated principal axes, followed by pairwise orthogonal varimax rotations.
function paf(C,k){
 let d=C.length;check(k>=1&&Number.isInteger(k)&&k<d&&d*(d-1)/2>=d*k-k*(k-1)/2,'因子数过多，模型自由度不足')
 let h=inverse(C).M.map((r,i)=>1-1/r[i]),L,conv=false
 for(let t=0;t<400;t++){
  let E=eigen(C.map((r,i)=>r.map((v,j)=>i===j?h[i]:v))).slice(0,k)
  check(E.every(([v])=>v>0),'非正特征值，请减少因子数')
  L=tr(E.map(([l,r])=>r.map(x=>Math.sqrt(l)*x)))
  let next=L.map(r=>dot(r,r))
  check(next.every(v=>v>=0&&v<=1.00001),'出现异常共同度，请检查相关结构并减少因子数')
  if(Math.max(...next.map((v,i)=>Math.abs(v-h[i])))<1e-6){conv=true;h=next;break}
  h=next
 }
 check(conv,'主轴法未收敛，请减少因子数量')
 for(let z=0;z<100;z++){
  let delta=0
  for(let i=0;i<k;i++)for(let j=0;j<i;j++){
   let u=L.map(r=>sq(r[i])-sq(r[j])),v=L.map(r=>2*r[i]*r[j])
   let angle=Math.atan2(2*(dot(u,v)-sum(u)*sum(v)/d),dot(u,u)-dot(v,v)-(sq(sum(u))-sq(sum(v)))/d)/4
   let c=Math.cos(angle),s=Math.sin(angle);delta=Math.max(delta,Math.abs(angle))
   for(let r of L){let x=r[i],y=r[j];r[i]=c*x+s*y;r[j]=c*y-s*x}
  }
  if(delta<1e-6)return {h,L}
 }
 throw Error('旋转未收敛')
}
function normCheck(a){
 let n=a.length,m=mean(a),b=a.map(v=>v-m),u=mean(b.map(sq));check(n>=8&&u>0,'至少 8 个非恒定有效值')
 let g=mean(b.map(x=>x**3))/u**1.5,e=mean(b.map(x=>x**4))/sq(u)-3,j=n*(sq(g)+sq(e)/4)/6
 return [n,g,e,j,pval(chi(j,2))]
}
function kw(groups){
 let a=groups.flat(),n=a.length,r=rank(a),offset=0
 let part=groups.map(g=>{let t=mean(r.slice(offset,offset+g.length));offset+=g.length;return t})
 let tie=1-sum(count(a).map(([v,k])=>k**3-k))/(n**3-n);check(tie>0)
 let z=12*sum(part.map((v,j)=>groups[j].length*sq(v-(n+1)/2)))/(n*(n+1)*tie)
 return {part,z,p:chi(z,groups.length-1)}
}
function pairwise(groups,g){
 let n=sum(groups.map(a=>a.length)),k=g.length,df=n-k,mse=sum(groups.map(a=>variance(a)*(a.length-1)))/df
 let dev=groups.map(a=>{let m=quant(a,.5);return a.map(x=>Math.abs(x-m))}),m=mean(dev.flat())
 let f=sum(dev.map(a=>a.length*sq(mean(a)-m)))/(k-1)/(sum(dev.map(a=>variance(a)*(a.length-1)))/df)
 let a=[]
 groups.forEach((b,i)=>groups.slice(0,i).forEach((c,j)=>{let diff=mean(b)-mean(c),t=diff/Math.sqrt(mse*(1/b.length+1/c.length));a.push([g[i],g[j],diff,t,pval(Math.min(1,tp(t,df)*k*(k-1)/2))])}))
 return note('Levene 检验（以中位数为中心） F = '+fmt(f)+'，p = '+pval(fp(f,k-1,df))+'。若不满足等方差条件，请谨慎解释下表。')+box('两两比较 · 共用组内方差，Bonferroni 校正',table(['组一','组二','均值差','t','校正 p'],a))
}
function modelResult(m,X,labels,info,rows){
 if(m===23){
 let {coef,se,iter,r2,lr}=logistic(X)
 return info+cards([['McFadden R²',r2],['似然比 χ²',lr],['模型 p',pval(chi(lr,coef.length-1))],['迭代次数',iter]])+box('结局 '+labels[0]+' = 1 · 二项 Logit',table(['变量','B','标准误','Wald z','p','OR','OR '+conf()+'% 下限','OR 上限'],coef.map((b,i)=>[i?labels[i]:'截距',b,se[i],b/se[i],pval(chi(sq(b/se[i]),1)),Math.exp(b),Math.exp(b-zcrit()*se[i]),Math.exp(b+zcrit()*se[i])])) )+classOutput(X,coef,rows)+note('保持其余变量不变，OR 表示每增加一单位的优势比。置信区间采用 Wald 近似；关联不推断因果。')
 }
 if(m===24){
 let A=tr(X),k=+$('factors').value;check(X.length>A.length&&A.length>=3,'请选至少三项，完整样本数需大于题项数')
 let {h,L}=paf(A.map(a=>A.map(b=>corr(a,b))),k)
 return info+box('主轴因子法 · Varimax 正交旋转',table(['题项',...L[0].map((_,i)=>'因子 '+(i+1)),'共同度'],L.map((r,i)=>[labels[i],...r,h[i]])))+note('初始共同度为复相关系数平方，未作 Kaiser 标准化。请结合题项语义与载荷解释维度，不能只凭本表确认效度。')
 }
}

