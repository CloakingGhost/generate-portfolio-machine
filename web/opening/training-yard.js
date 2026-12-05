import { swingWorkshopDoor } from './workshop-door.js';
import { createCoachPractice } from './coach-practice.js';
import { coaches } from './village-coaches.js';
import { pathFoot, stops, villageRoute, followRoute } from './village-paths.js';
import { separateNotebook } from './journey-url.js';
import { forestMusic } from './forest-music.js';
import { createVillageBoard } from './village-board.js';
import { careers } from './kosa-careers.js';
import * as THREE from './vendor/three-0.170.0.min.js';

import { hatchingCloseup } from './hatching-closeup.js';

const $ = id => document.getElementById(id);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const speed = Math.max(0.25, Math.min(10, Number(new URLSearchParams(location.search).get('speed')) || 1));
const W = 390, H = 844;
const nest = [196, 774];
let renderer, portrait, trainer, walkAtlas;
let chosenCareer = 0;
function equipCareer(index) {
  chosenCareer = index;
  const career = careers[index];
  for (const slot of document.querySelectorAll('[data-equipped]')) {
    const icon = new Image();
    icon.src = './assets/gear-'+career.art+'.png';
    icon.alt = '';
    slot.replaceChildren(icon, '장착 · '+career.gear);
  }
}
function chooseTrainer(textures) {
  const choices = $('trainer-options');
  for (const [index, career] of careers.entries()) {
    const label = document.createElement('label');
    const radio = document.createElement('input');
    radio.type = 'radio'; radio.name = 'career'; radio.value = index; radio.checked = index === chosenCareer;
    const image = new Image(); image.src = textures[index].image.src; image.alt = '';
    const name = document.createElement('small'); name.textContent = career.name;
    const job = document.createElement('strong'); job.textContent = career.job;
    label.append(radio, image, job, name); choices.append(label);
    radio.onchange = () => equipCareer(index);
  }
  equipCareer(chosenCareer);
  $('trainer-select').hidden = false;
  return new Promise(resolve => {
    $('new-notebook').hidden = !board.getState().job;
    if (board.getState().job) $('trainer-start').textContent = '이 수첩으로 프롤로그 다시 보기';
    $('original-notebook').hidden = !separateNotebook;
    $('resume-posting').hidden = !board.getState().job;
    $('resume-posting').onclick = () => { equipCareer(board.getState().career || 0); resuming = true; $('trainer-start').click(); };
    $('trainer-start').onclick = () => {
      unlockAudio();
      trainer = sprite(walkAtlas, scene, 65*128/150, 65, 4);
      drawStride(0,-1,0);
      trainer.center.set(.5,0); trainer.visible = false;
      $('trainer-select').hidden = true;
      resolve();
    };
  });
}
const scene = new THREE.Scene();
const camera = new THREE.OrthographicCamera(0, W, H, 0, 0.1, 100);
camera.position.z = 10;
const baby = new THREE.Group();
const shells = new THREE.Group();
baby.add(shells);
scene.add(baby);
const leaves = new THREE.Group();
scene.add(leaves);
let grownSprite, shellTexture, youngTexture, flameTexture, shellBase;
let lid, face, action, taps = 0, sceneVersion = 0, busy = true;
let soundOn = localStorage.getItem('ibi-muted') !== 'yes', audio;
const playMusic = forestMusic(() => audio);
$('sound').setAttribute('aria-pressed',String(soundOn));
let resuming = false;
const sayStatus = text => { $('status').textContent = text; };

function place(x, y) { baby.position.set(x, H - y, 0); }
function render() {
  if (portrait?.object.visible) portrait.draw();
  if (trainer?.visible && baby.visible) shells.renderOrder = baby.position.y <= trainer.position.y ? 1 : -1;
  renderer.render(scene, camera);
}
function sprite(map, parent, width, height, order) {
  const material = new THREE.SpriteMaterial({map, transparent:true, depthTest:false, depthWrite:false, toneMapped:false});
  const part = new THREE.Sprite(material);
  part.scale.set(width, height, 1);
  part.renderOrder = order;
  parent.add(part);
  return part;
}
function shellLayer(atlas, column, order) {
  const map = atlas.clone();
  map.repeat.set(1 / 3, 1);
  map.offset.x = column / 3;
  map.needsUpdate = true;
  const part = sprite(map, shells, 48, 65, order);
  part.position.y = 32.5;
  return part;
}
// Three.js sprites face the camera; material.rotation rotates their artwork.
// Rotate the group to swing the sprite centres, and the materials to match.
function tilt(angle, capTilt = 0) {
  shells.rotation.z = angle;
  for (const part of shells.children) part.material.rotation = angle;
  lid.material.rotation += capTilt;
}
function openShell(amount, capTilt = 0) {
  lid.position.y = 32.5 - (1 - amount) * 17;
  face.position.y = 32.5 - (1 - amount) * 4;
  face.visible = amount > 0.02;
  tilt(shells.rotation.z, capTilt);
}
function makeLeaves() {
  const tile = document.createElement('canvas');
  tile.width = 12; tile.height = 8;
  const g = tile.getContext('2d');
  g.fillStyle = '#80502a';
  g.fillRect(0,4,3,2); g.fillRect(2,2,6,4); g.fillRect(5,1,5,4); g.fillRect(8,0,4,2);
  g.fillStyle = '#dda557';
  g.fillRect(2,4,3,1); g.fillRect(5,3,3,1); g.fillRect(8,2,2,1);
  const tex = new THREE.CanvasTexture(tile);
  tex.colorSpace = THREE.SRGBColorSpace; tex.magFilter = THREE.NearestFilter;
  for (let i = 0; i < 3; i++) sprite(tex, leaves, 12-i, 8, 5+i);
}
function rustle(t) {
  leaves.children.forEach((leaf, i) => {
    leaf.position.set(nest[0]-12+i*6+(i-1)*10*t, H-nest[1]+4+10*Math.sin(t*Math.PI)-i*2, 0);
    leaf.material.rotation = (i-1)*0.55+t*(i-1.4);
  });
}

