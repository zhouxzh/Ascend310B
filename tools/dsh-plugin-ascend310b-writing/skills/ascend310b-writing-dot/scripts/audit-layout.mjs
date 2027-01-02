// Run from the textbook root. No site assets are written.
import fs from 'node:fs'
import {inspectTypography,stageColorIssues} from './typography.mjs'
import {checkContent,countRows} from './content.mjs'
import path from 'node:path'
import {createRequire} from 'node:module'
import {spawnSync} from 'node:child_process'
const puppeteer=createRequire(path.resolve('package.json'))('puppeteer')
function geometry(svg){
 const doc=new DOMParser().parseFromString(svg,'image/svg+xml')
 const root=doc.documentElement
 if(root.localName!=='svg')throw new Error('Invalid Graphviz SVG')
 root.querySelectorAll('script,foreignObject,image,use,style').forEach(e=>e.remove())
 for(const e of root.querySelectorAll('*'))for(const a of [...e.attributes])if(/^on|href$/i.test(a.name))e.removeAttribute(a.name)
 document.body.replaceChildren(document.importNode(root,true))
 const $=s=>[...document.querySelectorAll(s)]
 const graph=$('g.graph')[0],w=$('svg')[0].viewBox.baseVal.width,h=$('svg')[0].viewBox.baseVal.height
 const scale=graph.transform.baseVal.consolidate().matrix.a
 const title=e=>e.querySelector('title')?.textContent||''
 const nodes=$('g.node').map(e=>{
  const shape=e.querySelector('polygon,ellipse,path,rect'),box=shape?.getBBox()
  const baselines=[...e.querySelectorAll('text')].filter(t=>t.textContent.trim()).map(t=>Number(t.getAttribute('y')))
  return {name:title(e),shape,box,baselines,grouped:e.classList.contains('layer-group'),fill:shape?.getAttribute('fill'),decision:shape?.tagName==='polygon'&&shape.points.length===5&&Math.abs(shape.points[0].x-shape.points[2].x)<.1&&Math.abs(shape.points[1].y-shape.points[3].y)<.1}
 })
 const edges=$('g.edge'),issues={},texts=[],sizes=[],families=new Set(),colors=new Set()
 function flag(key,what){(issues[key]??=new Set()).add(what)}
 const inside=(r,x,y,p=0)=>r&&x>r.x+p&&x<r.x+r.width-p&&y>r.y+p&&y<r.y+r.height-p
 const hits=(a,b,p)=>Math.min(a.x+a.width,b.x+b.width)-Math.max(a.x,b.x)>p&&Math.min(a.y+a.height,b.y+b.height)-Math.max(a.y,b.y)>p
 for(const t of $('text')){
  const box=t.getBBox(),e=t.closest('g'),name=title(e),s=Number.parseFloat(getComputedStyle(t).fontSize)
  if(!t.textContent.trim())continue
  sizes.push(s);families.add(t.getAttribute('font-family'))
  let rect={x:box.x+1,y:box.y+box.height*.15,width:box.width-2,height:box.height*.70,name,txt:t.textContent}
  const n=nodes.find(n=>n.name===name)
  if(n?.box && n.shape.getAttribute('stroke')!=='transparent'){
   const r=n.box
   if(rect.x<r.x-1||rect.x+rect.width>r.x+r.width+1||rect.y<r.y-1||rect.y+rect.height>r.y+r.height+1)flag('out',name+' '+rect.txt)
  }
  for(const a of texts)if(hits(a,rect,1))flag('text',a.txt+' / '+rect.txt)
  texts.push(rect)
 }
 // A stage has several table cells, not one long multiline action.
 const stages=nodes.filter(n=>n.box&&n.shape.closest('g.node').querySelectorAll('polygon').length>=2&&
  texts.some(t=>t.name===n.name&&/^[→←]$/.test(t.txt.trim())))
 for(const n of stages){
  const labels=texts.filter(t=>t.name===n.name)
  if(labels.some(t=>t.txt.trim()==='←'))flag('stageOrder',n.name)
  const row=labels.filter(t=>/^\s*\d+[.、．]\s*[^\d\s]/.test(t.txt)).sort((a,b)=>a.x-b.x)
  if(row.some((t,i)=>i&&parseInt(t.txt)<parseInt(row[i-1].txt)))flag('stageOrder',n.name)
 }
 for(const edge of edges){
  const [a,b]=title(edge).split('->').map(id=>stages.find(n=>n.name===id.split(':')[0])?.box)
  const path=edge.querySelector('path')
  if(!a||!b||!path)continue
  const from=path.getPointAtLength(0),to=path.getPointAtLength(path.getTotalLength())
  if(to.y<=from.y||path.getBBox().width>2||Math.abs(from.x-a.x-a.width/2)>2||
     Math.abs(to.x-b.x-b.width/2)>2||Math.abs(a.width-b.width)>2)
   flag('stageAlignment',title(edge))
 }
 for(const [i,n] of nodes.entries()){
  if(n.fill)colors.add(n.fill)
  if(n.box)for(const m of nodes.slice(i+1))if(m.box&&hits(n.box,m.box,2))flag('boxes',n.name+' / '+m.name)
  if(n.decision){
   // Graphviz renders dir=back at the first endpoint; an unmarked
   // connector may be decorative. Only count visible outgoing arrows.
   const branches=edges.filter(e=>{
    const [a,b]=title(e).split('->').map(x=>x.split(':')[0])
    if(a!==n.name&&b!==n.name)return false
    const line=e.querySelector('path')
    if(!line)return false
    const other=line.getPointAtLength(a===n.name?line.getTotalLength():0)
    const here=line.getPointAtLength(a===n.name?0:line.getTotalLength())
    return [...e.querySelectorAll('polygon')].some(poly=>{
     const r=poly.getBBox(),dist=p=>Math.hypot(p.x-r.x-r.width/2,p.y-r.y-r.height/2)
     return dist(other)<dist(here)
    })
   })
   if(branches.length<2)flag('decision',n.name+' '+branches.length)
   else if(branches.some(e=>!e.querySelector('text'))){
    // Free-standing yes/no labels are common in fixed layouts. One
    // label cannot serve both branches of the same decision.
    const free=new Set(texts.filter(t=>/^(是|否|成功|失败)$/.test(t.txt)))
    const labelled=branches.every(e=>{
     const dst=title(e).split('->').map(x=>x.split(':')[0]).find(x=>x!==n.name)
     const path=e.querySelector('path')
     for(const t of free){
      const length=path.getTotalLength()
      for(let j=0;j<=24;j++){
       const p=path.getPointAtLength(j*length/24)
       if(Math.hypot(p.x-t.x-t.width/2,p.y-t.y-t.height/2)<18){
        free.delete(t)
        return true
       }
      }
     }
     return e.querySelector('text')||$('g.node').some(v=>title(v)===dst&&/^(是|否|成功|失败)[：:，]/.test(v.querySelector('text')?.textContent))
    })
    if(!labelled)flag('branchReview',n.name)
   }
  }
 }
 for(const arrow of $('g.edge polygon')){
  for(const t of texts)if(hits(t,arrow.getBBox(),1)&&[...arrow.points].some(p=>inside(t,p.x,p.y)))flag('arrow',title(arrow.closest('g.edge'))+' / '+t.txt)
 }
 // Only components with an actual visible edge can be independent flows.
 const adjacency=new Map()
 for(const e of edges){
  const [a,b]=title(e).split(/->|--/).map(s=>s.split(':')[0])
  if(!a||!b||a===b||!e.querySelector('path'))continue
  for(const [x,y] of [[a,b],[b,a]]){
   if(!adjacency.has(x))adjacency.set(x,[])
   adjacency.get(x).push(y)
  }
 }
 const components=[]
 for(const start of adjacency.keys()){
  const queue=[start]
  components.push(start)
  while(queue.length){
   const key=queue.pop()
   if(!adjacency.has(key))continue
   queue.push(...adjacency.get(key))
   adjacency.delete(key)
  }
 }
 const panels=nodes.filter(n=>/^panel_[a-z]$/.test(n.name)).map(n=>texts.find(t=>t.name===n.name)).filter(Boolean)
 if(components.length>1&&panels.length!==components.length)flag('panelReview',components.join(' / '))
 for(const [i,t] of panels.entries()){
  for(const other of panels.slice(i+1)){
   if(Math.abs(t.y-other.y)<Math.max(t.height,other.height)&&Math.abs(t.y-other.y)>1)
    flag('panelBaseline',t.name+' / '+other.name)
  }
 }
 const segments=[]
 for (const edge of edges)for (const path of edge.querySelectorAll('path')){
  const name=title(edge),ends=name.split(/->|--/).map(s=>s.split(':')[0]),len=path.getTotalLength(),steps=Math.min(10000,Math.ceil(len/2))
  const others=nodes.filter(n=>n.box&&!ends.includes(n.name)&&n.shape.getAttribute('stroke')!=='transparent')
  let prev=path.getPointAtLength(0),diag=0
  for(let i=1;i<=steps;i++){
   const q=path.getPointAtLength(len*i/steps)
   for(const n of others)if(inside(n.box,q.x,q.y,1.5)&&n.shape.isPointInFill(q))flag('pierce',name+' / '+n.name)
   for(const t of texts)if(inside(t,q.x,q.y,1))flag('over',name+' / '+t.txt)
   if(Math.min(Math.abs(q.x-prev.x),Math.abs(q.y-prev.y))>.12)diag+=2
   segments.push([prev,q,name,ends])
   prev=q
  }
  if(diag>5)flag('diag',name)
 }
 const orient=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x)
 segments.sort((a,b)=>Math.min(a[0].x,a[1].x)-Math.min(b[0].x,b[1].x))
 for(let i=0;i<segments.length;i++){
  const [a,b,k,ends]=segments[i]
  for(let j=i+1;j<segments.length;j++){
   const [c,d,l,ee]=segments[j]
   if(Math.min(c.x,d.x)>Math.max(a.x,b.x))break
   if(k===l||Math.max(a.y,b.y)<Math.min(c.y,d.y)||Math.max(c.y,d.y)<Math.min(a.y,b.y)||ends.some(e=>ee.includes(e)))continue
   if(orient(a,b,c)*orient(a,b,d)<0&&orient(c,d,a)*orient(c,d,b)<0)flag('cross',[k,l].sort().join(' / '))
  }
 }
 const rows=nodes.filter(n=>!stages.includes(n)).map(({name,baselines,grouped})=>({name,baselines,grouped}))
 return {w,h,scale,rows,minimum:Math.min(...sizes),maximum:Math.max(...sizes),fonts:[...families],colors:[...colors],nodes:nodes.length,edges:edges.length,diamonds:nodes.filter(n=>n.decision).length,issues:Object.fromEntries(Object.entries(issues).map(([k,v])=>[k,[...v]]))}
}

