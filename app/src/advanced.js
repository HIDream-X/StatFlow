// Two-sided conditional test. Sum tables no more probable than the observation.
function fisher22([[a,b],[c,d]]){
 let n=a+b+c+d,l=a+b,k=a+c
 let logC=(x,y)=>lg(x+1)-lg(y+1)-lg(x-y+1),base=logC(n,l),mass=x=>logC(k,x)+logC(n-k,l-x)-base
 let obs=mass(a),p=0
 for(let x=Math.max(0,l-n+k);x<=Math.min(l,k);x++){let v=mass(x);if(v<=obs+1e-9)p+=Math.exp(v)}
 return Math.min(1,p)
}
// O(n log n) inversion counts and null variance corrected for ties on both axes.
function tauTest(X,Y){
 let n=X.length,N=n*(n-1),pairs=N/2
 check(n>=3&&Y.length===n,'至少需要三对观测')
 let ties=a=>{let m=new Map();for(let x of a)m.set(x,(m.get(x)||0)+1)
 let r=[...m.values()];return [sum(r.map(t=>t*(t-1)/2)),sum(r.map(t=>t*(t-1)*(2*t+5))),sum(r.map(t=>t*(t-1)*(t-2)))]}
 let [u,a,b]=ties(X),[v,c,d]=ties(Y)
 check(u<pairs&&v<pairs,'无法计算常量列的秩相关')
 let order=X.map((_,i)=>i).sort((i,j)=>X[i]-X[j]),m=new Map(unique(Y).sort((a,b)=>a-b).map((x,i)=>[x,i+1]))
 let data=new Int32Array(n+1),query=x=>{let s=0;for(;x;x-=x&-x)s+=data[x];return s},S=0
 for(let i=0,j;i<n;i=j){
 j=i+1;while(j<n&&X[order[i]]===X[order[j]])j++
 for(let k=i;k<j;k++){let w=m.get(Y[order[k]]);S+=query(w-1)+query(w)-i}
 for(let k=i;k<j;k++)for(let w=m.get(Y[order[k]]);w<=n;w+=w&-w)data[w]++
 }
 let variance=(N*(2*n+5)-a-c)/18+2*u*v/N+b*d/(9*N*(n-2))
 return [S/Math.sqrt((pairs-u)*(pairs-v)),chi(S*S/variance,1)]
}
function rankSum4(a,b){
 let n=a.length,m=b.length,r=rank(a.concat(b)),u=sum(r.slice(0,n))-n*(n+1)/2
 let variance=n*m/(n+m)*sum(r.map(x=>sq(x-(n+m+1)/2)))/(n+m-1)
 check(n>0&&m>0&&variance>0,'需要两个非空组，且观测不能全部相同')
 let z=Math.max(Math.abs(u-n*m/2)-.5,0)/Math.sqrt(variance)
 return [u,chi(z*z,1),2*u/(n*m)-1]
}
function signed4(d){
 let a=d.filter(v=>v!==0),r=rank(a.map(Math.abs)),pos=sum(r.filter((_,i)=>a[i]>0)),neg=sum(r)-pos
 check(a.length,'配对差值全部为零')
 return [Math.min(pos,neg),chi(sq(pos-neg)/sum(r.map(sq)),1),a.length,pos,neg]
}
function path4(rows){
 let n=rows.length,x=0,y=0,z=0,xx=0,zz=0,xy=0,xz=0,zy=0
 for(let [a,b,c] of rows){x+=a;y+=b;z+=c;xx+=a*a;zz+=c*c;xy+=a*b;xz+=a*c;zy+=c*b}
 xx-=x*x/n;zz-=z*z/n;xy-=x*y/n;xz-=x*z/n;zy-=z*y/n
 let den=xx*zz-xz*xz
 if(!(den>1e-12*xx*zz&&xx>0&&zz>0))return null
 let a=xz/xx,b=(zy*xx-xz*xy)/den
 return [a,b,xy/xx,xy/xx-a*b,a*b]
}
function boot4(rows,B,seed){
 let initial=path4(rows);check(initial,'中介变量与自变量完全共线或存在常量')
 let index=()=>Math.floor((seed=(Math.imul(1664525,seed)+1013904223)>>>0)/4294967296*rows.length)
 let out=[];for(let i=0;i<B;i++){let v=path4(rows.map(()=>rows[index()]));if(v)out.push(v[4])}
 check(out.length>=B*.9,'有效重抽样不足 90%，请检查共线性与样本量')
 return [initial,quant(out,sig()/2),quant(out,1-sig()/2),out.length]
}
function linear4(y,X){
 let n=y.length,k=X.length,df=n-k-1,A=[y.map(()=>1),...X]
 let inv=inverse(A.map(a=>A.map(b=>dot(a,b)))).M,u=A.map(a=>dot(a,y)),coef=inv.map(a=>dot(a,u))
 let res=y.map((v,i)=>v-sum(A.map((a,j)=>a[i]*coef[j]))),rss=dot(res,res),mse=rss/df,ss=(n-1)*variance(y)
 check(df>0&&rss>1e-20&&ss>0,'样本不足、完全拟合或因变量无变异')
 return {rss,r2:1-rss/ss,df,mse,cov:inv.map(row=>row.map(x=>x*mse)),coef,stats:coef.map((b,i)=>{let se=Math.sqrt(inv[i][i]*mse),t=b/se;return [b,se,t,tp(t,df)]})}
}
function advancedConfig(m,defaults){
 let idx=nums.filter(validNum),base=unique([...defaults.filter(validNum),...idx])
 let [x,y,z]=base
 if([29,30].includes(m)){x=H.findIndex((h,i)=>metadata[i].level!=='标识'&&unique(D.map(r=>r[i])).length===2);if(x<0)x=1;y=base.find(i=>i!==x)}
 let role={29:['分组','数值'],30:['分组','数值'],31:['测量 A','测量 B'],32:['自变量 X','因变量 Y','中介 M'],33:['自变量 X','因变量 Y','调节 W'],34:['第一层','因变量 Y','第二层'],35:['表现','重要性']}[m]
 return role.map((s,i)=>'<label>'+s+'<select id="'+['x','y','z'][i]+'">'+opts([x,y,z][i])+'</select></label>').join('')+(m===32?lab('重抽样',selectLab('reps',[500,1000,2000,5000],1000))+'<label>随机种子<input id="seed4" type="number" value="2026"></label>':'')
}
function advancedResult(m,R){
 let j=+$('x').value,k=+$('y').value,l=+$('z')?.value,ids=[32,33,34].includes(m)?[j,k,l]:[j,k]
 check(unique(ids).length===ids.length&&ids.every(i=>metadata[i]?.level!=='标识'),'请分别选择不同的研究变量')
 check(ids.slice(m<=30?1:0).every(validNum),'数值角色须使用连续或有序变量')
 let rows=R.filter(r=>ids.every(i=>m<=30&&i===j?blankKind(r[j])==='有效':number(r[i]))),n=rows.length
 check(n>=3,'需要至少三条完整记录')
 let info=note('完整记录 '+n+' / '+R.length+'。按所选列整行排除缺失。')
 if(m<=30){
 let groups=unique(rows.map(r=>r[j]));check(groups.length>=2&&groups.length<=60,'需要 2 至 60 组')
 let values=groups.map(g=>rows.filter(r=>r[j]===g).map(r=>+r[k]))
 let summary=box(H[k]+' · 按 '+H[j]+' 分组',table(['分组','人数','均值','标准差','Q1','中位数','Q3'],values.map((a,i)=>[groups[i],a.length,mean(a),a.length>1?sd(a):'—',quant(a,.25),quant(a,.5),quant(a,.75)])))
 if(m===29)return info+summary
 if(groups.length!==2)return info+summary+note('Mann–Whitney U 需独立的两组。请换用二分类变量或先进行筛选。')
 let [u,p,r]=rankSum4(...values)
 return info+summary+box('双侧秩和检验',table(['第一组 U','渐近 p','秩二列相关'],[[u,pval(p),r]]))+note('按首组减次组计算方向。已校正并列秩及连续性。小样本宜核对精确分布。')
 }
 let [x,y,z]=ids.map(i=>rows.map(r=>+r[i]))
 if(m===31){
 let [w,p,c,a,b]=signed4(x.map((v,i)=>v-y[i]))
 return info+box('配对差值 · A − B',table(['非零对','零差值','正秩和','负秩和','W','渐近 p'],[[c,n-c,a,b,w,pval(p)]]))+note('双侧 Wilcoxon 符号秩检验。排除零差值，并列取平均秩，未作连续性校正。小样本正态近似可能不准。')
 }
 let center=a=>{let u=mean(a);return a.map(v=>v-u)}
 if(m===35){
 let u=mean(x),v=mean(y)
 return info+note('每行须代表一个指标。分割线取各列的算术均值，落在线上时归入较高侧。')+box('IPA · 表现 '+fmt(u)+'，重要性 '+fmt(v),table(['指标序号','表现','重要性','分区'],x.map((t,i)=>[i+1,t,y[i],y[i]>=v?t>=u?'保持优势':'重点改进':t>=u?'评估投入':'低优先级'])))
 }
 check(n>=8&&x.every(Number.isFinite)&&sd(x)>0&&sd(y)>0&&sd(z)>0,'需要至少 8 条记录，且三列均非常量')
 let X=center(x),Z=center(z)
 if(m===32){
 let B=+$('reps').value,seed=+$('seed4').value
 check(Number.isInteger(seed)&&seed>=0&&seed<=4294967295&&[500,1000,2000,5000].includes(B),'请设置有效重抽样次数及非负 32 位整数种子')
 check(B*n<=15000000,'当前样本较大，请减少重抽样次数或使用专业计算环境')
 let [effects,low,high,c]=boot4(tr([X,center(y),Z]),B,seed)
 return info+box('简单中介 · 两个线性方程',table(['a · X → M','b · M → Y 控制 X','总效应','直接效应','间接效应 ab'],[effects]))+box('个案重抽样 · 百分位区间',table(['请求次数','有效次数','种子',conf()+'% 下限','上限'],[[B,c,seed,low,high]]))+note('间接效应区间'+(low>0||high<0?'未包含':'包含')+'零。假定观测独立，路径分解本身不能确证因果关系。')
 }
 let mod=m===33,a=linear4(y,mod?[X,Z]:[X]),b=linear4(y,mod?[X,Z,X.map((v,i)=>v*Z[i])]:[X,Z]),F=Math.max(0,(a.rss-b.rss)/b.mse)
 let labels=['截距',H[j],H[l],'X × W']
 let s=info+note('自变量均值中心化。'+(mod?'第二层加入乘积项，简单斜率取调节变量均值及其上下一个标准差。':'两层各加入一个变量，使用同一组完整记录。'))+box('嵌套模型比较',table(['第一层 R²','第二层 R²','ΔR²','F 变化','df₁','df₂','p'],[[a.r2,b.r2,b.r2-a.r2,F,1,b.df,pval(fp(F,1,b.df))]]))
 for(let [i,o] of [a,b].entries())s+=box('第 '+(i+1)+' 层系数',table(['变量','B','标准误','t','p'],o.stats.map(([c,se,t,p],i)=>[labels[i],c,se,t,pval(p)])))
 if(mod)s+=box('X 的简单斜率',table(['W 取值','斜率','标准误','p'],[-sd(z),0,sd(z)].map(w=>{let v=b.coef[1]+w*b.coef[3],se=Math.sqrt(b.cov[1][1]+2*w*b.cov[1][3]+w*w*b.cov[3][3]);return [w+mean(z),v,se,pval(tp(v/se,b.df))]})))
 return s
}
