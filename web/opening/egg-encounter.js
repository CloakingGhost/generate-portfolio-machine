// Bend the selected trainer at the neck, hips and knees while keeping the feet planted.
export function eggEncounter(walker, atlas, career) {
  const canvas = document.createElement('canvas');
  const w = atlas.naturalWidth/3, h = atlas.naturalHeight/6;
  canvas.width = w*1.5; canvas.height = h*1.25;
  canvas.setAttribute('aria-hidden','true'); walker.append(canvas);
  walker.classList.add('examining');
  const ctx = canvas.getContext('2d');
  const neck = [.46,.44,.48,.43,.47,.46][career];
  function pose(lift,lean,bend,step,frame) {
    ctx.clearRect(0,0,canvas.width,canvas.height);
    ctx.imageSmoothingEnabled = false;
    // Scanlines share their edges, so hats, coats and tools move with the body.
    const point = y => {
      const u=y/h, upper=Math.max(0,.76-u), head=Math.max(0,neck-u);
      return [w*.25+h*(lean*.42*upper-lift*.24*head+step*.11*Math.max(0,u-.68)),
        h*.25+y+h*(bend*.16*(1-u)+lean*.12*head-lift*.09*Math.min(1,(1-u)*2))];
    };
    for(let y=0;y<h;y++){
      const [x,top]=point(y),bottom=point(y+1)[1];
      ctx.drawImage(atlas,frame*w,career*h+y,w,1,Math.round(x),Math.round(top),w,Math.max(1,Math.round(bottom)-Math.round(top)));
    }
  }
  return pose;
}
