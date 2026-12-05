// Coordinates follow the painted map at 289 × 550. Radii describe room for feet.
const sx = 390/289, sy = 844/550;
const chains = [
  [9,[[145,530],[144,477],[144,453],[132,433],[129,416],[139,398],[158,379],[164,364],[157,349],[135,329],[126,315],[128,299]]],
  [12,[[129,416],[104,410],[80,405],[55,404]]],
  [8,[[128,299],[102,290],[85,279],[78,265],[84,249],[101,239],[125,235],[149,238],[171,248],[179,262],[172,278],[151,290],[128,299]]],
  // The paving runs inside the benches as well as along the outside loop.
  [5,[[128,299],[128,285],[111,282],[100,276],[95,265],[99,254],[111,246],[128,243],[144,246],[156,254],[161,265],[156,276],[144,282],[128,285]]],
  [7,[[78,265],[95,265]]],
  [7,[[161,265],[179,262]]],
  [6,[[128,243],[125,235]]],
  [7,[[78,265],[53,260],[40,254]]],
  [10,[[179,262],[205,266],[229,268],[249,266]]],
  [9,[[125,235],[128,214],[126,202],[133,187],[137,179],[131,168],[121,157],[119,143],[112,135],[101,126],[99,117],[107,106],[116,98]]],
  [4,[[116,98],[120,89],[112,80],[117,72],[131,65],[137,58],[135,49],[130,43],[136,38],[148,33],[145,26],[150,21]]],
  [6,[[126,202],[108,204],[93,195],[82,184],[72,175],[55,172]]],
  [10,[[131,168],[154,167],[177,166],[200,163],[211,161]]],
  // Cross the open forecourt diagonally and approach the steps from either side.
  [8,[[154,167],[174,158],[188,155],[200,151],[211,156],[211,161]]],
  [8,[[177,166],[188,155]]],
  [8,[[200,163],[200,151]]],
  [8,[[200,151],[202,140]]],
];
const segments=[], nodes=[], edges=[];
function node(p) {
  let i=nodes.findIndex(q=>p[0]===q[0] && p[1]===q[1]);
  if(i<0){i=nodes.push(p)-1;edges.push([]);}
  return i;
}
const dist=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]);
for(const [radius,points] of chains) for(let i=1;i<points.length;i++){
  const a=node(points[i-1]), b=node(points[i]);
  segments.push({a,b,radius}); edges[a].push(b);edges[b].push(a);
}
function nearest(p) {
  let best;
  for(const seg of segments){
    const a=nodes[seg.a],b=nodes[seg.b],dx=b[0]-a[0],dy=b[1]-a[1];
    const t=Math.max(0,Math.min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)));
    const q=[a[0]+dx*t,a[1]+dy*t], d=dist(q,p), outside=Math.max(0,d-seg.radius);
    if(!best || outside<best.outside || (outside===best.outside && d<best.d)) best={seg,q,d,outside};
  }
  return best;
}
const world=p=>[p[0]*sx,p[1]*sy];
const map=p=>[p[0]/sx,p[1]/sy];
export function pathFoot(x,y){
  const p=map([x,y]), {q,d,outside,seg}=nearest(p);
  if(!outside)return [x,y];
  return world(q.map((v,i)=>v+(p[i]-v)*seg.radius/d));
}
export const stops=Object.fromEntries(Object.entries({
  gate:[144,477],north:[150,21],board:[80,405],archive:[200,163],record:[139,398],
  workshop:[229,268],field:[72,175],link:[40,254]
}).map(([k,p])=>[k,world(p)]));

export function villageRoute(start,goal){
  const {seg,q}=nearest(map(start)),target=nodes.findIndex(p=>dist(world(p),goal)<.001);
  const cost=nodes.map(()=>Infinity),prev=[],pending=new Set(nodes.keys());
  for(const n of [seg.a,seg.b])cost[n]=dist(q,nodes[n]);
  while(pending.size){
    let n;
    for(const i of pending)if(n===undefined || cost[i]<cost[n])n=i;
    if(n===target)break;
    pending.delete(n);
    for(const i of edges[n]){
      const c=cost[n]+dist(nodes[n],nodes[i]);
      if(c<cost[i]){cost[i]=c;prev[i]=n;}
    }
  }
  const path=[];
  for(let i=target;i!==undefined;i=prev[i])path.unshift(world(nodes[i]));
  return [start,world(q),...path];
}
export function followRoute(path){
  const lengths=path.slice(1).map((p,i)=>dist(p,path[i]));
  const total=lengths.reduce((a,b)=>a+b,0);
  return {total,at(distance){
    for(let i=0;i<lengths.length;i++){
      if(lengths[i] && distance<=lengths[i])return path[i].map((v,k)=>v+(path[i+1][k]-v)*Math.max(0,distance)/lengths[i]);
      distance-=lengths[i];
    }
    return path.at(-1);
  }};
}
