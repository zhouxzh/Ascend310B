// From the repository root: node .../audit-web-font.mjs http://127.0.0.1:8182/
import fs from 'node:fs'
import path from 'node:path'
import {createRequire} from 'node:module'
import {pathToFileURL} from 'node:url'

export function fontRange(svg) {
  const view = /\bviewBox="([^"]+)"/.exec(svg)?.[1].trim().split(/[\s,]+/).map(Number)
  const transform = /<g\b[^>]*class="graph"[^>]*transform="([^"]+)"/.exec(svg)?.[1]
  const scale = /scale\(([\d.]+)(?:[ ,]+([\d.]+))?\)/.exec(transform || '')
  if (!view || view.length!==4 || !(view[2]>0) || !scale || !(+scale[1]>0) ||
      (scale[2] && +scale[1]!==+scale[2]) || /rotate\((?!0\))|matrix\(/.test(transform))
    throw Error('Unsupported SVG scale or viewBox')
  const sizes = [...svg.matchAll(/<text\b([^>]*)>([^<]*)<\/text>/g)]
    .filter(m=>m[2].trim()).map(m=>Number(/\bfont-size="([\d.]+)(?:px)?"/.exec(m[1])?.[1]))
  if (!sizes.length || sizes.some(s=>!(s>0))) throw Error('Missing SVG text metrics')
  return {min:Math.min(...sizes)*+scale[1]/view[2],max:Math.max(...sizes)*+scale[1]/view[2]}
}

export function checkWidth(range, width, body, available) {
  if (![width,body,available].every(n=>Number.isFinite(n)&&n>0)) throw Error('No measurable image or body')
  const low=width*range.min, high=width*range.max
  const lower=(body-1)/range.min, upper=(body+1)/range.max
  const ideal=2*body/(range.min+range.max)
  // Ignore subpixel rounding of a CSS layout unit at either limit.
  const status=lower>upper?'mixed':width>available+1?'overflow':
    high>body+1.001?'large':low<body-1.001?(available<lower?'constrained':'small'):'pass'
  return {low,high,ideal,lower,upper,status}
}

