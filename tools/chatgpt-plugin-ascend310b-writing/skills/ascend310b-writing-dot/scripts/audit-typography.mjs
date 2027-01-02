// Run in the repository root. Inspect the actual export without changing it.
import fs from 'node:fs'
import path from 'node:path'
import {createRequire} from 'node:module'
import {inspectTypography} from './typography.mjs'
const puppeteer=createRequire(path.resolve('package.json'))('puppeteer')

async function measureInk({blocks,transform,uri,w,h}){
  const img=new Image()
  img.src=uri
  await img.decode()
  if(Math.abs(img.width-w)>2||Math.abs(img.height-h)>2)return
  const canvas=document.createElement('canvas')
  canvas.width=img.width;canvas.height=img.height
  const ctx=canvas.getContext('2d',{willReadFrequently:true})
  ctx.fillStyle='#fff';ctx.fillRect(0,0,img.width,img.height);ctx.drawImage(img,0,0)
  const [scale,dx,dy]=transform
  for(const block of blocks){
    const [left,top,right,bottom]=block.bounds.map((v,i)=>Math.round((v+(i%2?dy:dx))*scale))
    const em=scale*block.size
    const inset=Math.max(2,Math.ceil(scale*1.25))
    const width=right-left-2*inset,height=bottom-top-2*inset
    if(width<=0||height<=0||em<8||left<0||top<0||right>img.width||bottom>img.height)continue
    const data=ctx.getImageData(left+inset,top+inset,width,height).data
    const lum=i=>(data[i]*3+data[i+1]*6+data[i+2])/10
    // Restrict pixel estimates to dark text on light backgrounds.
    if(lum(4*Math.floor(width/2))<170)continue
    // The rectangular inset still intersects dark rounded corners. Exclude
    // the actual Graphviz outline before finding the glyph bounds.
    const outline=block.outline?new Path2D(block.outline):null
    ctx.lineWidth=2*inset/scale
    const rows=[]
    let l=width,r=-1,u=height,b=-1
    for(let y=0;y<height;y++){
      let first=width,last=-1
      for(let x=0;x<width;x++){
        if(lum(4*(y*width+x))>=100)continue
        if(outline){
          const gx=(x+left+inset+0.5)/scale-dx,gy=(y+top+inset+0.5)/scale-dy
          if(!ctx.isPointInPath(outline,gx,gy)||ctx.isPointInStroke(outline,gx,gy))continue
        }
        first=Math.min(first,x);last=x
      }
      if(last<first)continue
      l=Math.min(l,first);r=Math.max(r,last);u=Math.min(u,y);b=y
      const prev=rows.at(-1)
      if(prev&&prev.end===y-1){
        prev.end=y;prev.left=Math.min(prev.left,first);prev.right=Math.max(prev.right,last)
      }else rows.push({end:y,left:first,right:last})
    }
    if(r<l||b<u||b-u<em*0.3)continue
    const margins=[l+inset,width-1-r+inset,u+inset,height-1-b+inset]
    const maxX=Math.max(...(rows.length===block.labels.length?rows:[{left:l,right:r}])
      .map(v=>Math.abs(v.left+v.right+1-width)/2))
    const offsetY=(u+b+1-height)/2
    block.ink={margins,em,maxX,offsetY}
    block.issues=block.issues.filter(k=>!['horizontal','vertical'].includes(k))
    if(maxX>Math.max(2,em*0.15))block.issues.push('horizontal')
    if(Math.abs(offsetY)>Math.max(2,em*0.15))block.issues.push('vertical')
  }
  return blocks
}

function* walk(file){
  if(!fs.statSync(file).isDirectory()){
    if(/\.dot$/i.test(file))yield file
    return
  }
  for(const e of fs.readdirSync(file,{withFileTypes:true})){
    if(!e.isSymbolicLink()&&!['node_modules','.temp','.cache','.git','dist'].includes(e.name))
      yield* walk(path.join(file,e.name))
  }
}
const browser=await puppeteer.launch(process.env.PUPPETEER_EXECUTABLE_PATH?
 {executablePath:process.env.PUPPETEER_EXECUTABLE_PATH}:{channel:'chrome'})
try{
  const page=await browser.newPage()
  const inputs=process.argv.slice(2)
  for(const dir of inputs.length?inputs:['src'])for(const file of walk(dir)){
    const base=file.slice(0,-4),src=base+'.svg',png=base+'.png'
    if(!fs.existsSync(src)||fs.statSync(src).mtimeMs<fs.statSync(file).mtimeMs){
      console.log(JSON.stringify({file,status:'svg-unverified'}));continue
    }
    const svg=fs.readFileSync(src,'utf8'),blocks=inspectTypography(svg)
    const transform=/transform="scale\(([\d.]+) [\d.]+\) rotate\(0\) translate\(([-\d.]+) ([-\d.]+)\)/.exec(svg)
    const box=/viewBox="0(?:\.0+)? 0(?:\.0+)? ([\d.]+) ([\d.]+)"/.exec(svg)
    let measured
    if(transform&&box&&fs.existsSync(png)&&fs.statSync(png).mtimeMs>=fs.statSync(file).mtimeMs){
      const uri='data:image/png;base64,'+fs.readFileSync(png,'base64')
      measured=await page.evaluate(measureInk,{blocks,transform:transform.slice(1).map(Number),uri,w:+box[1],h:+box[2]})
    }
    const result=measured||blocks
    const measuredCount=result.filter(b=>b.ink).length
    const status=!result.length?'no-boxes':!measuredCount?'svg-only':measuredCount===result.length?'paired':'partial'
    console.log(JSON.stringify({file,status,measuredCount,blocks:result}))
  }
}finally{await browser.close()}