function* files(p){
 if(fs.statSync(p).isDirectory()){
  for(const entry of fs.readdirSync(p,{withFileTypes:true})){
   if(!entry.isSymbolicLink()&&!['node_modules','.git','.temp','.cache','dist'].includes(entry.name))
    yield* files(path.join(p,entry.name))
  }
 }else if(/\.(dot|gv)$/i.test(p))yield p
}
const browser=await puppeteer.launch(process.env.PUPPETEER_EXECUTABLE_PATH?
 {executablePath:process.env.PUPPETEER_EXECUTABLE_PATH}:{channel:'chrome'})
try{
 const page=await browser.newPage()
 await page.setContent('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><body></body>')
 const inputs=process.argv.slice(2)
 let count=0
 for(const dir of inputs.length?inputs:['src'])for(const file of files(dir)){
  count++
  const source=fs.readFileSync(file,'utf8')
  const fixed=/\blayout\s*=\s*"?neato\b/i.test(source)&&/\bpos\s*=/.test(source)
  const result=spawnSync(fixed?'neato':'dot',fixed?['-n2','-Tsvg']:['-Tsvg'],{input:source,encoding:'utf8',timeout:15000,maxBuffer:8388608})
  const warnings=result.stderr?.trim()
  if(result.status!==0){
   console.log(JSON.stringify({file,error:result.error?.message||warnings||'Graphviz failed'}))
   process.exitCode=1
   continue
  }
  const report=await page.evaluate(geometry,result.stdout)
  for(const {name,baselines,grouped} of report.rows){
   const lines=countRows(baselines)
   if(lines>(grouped?3:2))(report.issues.lines??=[]).push(name+' '+lines)
  }
  delete report.rows
  const spec=file.slice(0,-4)+'.figure.json'
  report.content='manual-review'
  if(fs.existsSync(spec)){
   let problems
   try{problems=checkContent(result.stdout,JSON.parse(fs.readFileSync(spec,'utf8')))}
   catch(e){problems=[e.message]}
   report.content=problems.length?'review':'listed-facts-match'
   if(problems.length){report.issues.content=problems;process.exitCode=1}
  }
  const typography=inspectTypography(result.stdout)
  const palette=stageColorIssues(result.stdout)
  if(palette.length)report.issues.stagePalette=palette
  console.log(JSON.stringify({file,warnings,...report,typography}))
 }
 if(!count)throw new Error('No DOT files found')
}finally{await browser.close()}
