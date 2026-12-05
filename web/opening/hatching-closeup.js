// Paint into a Three.js texture in logical pixels. The drawing and cut masks
// share one fracture polyline, so every visible tooth fits its opposite edge.
export async function hatchingCloseup(THREE) {
  async function load(src) {
    const image = new Image();
    image.src = './assets/' + src;
    await image.decode();
    return image;
  }
  const [shell, head] = await Promise.all([load('speckled-shell.png'), load('baby-ibi.png')]);
  const tile = document.createElement('canvas');
  const width = 300, height = 420, density = 2;
  tile.width = width*density; tile.height = height*density;
  const g = tile.getContext('2d');
  const map = new THREE.CanvasTexture(tile);
  map.colorSpace = THREE.SRGBColorSpace;
  map.generateMipmaps = false; map.minFilter = THREE.LinearFilter;
  const object = new THREE.Sprite(new THREE.SpriteMaterial({map, transparent:true, depthTest:false, toneMapped:false}));
  object.scale.set(width,height,1);
  object.position.set(195,844-410,0);
  const x=55, y=126, w=190, h=266, base=392;
  const ridge = [[0,121],[12,118],[21,122],[33,108],[40,112],[52,113],[62,105],[68,119],[85,115],[94,124],[103,118],[116,120],[136,105],[144,114],[151,111],[161,112],[169,105],[179,114],[190,112]].map(([a,b])=>[x+a,y+b]);
  let pivot;
  let stem;
  function impact(px=.43, py=.32) {
    const sx=x+w*px, sy=y+h*py;
    const candidates = ridge.map(([rx,ry],i)=>({i,d:Math.hypot(rx-sx,ry-sy)}))
      .filter(({i,d})=>i>1 && i<ridge.length-2 && d>=37);
    pivot = candidates.sort((a,b)=>a.d-b.d)[0].i;
    const junction = ridge[pivot];
    const dx=junction[0]-sx, dy=junction[1]-sy, length=Math.hypot(dx,dy);
    const bend=(t,offset)=>[sx+t*dx-offset*dy/length,sy+t*dy+offset*dx/length];
    stem=[[sx,sy],bend(.20,2),bend(.33,-3),bend(.51,-1),bend(.67,4),bend(.75,1),junction];
  }
  impact();
  const state={stem:0, split:0, lift:0, hinge:0, rock:0, shed:0, peek:0};
  function path(points, progress=1) {
    g.beginPath();g.moveTo(...points[0]);
    const steps=progress*(points.length-1);
    for(let i=1;i<points.length && i-1<steps;i++) {
      const t=Math.min(1,steps-i+1), [a,b]=points[i-1], [c,d]=points[i];
      g.lineTo(a+(c-a)*t,b+(d-b)*t);
    }
  }
  function fissure(points, progress) {
    if(progress<=0)return;
    g.save();g.translate(0,1);path(points,progress);g.strokeStyle='#f0d6ac';g.lineWidth=2.2;g.stroke();g.restore();
    path(points,progress);g.strokeStyle='#503725';g.lineWidth=1.6;g.stroke();
  }
  function skin() {
    g.drawImage(shell,x,y,w,h);
    // Clip ink to the painted silhouette (the end points extend past the rim).
    g.save();g.clip(eggOutline);
    fissure(stem,state.stem);
    fissure(ridge.slice(0,pivot+1).reverse(),state.split);
    fissure(ridge.slice(pivot),state.split);
    g.restore();
  }
  const eggOutline=new Path2D();
  eggOutline.moveTo(x+w/2,y+1);
  eggOutline.bezierCurveTo(x+w*.78,y,x+w,y+h*.33,x+w-2,y+h*.59);
  eggOutline.bezierCurveTo(x+w,y+h*.85,x+w*.83,y+h,x+w/2,y+h-2);
  eggOutline.bezierCurveTo(x+w*.14,y+h,x,y+h*.84,x+2,y+h*.59);
  eggOutline.bezierCurveTo(x,y+h*.34,x+w*.23,y,x+w/2,y+1);
  eggOutline.closePath();
  function half(upper) {
    g.save();
    if(upper) {
      g.translate(0,-state.lift);
      g.translate(230,243);g.rotate(state.hinge);g.translate(-230,-243);
    }
    path(ridge);
    const edge=upper?0:height;
    g.lineTo(width,edge);g.lineTo(0,edge);g.closePath();g.clip();
    skin();
    g.clip(eggOutline);
    path(ridge);
    g.strokeStyle=upper?'#937657':'#edd4a7';g.lineWidth=upper?5.4:6.2;g.stroke();
    g.strokeStyle=upper?'#634a37':'#886c4c';g.lineWidth=1.7;g.stroke();
    g.restore();
  }
  function draw() {
    g.setTransform(density,0,0,density,0,0);g.clearRect(0,0,width,height);
    g.save();g.translate(150,base-2);g.scale(1,.14);
    const shadow=g.createRadialGradient(0,0,4,0,0,80);
    shadow.addColorStop(0,'rgba(24,12,6,.72)');shadow.addColorStop(1,'rgba(24,12,6,0)');
    g.fillStyle=shadow;g.fillRect(-80,-80,160,160);g.restore();
    g.save();g.translate(150,base);g.rotate(state.rock);g.translate(-150,-base);
    if (state.lift || state.hinge) {
      const headTop=194-state.lift*.69-state.peek*9;
      g.drawImage(head,69,headTop,162,154);
      half(false);half(true);
    } else skin();
    g.restore();
    if(state.shed>0 && state.shed<1){
      const t=state.shed;
      for(let i=0;i<7;i++){
        const sign=i%2?1:-1;
        g.save();g.translate(150+sign*(34+i*6+t*(30+i*4)),244-90*t+250*t*t+i*2);
        g.rotate(sign*t*(3+i));g.globalAlpha=Math.min(1,(1-t)*4);
        g.beginPath();g.moveTo(-2-i%3,0);g.lineTo(1,-3-i%2);g.lineTo(3,2);g.closePath();
        g.fillStyle=i%2?'#dcc296':'#b99a75';g.fill();g.restore();
      }
    }
    map.needsUpdate=true;
  }
  draw();
  return {object,state,impact,draw};
}
