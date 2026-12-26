let output={}
for(let n=0;n<=1;n++){
 swap(n)
 for(let i=0;i<titles.length;i++){
 if([15,16,21,22,25,28].includes(i))continue
 tables=[]
 go(i)
 let s=$('out').innerHTML
 assert(s&&!/undefined|NaN|not defined|is not a function/.test(s),'invalid page '+i)
 if(i!==16&&!(n===0&&i===23))assert(!s.includes('notice bad'),'unexpected warning '+i)
 if(i===23&&n===0)assert(s.includes('二元因变量'))
 for(let attr of s.matchAll(/on(?:click|change|blur)="([^"]*)"/g))new Function(attr[1])
 if(i===5&&n===0)assert(s.includes('复算一致'))
 if(i===20){for(let j=0;j<8;j++){
 $('plotX').value=n?'4':'3';$('plotY').value=n?'7':'5';$('chartType').selectedIndex=j
 if(j===4)$('plotX').value='1'
 assert(plot().includes('</svg>'))}}
 if(i===23&&n===1)assert(s.includes('Wald'))
 if(i===24&&n===1)assert(s.includes('共同度'))
 output[n+'_'+i]=tables
 }
}
go(18);preset(0);scoreScale();assert(H.length===39)
rollback(undoList,redoList);assert(H.length===38)
go(1);toggle(2);assert(excluded.has(2))
let project={format:'statflow-2',name,sessionType,original,...snapshot(),isDemo,historyLog,reports,trial}
openProject(structuredClone(project));assert(excluded.has(2)&&D.length===720)
assert(csv('a,b\n1,"x,y"')[1][1]==='x,y')
assert(Math.abs(tp(2.228138852,10)-.05)<1e-7)
assert(Math.abs(fp(3.49282848,2,20)-.05)<1e-7)
assert(Math.abs(chi(3.84145882,1)-.05)<1e-7)
fs.writeFileSync(path.join(__dirname,'results.json'),JSON.stringify(output))
console.log('PASS navigation, models, chart rendering, project, undo, scoring and probability checks')

