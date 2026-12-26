// Style presets and chart definitions. All drawing controls belong to one panel only.
const looks=[
 ['StatFlow 学术','205caa 149887 e89238 875fbe d65748 5ca5db e3bb58 59677d','#193551',21,2,4],
 ['Nature 参考','277b98 e0634b 38a486 4c5a87 edb589 85b6cf ac665e 747d69','#172739',18,1.5,3],
 ['Science 参考','2057aa cf352f 00a183 f2a413 985ba1 70b1cc 8a9847 4c5869','#19283d',21,2,4],
 ['NEJM 参考','226981 b54738 158278 d69c52 8e6951 579ac0 775392 8998a7','#133847',18,1.5,3],
 ['莫兰迪','70879a d58d80 709e96 bc9963 9a869e c59fa7 97adbb 919977','#3d525f',21,2,4],
 ['黑白打印','282828 929292 505050 bcbcbc 666666 aaaaaa 404040 cccccc','#151515',18,1.5,3],
 ['色觉友好','0072b2 d55e00 009e73 cc79a7 e69f00 56b4e9 333333 e0cc39','#122938',21,2,5],
 ['学术演示','1558bd e17d18 04907c 8355c1 d4465d 46a7d5 b19633 444f75','#10356c',24,3,5]]
const families=[['比较',[0,9,2,11,15,20]],['分布',[1,5,18,17,22,23]],['构成',[4,14,10]],['关系',[3,6,12,13,19]],['趋势',[7,21]],['问卷',[8,16,27]],['统计诊断',[24,25,26]]]
const hasTwo=t=>[2,3,10,11,12,13,15,18,19,25,26,27].includes(t)
const matrixKind=t=>t===6||t===24
const roleNames=t=>({2:['分组','数值'],3:['横轴','纵轴'],6:['相关变量','相关变量'],10:['分组','类别'],11:['分组','类别'],12:['行变量','列变量'],13:['自变量','因变量'],15:['分组','数值'],18:['分组','分析变量'],19:['横轴','纵轴'],24:['成分变量','成分变量'],25:['自变量','因变量'],26:['预测分数','实际分类'],27:['表现','重要性']})[t]||[[0,4,9,14,20].includes(t)?'分类变量':t===8?'多选题':'分析变量','第二变量']
const validNum=j=>j>=0&&nums.includes(j)&&!['标识','文本','名义','日期','多选'].includes(metadata[j]?.level)
function suggestions(a,b){
 if(a<0)return [0,1,5,3]
 if(metadata[a]?.level==='多选')return [8]
 if(b>=0&&a!==b){
 if(validNum(a)&&validNum(b))return [3,13,6,25]
 if(validNum(a)||validNum(b))return [18,2,15]
 return [10,11,12]
 }
 if(metadata[a]?.level==='有序')return [16,0,9,5]
 let v=analysisRows().map(r=>r[a]).filter(x=>blankKind(x)==='有效'),k=unique(v).length
 if(validNum(a)){
 if(!k)return [0]
 let b=v.map(Number),q=quant(b,.25),r=quant(b,.75)
 if(k<=1)return [0,9]
 return b.some(x=>x<q-1.5*(r-q)||x>r+1.5*(r-q))?[5,1,17,22]:[1,5,17,22]
 }
 return k<=5?[0,9,4,14]:[0,9]
}
const whyKind=['比较不同类别的频数','观察定量分布','比较组间均值','观察两个变量之间的关系','查看少量类别构成','查看分位数与异常记录','比较多个变量之间的相关性','按作答顺序连接数值','按有效作答人数统计多选响应','比较类别数量','比较组内构成','比较各组比例','比较交叉类别','查看一元线性趋势','展示各类占比','呈现均值及区间','有序回答构成','观察分布形态','比较各组的中位数与异常点','用第三个变量表示大小','比较多个类别','按记录顺序展示面积','检查近似正态性','检查累积概率','评估主成分个数','检查残差','评估二元分类','比较表现和重要性']
function mini(i){
 let cone=[1,17].includes(i),box=[5,18].includes(i),r=[4,14].includes(i)
 let shape=r?'<circle cx="21" cy="15" r="10" stroke="#4981c9" stroke-width="'+(i===4?5:10)+'" fill="none"/><path d="M21 5A10 10 0 0 1 31 15" stroke="#26a495" stroke-width="5" fill="none"/>':
 box?[11,24,36].map((x,j)=>'<path stroke="#1862a3" d="M'+x+' 3v23"/><rect x="'+(x-5)+'" y="'+(8-j*2)+'" width="10" height="12" fill="'+(j?'#5194d4':'#1c9d90')+'"/><path d="M'+(x-5)+' '+(15-j*2)+'h10" stroke="white"/>').join(''):
 [6,12].includes(i)?Array.from({length:12},(_,j)=>'<rect x="'+(6+j%4*9)+'" y="'+(2+Math.floor(j/4)*9)+'" width="8" height="8" fill="'+['#2065ae','#cadef2','#d77656','#83b5dc'][(j*j+j+Math.floor(j/4))%4]+'"/>').join(''):
 [3,13,19,22,23,25,27].includes(i)?[22,15,21,13,9,14,6,10].map((y,j)=>'<circle cx="'+(6+j*4.6)+'" cy="'+y+'" r="'+(i===19?j%3+2:2)+'" fill="#3176bc"/>').join('')+([13,22,23].includes(i)?'<path d="M3 25L42 4" stroke="#dc825b"/>':''):
 [7,21,24,26,17].includes(i)?'<path d="'+(i===17?'M3 26Q12 26 17 9T28 10T41 26':i===26?'M3 26Q6 3 41 3':'M3 24L13 10L23 18L33 6L42 13')+'" fill="'+(i===21?'#c3dcf8':'none')+'" stroke="#226aba" stroke-width="2"/>':
 [0,8,10,16].includes(i)?[32,21,37].map((w,j)=>'<rect x="4" y="'+(3+9*j)+'" height="6" width="'+w+'" fill="'+(j===1?'#21a48d':'#427dc0')+'"/>').join(''):
 (cone?[7,16,26,19,7]:[13,23,16,8,18]).map((v,j)=>'<rect x="'+(3+j*8)+'" y="'+(28-v)+'" width="'+(cone?7:5)+'" height="'+v+'" fill="'+(j===1?'#23a58e':'#4785cd')+'"/>').join('')
 return '<svg aria-hidden="true" width="41" height="29" viewBox="0 0 46 30">'+shape+'</svg>'
}
const newPlotIds=['boxFill','edgeInk','boxOpacity','whiskerInk','medianInk','meanInk','medianWeight','whiskerWeight','whiskerDash','meanShape','pointInk','outShape','pointAlpha','outShow','meanSize','rawRadius','maxBubble','fitInk','refInk','boxColors','look','metric','heatPart','heatDiag','heatStars','negColor','neutralColor','posColor','iqrRule','boxMean','boxPoints','outInk','outSize','boxWidth','binCount','errType','catLimit','smooth','seriesInk','linePoints','topColor','heatKey','multiSep','valueMode']
const boolIds=['outShow','marks','transparent','gridLines','boldTitle','heatDiag','heatStars','boxMean','boxPoints','linePoints','heatKey']
const isOn=id=>$(id)?.checked
const rgb=(id,d)=>/^#[\da-f]{6}$/i.test($(id)?.value)?$(id).value:d
function presetColors(i){return looks[i][1].split(' ').map(v=>'#'+v)}
function paintTheme(i,redraw=true){
 if(!looks[i])i=0
 let p=looks[i],c=presetColors(i)
 $('boxFill').value=c[0];$('edgeInk').value=c[0];$('whiskerInk').value=c[0];$('medianInk').value=p[2];$('meanInk').value=c[1];$('pointInk').value=c[0];$('fitInk').value=c[1];$('refInk').value=i===5?'#555555':'#b2522e';$('boxColors').value='';$('look').value=i;$('seriesScheme').selectedIndex=0;$('colorList').value=''
 $('headingSize').value=p[3];$('strokeW').value=p[4];$('dotSize').value=p[5];$('titleInk').value=p[2];$('seriesInk').value=c[0];$('topColor').value=c[1]
 $('chartFont').selectedIndex=i===3?1:0;$('fontSize').value=i===7?'18':'14';$('gridLines').checked=[0,4,5,7].includes(i);$('gridDash').selectedIndex=i===5?1:0
 $('negColor').value=i===5?'#b2b2b2':i===0?'#c44b36':c[1];$('neutralColor').value='#f8fafc';$('posColor').value=c[0];$('outInk').value=i===5?'#111111':'#c54d34'
 if(redraw)updateChart()
}
function baseColors(){return [...presetColors(+$('look').value||0),'#8671b5','#4a7d78','#af5989','#638049']}
function designColors(){
 let colors=baseColors();colors[0]=rgb('seriesInk',colors[0]);colors[1]=rgb('topColor',colors[1])
 if($('seriesScheme').selectedIndex===3)return seriesColors(colors)
 return colors
}
function paletteUI(){
 return '<div class="swatches">'+looks.map(([n],i)=>'<button id="look'+i+'" onclick="paintTheme('+i+')"><span>'+presetColors(i).slice(0,5).map(x=>'<i style="background:'+x+'"></i>').join('')+'</span>'+n+'</button>').join('')+'</div><div class="row">'+action('存为模板','saveStyle()')+action('我的模板','userStyles()')+'</div>'
}
function fold(id,n,s,open=false){return '<details id="'+id+'" class="optionGroup" '+(open?'open':'')+'><summary>'+n+'</summary>'+s+'</details>'}
function lab(n,s){return '<label class="setting"><span>'+n+'</span>'+s+'</label>'}
function tick(id,n,on=false){return '<label><input type="checkbox" id="'+id+'" '+(on?'checked':'')+'>'+n+'</label>'}
function tone(id,n,c){return lab(n,'<input id="'+id+'" type="color" value="'+c+'">')}
function panel4(){
 let sel=selectLab
 return '<div class="switcher mainSwitch">'+action('图表设置','graphTab(0)')+action('样式设置','graphTab(1)')+'</div><div id="panelScroll"><div id="typePane">'+
 fold('picker','图表类型　<span id="currentKind"></span>','<div class="switcher">'+action('推荐','tabKinds(false)')+action('全部','tabKinds(true)')+'</div><div id="allKinds" hidden><input id="typeSearch" type="search" placeholder="搜索图表">'+sel('family',['全部分类',...families.map(v=>v[0])])+'</div><div id="typeList" class="types">'+kinds.map((n,i)=>'<button id="kind'+i+'" onclick="setKind('+i+')" title="'+whyKind[i]+'">'+mini(i)+'<span>'+n+'</span></button>').join('')+'</div>',true)+
 '<div id="layChoices">'+lab('绘图布局',sel('composeMode',['自动','合并绘制','分面绘制','独立绘制']))+'<small id="layNote"></small></div>'+fold('dataOpts','数据设置','<div id="sortBox">'+lab('排序',sel('pSort',['数值降序','标签升序','原始顺序']))+'</div><div id="freqBox">'+lab('统计量',sel('pStat',['人数','百分比']))+'</div>'+'<div id="limitBox">'+lab('显示类别上限',sel('catLimit',[8,12,16,24,40],12))+'</div>')+
 fold('paramBox','<span id="paramTitle">参数</span>',
 '<div id="whisker">'+lab('须线',sel('iqrRule',['1.5 × IQR','3 × IQR','最小和最大值']))+'</div><div id="bins">'+lab('分箱数',sel('binCount',['自动',5,8,10,12,15,20,25,30]))+'</div><div id="coeff">'+lab('相关系数',sel('metric',['Pearson','Spearman','Kendall τ-b']))+'<small>使用所选变量均有效的样本。</small></div><div id="err">'+lab('误差范围',sel('errType',['均值置信区间','标准误','标准差']))+'</div><div id="band">'+lab('带宽倍数',sel('smooth',[0.5,0.75,1,1.5,2],1))+'</div><div id="sepBox">'+lab('分隔符','<input id="multiSep" placeholder="自动识别">')+'</div><div id="groupValue">'+lab('统计量',sel('valueMode',['组内百分比','人数']))+'</div>')+'</div>'+
 '<div id="elementPane" hidden>'+'<div id="copyLook">'+action('应用样式到全部图表','copyAllStyles()')+'</div>'+fold('themeBox','科研主题',paletteUI(),true)+
 fold('headingBox','标题与图注','<input id="chartName" placeholder="自动标题"><input id="subTitle" placeholder="副标题">'+lab('标题位置',sel('alignTitle',['标题左对齐','标题居中']))+lab('字号',sel('headingSize',[16,18,21,24],21))+tick('boldTitle','标题加粗',true)+tone('titleInk','标题颜色','#203855')+'<input id="caption" placeholder="图注 · 样本量或数据来源">')+
 fold('cartesian','坐标轴与网格','<div id="scaleFields">'+['x','y'].map((id,i)=>'<input id="'+id+'label" placeholder="'+(i?'纵':'横')+'轴名称与单位"><div class="bounds">'+['Low','High','Step'].map((k,j)=>'<input id="'+id+k+'" type="number" step="any" placeholder="'+['最小','最大','间隔'][j]+'">').join('')+'</div>').join('')+'<small>留空自动，设置范围可能裁切数据。</small></div>'+tick('gridLines','水平网格线')+sel('gridDash',['实线网格','虚线网格']))+
 fold('legendBox','图例',lab('位置',sel('keyLocation',['上方','下方','隐藏'])))+
 fold('inkBox','数据系列',tone('seriesInk','主色','#205caa')+'<div id="fitBox">'+tone('fitInk','拟合线','#cf5a21')+'</div><div id="refBox">'+tone('refInk','参考线','#b2522e')+'</div><div id="bubbleBox">'+lab('最大半径',sel('maxBubble',[10,16,22,28,34],22))+'</div>'+'<div id="multiInk">'+tone('topColor','第二系列','#149887')+'<div id="perInk"></div><details><summary>批量色值</summary><input id="colorList" placeholder="#1766dc, #e68a28"></details></div><div id="lineBox">'+lab('线宽',sel('strokeW',[1,1.5,2,2.5,3,4],2))+'</div><div id="pointBox"><div id="regularPoint">'+lab('点半径',sel('dotSize',[2,3,4,5,6],4))+'</div>'+lab('不透明度',sel('dotOpacity',[0.3,0.5,0.6,0.8,1],0.6))+'</div><div id="lineDots">'+tick('linePoints','显示折点')+'</div>')+
 fold('markBox','数据标签',tick('marks','显示数值',true)+lab('小数位数',sel('digits',[0,1,2,3,4],2)))+
 fold('heatOptions','色阶与矩阵',tone('negColor','负相关','#c44b36')+tone('neutralColor','零值','#f8fafc')+tone('posColor','正相关','#205caa')+sel('heatPart',['完整矩阵','下三角','上三角'])+tick('heatDiag','显示对角线',true)+tick('heatStars','显著性星号')+tick('heatKey','显示色阶',true))+
 fold('boxOptions','箱体与标记',tone('boxFill','填充色','#205caa')+'<div id="otherBoxes"></div>'+tone('edgeInk','边框','#205caa')+lab('不透明度',sel('boxOpacity',[15,30,45,60,80,100],45))+lab('箱宽',sel('boxWidth',['窄','适中','宽'],'适中'))+
 fold('boxLines','中位线与须线',tone('medianInk','中位线','#193551')+lab('中位线宽',sel('medianWeight',[1,1.5,2,3,4],2))+tone('whiskerInk','须线','#205caa')+lab('须线宽',sel('whiskerWeight',[1,1.5,2,3],1.5))+lab('须线类型',sel('whiskerDash',['实线','虚线','点线'])))+
 tick('boxMean','显示均值',true)+'<div id="meanStyle">'+tone('meanInk','均值颜色','#149887')+lab('形状',sel('meanShape',['叉号','圆形','菱形']))+lab('半径',sel('meanSize',[3,4,5,6,7],4))+'</div>'+
 '<div id="outStyle">'+tick('outShow','显示异常点',true)+'<div id="outDetails">'+tone('outInk','异常点颜色','#c54d34')+lab('形状',sel('outShape',['圆形','菱形','方形']))+lab('半径',sel('outSize',[3,4,5,6,7],5))+'</div></div>'+
 tick('boxPoints','叠加原始数据点')+'<div id="rawStyle">'+tone('pointInk','数据点','#205caa')+lab('半径',sel('rawRadius',[1,2,3,4],2))+lab('不透明度',sel('pointAlpha',[0.2,0.4,0.6,0.8,1],0.4))+'</div>')+
 fold('canvasBox','字体与画布',lab('字体',sel('chartFont',['微软雅黑','宋体','等线','Arial']))+lab('基础字号',sel('fontSize',[12,14,16,18,20],14))+lab('比例',sel('ratio',['16:9','4:3','1:1']))+tick('transparent','透明背景'))+'</div>'+
 '<div hidden><input id="boxColors">'+sel('chartType',kinds)+sel('palette',['学术蓝','青绿','石墨','暖橙','紫藤','蓝橙'])+sel('seriesScheme',['主题色','色觉友好','黑白打印','自定义系列'])+'<input id="look" value="0"></div></div>'
}
