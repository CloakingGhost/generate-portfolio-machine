// Coordinates are measured on the painted map, so the water and foliage stay on
// their banks and branches when the mobile viewport crops the background.
const maps = {
  village: {
    image:'forest-village.webp', size:[394,750],
    crowns:[
      [[0,0],[70,0],[76,17],[61,29],[28,45],[0,37]],
      [[272,0],[394,0],[394,36],[372,43],[348,30],[326,39],[305,36],[281,28]],
      [[0,85],[26,78],[55,88],[49,109],[26,126],[0,131]],
      [[0,318],[26,313],[53,336],[48,362],[18,377],[0,369]],
      [[343,402],[394,388],[394,467],[365,454],[345,440],[318,444]],
      [[0,690],[31,689],[59,708],[81,719],[104,750],[0,750]],
      [[310,730],[337,704],[362,691],[394,682],[394,750],[270,750]]
    ],
    perches:[[26,107],[350,75],[48,319],[363,385],[314,555]]
  },
  road: {
    image:'center-road.webp', size:[600,400],
    crowns:[
      [[502,0],[600,0],[600,48],[575,64],[548,50],[532,42]],
      [[380,111],[420,78],[452,83],[477,108],[470,130],[430,145],[388,151]],
      [[0,50],[38,48],[57,62],[43,79],[2,89]]
    ], perches:[[464,114],[523,185],[384,159]]
  },
  mill: {
    image:'portfolio-glade.webp', size:[421,750],
    crowns:[
      [[0,0],[80,0],[70,23],[51,41],[25,47],[0,71]],
      [[225,0],[328,0],[314,25],[292,34],[263,35],[243,26]],
      [[348,0],[421,0],[421,57],[392,49],[374,28]]
    ], perches:[[258,65],[375,108],[67,39]]
  }
};

