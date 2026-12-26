(async()=>{
 let log=[]
 try{
 swap(0);go(5);check($('out').innerText.includes('复算一致'),'alpha');pin()
 go(1);colPopup(1);closeGrid()
 for(let m of [0,1,2,3,4,5,6,7,8,9,10,11,12,13,17,18,19,20,24,26,27]){go(m);check($('out').innerText.trim(),'页面 '+m);log.push(m)}
 let v=await nativeRead({e:'C',t:2,mb:20,chunk:50000},'a,b\n1,2\n3,4\n')
 check(v.ok&&v.rows.length===3,'desktop import')
 window.chrome.webview.postMessage('CHECK PASS '+log)
 }catch(e){window.chrome.webview.postMessage('CHECK FAIL '+e.message+' '+log)}
})()
