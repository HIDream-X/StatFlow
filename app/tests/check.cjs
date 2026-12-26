const fs=require('fs'),assert=require('assert'),path=require('path')
let html=fs.readFileSync(path.join(__dirname,'../dist/StatFlow.html'),'utf8'),src=html.split('<script>')[1].split('</script>')[0]
const nodes={},els=[]
global.window={scrollTo(){},addEventListener(){}}
global.confirm=()=>true
class El{
 constructor(id){this.id=id;this.dataset={};this.value='';this.checked=false;this.selectedIndex=0;this.style={};this.classList={toggle(){}};this.val=''}
 showModal(){this.open=true}
 close(){this.open=false}
 select(){}
 set innerHTML(h){
 this.val=h
 if(!['out','stylePanel','modal','gridDialog','config','nav','top','actions'].includes(this.id))return
 for(let i=els.length-1;i>=0;i--)if(els[i].parent===this.id){delete nodes[els[i].id];els.splice(i,1)}
 for(let m of h.matchAll(/<dialog id="[^"]+"[^>]*>|<textarea [^>]*>|<input [^>]*>|<select [^>]*>[\s\S]*?<\/select>|<button [^>]*id="[^"]+"[^>]*>|<(?:div|small|span) id="[^"]+"[^>]*>|<details id="[^"]+"[^>]*>|<section id="[^"]+"[^>]*>/g)){
 let v=m[0],id=v.match(/id="([^"]+)"/)?.[1],el=new El(id)
 el.parent=this.id;el.type=v.match(/type="([^"]*)"/)?.[1];el.className=v.match(/class="([^"]*)"/)?.[1]
 el.value=v.match(/value="([^"]*)"/)?.[1]||'';el.checked=v.includes('checked')
 if(v.startsWith('<select')){
 let options=[...v.matchAll(/<option([^>]*)>([^<]*)<\/option>/g)];el.selectedIndex=Math.max(0,options.findIndex(o=>o[1].includes('selected')));let o=options[el.selectedIndex];el.value=o?.[1].match(/value="([^"]*)"/)?.[1]||o?.[2]||''
 if(['stylePanel','out'].includes(this.id)&&options.length){
  el.options=options.map(o=>({value:o[1].match(/value="([^"]*)"/)?.[1]??o[2]}))
  Object.defineProperty(el,'value',{get(){return this.options[this.selectedIndex]?.value??''},set(v){this.selectedIndex=this.options.findIndex(o=>o.value===String(v))}})
 }
 }
 if(id)nodes[id]=el;els.push(el)
 }
 }
 get innerHTML(){return this.val}
 querySelectorAll(){return els.filter(e=>e.parent===this.id)}
}
for(let id of ['title','subtitle','actions','top','file','nav','out','size','config','engine','toast','modal','layout','fields','stylePanel','menu','version','records','commands','zField','plotNote','plotDrop','myCharts','family','sheetTabs','tabMenu'])nodes[id]=new El(id)
global.document={body:new El(),getElementById:id=>nodes[id]||(/^gh[0-9]+$/.test(id)?{offsetLeft:62}:undefined),querySelectorAll:sel=>els.filter(e=>e.className===sel.split(':')[0].slice(1)&&(!sel.includes('checked')||e.checked))}
let tables=[]
src=src.replace("table=(h,a)=>","table=(h,a)=>({capture:tables.push([h,a])})&&")
eval(src+['logic.js','grid.cjs','release.cjs','pro.cjs','four.cjs','interaction.cjs','help.cjs'].map(f=>fs.readFileSync(path.join(__dirname,f),'utf8')).join('\n'))