const images = new Map();
function picture(file) {
  if (!images.has(file)) {
    const pic = new Image(); pic.src = './assets/'+file; images.set(file,pic);
  }
  return images.get(file);
}
function path(ctx, points) {
  ctx.beginPath();
  points.forEach(([x,y],i)=>i ? ctx.lineTo(x,y) : ctx.moveTo(x,y));
  ctx.closePath();
}
function polygon(ctx, color, points) {
  path(ctx,points); ctx.fillStyle=color; ctx.fill();
}
function canopy(ctx, pic, map, t) {
  map.crowns.forEach((points,i) => {
    const sway = Math.sin(t*1.24+i*1.7) + .45*Math.sin(.63*t+2*i);
    ctx.save(); path(ctx,points); ctx.clip();
    const xs=points.map(p=>p[0]), ys=points.map(p=>p[1]);
    const x=Math.min(...xs), y=Math.min(...ys), w=Math.max(...xs)-x, h=Math.max(...ys)-y;
    // Only redraw this crown. Its trunk and neighboring rooftops remain stationary.
    ctx.drawImage(pic, x/map.size[0]*pic.width,y/map.size[1]*pic.height,
      w/map.size[0]*pic.width,h/map.size[1]*pic.height,x+sway*1.45,y+Math.abs(sway)*.55,w,h);
    ctx.restore();
  });
}
const stream = [
  [[324,252],[351,248],[367,262],[409,279],[420,281],[420,288],[388,279],[342,273],[316,266]],
  [[361,317],[379,316],[420,339],[421,468],[409,456],[415,431],[398,416],[407,399],[398,389],[405,372],[390,362],[361,353],[353,343]],
  [[418,494],[421,492],[421,611],[392,617],[363,610],[377,590],[365,575],[363,550],[382,532],[402,527]]
];
const currentLines=[
  [[334,260],[349,269],[377,272],[393,278],[416,282]],
  [[364,326],[387,331],[410,348],[377,350],[405,367],[418,379],
    [407,393],[418,414],[407,432],[419,449]],
  [[420,506],[408,528],[382,538],[373,554],[382,567],[395,575],[370,599],[400,605]]
];
function runningWater(ctx,pic,t) {
  for (const [index,points] of stream.entries()) {
    ctx.save(); path(ctx,points); ctx.clip();
    const ys=points.map(p=>p[1]), min=Math.min(...ys), max=Math.max(...ys);
    for (let y=min; y<max; y+=3) {
      const ripple=Math.sin(y*.35-t*3.1);
      ctx.drawImage(pic,300/421*pic.width,
        (y+.9*Math.cos(y*.12-t*4))/750*pic.height,
        121/421*pic.width,3/750*pic.height,300+ripple,y,121,3.2);
    }
    // Crests drift through the channel, disappear beneath the bridge, and
    // reappear in the lower reach. Clipping keeps foam off rocks and banks.
    const line=currentLines[index];
    for(let i=0;i<7;i++){
      const phase=(t*(index === 0 ? .68 : .39)+i*.73)%(line.length-1);
      const segment=Math.floor(phase), u=phase-segment;
      const [a,b]=[line[segment],line[segment+1]];
      const x=a[0]+(b[0]-a[0])*u+Math.sin(i*8)*4;
      const y=a[1]+(b[1]-a[1])*u+Math.cos(i*3)*1.8;
      ctx.fillStyle='rgba(213,244,232,'+(.18+.22*Math.sin(Math.PI*u))+')';
      ctx.fillRect(x,y,2.5+i%3,1.2); ctx.fillRect(x+1.2,y+1,1.5,1);
    }
    ctx.restore();
  }
  // White water spilling under the wheel and foam travelling down the bend.
  for (let i=0;i<21;i++) {
    const progress=(t*(.7+i%3*.1)+i*.618)%1;
    const x=325+(i*13%25)+progress*11;
    const y=250+progress*16+Math.sin(i*3)*2;
    ctx.fillStyle='rgba(227,250,242,'+(.2+.54*Math.sin(progress*Math.PI))+')';
    ctx.fillRect(x,y,1.5,1.5+progress*2);
  }
}
// Project the original painted grain around the elliptical spoke face and over
// the outer paddles. The post and the axle stay in front of the moving wood.
const wheelFrames = new Map();
function turnWheel(ctx, pic, t) {
  const cx=301.5,cy=211.5,rx=31,ry=50,depth=28;
  const left=299,top=155,width=67,height=111,half=Math.PI/2;
  const count=32, sector=Math.PI/4;
  const phase=Math.floor(t*.28/sector*count)%count;
  if(!wheelFrames.has(phase)) {
    if(!wheelFrames.has('source')) {
      const sample=document.createElement('canvas');
      sample.width=421;sample.height=750;
      const sampleCtx=sample.getContext('2d',{willReadFrequently:true});
      sampleCtx.drawImage(pic,0,0,421,750);
      wheelFrames.set('source',sampleCtx.getImageData(0,0,421,750).data);
    }
    const source=wheelFrames.get('source'), angle=phase/count*sector;
    const frame=document.createElement('canvas');frame.width=width;frame.height=height;
    const f=frame.getContext('2d'), pixels=f.createImageData(width,height);
    for(let j=0;j<height;j++) for(let i=0;i<width;i++) {
      const x=left+i+.5,y=top+j+.5,dx=(x-cx)/rx,dy=(y-cy)/ry;
      const radius=Math.hypot(dx,dy);
      let u,v,shade=1;
      if(radius<.96 && dx>=0) {
        const a=Math.atan2(dy,dx)-angle;
        u=cx+rx*radius*Math.abs(Math.cos(a));
        v=cy-ry*radius*Math.abs(Math.sin(a));
      } else {
        // The back rim is slightly higher in the perspective of the painting.
        let arc=0,across=0;
        for(let k=0;k<3;k++){
          arc=Math.asin(Math.max(-1,Math.min(1,(y+4*across-cy)/ry)));
          across=(x-cx-rx*Math.cos(arc))/depth;
        }
        if(across<.045||across>.98||Math.abs(arc)>half-.06) continue;
        const step=Math.PI/8;
        const fraction=((arc-angle+8*Math.PI)%step)/step;
        // Sample the edge and the hollow of a complete board in the painting.
        const sampleArc=-.79+fraction*.385;
        u=cx+rx*Math.cos(sampleArc)+depth*across;
        v=cy+ry*Math.sin(sampleArc)-4*across;
        shade=1-.15*(Math.sin(arc)+.4);
      }
      const index=(Math.round(v)*421+Math.round(u))*4,out=(j*width+i)*4;
      for(let c=0;c<3;c++) pixels.data[out+c]=source[index+c]*shade;
      pixels.data[out+3]=255;
    }
    f.putImageData(pixels,0,0);wheelFrames.set(phase,frame);
  }
  ctx.save();
  path(ctx,[[302,162],[330,159],[347,171],[360,189],[363,217],[359,238],
    [351,249],[327,256],[305,263],[301,260],[300,224],[307,221],[311,216],[311,207],[301,204]]);
  ctx.clip();ctx.drawImage(wheelFrames.get(phase),left,top);
  ctx.restore();
}
function bird(ctx,t,from,to) {
  const arc=Math.sin(Math.PI*t);
  const x=Math.round(from[0]+(to[0]-from[0])*t), y=Math.round(from[1]+(to[1]-from[1])*t-arc*32);
  const wing=Math.sin(t*55) > 0 ? -2 : 1;
  ctx.save(); ctx.translate(x,y);ctx.scale(to[0]<from[0]?-1:1,1);
  polygon(ctx,'#354451',[[-4,-1],[-1,0],[1,-1],[3,-2],[4,-1],[3,1],[0,2],[-2,1]]);
  polygon(ctx,'#667d88',[[-2,0],[-3,wing*2],[0,wing],[2,0],[0,1]]);
  ctx.fillStyle='#c7bfa1';ctx.fillRect(1,0,1.6,1);
  ctx.fillStyle='#c29954';ctx.fillRect(4,-1,1.5,1);
  ctx.restore();
}
const motionPreference=matchMedia('(prefers-reduced-motion: reduce)');
function mounted(host,kind) {
  const map=maps[kind], pic=picture(map.image), layer=document.createElement('canvas');
  layer.className='woodland-motion'; layer.setAttribute('aria-hidden','true');
  host.prepend(layer);
  const ctx=layer.getContext('2d');
  let index=0, flight=-10, last=-1, box;
  function resize(){
    const w=host.clientWidth,h=host.clientHeight;
    if (!w||!h||!pic.naturalWidth) return;
    const css=getComputedStyle(host), [sx,sy]=css.backgroundSize.split(' ');
    const scale=Math.max(w/pic.width,h/pic.height);
    const width=sx==='cover'?pic.width*scale:sx.endsWith('%')?w*parseFloat(sx)/100:w;
    const height=sy?.endsWith('%')?h*parseFloat(sy)/100: width*pic.height/pic.width;
    const offset = value=> value.endsWith('%') ? parseFloat(value)/100 : .5;
    box={w,h,width,height,x:(w-width)*offset(css.backgroundPositionX), y:(h-height)*offset(css.backgroundPositionY)};
    const density=Math.min(1.5,window.devicePixelRatio||1,1080/w);
    layer.width=Math.round(w*density); layer.height=Math.round(h*density);
  }
  const ro=new ResizeObserver(resize); ro.observe(host);
  if(pic.complete) resize(); else pic.addEventListener('load',resize,{once:true});
  function sing(now) { if(now-flight>4){index=(index+1)%map.perches.length;flight=now;} }
  function frame(now) {
    if(!box||!ctx||!pic.naturalWidth||now-last<.09) return;
    last=now;
    const {w,h,width,height,x,y}=box;
    ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,layer.width,layer.height);
    ctx.scale(layer.width/w,layer.height/h);ctx.translate(x,y);
    ctx.scale(width/map.size[0],height/map.size[1]);ctx.imageSmoothingEnabled=false;
    canopy(ctx,pic,map,now);
    if(kind==='mill'){runningWater(ctx,pic,now);turnWheel(ctx,pic,now);}
    const t=(now-flight)/3.2;
    if(t>=0 && t<1) bird(ctx,t,map.perches[index],map.perches[(index+1)%map.perches.length]);
    else bird(ctx,0,map.perches[(index+1)%map.perches.length],map.perches[index]);
  }
  return {host,kind,sing,frame,remove(){ro.disconnect();pic.removeEventListener('load',resize);layer.remove();}};
}

