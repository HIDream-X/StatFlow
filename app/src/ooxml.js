// Minimal stored ZIP writer for offline Open XML exports. No macros, formulas or links.
const xml=v=>esc(String(v).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g,'')).replaceAll('"','&quot;')
function zipParts(parts){
 let data=[],central=[],offset=0,cdSize=0,encoder=new TextEncoder()
 let u16=n=>[n&255,n>>>8&255],u32=n=>[...u16(n),...u16(n>>>16)]
 for(let [key,value] of Object.entries(parts)){
  let name=encoder.encode(key),bytes=encoder.encode(value),crc=-1
  for(let x of bytes){crc^=x;for(let j=0;j<8;j++)crc=crc&1?(crc>>>1)^0xedb88320:crc>>>1}
  let base=[...u16(20),...u16(0),...u16(0),...u16(0),...u16(33),...u32(~crc),...u32(bytes.length),...u32(bytes.length),...u16(name.length),0,0]
  let head=Uint8Array.from([...u32(0x04034b50),...base,...name]),dir=Uint8Array.from([...u32(0x02014b50),20,0,...base,...Array(10).fill(0),...u32(offset),...name])
  data.push(head,bytes);central.push(dir);offset+=head.length+bytes.length;cdSize+=dir.length
 }
 let n=central.length
 return new Blob([...data,...central,Uint8Array.from([...u32(0x06054b50),0,0,0,0,...u16(n),...u16(n),...u32(cdSize),...u32(offset),0,0])],{type:'application/zip'})
}
function saveBlob(blob,file){
 let a=document.createElement('a');a.download=file;a.href=URL.createObjectURL(blob);a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000)
}
const rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
function relationship(type,target){
 return '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="'+rel+'/'+type+'" Target="'+target+'"/></Relationships>'
}
function packageParts(type,main,extra=''){
 return {'[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/'+main+'" ContentType="application/vnd.openxmlformats-officedocument.'+type+'.main+xml"/>'+extra+'</Types>','_rels/.rels':relationship('officeDocument',main)}
}
function workbook(a,numeric=[]){
 let ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
 let p=packageParts('spreadsheetml.sheet','xl/workbook.xml','<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
 p['xl/workbook.xml']='<workbook xmlns="'+ns+'" xmlns:r="'+rel+'"><sheets><sheet sheetId="1" name="StatFlow" r:id="rId1"/></sheets></workbook>'
 p['xl/_rels/workbook.xml.rels']=relationship('worksheet','worksheets/sheet1.xml')
 function col(i){return (i>=26?col(Math.floor(i/26)-1):'')+String.fromCharCode(65+i%26)}
 let rows=a.map((r,i)=>'<row r="'+(i+1)+'">'+r.map((x,j)=>{
 check(String(x).length<=32767,'Excel 单元格最多 32767 个字符')
 let ref=col(j)+(i+1)
 if(i&&numeric.includes(j)&&number(x)&&!/^0\d/.test(x)&&String(x).length<16)return '<c r="'+ref+'"><v>'+Number(x)+'</v></c>'
 return '<c r="'+ref+'" t="inlineStr"><is><t xml:space="preserve">'+xml(x)+'</t></is></c>'
 }).join('')+'</row>').join('')
 p['xl/worksheets/sheet1.xml']='<worksheet xmlns="'+ns+'"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews><sheetData>'+rows+'</sheetData></worksheet>'
 return zipParts(p)
}
function exportBook(){saveBlob(workbook([H,...(mode===1?order.map(i=>D[i]):active())],nums.filter(i=>metadata[i].level!=='标识')),'StatFlow-纳入数据.xlsx')}
function wordFile(title,arr){
 let p=packageParts('wordprocessingml.document','word/document.xml')
 function para(s,size=21,bold=false,color='273C4D'){
 return '<w:p><w:pPr><w:spacing w:after="100" w:before="80"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="微软雅黑"/>'+(bold?'<w:b/>':'')+'<w:color w:val="'+color+'"/><w:sz w:val="'+size+'"/></w:rPr><w:t xml:space="preserve">'+xml(String(s).replaceAll('\n','  '))+'</w:t></w:r></w:p>'}
 let body=para('STATFLOW     /     市场调研统计报告',22,true,'1665DE')+para(title,36,true)
 for(let r of arr){
 body+=para(r.title,28,true,'1665DE')+para(r.stamp+'  /  纳入 '+r.n+' 份  /  数据版本 '+r.revision,18)
 for(let v of r.notes)body+=para(v)
 for(let rows of r.tables){
 let count=rows[0].length,w=Math.floor(9500/count)
 body+='<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders><w:top w:val="single" w:sz="12"/><w:bottom w:val="single" w:sz="12"/></w:tblBorders></w:tblPr><w:tblGrid>'+('<w:gridCol w:w="'+w+'"/>').repeat(count)+'</w:tblGrid>'
 rows.forEach((row,i)=>body+='<w:tr>'+(i?'':'<w:trPr><w:tblHeader/></w:trPr>')+row.map(c=>'<w:tc><w:tcPr><w:tcW w:w="'+w+'" w:type="dxa"/>'+(i?'':'<w:tcBorders><w:bottom w:val="single" w:sz="6"/></w:tcBorders>')+'</w:tcPr>'+para(c,count>7?16:18,!i)+'</w:tc>').join('')+'</w:tr>')
 body+='</w:tbl>'+para('')
 }
 }
 p['word/document.xml']='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+body+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1080" w:bottom="1080" w:left="1150" w:right="1150"/></w:sectPr></w:body></w:document>'
 return zipParts(p)
}
function exportWord(){check(reports.length,'请先加入分析结果');saveBlob(wordFile(name,reports),'StatFlow-统计报告.docx')}
