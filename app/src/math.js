const sum=a=>a.reduce((s,v)=>s+v,0),mean=a=>sum(a)/a.length,sq=x=>x*x,
variance=a=>{let m=mean(a);return sum(a.map(x=>sq(x-m)))/(a.length-1)},
sd=a=>Math.sqrt(variance(a)),tr=A=>A[0].map((_,j)=>A.map(r=>r[j])),
dot=(a,b)=>sum(a.map((x,i)=>x*b[i])), 
corr=(a,b)=>{let x=mean(a),y=mean(b);return dot(a.map(v=>v-x),b.map(v=>v-y))/(sd(a)*sd(b)*(a.length-1))},
alpha=A=>A.length/(A.length-1)*(1-sum(A.map(variance))/variance(tr(A).map(sum))),
rank=a=>{let b=[...a].sort((x,y)=>x-y),m=new Map();for(let i=0,j;i<b.length;i=j){j=i+1;while(b[j]===b[i])j++;m.set(b[i],(i+j+1)/2)}return a.map(x=>m.get(x))},
check=(x,msg='样本不足、变量恒定或矩阵不可逆，请调整变量。')=>{if(!x)throw Error(msg)}
function lg(x){
 let z=x-1,t=z+7.5,a=.99999999999980993
 ;[676.5203681218851,-1259.1392167224028,771.3234287776531,-176.6150291621406,12.507343278686905,-.13857109526572012,9.984369578019572e-6,1.5056327351493116e-7].forEach((c,i)=>a+=c/(z+i+1))
 return .9189385332046727+(z+.5)*Math.log(t)-t+Math.log(a)
}
function beta(x,a,b){
 if(x<=0)return 0;if(x>=1)return 1
 if(x>(a+1)/(a+b+2))return 1-beta(1-x,b,a)
 let c=1,d=1/(1-(a+b)*x/(a+1)),h=d
 for(let i=1;i<=500;i++){
 let u=2*i,prev=h
 for(let q of [i*(b-i)*x/((a+u-1)*(a+u)),-(a+i)*(a+b+i)*x/((a+u)*(a+u+1))]){
 d=1/(1+q*d||1e-300);c=1+q/c||1e-300;h*=c*d}
 if(Math.abs(h-prev)<1e-13*Math.abs(h))return Math.exp(lg(a+b)-lg(a)-lg(b)+a*Math.log(x)+b*Math.log1p(-x))*h/a
 }throw Error('概率计算未收敛')
}
const tp=(t,d)=>beta(d/(d+t*t),d/2,.5),fp=(f,a,b)=>beta(b/(b+a*f),b/2,a/2)
function chi(x,k){
 let a=k/2,z=x/2;if(!z)return 1
 let l=Math.exp(a*Math.log(z)-z-lg(a))
 if(z<a+1){let v=1/a,s=v;for(let i=1;i<5000;i++){v*=z/(a+i);s+=v;if(v<s*1e-14)return Math.max(0,1-l*s)}}
 else{let b=z+1-a,c=1e300,d=1/b,h=d;for(let i=1;i<5000;i++){let v=i*(a-i);b+=2;d=1/(v*d+b);c=b+v/c;h*=d*c;if(Math.abs(d*c-1)<1e-14)return l*h}}
 throw Error('概率计算未收敛')
}
function inverse(A){
 let B=A.map((r,i)=>r.concat(r.map((_,j)=>+(i===j)))),det=1
 for(let i=0;i<A.length;i++){
 let k=i;for(let j=i+1;j<A.length;j++)if(Math.abs(B[j][i])>Math.abs(B[k][i]))k=j
 if(k!==i){[B[k],B[i]]=[B[i],B[k]];det*=-1}
 let v=B[i][i];check(Math.abs(v)>1e-11);det*=v;B[i]=B[i].map(x=>x/v)
 B.forEach((r,j)=>{if(j!==i)B[j]=r.map((x,h)=>x-r[i]*B[i][h])})
 }return {M:B.map(r=>r.slice(A.length)),det}
}
function eigen(R){
 let A=R.map(r=>r.slice()),V=A.map((r,i)=>r.map((_,j)=>+(i===j)))
 for(let iter=0;iter<10000;iter++){
 let p=0,q=1
 A.forEach((r,i)=>r.forEach((v,j)=>{if(i<j&&Math.abs(v)>Math.abs(A[p][q])){p=i;q=j}}))
 if(Math.abs(A[p][q])<1e-11)return V.map((_,i)=>[A[i][i],V.map(r=>r[i])]).sort((a,b)=>b[0]-a[0])
 let a=.5*Math.atan2(2*A[p][q],A[q][q]-A[p][p]),c=Math.cos(a),s=Math.sin(a)
 function rotate(r){let x=r[p],y=r[q];r[p]=c*x-s*y;r[q]=s*x+c*y}
 A.forEach(rotate);V.forEach(rotate);A=tr(A);A.forEach(rotate);A=tr(A)
 }throw Error('特征分解未收敛')
}