const game=document.getElementById('game');
if(game) {
  let active,raf=0;
  function tick(ts) {
    if(!active) return;
    active.frame(ts/1000);raf=requestAnimationFrame(tick);
  }
  function select() {
    const room=game.querySelector('#record-workshop[open]');
    if(room) {
      const map=room.querySelector('.rw-glade,.rw-binding.rw-room-walk,.rw-portfolio.rw-room-walk');
      return map?[map,'mill']:[];
    }
    if(game.querySelector('dialog[open]'))return [];
    if(game.classList.contains('village'))return [game,'village'];
    if(game.dataset.phase==='trail')return [document.getElementById('road-panorama'),'road'];
    return [];
  }
  function refresh() {
    const [host,kind]=document.hidden||motionPreference.matches?[]:select();
    if(active?.host===host)return;
    cancelAnimationFrame(raf);active?.remove();active=undefined;
    if(host){active=mounted(host,kind);raf=requestAnimationFrame(tick);}
  }
  new MutationObserver(events=>{
    if(events.some(e=>e.type==='attributes'||[...e.addedNodes,...e.removedNodes].some(n=>
      n.nodeType===1 && (n.matches('dialog,.rw-map,.rw-room-walk')||n.querySelector('dialog,.rw-map,.rw-room-walk'))))) refresh();
  }).observe(game,{subtree:true,childList:true,attributes:true,attributeFilter:['data-phase','data-room','open']});
  document.addEventListener('forest-birdsong',()=>active?.sing(performance.now()/1000));
  document.addEventListener('visibilitychange',refresh);
  motionPreference.addEventListener('change',refresh);refresh();
}
