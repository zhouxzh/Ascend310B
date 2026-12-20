/* Add-on viewer for ROSBoard's standard ROS MarkerArray messages. */
"use strict";

class SemanticMarkerViewer extends Viewer {
  onCreate() {
    this.card.css({"width":"min(96vw, 850px)", "max-width":"850px"});
    this.mode = "iso";
    this.angle = .45;
    this.zoom = .85;
    this.markers = [];
    this.toolbar = $("<div>").css({"display":"flex","gap":"8px","align-items":"center","padding":"10px"});
    this.card.content.append(this.toolbar);
    const add = (label, mode) => $("<button>").addClass("mdl-button mdl-js-button").text(label)
      .css({"color":"#b9e6dd","border":"1px solid #566b71","border-radius":"4px"})
      .on("click", () => {this.mode=mode; this.draw();}).appendTo(this.toolbar);
    add("三维视角", "iso"); add("俯视", "top");
    this.summary = $("<span>").css({"font-size":"12px","color":"#b6c7cd"}).appendTo(this.toolbar);
    this.canvas = $("<canvas>").attr({width: 850, height: 480})
      .css({"width":"100%","height":"auto","display":"block","background":"#132129","touch-action":"none"}).appendTo(this.card.content)[0];
    this.ctx = this.canvas.getContext("2d");
    let dragging = false;
    this.canvas.addEventListener("pointerdown", e=>{dragging=true;this.canvas.setPointerCapture(e.pointerId);});
    this.canvas.addEventListener("pointerup", ()=>{dragging=false;});
    this.canvas.addEventListener("pointermove", e=>{if(dragging){this.angle+=e.movementX/150;this.draw();}});
    this.canvas.addEventListener("wheel", e=>{e.preventDefault();this.zoom=Math.max(.4,Math.min(4,this.zoom*Math.exp(-e.deltaY/800)));this.draw();},{passive:false});
    $("<div>").text("灰色为历史 SLAM 栅格 · 彩色为实时语义点 · 红色为持续人员候选，黄色为新候选 · 拖动旋转 · 滚轮缩放")
      .css({"font-size":"12px","padding":"10px","color":"#b6c7cd"}).appendTo(this.card.content);
    this.draw();
  }

  onData(msg) {
    this.card.title.text("R550 SLAM 地图 · 语义地图 · 人员轨迹");
    this.markers = Array.isArray(msg.markers) ? msg.markers.filter(m => m.action === 0 && m.header.frame_id === "map") : [];
    this.draw();
  }

  draw() {
    if (!this.ctx) return;
    const c=this.ctx, w=this.canvas.width, h=this.canvas.height, s=55*this.zoom;
    const project=(p)=>{
      let x=p.x, y=p.y, z=p.z || 0;
      const a=this.angle, xx=x*Math.cos(a)-y*Math.sin(a), yy=x*Math.sin(a)+y*Math.cos(a);
      return this.mode==="top" ? [w/2-yy*s,h*.57-xx*s] : [w/2-yy*s,h*.63-xx*s*.48-z*s*.80];
    };
    const color=(a, fallback="#dce8ed")=>a ? "rgba("+[a.r,a.g,a.b].map(v=>Math.round(255*v)).join(",")+","+Math.max(a.a,.40)+")" : fallback;
    const line=(a,b,col,width=1)=>{c.strokeStyle=col;c.lineWidth=width;c.beginPath();c.moveTo(...project(a));c.lineTo(...project(b));c.stroke();};
    const dot=(p,col,r=1.6)=>{const [x,y]=project(p);c.fillStyle=col;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill();};
    c.fillStyle="#132129";c.fillRect(0,0,w,h);
    for(let i=-4;i<=4;i+=.5){line({x:i,y:-4},{x:i,y:4},"#2b4048");line({x:-4,y:i},{x:4,y:i},"#2b4048");}
    const slam = this.markers.filter(m => m.type===5 && m.ns.startsWith("slam_"));
    for(const m of slam){
      c.lineCap="butt";
      c.lineWidth=Math.max(1,m.scale.x*s*(this.mode==="top"?1:.65));
      c.strokeStyle=color(m.color);
      c.beginPath();
      for(let i=0;i+1<m.points.length;i+=2){c.moveTo(...project(m.points[i]));c.lineTo(...project(m.points[i+1]));}
      c.stroke();
    }
    line({x:0,y:0},{x:1,y:0},"#f1847d",2);line({x:0,y:0},{x:0,y:1},"#76c6a7",2);
    dot({x:0,y:0},"#b8eee0",5);c.fillStyle="#e4eef2";const o=project({x:0,y:0});c.fillText("R550",o[0]+7,o[1]+4);
    let points=0,objects=0,people=0;
    for(const m of this.markers){
      const p=m.pose.position, col=color(m.color), ss=m.scale;
      if(m.type===8){
        points+=m.points.length;
        m.points.forEach((q,i)=>dot(q,color(m.colors && m.colors[i],col),1.5));
      }else if(m.type===1){
        objects++;
        const v=[];
        for(const z of [-ss.z/2,ss.z/2])for(const y of [-ss.y/2,ss.y/2])for(const x of [-ss.x/2,ss.x/2])v.push({x:p.x+x,y:p.y+y,z:p.z+z});
        for(const [i,j] of [[0,1],[0,2],[1,3],[2,3],[4,5],[4,6],[5,7],[6,7],[0,4],[1,5],[2,6],[3,7]])line(v[i],v[j],col,1.7);
      }else if(m.type===3 || m.type===2){
        people++;
        dot({x:p.x,y:p.y,z:this.mode==="top"?0:p.z},col,6);
        if(this.mode==="iso")line({x:p.x,y:p.y,z:0},{x:p.x,y:p.y,z:2*p.z},col,2.5);
      }else if(m.type===4){
        for(let i=1;i<m.points.length;i++)line(m.points[i-1],m.points[i],col,2);
      }else if(m.type===9){
        const [x,y]=project(p);c.font="13px sans-serif";c.fillStyle="#e6f1f1";c.fillText(m.text,x+4,y-3);
      }
    }
    this.summary.text((slam.length?"历史 SLAM（静态配准） · ":"")+"语义点 "+points+" · 实物框 "+objects+" · 人员候选 "+people);
  }
}

SemanticMarkerViewer.friendlyName = "语义地图与人员轨迹";
SemanticMarkerViewer.supportedTypes = ["visualization_msgs/msg/MarkerArray"];
SemanticMarkerViewer.maxUpdateRate = 3.0;
Viewer.registerViewer(SemanticMarkerViewer);
