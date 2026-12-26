// Shared scales are fitted once, across all series. IDs always refer to the unfiltered worksheet.
function combinedChart(job,R,V,txt,block,line,path,fmtN,mark,colors,cut){
 let {ids,t}=job,cols=t===3?ids.slice(1):ids,names=cols.map(j=>H[j]),svg='',n=0,extra=''
 let limit=+$('catLimit').value||12,mode=$('keyLocation').selectedIndex
 let top=96,bottom=V-76
 let answers=cols.map(j=>R.flatMap((r,i)=>blankKind(r[j])==='有效'&&(t!==3||number(r[ids[0]]))?[[r[j],rowMap[i],i]]:[]))
 check(answers.every(a=>a.length),'每个系列至少需要一个有效观测')
 n=unique(answers.flatMap(a=>a.map(v=>v[1]))).length
 let values=answers.map(a=>a.map(r=>+r[0]))
 if(![0,9,16].includes(t))check(answers.every(a=>a.every(v=>number(v[0]))),'合并绘制需要数值变量')
 function legend(labels){
 job.inks=labels
 if(mode===2)return
 let width=Math.min(labels.length,4),h=23*Math.ceil(labels.length/width)
 let y=mode===0?82:bottom+46
 if(mode===0)top+=h;else{bottom-=h;y-=h}
 labels.forEach((name,i)=>{let a=82+i%width*808/width,b=y+23*Math.floor(i/width)
 svg+='<g><title>'+esc(name)+'</title>'+block(a,b-10,14,11,colors[i])+txt(a+20,b,cut(name,Math.min(22,Math.floor(52/width))),'start',13)+'</g>'})
 }
 if([0,9,16].includes(t)){
 let cats=unique(answers.flatMap(a=>a.map(v=>v[0]))),percent=t===16||$('pStat').selectedIndex===1
 let maps=answers.map(a=>{let m=new Map();for(let [x,i] of a){if(!m.has(x))m.set(x,[]);m.get(x).push(i)}return m})
 let count=(l,x)=>maps[l].get(x)?.length||0,amount=(l,x)=>count(l,x)*(percent?100/answers[l].length:1)
 check(cats.length<=1000,'类别过多，请先分组')
 if(t===16){check(cats.length<=12,'量表类别数超过 12');cats.sort(compareCell)}
 else if($('pSort').selectedIndex===0)cats.sort((a,b)=>sum(cols.map((_,i)=>count(i,b)-count(i,a))))
 else if($('pSort').selectedIndex===1)cats.sort(compareCell)
 plotted=[['变量',...cats],...names.map((s,l)=>[s,...cats.map(x=>count(l,x))])]
 job.categories=cats.length
 if(t!==16&&cats.length>limit){extra='仅绘制前 '+limit+' 类。';cats=cats.slice(0,limit)}
 legend(t===16?cats:names)
 let height=bottom-top
 if(t===16){
 let step=height/names.length
 names.forEach((s,i)=>{
 let x=185,y=top+i*step;svg+=txt(173,y+step*.45,cut(s,10),'end',13)
 cats.forEach((v,l)=>{let q=amount(i,v),w=6.8*q;if(!w)return
 svg+=hit(maps[i].get(v),s+' · '+v+' · '+fmtN(q)+'%',cols[i])+block(x,y,w,.78*step,colors[l])+(mark&&w>57?txt(x+w/2,y+.43*step,fmtN(q)+'%','middle',12,'white'):'')+'</g>';x+=w})
 })
 }else{
 let max=Math.max(...cats.map(v=>Math.max(...cols.map((_,i)=>amount(i,v))))),step=(t===9?805:height)/cats.length,bar=step*.8/names.length
 cats.forEach((v,l)=>{
 let x=68+step*l,y=top+step*l
 svg+=t===9?txt(x+step/2,bottom+20,cut(v,Math.max(3,Math.floor(step/14))),'middle',12):txt(170,y+step*.5+4,cut(v,11),'end',12)
 cols.forEach((j,i)=>{
 let m=amount(i,v),len=m/max*(t===9?height:640),pos=i*bar+step*.1,caption=fmtN(m)+(percent?'%':'')
 if(!m)return
 svg+=hit(maps[i].get(v),H[j]+' · '+v+' · '+caption,j)
 svg+=t===9?block(x+pos,bottom-len,bar*.91,len,colors[i]):block(180,y+pos,len,bar*.91,colors[i])
 if(mark&&bar>(t===9?21:11))svg+=t===9?txt(x+pos+bar/2,bottom-len-5,caption,'middle',11):txt(825-640+len,y+pos+bar*.7,caption,'start',11)
 svg+='</g>'
 })
 })
 }
 extra+=percent?'按各变量有效人数计算百分比，导出表为人数。':'按各变量有效记录计数。'
 }else if(t===15){
 let opt=$('errType').selectedIndex,caption=[conf()+'% 置信区间半宽','标准误','标准差'][opt]
 let stats=values.map((a,i)=>{check(a.length>1,'每列至少需要两个数值');let m=mean(a),se=sd(a)/Math.sqrt(a.length),e=[ci95(0,se,a.length-1)[1],se,sd(a)][opt];return [names[i],a.length,m,e]})
 plotted=[['变量','人数','均值',caption],...stats]
 let lo=Math.min(...stats.map(v=>v[2]-v[3])),hi=Math.max(...stats.map(v=>v[2]+v[3])),x=v=>190+590*(v-lo)/(hi-lo||1)
 stats.forEach(([s,num,m,e],i)=>{
 let y=top+(bottom-top)*(i+.5)/stats.length,a=x(m-e),b=x(m+e)
 svg+=txt(175,y+4,cut(s,12),'end')+hit(answers[i].map(v=>v[1]),s+' · '+fmtN(m)+' ± '+fmtN(e),cols[i])+line(a,y,b,y)+line(a,y-6,a,y+6)+line(b,y-6,b,y+6)+'<circle cx="'+x(m)+'" cy="'+y+'" r="5" fill="'+colors[0]+'"/>'+(mark?txt(810,y+4,fmtN(m),'start'):'')+'</g>'
 })
 svg+=txt(190,bottom+16,fmtN(lo))+txt(780,bottom+16,fmtN(hi));extra=caption
 }else if(t===20){
 check(values.length>=3,'雷达图需要至少三个可比指标')
 let means=values.map(mean),high=Math.max(...values.map(v=>Math.max(...v)))
 check(high>0&&values.every(v=>Math.min(...v)>=0),'雷达图仅支持非负指标')
 let xy=(i,r)=>[460+Math.sin(i*2*Math.PI/means.length)*r,V/2-Math.cos(i*2*Math.PI/means.length)*r],rad=(V-210)/2
 plotted=[['指标','有效数','均值'],...names.map((s,i)=>[s,values[i].length,means[i]])]
 for(let r of [.25,.5,.75,1])svg+=path([...means,0].map((_,i)=>xy(i%means.length,rad*r)),'#cbd6e0')
 let points=means.map((m,i)=>xy(i,rad*m/high))
 svg+=path([...points,points[0]],colors[0],colors[0]+'44')
 names.forEach((s,i)=>{svg+=txt(...xy(i,rad+23),cut(s,10)+(mark?' '+fmtN(means[i]):''))})
 extra='各指标均值，轴范围 0 至 '+fmtN(high)
 }else if(t===1){
 legend(names)
 let lo=Math.min(...values.map(a=>Math.min(...a))),hi=Math.max(...values.map(a=>Math.max(...a))),bins=+$('binCount').value||Math.min(12,Math.ceil(Math.sqrt(n)))
 check(hi>lo,'常量无法分箱')
 let step=(hi-lo)/bins,dx=795/bins
 let binsBySeries=answers.map(a=>{let g=Array.from({length:bins},()=>[]);for(let [v,i] of a)g[Math.min(bins-1,Math.floor((+v-lo)/step))].push(i);return g})
 let high=Math.max(...binsBySeries.flatMap(g=>g.map(v=>v.length)))
 plotted=[['下界','上界',...names]]
 for(let i=0;i<bins;i++){
 let x=69+i*dx
 plotted.push([lo+i*step,lo+(i+1)*step,...binsBySeries.map(g=>g[i].length)])
 if(i%Math.ceil(bins/8)===0)svg+=txt(x,bottom+18,fmtN(lo+i*step),'middle',12)
 binsBySeries.forEach((g,l)=>{let q=g[i].length,w=dx/names.length,h=(bottom-top)*q/high
 if(q)svg+=hit(g[i],names[l]+' · '+q,cols[l])+block(x+w*l,bottom-h,.97*w,h,colors[l])+(mark&&w>16?txt(x+w*(l+.5),bottom-h-4,q,'middle',11):'')+'</g>'})
 }
 svg+=txt(864,bottom+18,fmtN(hi),'middle',12);extra='统一分箱 · 组内并列，末组含上界。'
 }else{
 legend(names)
 let series=answers.map((a,i)=>{
 if(t!==17)return a.map(([v,id,idx])=>[t===3?+R[idx][ids[0]]:idx+1,+v,id])
 let b=values[i],h=(+$('smooth').value||1)*1.06*sd(b)*b.length**(-.2),low=Math.min(...b),high=Math.max(...b)
 check(h>0,'密度图各列需有变异')
 return Array.from({length:120},(_,i)=>{let x=low-3*h+i*(high-low+6*h)/119;return [x,mean(b.map(v=>Math.exp(-.5*sq((x-v)/h))))/(h*Math.sqrt(2*Math.PI))]})
 })
 check(series.every(a=>a.length<=10000),'每系列最多 10000 个点')
 let span=k=>axisScale(k?'y':'x',Math.min(...series.map(a=>Math.min(...a.map(r=>r[k])))),Math.max(...series.map(a=>Math.max(...a.map(r=>r[k])))))
 let [lo,hi,xt]=span(0),[low,high,yt]=span(1),x=v=>90+(v-lo)/(hi-lo)*748,y=v=>bottom-(bottom-top)*(v-low)/(high-low)
 for(let v of xt)svg+=txt(x(v),bottom+20,+v.toPrecision(4),'middle',12)
 for(let v of yt){
 if(isOn('gridLines'))svg+='<g stroke-dasharray="'+($('gridDash').selectedIndex?'5 4':'none')+'">'+line(90,y(v),838,y(v),'#dfe6ee')+'</g>'
 svg+=txt(80,y(v)+4,+v.toPrecision(4),'end',12)
 }
 let xname=$('xlabel').value||(t===3?H[ids[0]]:t===7?'记录顺序':'数值')
 svg+=line(90,top,90,bottom)+line(90,bottom,838,bottom)+txt(460,bottom+42,cut(xname,34))+'<g transform="translate(20 '+((top+bottom)/2)+') rotate(-90)">'+txt(0,0,cut($('ylabel').value,20))+'</g>'
 svg+='<defs><clipPath id="plotBounds"><rect x="88" y="'+(top-2)+'" width="752" height="'+(bottom-top+4)+'"/></clipPath></defs><g clip-path="url(#plotBounds)">'
 plotted=[['系列',xname,t===17?'密度':'数值']]
 series.forEach((a,i)=>{
 let c=colors[i]
 if(t!==3)svg+=path(a.map(v=>[x(v[0]),y(v[1])]),c)
 for(let [u,v,id] of a){
 plotted.push([names[i],u,v])
 if(t===3||t===7&&isOn('linePoints'))svg+=hit([id],names[i]+' · '+fmtN(u)+' / '+fmtN(v),cols[i])+'<circle cx="'+x(u)+'" cy="'+y(v)+'" r="'+(+$('dotSize').value||4)+'" opacity="'+(+$('dotOpacity').value||.6)+'" fill="'+c+'"/></g>'
 }
 })
 svg+='</g>'
 }
 return [svg,n,extra]
}
