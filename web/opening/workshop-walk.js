import { swingWorkshopDoor } from './workshop-door.js';
// Points mark feet on the illustrated floor. Connected segments double as the
// walkable corridors and as the routes used when someone taps a doorway.
const hall = {
  points:{village:[50,78],entry:[50,73.5],floor:[50,72],stairs:[50,69],upstairs:[50,39.4],left:[25,72],leftAisle:[31,61],right:[75,72],rightAisle:[67,61]},
  ways:[['village','entry',4],['entry','floor',4],['floor','left',3],['left','leftAisle',3],['floor','right',3],['right','rightAisle',3],['floor','stairs',7],['stairs','upstairs',4]],
  doors:{upstairs:'2층 계단',village:'마을로'},
  start:'entry', returns:{upstairs:'floor'}, crossing:'upstairs'
};
const upstairs = {
  points:{hall:[50,70],landing:[50,38.8],floor:[50,34],left:[32,34],cards:[32,31],right:[68,34],desks:[68,31]},
  ways:[['hall','landing',3],['landing','floor',4],['floor','left',3],['left','cards',3],['floor','right',3],['right','desks',3]],
  doors:{cards:'카드 자료실',desks:'보완 작업실',hall:'1층 계단'},
  start:'landing',returns:{cards:'left',desks:'right'},crossing:'hall'
};
const glade = {
  points:{hall:[49,94],entry:[46,84],bend:[41,73],fork:[45,64],binding:[40,60],trail:[30,60],stream:[23,57],portfolio:[13,55]},
  ways:[['hall','entry',4],['entry','bend',4],['bend','fork',5],['fork','binding',3],['fork','trail',3],['trail','stream',3],['stream','portfolio',3]],
  doors:{binding:'숲속 제본대',portfolio:'완성본 서가',hall:'마을 가는 길'},
  start:'entry', returns:{binding:'fork',portfolio:'stream'}
};
function roomScene(destination, label) {
  return {
    points:{[destination]:[16,76],floor:[45,76],desk:[70,76]},
    ways:[[destination,'floor',8],['floor','desk',8]],
    doors:{[destination]:label},start:'desk',returns:{},small:true
  };
}
const maps = {hall,upstairs,glade,cards:roomScene('upstairs','2층 복도로'),desks:roomScene('upstairs','2층 복도로'),
  binding:roomScene('glade','숲길로'),portfolio:roomScene('glade','숲길로')};
const keys = {ArrowUp:[0,-1],ArrowDown:[0,1],ArrowLeft:[-1,0],ArrowRight:[1,0]};
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const mounts = new WeakMap();