function diagrams(file) {
  const text=fs.readFileSync(file,'utf8').replace(/^\x60{3,}[^\n]*\n[\s\S]*?^\x60{3,}\s*$/gm,'')
  const images=[]
  for (const m of text.matchAll(/!\[[^\]\n]*\]\(\s*<?([^)\n]+?\.(?:png|svg))>?(?:\s+"[^"]*")?\s*\)(?:\{([^}\n]*)\})?|<img\b[^>]*?\bsrc="([^"]+\.(?:png|svg))"[^>]*>/gi)) {
    const src=decodeURIComponent(m[1]||m[3])
    if (/^(?:\/|[a-z]+:)/i.test(src)) continue
    const asset=path.join(path.dirname(file),src)
    const dot=asset.replace(/\.\w+$/,'.dot')
    if (!fs.existsSync(dot)) continue
    images.push({dot:dot.split(path.sep).join('/'),asset,id:m[2]?.match(/#([^\s}]+)/)?.[1],
      stem:path.parse(asset).name})
  }
  return images
}

async function audit(preview) {
  const base=new URL(preview)
  if(!['127.0.0.1','localhost','[::1]'].includes(base.hostname))throw Error('Use a local production preview')
  const puppeteer=createRequire(path.resolve('package.json'))('puppeteer')
  const browser=await puppeteer.launch(process.env.PUPPETEER_EXECUTABLE_PATH?
    {executablePath:process.env.PUPPETEER_EXECUTABLE_PATH}:{channel:'chrome'})
  const pages=[]
  for(const dir of ['book','experiment','appendix']){
    for(const md of fs.readdirSync('src/'+dir)){
      if(/^(chapter|case|appendix)\d+\.md$/.test(md))pages.push(dir+'/'+md)
    }
  }
  const results=[]
  try{
    await Promise.all(Array.from({length:4},async()=>{
      const p=await browser.newPage()
      await p.setRequestInterception(true)
      p.on('request',r=>r.url().startsWith('data:')||r.url().startsWith(base.origin+'/')?r.continue():r.abort())
      while(pages.length){
        const md=pages.shift(), page=md.replace(/\.md$/,'.html')
        const images=diagrams('src/'+md)
        if(!images.length){results.push({page,items:[]});continue}
        const items=images.map(({dot,asset,id,stem})=>{
          try{
            const svg=dot.replace(/\.dot$/,'.svg')
            if([svg,asset].some(f=>fs.statSync(f).mtimeMs<fs.statSync(dot).mtimeMs))throw Error('Stale SVG or rendered asset')
            return {dot,id,stem,range:fontRange(fs.readFileSync(svg,'utf8')),views:[]}
          }catch(e){return {dot,id,stem,error:e.message,views:[]}}
        })
        for(const [width,height] of [[1440,1000],[1024,768],[768,1024]]){
          await p.setViewport({width,height})
          // Load at the actual target width. Resizing a hydrated VuePress page
          // can retain sidebar state from a different breakpoint.
          const url=new URL(page,base).href
          const response=p.url()===url?await p.reload({waitUntil:'load'}):await p.goto(url,{waitUntil:'load'})
          if(!response.ok()&&response.status()!==304) throw Error(page+' HTTP '+response.status())
          await p.evaluate(async stems=>{
            const targets=[...document.querySelectorAll('#markdown-content img')].filter(img=>{
              const name=decodeURIComponent(new URL(img.src).pathname.split('/').pop()).replace(/\.\w+$/,'')
              return stems.some(s=>name===s||name.startsWith(s+'-'))
            })
            await Promise.race([Promise.allSettled(targets.map(img=>{
              img.loading='eager'
              return img.decode()
            })),new Promise(resolve=>setTimeout(resolve,10000))])
          },images.map(i=>i.stem))
          await new Promise(resolve=>setTimeout(resolve,650))
          const sizes=await p.evaluate(async images=>{
            await document.fonts.ready
            const root=document.querySelector('#markdown-content')
            const para=[...root.querySelectorAll('p')].find(el=>el.innerText.length>35&&!el.closest('figure,table,li,blockquote,aside,.hint-container'))
            const body=parseFloat(getComputedStyle(para||root).fontSize)
            const used=new Set()
            return images.map(({id,stem})=>{
              const img=[...root.querySelectorAll('img')].find(el=>{
                const name=decodeURIComponent(new URL(el.src).pathname.split('/').pop()).replace(/\.\w+$/,'')
                return !used.has(el)&&(!id||id===el.id)&&(name===stem||name.startsWith(stem+'-'))
              })
              if(!img?.naturalWidth)return null
              used.add(img)
              const rect=img.getBoundingClientRect(),style=getComputedStyle(img)
              const fit=['contain','scale-down'].includes(style.objectFit)
              const shown=fit?Math.min(rect.width,rect.height*img.naturalWidth/img.naturalHeight):rect.width
              const parent=img.closest('figure')?.parentElement||img.parentElement,cs=getComputedStyle(parent)
              const available=parent.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight)
              return {body,shown,available,alt:img.alt}
            })
          },images)
          items.forEach((item,i)=>{
            if(item.error)return
            const s=sizes[i]
            if(!s){item.error='Image missing, unmatched or unloaded';return}
            item.alt=s.alt
            try{item.views.push({width,body:s.body,shown:s.shown,available:s.available,...checkWidth(item.range,s.shown,s.body,s.available)})}
            catch(e){item.error=e.message}
          })
        }
        results.push({page,items})
      }
    }))
  }finally{await browser.close()}
  if(!results.some(r=>r.items.length))throw Error('No published DOT assets found')
  for(const r of results.sort((a,b)=>a.page.localeCompare(b.page))){
    console.log(JSON.stringify(r))
    if(r.items.some(i=>i.error))process.exitCode=1
  }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)
  await audit(process.argv[2]||'http://127.0.0.1:8182/')
