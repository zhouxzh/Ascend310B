// Graphviz SVG coordinates are in graph units, before the common viewBox
// transform. Compare ratios in these units, not in output pixels.
export function inspectTypography(svg) {
  const records = [];
  const attrs = s => Object.fromEntries([...s.matchAll(/([\w-]+)="([^"]*)"/g)].map(m => [m[1],m[2]]));
  const decode = str => str.replace(/&#(\d+);/g, (_,n) => String.fromCharCode(Number(n))).replaceAll('&amp;', '&');
  for (const [,body] of svg.matchAll(/<g\b[^>]*class="node(?:\s[^"]*)?"[^>]*>([\s\S]*?)<\/g>/g)) {
    const id = decode(/<title>(.*?)<\/title>/.exec(body)?.[1] || '');
    const boxes = [];
    // Alternating fills inside a single table outline denote independent
    // record rows. Their row pitch is not paragraph line spacing.
    const bands = [...body.matchAll(/<polygon\b[^>]*stroke="none"[^>]*>/g)].length;
    for (const [,tag,raw] of body.matchAll(/<(polygon|path|rect)\s+([^>]+)>/g)) {
      const a=attrs(raw);
      if (!a.stroke || ['transparent','none'].includes(a.stroke)) continue;
      const xy = tag==='rect' ? [+a.x,+a.y,+a.x + +a.width,+a.y + +a.height] :
        ((a.points || a.d || '').match(/-?\d+(?:\.\d+)?/g) || []).map(Number);
      if (xy.length<4 || xy.length%2) continue;
      const xs=xy.filter((_,i)=>!(i%2)), ys=xy.filter((_,i)=>i%2);
      if(tag==='polygon' && (new Set(xs).size!==2 || new Set(ys).size!==2)) continue;
      const l=Math.min(...xs), r=Math.max(...xs), t=Math.min(...ys), b=Math.max(...ys);
      boxes.push({l,r,t,b,area:(r-l)*(b-t),lines:[],outline:tag==='path'?a.d:undefined});
    }
    boxes.sort((a,b)=>a.area-b.area);
    if(boxes.length===1 && bands>1) continue;
    for(const [,raw,text] of body.matchAll(/<text\s+([^>]*)>([^<]*)<\/text>/g)){
      const a=attrs(raw), x=+a.x, y=+a.y, size=+a['font-size'];
      if(!text.trim() || !(size>0)) continue;
      // A nested HTML cell owns its labels. Never merge adjacent cells or
      // measure a stage heading against the entire outer frame.
      const box=boxes.find(v=>x>=v.l-0.1 && x<=v.r+0.1 && y>=v.t && y<=v.b);
      if(box) box.lines.push({x,y,size,anchor:a['text-anchor'],text:decode(text)});
    }
    for(const box of boxes){
      const {l,r,t,b,lines}=box;
      if(!lines.length || boxes.some(v=>v.area<box.area && v.l>=l && v.r<=r && v.t>=t && v.b<=b)) continue;
      lines.sort((a,b)=>a.y-b.y);
      const size=Math.max(...lines.map(v=>v.size));
      const gaps=lines.slice(1).map((v,i)=>(v.y-lines[i].y)/Math.max(v.size,lines[i].size));
      // Parallel cells without borders, mixed inline runs and superscripts
      // need visual review; they are not one vertical paragraph.
      if(gaps.some(g=>g<0.5) || lines.some(v=>v.size<size*0.9)) continue;
      const dx=lines.every(v=>v.anchor==='middle') ?
        Math.max(...lines.map(v=>Math.abs(v.x-(l+r)/2)))/size : null;
      // Baseline offset is a screening estimate only. Verify ink on the PNG.
      const dy=((lines[0].y+lines.at(-1).y-t-b)/2)/size-0.38;
      const spare=(b-t-(lines.at(-1).y-lines[0].y))/size-1;
      const issues=[];
      if(gaps.some(g=>g>1.15)) issues.push('loose');
      if(gaps.some(g=>g<0.95)) issues.push('tight');
      if(dx!==null && dx>0.15) issues.push('horizontal');
      if(Math.abs(dy)>0.15) issues.push('vertical');
      if(lines.length>1 && spare>1.5) issues.push('padding');
      records.push({id,labels:lines.map(v=>v.text),gaps,dx,dy,spare,issues,bounds:[l,t,r,b],size,outline:box.outline});
    }
  }
  return records;
}

// Stage identity is explicit. A chart, network or decision tree may have
// different color semantics and should not be classified by its node count.
export function stageColorIssues(svg) {
  const palette = {
    prepare: ['#f3f8fe','#e3effb'], verify: ['#f0faf8','#ddf3ee'],
    collect: ['#fffaf0','#fff0d6'], analyze: ['#f8f5fe','#ede6f8']
  };
  const luminance = color => {
    const [r,g,b] = color.slice(1).match(/../g).map(v => parseInt(v,16)/255)
      .map(v => v <= 0.04045 ? v/12.92 : ((v+0.055)/1.055)**2.4);
    return 0.2126*r+0.7152*g+0.0722*b;
  };
  const issues = new Set();
  for (const [,role,node] of svg.replaceAll('&#45;', '-').matchAll(/<g\b[^>]*class="node stage-([a-z]+)"[^>]*>([\s\S]*?)<\/g>/g)) {
    const colors = [...node.matchAll(/<(?:polygon|path|rect)\b[^>]*\bfill="(#[0-9a-f]{6})"/gi)].map(m=>m[1].toLowerCase());
    const expected = palette[role];
    if (!expected || colors[0] !== expected[0] || !colors.includes(expected[1]) ||
        colors.slice(1).some(c => ![expected[1],'#dcf2df','#fce4e4'].includes(c))) issues.add(role+' 配色');
    const labels = [...node.matchAll(/<text\b([^>]*)>([^<]+)<\/text>/g)];
    if (!labels[0]?.[2].trim() || labels.filter(m=>/^\s*\d+[.、．]/.test(m[2])).length<2)
      issues.add(role+' 灰度阅读需要阶段名和步骤编号');
    for (const [,attr] of labels) {
      const color = /fill="(#[0-9a-f]{6})"/i.exec(attr)?.[1] || '#000000';
      if (colors.some(bg => (luminance(bg)+0.05)/(luminance(color)+0.05)<4.5))
        issues.add(role+' 文字对比度');
    }
  }
  return [...issues];
}
