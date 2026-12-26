// The drawing never stores a filtered offset as a worksheet row.
function hit(ids,text,column=renderJob?.ids?.at(-1)){
 let i=hits.push({ids,text,column})-1
 return '<g data-hit="'+i+'"><title>'+esc(text)+'</title>'
}
function hitClick(e){
 let node=e.target.closest?.('[data-hit]')
 if(node&&!e.shiftKey)selectHits([hits[+node.dataset.hit]],e.ctrlKey||e.metaKey)
}
function beginBrush(e){
 if(!e.shiftKey||e.button!==0)return
 let svg=e.target.closest?.('svg');if(!svg)return
 e.preventDefault()
 let rect=document.createElementNS('http://www.w3.org/2000/svg','rect'),start=[e.clientX,e.clientY],bounds
 rect.setAttribute('fill','#237adb20');rect.setAttribute('stroke','#237adb');svg.append(rect)
 function drag(v){
 let x=Math.min(start[0],v.clientX),y=Math.min(start[1],v.clientY),w=Math.abs(v.clientX-start[0]),h=Math.abs(v.clientY-start[1])
 bounds=[x,y,x+w,y+h];let m=svg.getScreenCTM().inverse(),p=new DOMPoint(x,y).matrixTransform(m)
 for(let [k,t] of Object.entries({x:p.x,y:p.y,width:w*m.a,height:h*m.d}))rect.setAttribute(k,t)
 }
 window.addEventListener('pointermove',drag)
 window.addEventListener('pointerup',v=>{
 window.removeEventListener('pointermove',drag);rect.remove();drag(v)
 let [x,y,u,w]=bounds,items=[...svg.querySelectorAll('[data-hit]')].filter(g=>{let b=g.getBoundingClientRect();return b.left<=u&&b.top<=w&&b.right>=x&&b.bottom>=y}).map(g=>hits[+g.dataset.hit])
 selectHits(items,e.ctrlKey||e.metaKey)
 },{once:true})
}
function selectHits(items,add){
 if(!add)chosenCases.clear()
 for(let h of items)for(let id of h.ids)chosenCases.add(id)
 reportHits(items.length===1?items[0].text:'框选记录',items.length===1?items[0].column:null)
}
function locateRow(i,j){
 check(i>=0&&i<D.length,'记录不存在');go(1);let p=order.indexOf(i);check(p>=0,'记录已被筛选隐藏');goCell(p,j)
}
function reportHits(msg='已选择',column){
 let ids=[...chosenCases],j=+$('plotX').value,k=+$('plotY').value,v=unique([H.findIndex((_,i)=>metadata[i].level==='标识'),j,k,...selectedFields,...modelColumns]).filter(i=>i>=0),out=$('plotExtras')
 $('figure')?.querySelectorAll?.('[data-hit]')?.forEach(e=>e.classList.toggle('picked',hits[+e.dataset.hit]?.ids.some(i=>chosenCases.has(i))))
 out.innerHTML=ids.length?'<div class="row"><strong>'+esc(msg)+' · '+ids.length+' 条</strong>'+action('标记待复核','safe(markHits)')+action('仅保留所选','safe(()=>filterHits(true))')+action('排除所选','safe(()=>filterHits(false))')+action('清除选择','selectHits([],false)')+'</div><div class="hitList"><table><tr><th>数据行</th>'+v.map(i=>'<th>'+esc(H[i])+'</th>').join('')+'</tr>'+ids.slice(0,100).map(i=>'<tr><td>'+action('定位 '+(i+1),'safe(()=>locateRow('+i+','+(column??(k>=0?k:j))+'))')+'</td>'+v.map(c=>'<td>'+esc(D[i][c])+'</td>').join('')+'</tr>').join('')+'</table></div><small>显示前 100 条。操作作用于全部选中记录。</small>':''
}
function markHits(){for(let i of chosenCases)study.review[study.rows[i]]='待复核';touch();reportHits('已标记')}
function filterHits(only){
 let ids=rowMap.filter(i=>only?!chosenCases.has(i):chosenCases.has(i))
 check(ids.length&&ids.length<rowMap.length,'请保留至少一条有效记录')
 if(confirm('将从当前样本中排除 '+ids.length+' 行，留下 '+(rowMap.length-ids.length)+' 行。可在工作台撤销。'))gridChange('图上筛选 · 排除 '+ids.length+' 行',()=>{filterState.base=unique([...filterState.base,...ids])},false,true)
}
function boxes(t,j,k,R,V,txt,line,block,c,fmtN,mark){
 let g=new Map(),valid=new Set(),rule=$('iqrRule').selectedIndex
 for(let col of renderJob?.combine?renderJob.ids:[t===5?j:k])R.forEach((r,i)=>{if(!number(r[col])||t===18&&blankKind(r[j])!=='有效')return
 let key=t===5?H[col]:r[j];if(!g.has(key))g.set(key,[]);g.get(key).push([+r[col],rowMap[i]]);valid.add(rowMap[i])})
 let n=valid.size
 check(n&&g.size<=12,'需要有效数值，最多绘制 12 组。')
 let low=Infinity,high=-Infinity,nb=0,s='',items=[]
 for(let [key,a] of g){
 let b=a.map(v=>v[0]).sort((a,b)=>a-b),[q,m,r]=[.25,.5,.75].map(p=>quant(b,p)),width=(r-q)*[1.5,3,0][rule],l=rule===2?b[0]:b.find(v=>v>=q-width),u=rule===2?b.at(-1):b.slice().reverse().find(v=>v<=r+width)
 low=Math.min(low,b[0]);high=Math.max(high,b.at(-1));items.push({key,a,q,m,r,l,u,avg:mean(b)})}
 if(renderJob?.extent)[low,high]=renderJob.extent
 let x=v=>175+660*(high===low?.5:(v-low)/(high-low)),dy=(V-162)/g.size,rad=Math.min(158,dy)*[.15,.255,.36][$('boxWidth').selectedIndex],ink=rgb('outInk','#c54d34')
 plotted=[['变量或组别','人数','下须','Q1','中位数','Q3','上须','均值','异常记录数']]
 for(let i=0;i<=5;i++){
 let v=low+(high-low)*i/5
 if(i&&low===high)break
 s+=line(x(v),90,x(v),V-65,'#e1e8f0')+txt(x(v),V-45,fmtN(v))
 }
 let defaults=baseColors(),overrides=$('boxColors').value.split(',')
 renderJob.boxes=items.map(({key},i)=>[t===5?key:labelCell(j,key),i===0?rgb('boxFill',c):/^#[0-9a-f]{6}$/i.test(overrides[i])?overrides[i]:defaults[i%defaults.length]])
 let whisk=(x1,y1,x2,y2,median=false)=>'<line x1="'+x1+'" x2="'+x2+'" y1="'+y1+'" y2="'+y2+'" stroke="'+rgb(median?'medianInk':'whiskerInk',c)+'" stroke-width="'+(+$(median?'medianWeight':'whiskerWeight').value||2)+'" stroke-dasharray="'+(median?'none':['none','6 4','2 3'][$('whiskerDash').selectedIndex])+'"/>'
 let symbol=(x,y,r,ink,shape,opacity=1)=>'<g fill="'+ink+'" opacity="'+opacity+'">'+(shape===0?'<circle cx="'+x+'" cy="'+y+'" r="'+r+'"/>':shape===3?'<path d="M'+(x-r)+' '+(y-r)+'l'+(2*r)+' '+(2*r)+'m0 '+(-2*r)+'l'+(-2*r)+' '+(2*r)+'" stroke="'+ink+'" stroke-width="2"/>':'<rect x="'+(x-r*.8)+'" y="'+(y-r*.8)+'" width="'+(r*1.6)+'" height="'+(r*1.6)+'" transform="rotate('+(shape===1?45:0)+' '+x+' '+y+')"/>')+'</g>'
 items.forEach(({key,a,q,m,r,l,u,avg},i)=>{
 let y=90+dy*(i+.5),p=new Map(),count=0,label=t===5?key:labelCell(j,key)
 s+=txt(152,y+5,String(label).slice(0,10),'end',13)+whisk(x(l),y,x(q),y)+whisk(x(r),y,x(u),y)
 for(let v of [l,u])s+=whisk(x(v),y-rad*.6,x(v),y+rad*.6)
 s+='<g><title>'+esc('Q1 '+fmtN(q)+' · 中位数 '+fmtN(m)+' · Q3 '+fmtN(r))+'</title><rect x="'+x(q)+'" y="'+(y-rad)+'" width="'+Math.max(.8,x(r)-x(q))+'" height="'+rad*2+'" fill="'+renderJob.boxes[i][1]+'" fill-opacity="'+(+$('boxOpacity').value/100)+'" stroke="'+rgb('edgeInk',c)+'"/>'+whisk(x(m),y-rad,x(m),y+rad,true)+'</g>'
 if(mark)s+=txt(894,y+5,fmtN(m),'end',13)
 if(isOn('boxMean'))s+=symbol(x(avg),y,+$('meanSize').value,rgb('meanInk','#273942'),[3,0,1][$('meanShape').selectedIndex])
 for(let [v,id] of a){if(!p.has(v))p.set(v,[]);p.get(v).push(id)}
 for(let [v,ids] of p){
 let out=v<l||v>u;if(out)count+=ids.length
 if(out?!isOn('outShow'):!isOn('boxPoints'))continue
 s+=hit(ids,(out?'异常点':'数据点')+' · '+label+' = '+v+' · '+ids.length+' 条',t===5?H.indexOf(key):k)+symbol(x(v),y+(out?0:rad*.6),out?+$('outSize').value:+$('rawRadius').value,out?ink:rgb('pointInk',c),out?$('outShape').selectedIndex:0,out?1:+$('pointAlpha').value)+'</g>'
 }
 nb+=count;plotted.push([key,a.length,l,q,m,r,u,avg,count])
 })
 renderJob.outliers=nb
 return [s,n,['1.5 × IQR','3 × IQR','最小值至最大值'][rule]+'，异常值 '+nb+' 个。'+(isOn('boxMean')?[' × 均值。',' ● 均值。',' ◆ 均值。'][$('meanShape').selectedIndex]:'')+(mark?' 右侧为中位数。':'')]
}
function mixColor(a,b,r){
 return '#'+[1,3,5].map(i=>Math.round(parseInt(a.slice(i,i+2),16)*(1-r)+parseInt(b.slice(i,i+2),16)*r).toString(16).padStart(2,'0')).join('')
}
function matrix4(j,k,R,ht,txt,block,mark,fmtN){
 let ids=(modelColumns.length?modelColumns:unique([j,k])).filter(i=>i>=0)
 check(ids.length>=2&&ids.length<=12&&ids.every(i=>nums.includes(i)&&!['标识','名义'].includes(metadata[i].level)),'请选择 2 至 12 个有序或连续数值变量')
 let rows=R.filter(r=>ids.every(i=>number(r[i]))),n=rows.length,method=$('metric').selectedIndex
 check(n>2,'至少需要三个完整样本')
 let a=ids.map(j=>rows.map(r=>+r[j])),b=method===1?a.map(rank):a,size=Math.min(85,ht/ids.length,520/ids.length),s='',part=$('heatPart').selectedIndex,metric=['Pearson','Spearman','Kendall τ-b'][method],stars=isOn('heatStars')
 let color=q=>mixColor(rgb('neutralColor','#f8fafc'),q<0?rgb('negColor','#c44b36'):rgb('posColor','#205caa'),Math.min(1,Math.abs(q)))
 let cache=new Map();plotted=[[metric,...ids.map(i=>H[i])]]
 b.forEach((r,i)=>{
 let y=94+i*size
 s+=txt(262,y+size*.6,(i+1)+' '+H[ids[i]].slice(0,14),'end',13)+txt(276+(i+.5)*size,84,i+1)
 let v=b.map((col,l)=>{
 let key=[Math.min(i,l),Math.max(i,l)].join()
 if(!cache.has(key)){
 let q=sourceLink?.m===7?sourceLink.matrix[i][l]:corr(r,col)
 check(Number.isFinite(q),'常量变量无法计算相关系数')
 cache.set(key,method===2?tauTest(r,col):[q,Math.abs(q)>=1?0:tp(q*Math.sqrt((n-2)/(1-q*q)),n-2)])
 }
 let [q,p]=cache.get(key),x=276+l*size
 if((i!==l||isOn('heatDiag'))&&!(part===1&&l>i||part===2&&l<i)){
 let text=fmtN(q)+(i!==l&&stars?(p<.001?'***':p<.01?'**':p<.05?'*':''):'')
 s+='<g><title>'+esc(H[ids[i]]+' × '+H[ids[l]]+' · '+text+(i===l?'':' · p '+fmt(p)))+'</title>'+block(x,y,size-1,size-1,color(q))+(mark?txt(x+size/2,y+size*.58,text,'middle',Math.min(14,size*1.5/text.length),Math.abs(q)>.68&&+$('look').value!==5?'white':'#172c42'):'')+'</g>'
 }
 return q});plotted.push([H[ids[i]],...v])})
 if(isOn('heatKey'))for(let i=0;i<=100;i++){let y=94+ht*i/101;s+=block(831,y,14,ht/101+1,color(1-i/50));if(i%50===0)s+=txt(853,y+6,1-i/50,'start',12)}
 return [s,n,metric+' · 整行排除缺失'+(stars?'　* p < .05，** p < .01，*** p < .001（双侧近似，未校正）':'')]
}