// Invalidate an in-flight beat when the player skips to the coach.
function beat(ms, draw = () => {}) {
  const version = sceneVersion, start = performance.now();
  const duration = ms / speed;
  return new Promise(resolve => {
    function frame(now) {
      if (version !== sceneVersion) return resolve(false);
      const t = Math.min(1, (now-start)/duration);
      draw(t); render();
      if (t < 1) requestAnimationFrame(frame);
      else resolve(true);
    }
    requestAnimationFrame(frame);
  });
}
function unlockAudio() {
  if (!soundOn) return;
  try {
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (Audio && !audio) audio = new Audio();
    if (audio?.state === 'suspended') audio.resume().catch(() => {});
    playMusic(true);
  } catch { /* Captions and movement also carry every beat. */ }
}
function knock(hz, level = 0.13, length = 0.13) {
  if (!soundOn || audio?.state !== 'running') return;
  const oscillator = audio.createOscillator(), gain = audio.createGain(), now = audio.currentTime;
  oscillator.type = 'sine';
  oscillator.frequency.setValueAtTime(hz, now);
  oscillator.frequency.exponentialRampToValueAtTime(hz*0.42, now+length);
  gain.gain.setValueAtTime(0.001, now);
  gain.gain.exponentialRampToValueAtTime(level, now+0.006);
  gain.gain.exponentialRampToValueAtTime(0.001, now+length);
  oscillator.connect(gain).connect(audio.destination);
  oscillator.start(now); oscillator.stop(now+length);
}
document.addEventListener('workshop-door-opening',()=>{
  unlockAudio();
  if(document.hidden) return;
  knock(325,.045,.065);
  knock(175,.035,.12);
});
function shellSnap(duration, volume) {
  if (!soundOn || audio?.state !== 'running') return;
  const buffer = audio.createBuffer(1, Math.ceil(audio.sampleRate*duration), audio.sampleRate);
  const samples = buffer.getChannelData(0);
  for (let i=0; i<samples.length; i++) {
    const t = i / samples.length;
    const envelope = Math.exp(-30*t) + (t>.26 ? .55*Math.exp(-35*(t-.26)) : 0);
    samples[i] = (Math.random()*2-1)*envelope*volume;
  }
  const source = audio.createBufferSource();
  const filter = audio.createBiquadFilter();
  filter.type = 'bandpass'; filter.frequency.value=2500; filter.Q.value=.8;
  source.buffer=buffer; source.connect(filter).connect(audio.destination); source.start();
}
function forestTone(from,to,delay,length,level) {
  if (!soundOn || document.hidden || audio?.state !== 'running') return;
  const t = audio.currentTime+delay, osc = audio.createOscillator(), gain = audio.createGain();
  osc.frequency.setValueAtTime(from,t); osc.frequency.exponentialRampToValueAtTime(to,t+length);
  gain.gain.setValueAtTime(.0001,t); gain.gain.exponentialRampToValueAtTime(level,t+.015);
  gain.gain.exponentialRampToValueAtTime(.0001,t+length);
  osc.connect(gain).connect(audio.destination); osc.start(t); osc.stop(t+length);
}
let lastFoot = -1, roadStep = -1;
function footstep() {
  if (!soundOn || document.hidden || audio?.state !== 'running' || audio.currentTime-lastFoot < .21) return;
  lastFoot = audio.currentTime;
  knock(90+Math.random()*30,.031,.09); shellSnap(.045,.055);
}
function birds() {
  const byMill = document.querySelector('#record-workshop[open][data-room=glade]');
  const outdoors = byMill || (['trail','coach','trained','guide'].includes($('game').dataset.phase) && !document.querySelector('dialog[open]'));
  if (outdoors && !document.hidden) {
    document.dispatchEvent(new Event('forest-birdsong'));
    forestTone(1840,2620,0,.13,.012); forestTone(2370,1760,.19,.16,.009);
  }
  setTimeout(birds,11500+Math.random()*12000);
}
setTimeout(birds,8000);
$('experience-board').addEventListener('card-reading-change',({detail})=>{
  const report=board.getState().report;
  if (detail.phase === 'ready' && (report?.added?.length || report?.updated?.length)) {
    forestTone(588,588,0,.17,.055); forestTone(880,880,.13,.28,.045);
  }
});
function updateSoundButtons() {
  for (const button of [$('sound'), $('selection-sound')]) {
    button.setAttribute('aria-pressed',String(soundOn));
    button.firstElementChild.textContent = '♫';
    button.title = soundOn ? '소리 끄기' : '소리 켜기';
  }
}
updateSoundButtons();
$('selection-sound').onclick = () => $('sound').click();
$('sound').onclick = () => {
  soundOn = !soundOn;
  localStorage.setItem('ibi-muted',soundOn ? 'no' : 'yes');
  playMusic(soundOn);
  updateSoundButtons();
  if (soundOn) { unlockAudio(); knock(570, 0.06); }
};
function mark(text = '', atCoach = false) {
  $('marker').textContent = text;
  $('marker').hidden = !text;
  $('marker').classList.toggle('coach', atCoach);
}
function speech(name, text, atCoach = false) {
  $('speaker').textContent = name;
  $('line').textContent = text;
  $('speech').classList.toggle('coach', atCoach);
  $('speech').hidden = !text;
}
function command(label, button, handler) {
  $('objective-label').textContent = label;
  $('action').textContent = button;
  $('action').disabled = !handler;
  action = handler;
}
function phase(name) {
  $('game').dataset.phase = name;
  $('mentor-stations').inert = !['coach','trained'].includes(name);
}
$('action').onclick = () => { unlockAudio(); action?.(); };
$('egg-target').onclick = event => {
  unlockAudio();
  if (!taps && !busy && event.detail) {
    const r = event.currentTarget.getBoundingClientRect();
    portrait.impact((event.clientX-r.left)/r.width, (event.clientY-r.top)/r.height);
  }
  tap();
};
$('skip').onclick = () => {
  const onTrail = $('game').dataset.phase === 'trail';
  sceneVersion++;
  if (onTrail) meetEgg();
  else arrive();
};

