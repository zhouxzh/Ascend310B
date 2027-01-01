// Run against a local VuePress production preview, from the repository root.
import {createRequire} from 'node:module'
import path from 'node:path'
import fs from 'node:fs'
const puppeteer=createRequire(path.resolve('package.json'))('puppeteer')
const origin=new URL(process.argv[2] || 'http://127.0.0.1:8182/')
if(!['localhost','127.0.0.1','[::1]'].includes(origin.hostname))throw Error('Local preview required')
const browser=await puppeteer.launch(process.env.PUPPETEER_EXECUTABLE_PATH?
 {executablePath:process.env.PUPPETEER_EXECUTABLE_PATH}:{channel:'chrome'})
try {
 const queue=[]
 for(const dir of ['book','experiment','appendix']){
  for(const file of fs.readdirSync('src/'+dir)){
   if(/^(chapter|case|appendix)\d+\.md$/.test(file))queue.push(dir+'/'+file.replace(/\.md$/,'.html'))
  }
 }
 if(!queue.length)throw Error('No manuscripts found')
 await Promise.all(Array.from({length:3},async()=>{
  const p=await browser.newPage()
  await p.setRequestInterception(true)
  p.on('request',r=>r.url().startsWith(origin.origin+'/')&&['document','stylesheet','font'].includes(r.resourceType())?r.continue():r.abort())
  while(queue.length){
   const file=queue.shift()
   const response=await p.goto(new URL(file,origin).href,{waitUntil:'load'})
   if(!response.ok())throw Error(file+' HTTP '+response.status())
   for(const [width,height] of [[1440,1000],[1024,768],[768,1024]]){
    await p.setViewport({width,height})
    const result=await p.evaluate(async()=>{
     await document.fonts.ready
     const body=document.querySelector('.vp-page')
     if(!body)throw Error('Missing VuePress content')
     const para=[...body.querySelectorAll('p')].find(n=>n.innerText.length>35&&!n.closest('figure,table,li,aside,blockquote,.hint-container'))
     const size=n=>parseFloat(getComputedStyle(n).fontSize)
     const reference=size(para||body)
     const counts={},issues=[]
     if(reference!==16)issues.push({kind:'body',size:reference})
     for(const selector of ['figcaption','caption','.textbook-panel-title','.textbook-panel-letter']){
      const items=body.querySelectorAll(selector)
      counts[selector]=items.length
      for(const el of items){
       // Math subscripts and superscripts retain their relative scale.
       const off=[el,...el.querySelectorAll('a,code,strong,em,.katex')].find(n=>n.textContent.trim()&&size(n)!==reference)
       if(off)issues.push({kind:selector,size:size(off),text:off.textContent.trim().slice(0,60)})
      }
     }
     return {reference,counts,issues}
    })
    if(result.issues.length)process.exitCode=1
    console.log(JSON.stringify({file,width,...result}))
   }
  }
 }))
} finally {await browser.close()}
