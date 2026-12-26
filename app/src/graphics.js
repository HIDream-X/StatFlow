const kinds=['频数条形图','分布直方图','分组均值','散点图','环形图','箱线图','相关热力图','折线图','多选响应率','柱状图','百分比堆积','分组柱状图','交叉热力图','回归拟合图','饼图','均值误差棒','李克特量表','密度图','分组箱线图','气泡图','雷达图','面积图','正态 Q-Q 图','正态 P-P 图','碎石图','残差图','ROC 曲线','IPA 四象限']
const inks=['#206bd7','#12826d','#485665','#c06834','#8553c4','#0072b2']
let modelColumns=[],plotted=[],plotNote=''
const plotIds=[...newPlotIds,...extraStyle,'autoPlot','chartType','plotX','plotY','plotZ','pSort','pStat','palette','chartName','fontSize','marks','ratio','digits','caption','alignTitle','transparent','headingSize','strokeW','dotSize','dotOpacity','xlabel','ylabel','gridLines']
function savedList(){
 $('myCharts').innerHTML=(figures.length?action('批量导出 SVG','safe(batchSVG)'):'')+figures.map((f,i)=>'<div class="row"><button style="flex:1" onclick="safe(()=>recall('+i+'))">'+esc(f.title)+(f.svg?' · 固定':'')+'</button><button class="iconBtn" title="重命名" onclick="editChart('+i+')">✎</button><button class="iconBtn" title="复制图表" onclick="editChart('+i+',true)">⧉</button><button class="iconBtn" title="删除配置"  onclick="if(confirm(\'删除图表配置？\')){figures.splice('+i+',1);touch();savedList()}">×</button></div>').join('')||'<small>保存后可重用绘图配置</small>'
}
function figureExport(){plot();modal('导出图表',chooseExport()+'<div class="row">'+action('SVG 矢量图','saveSVG()')+action('PNG 2×','raster(2)')+action('PNG 4×','raster(4)')+action('复制图片','raster(2,true)')+action('打印整版 / PDF','dismiss();print()')+action('Excel 数据','safe(exportTables)')+'</div>'+printChoices())}
function raster(scale,copy=false){
 let img=new Image()
 img.onload=()=>{let c=document.createElement('canvas');c.width=img.width*scale;c.height=img.height*scale;c.getContext('2d').drawImage(img,0,0,c.width,c.height);c.toBlob(async b=>{if(copy)try{await navigator.clipboard.write([new ClipboardItem({'image/png':b})]);$('problem').textContent='已复制'}catch{$('problem').textContent='剪贴板不可用，请导出 PNG'}else saveBlob(b,'StatFlow.png')})}
 img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(outputSVG())
}
function plotOne(job,R){
 let t=job.t,[j=+$('plotX').value,k=+$('plotY').value,z=+$('plotZ').value]=job.ids
 if(job.combine||job.scores)k=-1
 if(sourceLink)check(sourceLink.rev===study.rev,'数据已更新，请重新分析或重新选择变量')
 check(t>=0&&j>=0&&H[j]&&R.length,'请选择有效变量和样本')
 check(metadata[j].level!=='标识'&&metadata[k]?.level!=='标识','标识列不参与绘图，请选择研究变量')
 if(t===19)check(z>=0&&z!==j&&z!==k&&validNum(z),'请选择独立的气泡大小数值变量')
 if(!job.combine&&!job.scores&&[2,3,10,11,12,13,15,18,19].includes(t))check(k>=0&&k!==j,'请选择不同的 X、Y 变量')
 let f=+$('fontSize').value||14,W=920,V=[518,690,920][$('ratio').selectedIndex],c=inks[$('palette').selectedIndex],mark=$('marks').checked,d=+$('digits').value
 let cols
 cols=[5,18].includes(t)?[rgb('boxFill','#205caa')]:designColors();c=cols[0]
 let txt=(x,y,v,anchor='middle',size=f,color='#294058')=>'<text x="'+x+'" y="'+y+'" fill="'+color+'" text-anchor="'+anchor+'" font-size="'+(y===46?size:Math.round(size*f/14*10)/10)+'">'+esc(v)+'</text>'
 let block=(x,y,w,h,color=c)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" fill="'+color+'"/>'
 let path=(a,color=c,fill='none')=>'<polyline points="'+a.join(' ')+'" stroke="'+color+'" stroke-width="'+(+$('strokeW').value||2)+'"  fill="'+fill+'"/>'
 let line=(x,y,a,b,color=c)=>path([[x,y],[a,b]],color)
 let dot=(x,y,r=+$('dotSize').value||4)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" opacity="'+(+$('dotOpacity').value||.6)+'"  fill="'+c+'"/>'
 let cut=(s,n=13)=>String(s).length>n?String(s).slice(0,n-1)+'…':String(s)
 let title=$('chartName').value||jobTitle(job)||(sourceLink?sourceLink.name:kinds[t]+' · '+cut(H[j],22)+(k>=0&&[2,3,10,11,12,13,15,18,19].includes(t)?' × '+cut(H[k],13):''))
 let titleColor=/^#[a-f0-9]{6}$/i.test($('titleInk').value)?$('titleInk').value:'#233e60'
 let svg=($('transparent').checked?'':block(0,0,W,V,'white'))+'<g font-weight="'+($('boldTitle').checked?700:400)+'">'+txt($('alignTitle').selectedIndex?W/2:36,46,cut(title,39),$('alignTitle').selectedIndex?'middle':'start',+$('headingSize').value||21,titleColor)+'</g>'
 if($('subTitle').value)svg+=txt($('alignTitle').selectedIndex?W/2:36,66,cut($('subTitle').value,56),$('alignTitle').selectedIndex?'middle':'start',13)
 let a=R.map(r=>r[j]).filter(x=>blankKind(x)==='有效'),b=a.map(Number),n=a.length
 check(n,'没有有效回答')
 if([1,3,5,7,13,17,19,21].includes(t))check(a.every(number),'X 需要数值变量')
 let fmtN=v=>Number(v).toFixed(d),val=v=>cut(labelCell(j,v)),extra=''
 let bottom=V-78,ht=bottom-90
 if((job.combine||job.scores)&&t!==5){
 let r=combinedChart(job,R,V,txt,block,line,path,fmtN,mark,cols,cut);svg+=r[0];n=r[1];extra=r[2]
 }else if([5,18,6].includes(t)){
 let r=t===6?matrix4(j,k,R,ht,txt,block,mark,fmtN):boxes(t,j,k,R,V,txt,line,block,c,fmtN,mark);svg+=r[0];n=r[1];extra=r[2]
 }else if(t>=22){
 let r=diagPlot(t,j,k,R,txt,path,line,dot,bottom,c)
 svg+=r[0];plotted=r[1];n=r[2];extra=r[3]
 }else if([0,1,2,8,9,15,20].includes(t)){
 let histLo,histStep,p=count(a),suffix='',header=['类别','人数'],multi=t===8,percent=[0,9].includes(t)&&$('pStat').selectedIndex===1
 let sep=multi?$('multiSep').value||delimiter(j):'';if(multi){check(sep,'未识别多选分隔符');let q=freqSummary(R,j,sep);p=q.c;n=q.n;extra='多选按有效作答人数计算，占比之和可超过 100%。'}
 if([2,15].includes(t)){
 let g=new Map();n=0
 for(let r of R)if(blankKind(r[j])==='有效'&&number(r[k])){let x=r[j];if(!g.has(x))g.set(x,[]);g.get(x).push(+r[k]);n++}
 p=[...g].map(([x,y])=>[x,mean(y),y.length,t===15&&y.length>1?ci95(0,sd(y)/Math.sqrt(y.length),y.length-1)[1]:0,...[0,.25,.5,.75,1].map(u=>quant(y,u))])
 header=['分组','均值','组内人数',conf()+'% 误差半宽','最小','Q1','中位','Q3','最大']
 if(t!==15){header[3]='标准差';p.forEach(r=>r[3]=r[2]>1?sd(g.get(r[0])):'')}if(t===15){check(p.every(r=>r[2]>1),'误差棒每组至少 2 人');extra='均值的 '+conf()+'% 置信区间，按各组自由度使用 t 分布。';let opt=$('errType').selectedIndex;if(opt){extra=header[3]=opt===1?'标准误':'标准差';p.forEach(r=>r[3]=sd(g.get(r[0]))/(opt===1?Math.sqrt(r[2]):1))}}
 }else if(t===1){
 let [lo,hi]=job.extent||[Math.min(...b),Math.max(...b)];check(hi>lo,'常数列无法分箱')
 let bins=+$('binCount').value||Math.min(12,Math.ceil(Math.sqrt(n))),step=(hi-lo)/bins;histLo=lo;histStep=step
 p=Array.from({length:bins},(_,i)=>[fmt(lo+i*step)+'–'+fmt(lo+(i+1)*step),0]);b.forEach(x=>p[Math.min(bins-1,Math.floor((x-lo)/step))][1]++)
 }else if(percent||multi){p=p.map(([s,q])=>[s,q/n*100,q]);suffix='%';header=['选项','占比 %','人数']}
 check(p.length,'没有完整数据')
 if(t!==1){let sort=$('pSort').selectedIndex
 if(sort===0)p.sort((x,y)=>y[1]-x[1]);else if(sort===1)p.sort((x,y)=>compareCell(x[0],y[0]));else{let s=new Map(unique(a).map((x,i)=>[x,i]));p.sort((x,y)=>s.get(x[0])-s.get(y[0]))}}
 let limit=+$('catLimit').value||12
 plotted=[header,...p]
 job.categories=p.length;if(t!==1&&p.length>limit){extra+=' 仅展示前 '+limit+' 类。';p=p.slice(0,limit)}
 let lo=Math.min(0,...p.map(r=>r[1]-(t===15?r[3]:0))),hi=Math.max(0,...p.map(r=>r[1]+(t===15?r[3]:0))),range=hi-lo||1,dx=810/p.length,dy=(V-125)/p.length
 if(t===20){check(p.length>=3,'雷达图需要至少三个类别');let xy=(i,r)=>[460+r*Math.sin(2*Math.PI*i/p.length),V/2+12-r*Math.cos(2*Math.PI*i/p.length)],radius=ht*.42
 let dots=p.map((row,i)=>xy(i,row[1]/range*radius));svg+=path([...dots,dots[0]],c,c+'32')
 p.forEach(([s,q],i)=>{svg+=path([xy(i,0),xy(i,radius)],'#9eaec0')+txt(...xy(i,radius+25),cut(s,7)+(mark?' '+fmtN(q)+suffix:''))})
 }else p.forEach(([s,q,n,e,min,q1,med,q3,max],i)=>{
 svg+=hit(R.flatMap((r,h)=>(t===1?number(r[j])&&Math.min(p.length-1,Math.floor((+r[j]-histLo)/histStep))===i:multi?String(r[j]).split(sep).map(v=>v.trim()).includes(s):r[j]===s&&(![2,15].includes(t)||number(r[k])))?[rowMap[h]]:[]),s+' · '+fmtN(q)+suffix);let x=60+(i+.5)*dx,y=84+(i+.5)*dy,xx=v=>220+550*(v-lo)/range
 if(t===9||t===1){let w=dx*(t===1?.98:.64),h=ht*q/range
 svg+=block(x-w/2,bottom-h,w,h)+(mark?txt(x,bottom-h-9,fmtN(q)+suffix):'')+txt(x,bottom+19,cut(val(s),Math.floor(dx/13)),'middle',12)
 }else{
 svg+=txt(203,y+5,val(s),'end',14)
 
 svg+=block(Math.min(xx(0),xx(q)),y-Math.min(18,.29*dy),Math.abs(xx(q)-xx(0)),Math.min(36,.58*dy))
 if(t===15)svg+=line(xx(q-e),y,xx(q+e),y,'#11283e')+line(xx(q-e),y-6,xx(q-e),y+6,'#11283e')+line(xx(q+e),y-6,xx(q+e),y+6,'#11283e')
 if(mark)svg+=txt(878,y+5,fmtN(q)+suffix,'end')
 }svg+='</g>'
 })
 }else if(t===4||t===14){
 let p=count(a),off=0;check(p.length<=10,'最多显示 10 类')
 plotted=[['类别','人数'],...p]
 p.forEach(([s,q],i)=>{let rate=q/n*100
 svg+=hit(R.flatMap((r,h)=>r[j]===s?[rowMap[h]]:[]),s+' · '+q)+'<circle cx="263" cy="'+V/2+'" r="'+(t===4?130:82)+'" stroke="'+cols[i]+'" stroke-width="'+(t===4?66:164)+'" fill="none" pathLength="100" stroke-dasharray="'+rate+' '+(100-rate)+'" stroke-dashoffset="'+(-off)+'"/>'+block(502,93+i*34,14,14,cols[i])+txt(530,106+i*34,val(s)+(mark?' '+fmtN(rate)+'%':''),'start',14)+'</g>';off+=rate})
 }else if([10,11,12,16].includes(t)){
 let rows=R.filter(r=>blankKind(r[j])==='有效'&&(t===16||blankKind(r[k])==='有效'))
 let g=t===16?[H[j]]:unique(rows.map(r=>r[j])),h=unique(rows.map(r=>r[t===16?j:k])).sort(compareCell)
 if(t===16&&numericScale(j))h=numericScale(j);else if(t===16)check(h.length<=8,'量表类别过多')
 n=rows.length;check(n&&g.length<=10&&h.length<=8,'需要有效回答，最多 10 组 × 8 类')
 let maxGroup=Math.max(...g.map(s=>rows.filter(b=>b[j]===s).length));let keyPos=t===12?0:$('keyLocation').selectedIndex,ky=keyPos===1?V-56:77,dy=(V-(keyPos===1?187:160))/g.length;plotted=[['组别',...h]]
 if(keyPos!==2||t===12)h.forEach((s,l)=>{let x=180+l*700/h.length;svg+='<g><title>'+esc(s)+'</title>'+block(x,ky,12,12,cols[l])+txt(x+16,ky+11,cut(s,Math.floor(46/h.length)),'start',12)+'</g>'})
 g.forEach((v,i)=>{let y=110+i*dy,m=rows.filter(r=>t===16||r[j]===v),x=180;svg+=txt(167,y+.45*dy,cut(v,10),'end',13)
 let counts=h.map(w=>m.filter(r=>r[t===16?j:k]===w).length);plotted.push([v,...counts])
 counts.forEach((q,l)=>{let absolute=[11,12].includes(t)&&$('valueMode').selectedIndex===1,r=q/(absolute?maxGroup:m.length),w=700/h.length;svg+=hit(R.flatMap((b,idx)=>(t===16||b[j]===v)&&b[t===16?j:k]===h[l]?[rowMap[idx]]:[]),v+' · '+h[l]+'  '+q+' / '+m.length+' ('+fmtN(100*q/m.length)+'%)')
 if(t===12){svg+=block(180+l*w,y,w-2,dy-3,mixColor('#f5f8fc',c,r))+(mark?txt(180+(l+.5)*w,y+.52*dy,absolute?String(q):fmtN(r*100)+'%','middle',13,r>.6?'white':'#172b45'):'')}
 else if(t===11){let step=dy*.86/h.length;svg+=block(180,y+l*step,640*r,step-1,cols[l])+(mark?txt(188+640*r,y+(l+.8)*step,absolute?String(q):fmtN(r*100)+'%','start',Math.min(12,step)):'')}
 else{svg+=block(x,y,700*r,dy*.78,cols[l])+(mark&&r>.09?txt(x+350*r,y+.41*dy,fmtN(100*r)+'%','middle',13,'white'):'');x+=700*r}svg+='</g>'
 })});extra=[11,12].includes(t)&&$('valueMode').selectedIndex?'组内人数。':'组内百分比，导出表为人数。'
 }else{
 let points=[7,21].includes(t)?b.map((v,i)=>[i+1,v]):R.filter(r=>number(r[j])&&number(r[k])&&(t!==19||number(r[z])&&+r[z]>=0)).map(r=>t===19?[+r[j],+r[k],+r[z]]:[+r[j],+r[k]])
 if(t===17){let h=(+$('smooth').value||1)*1.06*sd(b)*n**(-.2),lo=Math.min(...b),hi=Math.max(...b);check(h>0,'需要非常量样本')
 points=Array.from({length:100},(_,i)=>{let x=lo-3*h+i*(hi-lo+6*h)/99;return [x,mean(b.map(v=>Math.exp(-.5*sq((x-v)/h))))/(h*Math.sqrt(2*Math.PI))]})}
 check(points.length>=2&&points.length<=10000,'需要 2 到 10000 个数值点')
 if(t!==17)n=points.length
 let [X,Y,Z]=tr(points),xmin=Math.min(...X),xmax=Math.max(...X),ymin=Math.min(...Y),ymax=Math.max(...Y),maxZ=Z?Math.max(...Z)||1:1
 let series=[7,17,21].includes(t)
 if(t===21){ymin=Math.min(ymin,0);ymax=Math.max(ymax,0)}
 if(job.extent&&[3,7].includes(t))[ymin,ymax]=job.extent
 if(job.extent&&t===17){;[xmin,xmax]=job.extent}
 let xt,yt,orig=[xmin,xmax,ymin,ymax]
 ;[xmin,xmax,xt]=axisScale('x',xmin,xmax);[ymin,ymax,yt]=axisScale('y',ymin,ymax)
 if(orig[0]<xmin||orig[1]>xmax||orig[2]<ymin||orig[3]>ymax)extra+=' 手动范围裁切了部分数据。'
 let xx=x=>95+740*(x-xmin)/(xmax-xmin||1),yy=y=>bottom-ht*(y-ymin)/(ymax-ymin||1)
 plotted=[series?t===17?[H[j],'密度']:['作答顺序',H[j]]:Z?[H[j],H[k],H[z]]:[H[j],H[k]],...points]
 let labelTick=v=>Math.abs(v)<1e-12?'0':String(+v.toPrecision(5))
 for(let v of xt)svg+=txt(xx(v),bottom+19,labelTick(v),'middle',12)
 for(let v of yt){
 if($('gridLines').checked)svg+='<g stroke-dasharray="'+($('gridDash').selectedIndex?'5 4':'none')+'">'+line(95,yy(v),835,yy(v),'#dfe6ee')+'</g>'
 svg+=txt(86,yy(v)+4,labelTick(v),'end',12)
 }
 if($('xlabel').value)svg+=txt(465,bottom+39,cut($('xlabel').value,32))
 if($('ylabel').value)svg+='<g transform="translate(23 '+(bottom+80)/2+') rotate(-90)">'+txt(0,0,cut($('ylabel').value,18))+'</g>'
 svg+=line(95,90,95,bottom)+line(95,bottom,842,bottom)+'<defs><clipPath id="plotBounds"><rect x="94" y="89" width="742" height="'+(ht+2)+'"/></clipPath></defs><g clip-path="url(#plotBounds)">'
 let pts=R.flatMap((r,i)=>number(r[j])&&([7,21].includes(t)||number(r[k])&&(t!==19||number(r[z])&&+r[z]>=0))?[rowMap[i]]:[])
 let xy=points.map(([x,y])=>[xx(x),yy(y)])
 svg+=series?t===21?path([[xy[0][0],yy(0)],...xy,[xy.at(-1)[0],yy(0)]],c,c+'44'):path(xy):xy.map(([x,y],i)=>hit([pts[i]],points[i].join(' · '))+dot(x,y,Z?(+$('maxBubble').value||22)*Math.sqrt(Z[i]/maxZ):undefined)+'</g>').join('')
 if([7,21].includes(t)&&isOn('linePoints'))svg+=xy.map(([x,y],i)=>hit([pts[i]],points[i].join(' · '))+dot(x,y)+'</g>').join('')
 if(t===13){let slope=corr(X,Y)*sd(Y)/sd(X),intercept=mean(Y)-slope*mean(X);check(Number.isFinite(slope),'拟合需要非常量变量');svg+=line(95,yy(intercept+xmin*slope),835,yy(intercept+xmax*slope),rgb('fitInk','#cf5a21'));extra+=' OLS 斜率 '+fmt(slope)+'，截距 '+fmt(intercept)}
 svg+='</g>'
 }
 plotNote=(job.combine?'去重有效样本 n = ':'有效 n = ')+n+' / '+R.length+'　'+extra
 svg+=txt(36,V-20,cut($('caption').value||plotNote,60),'start',13)
 return '<svg xmlns="http://www.w3.org/2000/svg" width="920" height="'+V+'" viewBox="0 0 920 '+V+'" font-family="'+(['Microsoft YaHei','SimSun','DengXian','Arial'][$('chartFont').selectedIndex]||'Microsoft YaHei')+', sans-serif" >'+svg+'</svg>'
}
function saveSVG(){safe(()=>download('StatFlow.svg',outputSVG(),'image/svg+xml'))}