function make(tag, className, text) {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}
function footOnSegment(point,a,b) {
  const dx=b[0]-a[0],dy=b[1]-a[1];
  const t=Math.max(0,Math.min(1,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/(dx*dx+dy*dy)));
  return [a[0]+dx*t,a[1]+dy*t];
}
const distance = (a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
function canStand(map, point) {
  return map.ways.some(([a,b,radius])=>distance(point,footOnSegment(point,map.points[a],map.points[b])) <= radius);
}
// All interior paths branch from a single corridor, so there is exactly one
// route between any two waypoints. Start on the segment under the player's feet.
function routeTo(map, feet, id) {
  let nearest, foot, gap=Infinity;
  for (const way of map.ways) {
    const projected=footOnSegment(feet,map.points[way[0]],map.points[way[1]]);
    const d=distance(projected,feet);
    if (d < gap) {nearest=way;foot=projected;gap=d;}
  }
  const distances = {[id]:0}, next={}, queue=[id];
  for (const end of queue) for (const [a,b] of map.ways) {
    const start = a===end ? b : b===end ? a : null;
    if (!start || start in distances) continue;
    distances[start]=distances[end]+distance(map.points[start],map.points[end]);
    next[start]=end; queue.push(start);
  }
  const [a,b]=nearest;
  let head=distance(foot,map.points[a])+distances[a] <= distance(foot,map.points[b])+distances[b] ? a : b;
  const path=[foot];
  while (head) {path.push(map.points[head]);head=next[head];}
  return path;
}

export function mountWorkshopWalk(host,{scene,onEnter,enabled,career,from}) {
  mounts.get(host)?.();
  const map=maps[scene], allowed=new Set(enabled);
  if (!map) return ()=>{};
  const initial=map.returns[from] || map.start;
  let feet=[...map.points[initial]], nearby, direction=from===map.crossing && scene==='hall'?'down':'up';
  let travelled=0, frame=0, last=0, pending=false, timer, disposed=false, journey, target;
  let trail=[], trailLength=0;
  // Keep the companion on the approach side when the player changes floors.
  const offsets=map.small?[[7,0],[-7,0]]:[[-6,0],[6,0],[-3,-4],[3,-4],[0,5]];
  let buddy=offsets.map(([dx,dy])=>[feet[0]+dx,feet[1]+dy]).find(pos=>canStand(map,pos)) || [...feet];
  const held=new Set(), controller=new AbortController(), signal=controller.signal;
  const labels = new Map();
  const avatar=make('span','ww-player'), pet=make('img','ww-companion');
  pet.src='./assets/ibi-'+(document.querySelector('#game').dataset.growth || 'in-shell')+'.png'; pet.alt='신이비'; avatar.setAttribute('role','img');avatar.setAttribute('aria-label','내 캐릭터');
  const index = Number(career ?? document.querySelector('input[name=career]:checked')?.value);
  avatar.style.backgroundPositionY=(Number.isInteger(index) && index>=0 && index<6 ? index*20 : 0)+'%';
  host.classList.add('ww-map');
  if(map.small) host.classList.add('ww-room');
  host.tabIndex=0;
  host.setAttribute('aria-label',map.small?'방 안에서 이동하기':'방향키로 걷고, 입구에 닿으면 Enter로 들어가기');
  host.append(avatar,pet);
  for (const [id,label] of Object.entries(map.doors)) {
    const pin=make('button','ww-place',label);
    pin.type='button';pin.dataset.destination=id;pin.disabled=!allowed.has(id);
    pin.setAttribute('aria-label',label+(pin.disabled?' · 아직 잠겨 있어':'까지 걸어가기'));
    const [x,y]=map.points[id];
    pin.style.left=x+'%';pin.style.top=(scene==='hall' && id==='village'?91:y)+'%';
    pin.addEventListener('click',()=>walkTo(id),{signal});
    host.append(pin);labels.set(id,pin);
  }
  function paint(moving) {
    const stride=moving ? [1,0,1,2][Math.floor(travelled/2)%4] : 1;
    const col=(direction==='down'?0:direction==='up'?3:6)+stride;
    avatar.style.left=feet[0]+'%';avatar.style.top=feet[1]+'%';
    avatar.style.backgroundPositionX=(col*12.5)+'%';
    avatar.style.setProperty('--ww-flip',direction==='left'?'-1':'1');
    pet.style.left=buddy[0]+'%';pet.style.top=buddy[1]+'%';
    avatar.style.zIndex=feet[1]>=buddy[1]?'4':'3';pet.style.zIndex=feet[1]>=buddy[1]?'3':'4';
    let closest=null, best=map.small?12:6.2;
    for(const id of allowed) {
      if (!map.doors[id]) continue;
      const d=distance(map.points[id],feet);
      if(d<=best) {best=d;closest=id;}
    }
    if (nearby!==closest) {
      for(const [id,pin] of labels) pin.classList.toggle('ww-near',id===closest);
      nearby=closest;
    }
  }
  function resetTrail() {trail=[buddy,feet];trailLength=distance(buddy,feet);}
  resetTrail();
  function moveTo(pos) {
    const dx=pos[0]-feet[0],dy=pos[1]-feet[1],delta=Math.hypot(dx,dy);
    if(delta<.001) return;
    direction=Math.abs(dx)>Math.abs(dy)?(dx>0?'right':'left'):(dy>0?'down':'up');
    feet=pos;travelled+=delta;trail.push(feet);trailLength+=delta;
    while(trail.length>1 && trailLength>7.2) {
      const a=trail[0],b=trail[1],len=distance(a,b),cut=Math.min(len,trailLength-7.2);
      if(cut>=len) trail.shift();
      else {trail[0]=[a[0]+(b[0]-a[0])*cut/len,a[1]+(b[1]-a[1])*cut/len];}
      trailLength-=cut;
    }
    buddy=trail[0];paint(true);
    if(!journey && scene==='hall' && dy>0 && feet[1]>=77 && Math.abs(feet[0]-50)<=4) enter('village');
    if(!journey && scene==='upstairs' && dy<0 && nearby && ['cards','desks'].includes(nearby) && feet[1]<=map.points[nearby][1]) enter(nearby);
    if (!journey && map.crossing && allowed.has(map.crossing)) {
      const stair=map.points[map.crossing];
      if(Math.abs(feet[0]-stair[0])<=4.01 && (scene==='hall'?dy<0 && feet[1]<=stair[1]:dy>0 && feet[1]>=stair[1])) enter(map.crossing);
    }
  }
  async function enter(id) {
    if(pending || disposed || !allowed.has(id)) return;
    pending=true;held.clear();journey=null;
    if(scene==='hall' && id==='village'){
      direction='down';paint(true);
      host.classList.add('ww-leaving');
      const passage=make('div','ww-exit-passage');
      host.append(passage);passage.append(avatar,pet);
      await swingWorkshopDoor(host,id,async()=>{
        if(disposed || reduced.matches)return;
        const start=[...feet], began=performance.now();
        await new Promise(resolve=>{
          function step(now){
            if(disposed){resolve();return;}
            const t=Math.min(1,(now-began)/1700);
            moveTo([start[0]+(50-start[0])*Math.min(1,t*3),start[1]+(109-start[1])*t]);
            if(t<1)requestAnimationFrame(step);else resolve();
          }
          requestAnimationFrame(step);
        });
      });
      if(!disposed)onEnter(id);
      return;
    }
    if(scene==='upstairs' && ['cards','desks'].includes(id)){
      await swingWorkshopDoor(host,id);
      if(!disposed)onEnter(id);
      return;
    }
    host.classList.add('ww-crossing');
    timer=setTimeout(()=>{if(!disposed)onEnter(id);},reduced.matches?0:150);
  }
  function walkTo(id) {
    if(pending || !allowed.has(id)) return;
    if(nearby===id && !(scene==='hall' && id==='village')) {enter(id);return;}
    held.clear();journey=routeTo(map,feet,id);target=id;kick();
  }
  // A four-way pad can follow a diagonal path by sliding along its edge.
  // Only the corridors already underfoot can contribute to the slide.
  function slideAlongPath(dx,dy) {
    let best=.45, result;
    const step=Math.hypot(dx,dy);
    for(const [a,b,r] of map.ways) {
      const foot=footOnSegment(feet,map.points[a],map.points[b]);
      if(distance(feet,foot)>r+.01) continue;
      for(const key of [a,b]) {
        const end=map.points[key], ex=end[0]-foot[0],ey=end[1]-foot[1], ahead=Math.hypot(ex,ey);
        if(ahead<.01)continue;
        const alignment=(ex*dx+ey*dy)/(ahead*step);
        if(alignment<=best)continue;
        const along=Math.min(step,ahead);
        // Ease toward the center just enough to round the end of a segment.
        const toward=Math.min(1,step*.22);
        const candidate=[feet[0]+ex/ahead*along+(foot[0]-feet[0])*toward,
          feet[1]+ey/ahead*along+(foot[1]-feet[1])*toward];
        if(canStand(map,candidate)) {best=alignment;result=candidate;}
      }
    }
    if(result)moveTo(result);
  }
  function moveHeld(seconds,ratio) {
    let x=0,y=0;
    for(const k of held){x+=keys[k][0];y+=keys[k][1];}
    const len=Math.hypot(x,y);
    if(!len) return;
    const dx=x/len*34*seconds,dy=y/len*34*seconds*ratio;
    const next=[feet[0]+dx,feet[1]+dy];
    if(canStand(map,next)) moveTo(next);
    else if(dx && canStand(map,[next[0],feet[1]])) moveTo([next[0],feet[1]]);
    else if(dy && canStand(map,[feet[0],next[1]])) moveTo([feet[0],next[1]]);
    else slideAlongPath(dx,dy);
  }
  function tick(now) {
    frame=0;
    if (pending || disposed || !host.isConnected) return;
    const seconds=Math.min(45,now-last)/1000;
    const ratio=host.clientWidth/Math.max(1,host.clientHeight);last=now;
    if(journey) {
      const point=journey[0], dx=point[0]-feet[0],dy=point[1]-feet[1];
      const len=Math.hypot(dx,dy/ratio),step=seconds*49;
      if(len<=step){moveTo(point);journey.shift();}
      else moveTo([feet[0]+dx*step/len,feet[1]+dy*step/len]);
      if(!journey.length) {enter(target);return;}
    } else moveHeld(seconds,ratio);
    if(!pending && (journey || held.size)) frame=requestAnimationFrame(tick);
    else paint(false);
  }
  function kick() {if(!frame){last=performance.now();frame=requestAnimationFrame(tick);}}
  function press(key) {
    if (pending || disposed || held.has(key)) return;
    journey=null;held.add(key);
    if(document.activeElement!==host)host.focus({preventScroll:true});
    moveHeld(.04,host.clientWidth/Math.max(1,host.clientHeight));kick();
  }
  function release(key) {held.delete(key);}
  function pause(){held.clear();journey=null;cancelAnimationFrame(frame);frame=0;if(!disposed)paint(false);}
  function keyDown(e) {
    if (document.querySelector('dialog:modal') || pending || !host.isConnected || host.closest('[inert]') || e.altKey || e.ctrlKey || e.metaKey || e.target.closest('textarea,input,select,summary,[contenteditable=true]')) return;
    if(e.key in keys){
      e.preventDefault();press(e.key);
    } else if(e.key==='Enter' && !e.repeat && nearby && !e.target.closest('button,a')) {
      e.preventDefault();enter(nearby);
    }
  }
  window.addEventListener('keydown',keyDown,{signal});
  window.addEventListener('keyup',e=>release(e.key),{signal});
  window.addEventListener('blur',pause,{signal});
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();},{signal});
  paint(false);
  function clean(){
    disposed=true;controller.abort();cancelAnimationFrame(frame);clearTimeout(timer);held.clear();
    avatar.remove();pet.remove();for(const pin of labels.values())pin.remove();
    host.classList.remove('ww-map','ww-room','ww-crossing');mounts.delete(host);
  }
  mounts.set(host,clean);return clean;
}
