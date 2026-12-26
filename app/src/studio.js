const extraStyle=['chartFont','titleInk','boldTitle','subTitle','seriesScheme','keyLocation','gridDash','xLow','xHigh','yLow','yHigh','xStep','yStep','colorList']
function seriesColors(cols){
 let scheme=$('seriesScheme').selectedIndex
 if(scheme===1)return ['#0072b2','#d55e00','#009e73','#cc79a7','#e69f00','#56b4e9','#333333','#f0e442','#6a598e','#967347']
 if(scheme===2)return ['#202020','#888888','#444444','#bbbbbb','#686868','#aaaaaa','#555555','#999999','#777777','#cccccc']
 if(scheme===3){
 let cs=$('colorList').value.trim().split(/[,，\s]+/)
 check(cs.length<=12&&cs.every(x=>/^#[0-9a-f]{6}$/i.test(x)),'请按 #1766dc, #e68a28 格式填写最多 12 个颜色')
 return [...cs,...cols.slice(cs.length)]
 }
 return cols
}
function axisScale(id,lo,hi){
 let read=(k,d)=>{let v=$(id+k).value.trim();return v===''?d:+v}
 let a=read('Low',lo),b=read('High',hi)
 if(a===b&&lo===hi&&$(id+'Low').value===''&&$(id+'High').value===''){a--;b++}
 let step=read('Step',(b-a)/5)
 check([a,b,step].every(Number.isFinite)&&b>a&&step>0&&step<=b-a&&(b-a)/step<=12.000001,id.toUpperCase()+' 轴范围或间隔无效，请保持 1–12 个间隔。')
 let ticks=Array.from({length:Math.floor((b-a)/step+1e-8)+1},(_,i)=>a+step*i)
 return [a,b,ticks]
}
function editChart(i,duplicate=false){
 let f=figures[i],s=prompt('图表名称',f.title+(duplicate?' 副本':''))
 if(!s?.trim())return
 if(duplicate)figures.push({...structuredClone(f),title:s.trim()});else f.title=s.trim()
 touch();savedList()
}
function batchSVG(){
 check(figures.length,'请先保存图表')
 let prev=plotConfig(),out={}
 try{
 figures.forEach((f,i)=>{
 if(f.svg){out[String(i+1).padStart(2,'0')+'.svg']=f.svg;return}
 check(f.columns.every((h,j)=>H[j]===h),'变量已变化，请先更新「'+f.title+'」')
 applyPlot(f.config)
 try{out[String(i+1).padStart(2,'0')+'.svg']=plot()}catch(e){throw Error(f.title+' · '+e.message)}
 })
 out['index.txt']=figures.map((f,i)=>String(i+1).padStart(2,'0')+'  '+f.title).join('\r\n')
 saveBlob(zipParts(out),'StatFlow-图表.zip')
 }finally{applyPlot(prev)}
}
function chartData(){plot();modal('绘图数据','<p>'+esc(plotNote)+'</p>'+action('导出全部数据',"saveBlob(workbook(plotted.map(r=>r.map(String))),'图表数据.xlsx')")+box('前 100 行',table(plotted[0],plotted.slice(1,101))))}