async function tap() {
  if (busy || taps >= 3) return;
  busy = true;
  taps++;
  const version = sceneVersion;
  const motion = reducedMotion ? 0.18 : 1;
  $('progress').children[taps-1].classList.add('lit');
  $('progress').setAttribute('aria-label', `알 두드리기 ${taps} / 3`);
  sayStatus(`알 두드리기 ${taps} / 3`);
  command('첫 만남', '귀 기울이는 중…', null);
  knock(390);
  mark('톡!');
  const pose = portrait.state;
  await beat(230, t => {
    pose.rock = 0.042 * motion * Math.sin(Math.PI*2*t)*(1-t);
    if(taps === 1) pose.stem = .52*t;
  });
  if (version !== sceneVersion) return;
  if (taps === 1) {
    if (!await beat(270)) return;
    knock(640, 0.07, 0.10);
    mark('…톡!');
    sayStatus('알 안에서 더 작은 톡 소리가 들려.');
    if (!await beat(410, t => { pose.rock = -0.034*motion*Math.sin(t*Math.PI*2)*(1-t); })) return;
  } else if (taps === 2) {
    mark('사각…'); shellSnap(.16,.35);
    sayStatus('윗껍질이 살짝 들리더니, 그 틈으로 눈이 보여.');
    if (!await beat(520, t => {
      pose.stem = Math.min(1,.52+1.2*t);
      pose.split = Math.max(0,(t-.40)/.60);
    })) return;
    if (!await beat(360,t => { pose.lift=5*t; pose.hinge=.17*t; pose.peek=t; })) return;
    if (!await beat(320)) return;
    if (!await beat(220,t => { pose.lift=5-4*t; pose.hinge=.17-.15*t; pose.peek=1-t; })) return;
  } else {
    phase('hatch');
    $('egg-target').hidden = true;
    mark(''); knock(490, 0.08);
    command('첫 만남','깨어나는 중…',null);
    if (!await beat(240,t => { pose.rock = .016*motion*Math.sin(t*Math.PI*4); })) return;
    shellSnap(.18,.32); forestTone(1070,695,.05,.11,.055);
    if (!await beat(840, t => {
      const u = t*t*(3-2*t);
      pose.lift=1+86*u+5*motion*Math.sin(u*Math.PI);
      pose.hinge=.02+.10*motion*Math.sin(Math.PI*u)-.045*u;
      pose.shed = reducedMotion ? 0 : t;
    })) return;
    if (!await beat(350,t => { pose.peek=t*.40; })) return;
    phase('greeting');
    $('progress').hidden = true;
    speech('신이비','방금 두드린 거, 너였어?');
    command('이비와의 대화','계속 듣기', secondLine);
    $('action').focus({preventScroll:true});
    return;
  }
  busy = false;
  command('첫 만남','알 두드리기',tap);
}
function secondLine() {
  phase('invitation');
  speech('신이비','저기 종이가 팔랑거려! 내가 먼저 가 볼게. 따라와!');
  command('이비와의 대화','신이비 따라가기',goToBoard);
}
const mentors = Object.entries(coaches).map(([art,coach])=>({
  ...coach,art,role:art==='workshop' ? '선배 개발자' : art==='link' ? '인성·협업' : coach.role
}));
let visitedPosting, visitedCoaches = new Set(), practiceAvailable = false, readingPhase = '';
const practice = createCoachPractice({
  note:$('mentor-note'),openWorkshop:()=>board.archive(),openBoard:()=>board.open(),
  openCard:art=>openCoach(art,'card')
});
function openCoach(art,mode) {
  const mentor = mentors.find(m=>m.art===art);
  const note = $('mentor-note');
  note.dataset.coach = art; note.dataset.mode = mode;
  $('mentor-portrait').src = './assets/coach-'+art+'.png';
  $('mentor-name').textContent = mentor.role+' 코치 '+mentor.name;
  $('mentor-place').textContent = mentor.place;
  sizeMeeting();
  note.querySelector('.meeting-stage').style.backgroundImage = 'url(./assets/place-'+art+'.webp)';
  $('meeting-trainer').style.backgroundPositionY = chosenCareer*20+'%';
  $('mentor-prompt').hidden = $('mentor-reply').hidden = true;
  if (mode === 'card' && board.renderMeeting(art)) {
    if (!note.open) note.showModal();
  } else {
    note.dataset.mode = 'practice';
    practice.open(art,board.getState(),readingPhase);
  }
}
function showCoaches() {
  for (const button of $('mentor-stations').querySelectorAll('[data-coach]')) {
    button.hidden = !analyzing && !practiceAvailable && !visitedCoaches.has(button.dataset.coach);
  }
  if (trainer && canWalk()) updateNearby();
}
$('experience-board').addEventListener('card-reading-change',({detail})=>{
  const current=board.getState();
  if (detail.postingId!==current.posting_id) return;
  readingPhase = detail.phase;
  if (readingPhase==='started') {
    practiceAvailable=true;
    sessionStorage.setItem('ibi-practice-open:'+detail.postingId,'1');
    showCoaches();
  }
  if(readingPhase==='ready' && current.report?.added?.length) {
    $('meeting-card-arrived').hidden=false;
    $('village-archive').classList.add('mission-target');
    celebrate('cards','경험 카드 도착','마을 오른쪽 위 기록 공방으로 걸어가서 카드를 펼쳐 봐!');
  }
  if ($('mentor-note').open && $('mentor-note').dataset.mode==='practice') {
    practice.notify(readingPhase,current);
  }
});
function sizeMeeting() {
  const box = $('game').getBoundingClientRect(), note = $('mentor-note');
  Object.assign(note.style,{left:box.left+'px',top:box.top+'px',width:box.width+'px',height:box.height+'px'});
}
window.addEventListener('resize',() => { if ($('mentor-note').open) sizeMeeting(); });
for (const mentor of mentors) {
  const button = document.createElement('button');
  button.type = 'button'; button.className = 'mentor'; button.dataset.coach = mentor.art; button.hidden = true;
  const [x,y] = stops[mentor.art];
  const offset={record:[-37,-8],workshop:[29,-16],field:[-29,-14],link:[-10,-12]}[mentor.art];
  button.style.left = (x+offset[0])/W*100+'%'; button.style.top = (y+offset[1])/H*100+'%';
  button.setAttribute('aria-label', mentor.role+' 코치 '+mentor.name+' 대화 열기'); button.title = mentor.name;
  const portrait = new Image(); portrait.alt = ''; portrait.src = './assets/coach-'+mentor.art+'.png';
  button.append(portrait);
  const tag = document.createElement('span');
  tag.textContent = mentor.name+' · '+(mentor.art === 'workshop' ? '개발' : mentor.art === 'link' ? '협업' : mentor.role); button.append(tag); $('mentor-stations').append(button);
  button.onclick = () => openCoach(mentor.art,'practice');
}
let analyzing = false;
let celebrations = Promise.resolve();
function celebrate(stage,title,caption) {
  celebrations = celebrations.then(async () => {
    const banner=document.createElement('div'), actor=document.createElement('img');
    const name=document.createElement('strong'), line=document.createElement('span');
    const box=$('game').getBoundingClientRect();
    banner.className='growth-moment'; banner.popover='manual'; banner.setAttribute('role','status');
    actor.src='./assets/'+({posting:'ibi-in-shell',cards:'ibi-young',portfolio:'ibi-flame'}[stage])+'.png';
    actor.alt=''; name.textContent=title; line.textContent=caption;
    const figures=document.createElement('div'), before=document.createElement('img');
    figures.className='growth-figures';
    before.src='./assets/'+({posting:'ember-egg',cards:'ibi-in-shell',portfolio:'ibi-young'}[stage])+'.png';
    before.alt=''; figures.append(before,actor);
    banner.append(figures,name,line); document.body.append(banner);
    Object.assign(banner.style,{top:box.top+'px',left:box.left+'px',width:box.width+'px',height:box.height+'px'});
    banner.showPopover();
    await new Promise(resolve=>setTimeout(resolve,2200)); banner.remove();
  });
}
let missionStarted = false;
const board = createVillageBoard({
  getCareer: () => chosenCareer,
  guideToWorkshop:()=>{
    const mission=$('arrival-mission');
    $('village-archive').classList.add('mission-target');
    $('mission-title').textContent='기록 공방 찾아가기';
    mission.querySelector('small').textContent='마을 미션';
    mission.querySelector('p').textContent='광장에서 북쪽으로 올라가다가 오른쪽으로 꺾어 봐. 파란 지붕 공방의 계단을 올라 문 앞까지 걸어가면 돼.';
    if(!mission.open)mission.showModal();
  },
  onWorkshopExit:()=>{
    const [x,y]=stops.archive;
    trainer.position.set(x,H-y,0);place(x+8,y-10);
    resetTrail();drawStride(0,1,0);updateNearby();render();
  },
  openDoor:async()=>{
    const game=$('game');
    $('village-archive').classList.remove('mission-target');
    game.classList.add('entering-workshop');
    held.clear();
    try {await swingWorkshopDoor(game,'archive');}
    finally {game.classList.remove('entering-workshop');}
  },
  onGrowth:celebrate,
  onAnalysis: active => {
    analyzing=active;
    const id=board.getState().posting_id;
    if(!active && id){sessionStorage.setItem('ibi-practice-open:'+id,'1');practiceAvailable=true;}
    showCoaches();
    if(active) {
      $('mission-title').textContent='코치와 면접 연습하기';
      const mission=$('arrival-mission');
      mission.querySelector('small').textContent='분석 중 미션';
      mission.querySelector('p').textContent='신이비가 공고를 읽는 동안 마을 코치를 찾아가 봐. 답변을 들려주면 다음 질문을 건네줄 거야.';
      $('village-note').close(); mission.showModal();
    }
  },
  guide: guideToCoach,
  syncMentors: state => {
    const growthKey='ibi-kindled:'+state.posting_id;
    if(state.posting_id && state.blocks?.length) localStorage.setItem(growthKey,'1');
    const mature=Boolean(state.posting_id && localStorage.getItem(growthKey));
    const inShell=!mature && !state.cards?.length;
    $('game').dataset.growth=mature?'flame':inShell?'in-shell':'young';
    $('meeting-ibi').src='./assets/ibi-'+(mature?'flame':inShell?'in-shell':'young')+'.png';
    if(grownSprite){grownSprite.material.map=mature?flameTexture:inShell?shellTexture:youngTexture; grownSprite.scale.set(inShell?36:60,inShell?48.75:52,1);render();}
    $('north-gate').hidden=!(state.blocks?.length || (state.cards||[]).filter(c=>c.matches?.length && c.missing?.length===0).length>=3);
    if (visitedPosting !== state.posting_id) {
      $('meeting-card-arrived').hidden=true;
      visitedPosting = state.posting_id; readingPhase = '';
      visitedCoaches = new Set((sessionStorage.getItem('ibi-coaches:'+visitedPosting) || '').split(',').filter(Boolean));
    }
    const art = {planner:'record',senior:'workshop',number:'field',people:'link'};
    for (const card of state.cards || []) {
      for (const turn of card.qa || []) visitedCoaches.add(art[turn.agent]);
    }
    practiceAvailable = !!state.posting_id && (sessionStorage.getItem('ibi-practice-open:'+state.posting_id)==='1' ||
      Object.keys(state.report || {}).length > 0 || !!state.question || visitedCoaches.size > 0);
    showCoaches();
  }
});
$('meeting-card-arrived').onclick=()=>{ $('meeting-card-arrived').hidden=true; board.archive(); };
async function guideToCoach(art) {
  const mentor = mentors.find(m => m.art === art);
  for (const dialog of document.querySelectorAll('dialog[open]')) dialog.close();
  const stations = $('mentor-stations');
  const destination = stations.querySelector('[data-coach="'+mentor.art+'"]');
  visitedCoaches.add(mentor.art);
  sessionStorage.setItem('ibi-coaches:'+visitedPosting,[...visitedCoaches].join(','));
  destination.hidden = false;
  phase('guide');
  stations.inert = true;
  command(mentor.name+' 만나러 가기', '신이비를 따라가는 중…', null);
  const route = followRoute(villageRoute([trainer.position.x,H-trainer.position.y],stops[art]));
  const lead = followRoute(villageRoute([baby.position.x,H-baby.position.y],stops[art]));
  await beat(reducedMotion ? 1 : Math.max(350,route.total*6),t => {
    const [x,y] = route.at(t*Math.max(0,route.total-16));
    const dx=x-trainer.position.x, dy=y-(H-trainer.position.y);
    drawStride(dx,dy,Math.hypot(dx,dy)); trainer.position.set(x,H-y,0);
    place(...lead.at(t*lead.total));
  });
  phase('coach');
  drawStride(0,0,0); lane = 0; resetTrail(); render();
  updateNearby();
  openCoach(mentor.art,'card');
}
$('village-board').onclick = () => {
  $('village-board').classList.remove('mission-target'); board.open();
};
$('north-gate').onclick=()=>{
  if(!canWalk() || $('north-gate').hidden)return;
  const mission=$('arrival-mission');
  mission.querySelector('small').textContent='신이비 · 제본소 찾아가기';
  $('mission-title').textContent='북쪽 숲길을 따라가자';
  mission.querySelector('p').textContent='광장에서 위로 올라가자. 기록 공방으로 꺾는 갈림길을 지나 숲길 끝까지 걸으면 제본소가 나와!';
  mission.showModal();
};
const workshopSill=[202*W/289,140*H/550];
function atWorkshopDoor(){
  return Math.abs(trainer.position.x-workshopSill[0])<=13 &&
    Math.abs(H-trainer.position.y-workshopSill[1])<=10;
}
$('village-archive').onclick = () => board.archive(atWorkshopDoor()?'threshold':undefined);
function revealVillage() {
  portrait.object.visible = leaves.visible = false;
  baby.visible = trainer.visible = true;
  baby.scale.setScalar(.70); shells.visible=false; grownSprite.visible=true;
  $('game').classList.remove('closeup');
  $('game').classList.add('village');
  document.querySelector('.place span').textContent = '신이비의 여정';
  document.querySelector('.place h1').textContent = '시작의 숲 마을';
  $('field').setAttribute('aria-label','입구 왼쪽에 공고 게시판과 핀, 광장 서쪽 샛길 끝에 링크, 왼쪽에 메트, 오른쪽에 볼트와 기록 공방이 있는 마을');
}
let facing = 'up', strideDistance = 0;
function drawStride(dx,dy,travel) {
  if (dx || dy) facing = Math.abs(dx) > Math.abs(dy) ? (dx < 0 ? 'left' : 'right') : (dy < 0 ? 'up' : 'down');
  const previousStep = Math.floor(strideDistance/32);
  strideDistance = travel ? strideDistance+travel : 0;
  if (travel && Math.floor(strideDistance/32) !== previousStep) footstep();
  const frame = travel ? [1,0,1,2][Math.floor(strideDistance/8)%4] : 1;
  const column = (facing === 'down' ? 0 : facing === 'up' ? 3 : 6)+frame;
  const left = facing === 'left';
  walkAtlas.repeat.set((left ? -1 : 1)/9,1/6);
  walkAtlas.offset.set((column+(left ? 1 : 0))/9,(5-chosenCareer)/6);
}
let trail = [], trailLength = 0, lane = 0, laneSide = 1;
function resetTrail() {
  trail = [[baby.position.x-lane,H-baby.position.y],[trainer.position.x,H-trainer.position.y]];
  trailLength = Math.hypot(trail[1][0]-trail[0][0],trail[1][1]-trail[0][1]);
  shells.rotation.z = 0;
}
function followTrail(x,y,travel) {
  if (!travel) return;
  trail.push([x,y]); trailLength += travel;
  while (trail.length > 1 && trailLength > 26) {
    const [ax,ay] = trail[0], [bx,by] = trail[1];
    const length = Math.hypot(bx-ax,by-ay);
    const advance = Math.min(length,trailLength-26);
    trailLength -= advance;
    if (advance >= length) trail.shift();
    else { trail[0] = [ax+(bx-ax)*advance/length,ay+(by-ay)*advance/length]; break; }
  }
  const vertical = facing === 'up' || facing === 'down';
  if (x > W-56) laneSide = -1;
  else if (x < 56) laneSide = 1;
  const targetLane = vertical ? 34*laneSide : 0;
  lane += Math.sign(targetLane-lane)*Math.min(Math.abs(targetLane-lane),travel*1.4);
  place(...pathFoot(trail[0][0]+lane,trail[0][1]));
  shells.rotation.z = reducedMotion ? 0 : .045*Math.sin(strideDistance/4.7);
}
function atVillageGate() {
  lane = 0; laneSide = 1;
  trainer.position.set(stops.gate[0],H-stops.gate[1],0); place(stops.gate[0]+3,stops.gate[1]+25);
  drawStride(0,-1,0); resetTrail();
}
async function goToBoard() {
  if ($('game').dataset.phase !== 'invitation') return;
  sceneVersion++; phase('walk'); speech('', ''); mark('');
  command('마을 입구','신이비를 따라가는 중…',null);
  if (!await beat(reducedMotion ? 60 : 360,t => { $('cut').style.opacity=t; })) return;
  revealVillage(); atVillageGate();
  if (!await beat(reducedMotion ? 60 : 430,t => { $('cut').style.opacity=1-t; })) return;
  arrive();
}
function arrive() {
  revealVillage(); busy = false;
  $('cut').style.opacity = 0; atVillageGate();
  render();
  phase('coach');
  $('egg-target').hidden = $('skip').hidden = $('progress').hidden = true;
  mark(''); speech('', '');
  updateNearby();
  if (!missionStarted) {
    missionStarted = true;
    $('village-board').classList.add('mission-target');
    $('arrival-mission').showModal();
  }
}
const directions = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
const held = new Set();
let moving = false, lastFrame = 0, nearby;
function canWalk() {
  return !$('game').classList.contains('entering-workshop') && ['coach','trained'].includes($('game').dataset.phase) && !document.querySelector('dialog[open]');
}
function updateNearby() {
  const targets = [
    [...stops.north,'제본소 길 안내',$('north-gate')],
    [...stops.board,'공고 게시판 보기',$('village-board')],
    [...workshopSill,'기록 공방 찾아가기',$('village-archive')],
    ...mentors.map(m => [...stops[m.art],m.name+' 코치와 대화하기',document.querySelector('[data-coach="'+m.art+'"]')])
  ];
  const x = trainer.position.x, y = H-trainer.position.y;
  const closest = targets.filter(t => !t[3].hidden)
    .map(t => ({t,d:Math.hypot(x-t[0],y-t[1])})).sort((a,b)=>a.d-b.d)[0];
  nearby = closest && closest.d < (closest.t[3].dataset.coach==='link' ? 34 : 59) ? closest.t[3] : null;
  command(nearby ? '가까운 곳' : '방향키로 마을 걷기',nearby ? closest.t[2] : '자유 이동 중',nearby ? () => nearby.click() : null);
}
function walkFrame(now) {
  if (!held.size || !canWalk()) { held.clear(); moving = false; drawStride(0,0,0); shells.rotation.z = 0; render(); return; }
  let dx = 0, dy = 0;
  for (const key of held) { dx += directions[key][0]; dy += directions[key][1]; }
  const step = Math.min(40,now-lastFrame)*.125/Math.max(1,Math.hypot(dx,dy));
  lastFrame = now;
  const [x,y] = pathFoot(trainer.position.x+dx*step,H-trainer.position.y+dy*step);
  const mx = x-trainer.position.x, my = y-(H-trainer.position.y);
  const travel = Math.hypot(mx,my);
  trainer.position.set(x,H-y,0);
  drawStride(mx,my,travel);
  followTrail(x,y,travel);
  if(dy<0 && atWorkshopDoor()){
    held.clear();moving=false;render();board.archive('threshold');return;
  }
  const [northX,northY]=stops.north;
  if (!$('north-gate').hidden && Math.hypot(x-northX,y-northY)<=5 && Math.hypot(x-mx-northX,y-my-northY)>5) {
    held.clear(); moving=false;drawStride(0,-1,0);render();board.archive('glade');return;
  }
  updateNearby(); render(); requestAnimationFrame(walkFrame);
}
function walkKey(key) {
  if ($('game').dataset.phase === 'trained') { phase('coach'); speech('',''); }
  held.add(key);
  if (!moving) { moving = true; lastFrame = performance.now()-16; requestAnimationFrame(walkFrame); }
}
window.addEventListener('keydown',e => {
  if (!canWalk() || e.metaKey || e.ctrlKey || e.altKey) return;
  if (directions[e.key]) { e.preventDefault(); walkKey(e.key); }
  else if (e.key === 'Enter' && nearby && !e.repeat && !e.target.closest('button')) { e.preventDefault(); nearby.click(); }
});
window.addEventListener('keyup',e => held.delete(e.key));
window.addEventListener('blur',() => held.clear());
for (const button of $('village-pad').children) {
  button.onpointerdown = e => {
    if (!canWalk()) return;
    e.preventDefault(); button.setPointerCapture(e.pointerId); walkKey(button.dataset.key);
  };
  button.onlostpointercapture = () => held.delete(button.dataset.key);
}
function updateClock() {
  const now = new Date();
  $('device-time').textContent = now.toLocaleTimeString('ko-KR', {timeZone:'Asia/Seoul',hour:'2-digit', minute:'2-digit', hourCycle:'h23'});
  setTimeout(updateClock, 60000 - (now.getSeconds()*1000 + now.getMilliseconds()));
}
updateClock();
async function revealTitle() {
  const card = $('title-card');
  card.style.opacity = 1;
  card.hidden = false;
  if (!reducedMotion && !await beat(650, t => {
    card.firstElementChild.style.opacity = t*t*(3-2*t);
  })) return false;
  card.firstElementChild.style.opacity = 1;
  return beat(reducedMotion ? 1000 : 1450);
}
function fadeTitleOut() {
  return beat(reducedMotion ? 1 : 650, t => {
    $('title-card').style.opacity = 1-t*t*(3-2*t);
  });
}
function dismissTitle() {
  $('title-card').hidden = true;
  $('game').classList.remove('opening-title');
}
function meetEgg() {
  const game = $('game');
  game.classList.remove('on-trail');
  game.classList.add('closeup');
  trainer.visible = false;
  portrait.object.visible = true;
  $('cut').style.opacity = 0;
  document.querySelector('.place h1').textContent = '통나무 속 작은 알';
  $('field').setAttribute('aria-label','통나무 안, 낙엽 위의 작은 알');
  speech('','');
  phase('egg'); busy = false;
  $('skip').hidden = $('egg-target').hidden = $('progress').hidden = false;
  mark('톡톡'); command('첫 만남','알 두드리기',tap);
  render(); $('egg-target').focus({preventScroll:true});
}
async function walkHome() {
  const game = $('game'), title = $('title-card');
  phase('chapter');
  game.classList.add('opening-title','on-trail');
  game.classList.remove('closeup');
  const caption = document.createElement('span'); caption.lang = 'en'; caption.textContent = 'Prologue';
  const heading = document.createElement('strong'); heading.textContent = '알을 깨고 나오다';
  title.firstElementChild.replaceChildren(caption,heading);
  title.firstElementChild.style.opacity = 0;
  sayStatus('프롤로그. 알을 깨고 나오다.');
  portrait.object.visible = false;
  const walker = $('road-trainer');
  const panorama = $('road-panorama');
  // The six atlas rows follow the career picker. Coordinates are in the 390px design space.
  walker.style.backgroundPositionY = (chosenCareer * 20)+'%';
  const frame = pose => { walker.style.backgroundPositionX = (pose*50)+'%'; };
  function compose(distance, progress) {
    const cameraX = 83 + distance*752;
    panorama.style.left = (-cameraX/W*100)+'%';
    walker.style.left = ((272 + distance*722 - cameraX)/W*100)+'%';
    walker.style.transform = 'translate(-50%,-100%) translateY('+progress+'px)';
  }
  const friends = $('classmates');
  friends.replaceChildren();
  for (const offset of [1,3]) {
    const peer = document.createElement('i');
    peer.className = 'road-peer';
    peer.style.backgroundPositionY = ((chosenCareer+offset)%careers.length*20)+'%';
    peer.classList.add('waving');
    peer.style.setProperty('--row', peer.style.backgroundPositionY);
    friends.append(peer);
  }
  frame(0); compose(0,0);
  $('field').setAttribute('aria-label','트레이닝 센터 앞에서 손을 흔들고 숲길로 걸어가는 트레이너');
  document.querySelector('.place h1').textContent = '트레이닝 센터 앞';
  if (!await revealTitle() || !await fadeTitleOut()) return;
  dismissTitle(); phase('trail');
  $('skip').hidden = false;
  speech('나','다들 안녕! 다음엔 수료증 말고 좋은 소식 들고 올게!');
  walker.style.setProperty('--row',walker.style.backgroundPositionY);
  walker.classList.add('waving');
  if (!await beat(2500)) return;
  speech('동기들','응, 연락해! 다음엔 우리 그냥 놀러 가자!');
  if (!await beat(1700)) return;
  walker.classList.remove('waving');
  const lines = [
    '몇 달 전엔 혼자서 아무것도 못 만들었는데.',
    '이젠 우리 팀이 만든 서비스도 있네.',
    '근데 내가 한 일을 지원서에 어떻게 쓰지?'
  ];
  for (const [i,line] of lines.entries()) {
    speech('나',line);
    if (!await beat(2900,t => {
      const distance = (i+t)/lines.length;
      if (i === 0) {
        const doorOpen = reducedMotion ? 0 : Math.max(0, Math.min(1,t/.15,(1-t)/.15));
        panorama.style.setProperty('--door-angle',(75*doorOpen)+'deg');
        [...friends.children].forEach((peer, index) => {
          const u = reducedMotion ? 1 : Math.min(1,Math.max(0,(t-.13-index*.12)/.56));
          const start = index ? 25 : 16.7;
          if (u > 0) {
            peer.classList.remove('waving');
            peer.classList.add('walking-back');
            const stride = [1,0,1,2][Math.floor(u*12)%4];
            peer.style.backgroundPositionX = stride*50+'%';
          }
          peer.style.left = (start+(21.3-start)*u)+'%';
          peer.style.top = (65.5-9*u)+'%';
          const size = 1-.35*u;
          peer.style.transform = 'translate(-50%,-100%) scale('+(u > 0 ? size : -size)+','+size+')';
          peer.style.opacity = Math.min(1,(1-u)*10);
        });
      }
      const gait = distance*28;
      if (roadStep !== Math.floor(gait)) { roadStep = Math.floor(gait); footstep(); }
      frame(reducedMotion ? 1 : 1+Math.floor(gait)%2);
      compose(reducedMotion ? (i+1)/lines.length : distance,reducedMotion ? 0 : Math.abs(Math.sin(gait*Math.PI))*1.8);
    })) return;
  }
  // The camera settles first. The trainer hears the shell before spotting it.
  knock(620,.07); mark('…톡!'); frame(2); compose(1,0);
  walker.classList.add('egg-approach','startled');
  const pose = col => { walker.style.backgroundPositionX = (col*100/3)+'%'; };
  pose(0);
  speech('나','응?');
  if (!await beat(900,t => {
    if (!reducedMotion) walker.style.left = ((159-4*Math.min(1,t*6))/W*100)+'%';
  })) return;
  walker.classList.remove('startled');
  pose(1);
  mark(''); speech('나','잠깐… 저 통나무 안에서 난 소리인가?');
  if (!await beat(650)) return;
  let lastStep = -1;
  if (!await beat(1800,t => {
    const stride = t*3, step = Math.min(2,Math.floor(stride));
    const f = stride-step, u = (step+f*f*(3-2*f))/3;
    walker.style.left = (((reducedMotion ? 159 : 155)+(reducedMotion ? 25 : 29)*u)/W*100)+'%';
    walker.style.top = (72-4*u)+'%';
    if (step !== lastStep) { footstep(); lastStep=step; }
    pose(step%2 ? 1 : 2);
  })) return;
  pose(3);
  if (!await beat(500)) return;
  speech('나','우와, 알이잖아. 방금 네가 두드린 거야?');
  if (!await beat(1700)) return;
  if (!await beat(reducedMotion ? 1 : 450,t => { $('cut').style.opacity=t; })) return;
  meetEgg();
}
async function start() {
  renderer = new THREE.WebGLRenderer({canvas:$('field'),alpha:true,antialias:true});
  renderer.setClearColor(0,0);
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  const observer = new ResizeObserver(() => {
    renderer.setSize($('game').clientWidth,$('game').clientHeight,false); render();
  });
  observer.observe($('game'));
  const loader = new THREE.TextureLoader();
  const [atlas, closeup, textures, walking] = await Promise.all([
    loader.loadAsync('./assets/hatchling.png'), hatchingCloseup(THREE),
    Promise.all(careers.map(career => loader.loadAsync('./assets/trainer-'+career.art+'.png'))),
    loader.loadAsync('./assets/village-walk.webp')
  ]);
  [shellTexture,youngTexture,flameTexture]=await Promise.all(['in-shell','young','flame'].map(k=>loader.loadAsync('./assets/ibi-'+k+'.png')));
  for(const tex of [shellTexture,youngTexture,flameTexture]){tex.colorSpace=THREE.SRGBColorSpace;tex.magFilter=THREE.NearestFilter;}
  grownSprite=sprite(youngTexture,baby,60,52,3);grownSprite.center.set(.5,0);grownSprite.visible=false;
  walkAtlas = walking; walkAtlas.colorSpace = THREE.SRGBColorSpace;
  walkAtlas.magFilter = THREE.NearestFilter; walkAtlas.generateMipmaps = false; walkAtlas.minFilter = THREE.LinearFilter;
  portrait = closeup;
  scene.add(portrait.object);
  baby.visible = leaves.visible = false;
  atlas.colorSpace = THREE.SRGBColorSpace;
  face = shellLayer(atlas,1,1);
  lid = shellLayer(atlas,0,2);
  shellBase=shellLayer(atlas,2,3);
  place(...nest);baby.scale.setScalar(0.79);openShell(0);
  makeLeaves();rustle(0);render();
  for (const texture of textures) {
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.magFilter = THREE.LinearFilter;
  }
  await board.load();
  phase('title');
  const begin = $('title-start');
  begin.hidden = false;
  begin.focus({preventScroll:true});
  await new Promise(resolve => {
    begin.onclick = () => {
      begin.hidden = true;
      unlockAudio();
      if (soundOn && audio) {
        const ctx = audio;
        const ring = () => {
          if (!soundOn || document.hidden || $('game').dataset.phase !== 'title') return;
          for (const [hz,delay,length,level] of [[587.33,0,.14,.09],[739.99,.10,.16,.082],[880,.21,.24,.085],[1174.66,.39,.55,.072],[739.99,.41,.46,.034]]) {
            forestTone(hz,hz,delay,length,level);
            forestTone(hz*2,hz*2,delay,length*.54,level*.22);
          }
        };
        if (ctx.state === 'running') ring(); else ctx.resume().then(ring).catch(()=>{});
      }
      resolve();
    };
  });
  if (!await revealTitle()) return;
  const selection = chooseTrainer(textures);
  $('trainer-select').inert = true;
  if (!await fadeTitleOut()) return;
  dismissTitle();
  phase('selection');
  $('trainer-select').inert = false;
  $('trainer-options').querySelector('input:checked').focus({preventScroll:true});
  await selection;
  if (resuming) {
    missionStarted = true; arrive(); board.open();
  } else await walkHome();
}
start().catch(error => {
  dismissTitle();
  console.error(error);
  command('장면을 열 수 없어','다시 열기',()=>location.reload());
  sayStatus('그래픽 장면을 불러오지 못했어. 브라우저 그래픽 가속을 확인해 줘.');
});
