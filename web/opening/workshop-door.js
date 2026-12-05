// Coordinates are the painted door leaves in each backdrop's reference frame.
const doors = {
  archive:{image:'forest-village',frame:[231,440],rect:[153,88,20,25]},
  village:{image:'workshop-interior',frame:[320,480],rect:[133,380,54,62]},
  cards:{image:'workshop-interior',frame:[320,480],rect:[91,101,22,48]},
  desks:{image:'workshop-interior',frame:[320,480],rect:[207,101,22,48]}
};

export async function swingWorkshopDoor(host,id,whileOpen) {
  const {image,frame:[w,h],rect:[x,y,width,height]}=doors[id];
  const opening=document.createElement('i'), leaf=document.createElement('i');
  opening.className='workshop-doorway'; opening.dataset.door=id;
  opening.setAttribute('aria-hidden','true');
  Object.assign(opening.style,{left:100*x/w+'%',top:100*y/h+'%',width:100*width/w+'%',height:100*height/h+'%'});
  Object.assign(leaf.style,{backgroundImage:'url("./assets/'+image+'.webp")',
    backgroundSize:(100*w/width)+'% '+(100*h/height)+'%',
    backgroundPosition:(100*x/(w-width))+'% '+(100*y/(h-height))+'%'});
  opening.append(leaf); host.prepend(opening);
  document.dispatchEvent(new Event('workshop-door-opening'));
  const instant=matchMedia('(prefers-reduced-motion: reduce)').matches;
  try {
    await leaf.animate([{transform:'rotateY(0)'},{transform:'rotateY(-84deg)'}],
      {duration:instant?0:520,easing:'cubic-bezier(.38,.02,.25,1)',fill:'forwards'}).finished;
    await whileOpen?.();
  } finally {opening.remove();}
}
