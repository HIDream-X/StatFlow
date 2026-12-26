const fs=require('fs'),path=require('path')
let code=fs.readFileSync(path.join(__dirname,'../src/ooxml.js'),'utf8')
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;'),check=(v,m)=>{if(!v)throw Error(m)},number=x=>Number.isFinite(+x)
eval(code+`
async function test(){
 const a=[['编号','满意度','建议'],['0001','4','<&说明'],['0002','5','=1+2']]
 const p=workbook(a,[1])
 const w=wordFile('测试问卷',[{title:'频数分析',stamp:'2026',n:2,engine:'B',revision:0,notes:['第一条'],tables:[a]}])
 fs.writeFileSync(path.join(__dirname,'check.xlsx'),Buffer.from(await p.arrayBuffer()))
 fs.writeFileSync(path.join(__dirname,'check.docx'),Buffer.from(await w.arrayBuffer()))
}
test()`)
