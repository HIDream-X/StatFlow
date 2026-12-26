// Baseline little-endian RGB TIFF, one uncompressed strip with physical resolution.
function tiffImage(width,height,dpi,rgba){
 let count=13,off=8+2+count*12+4,bits=off,x=off+6,y=off+14,start=off+22,bytes=width*height*3
 let buf=new ArrayBuffer(start+bytes),dv=new DataView(buf),a=new Uint8Array(buf),u16=(p,n)=>dv.setUint16(p,n,true),u32=(p,n)=>dv.setUint32(p,n,true)
 u16(0,0x4949);u16(2,42);u32(4,8);u16(8,count)
 let p=10
 function put(tag,type,n,value){u16(p,tag);u16(p+2,type);u32(p+4,n);u32(p+8,value);p+=12}
 put(256,4,1,width);put(257,4,1,height);put(258,3,3,bits);put(259,3,1,1);put(262,3,1,2);put(273,4,1,start)
 put(277,3,1,3);put(278,4,1,height);put(279,4,1,bytes);put(282,5,1,x);put(283,5,1,y);put(284,3,1,1);put(296,3,1,2)
 for(let k=0;k<3;k++)u16(bits+2*k,8)
 for(let k of [x,y]){u32(k,dpi);u32(k+4,1)}
 for(let i=0,j=start;i<rgba.length;i+=4){a[j++]=rgba[i];a[j++]=rgba[i+1];a[j++]=rgba[i+2]}
 return a
}
function exportPrint(){
 let dpi=+$('printDPI').value,mm=+$('printMM').value,width=Math.round(mm*dpi/25.4)
 check(mm>=40&&mm<=210&&[300,600].includes(dpi),'宽度范围为 40 至 210 mm')
 let img=new Image();img.onload=()=>safe(()=>{
 let canvas=document.createElement('canvas');canvas.width=width;canvas.height=Math.round(width*img.height/img.width)
 let c=canvas.getContext('2d');c.fillStyle='white';c.fillRect(0,0,width,canvas.height);c.drawImage(img,0,0,width,canvas.height)
 let bytes=tiffImage(width,canvas.height,dpi,c.getImageData(0,0,width,canvas.height).data)
 saveBlob(new Blob([bytes],{type:'image/tiff'}),'StatFlow-'+mm+'mm-'+dpi+'dpi.tif')
 })
 img.onerror=()=>tell('图像解析失败，请改用 SVG')
 img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(outputSVG())
}
function printChoices(){
 return box('印刷用 TIFF','<div class="row"><label>宽度（mm）<input id="printMM" type="number" min="40" max="210" value="85" style="width:86px"></label><label>分辨率（dpi）'+selectLab('printDPI',[300,600],300)+'</label>'+action('导出 TIFF','safe(exportPrint)')+'</div><small>白色背景、RGB、无压缩。常用单栏 85 mm，通栏 180 mm。请按目标期刊的要求调整。</small>')
}
function editInks(t){
 let group=$('perInk')
 if(!group||!currentJob||!plotted.length)return
 group.innerHTML='';if(!currentJob.inks&&![4,10,11,14,16].includes(t))return
 let colors=designColors(),labels=currentJob.inks||([4,14].includes(t)?plotted.slice(1).map(r=>r[0]):plotted[0].slice(1))
 group.innerHTML=labels.slice(2,12).map((s,i)=>'<label class="setting"><span>'+esc(s)+'</span><input type="color" value="'+colors[i+2]+'" data-series="'+(i+2)+'"></label>').join('')
}
function updateInk(e){
 let k=e.target.dataset.series
 if(k==null&&!['seriesInk','topColor'].includes(e.target.id))return
 if(k==null&&!$('colorList').value.trim())return
 let colors=designColors()
 colors[k!=null?+k:e.target.id==='seriesInk'?0:1]=e.target.value
 $('colorList').value=colors.join(', ');$('seriesScheme').selectedIndex=3
}
function unlink(){clearLink();$('plotX').value=-1;$('plotY').value=-1;updateChart()}
