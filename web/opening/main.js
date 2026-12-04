import * as THREE from 'three';

// ---------- 기본 설정 ----------
const canvas = document.getElementById('stage');
const frame = document.getElementById('frame');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

const scene = new THREE.Scene();
scene.background = new THREE.Color('#131a19');
scene.fog = new THREE.Fog('#131a19', 9, 22);

const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
const camBase = new THREE.Vector3(0, 2.3, 10.2);
const camLook = new THREE.Vector3(0, 0.85, 0);
camera.position.copy(camBase);

function resize() {
  const w = frame.clientWidth, h = frame.clientHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
window.addEventListener('resize', resize);
resize();

// ---------- 재질 도우미 ----------
const toneMap = (() => {
  const data = new Uint8Array([70, 70, 70, 255, 160, 160, 160, 255, 255, 255, 255, 255]);
  const t = new THREE.DataTexture(data, 3, 1, THREE.RGBAFormat);
  t.minFilter = t.magFilter = THREE.NearestFilter;
  t.needsUpdate = true;
  return t;
})();

const toon = (color, extra = {}) => new THREE.MeshToonMaterial({ color, gradientMap: toneMap, ...extra });
const outlineMat = new THREE.MeshBasicMaterial({ color: '#0d0a09', side: THREE.BackSide });

function withOutline(mesh, k = 0.045) {
  const o = new THREE.Mesh(mesh.geometry, outlineMat);
  o.scale.setScalar(1 + k);
  mesh.add(o);
  return mesh;
}

function canvasTex(w, h, draw) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

// 무작위지만 매번 같은 결과가 나오게
let seed = 7;
const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

function spotTexture(base, spot, count, rMin, rMax) {
  return canvasTex(512, 256, (g, w, h) => {
    g.fillStyle = base; g.fillRect(0, 0, w, h);
    for (let i = 0; i < count; i++) {
      const x = rand() * w, y = 30 + rand() * (h - 60), r = rMin + rand() * (rMax - rMin);
      g.fillStyle = spot;
      g.beginPath(); g.ellipse(x, y, r * 1.3, r, rand() * Math.PI, 0, Math.PI * 2); g.fill();
      if (x < rMax * 2) { g.beginPath(); g.ellipse(x + w, y, r * 1.3, r, 0, 0, Math.PI * 2); g.fill(); }
    }
  });
}

function glowSprite(color) {
  return canvasTex(64, 64, (g) => {
    const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    grd.addColorStop(0, color); grd.addColorStop(0.35, color); grd.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = grd; g.fillRect(0, 0, 64, 64);
  });
}

// ---------- 조명 ----------
scene.add(new THREE.HemisphereLight('#8fb0bd', '#2a1d14', 0.9));
const key = new THREE.DirectionalLight('#ffe2c0', 2.4);
key.position.set(-3, 5, 5);
scene.add(key);
const rim = new THREE.DirectionalLight('#7fb6ff', 2.2);
rim.position.set(3, 3, -4);
scene.add(rim);

// ---------- 배경: 눈 덮인 작은 언덕, 소나무, 별, 눈송이 ----------
const ground = new THREE.Mesh(new THREE.CylinderGeometry(2.6, 3.0, 0.6, 48), toon('#223030'));
ground.position.y = -0.3;
scene.add(ground);
const snowCap = new THREE.Mesh(new THREE.CylinderGeometry(2.55, 2.6, 0.06, 48), toon('#8ea2a2'));
snowCap.position.y = 0.01;
scene.add(snowCap);

const shadowTex = canvasTex(128, 128, (g) => {
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, 'rgba(10,14,14,.55)'); grd.addColorStop(1, 'rgba(10,14,14,0)');
  g.fillStyle = grd; g.fillRect(0, 0, 128, 128);
});
const blob = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }));
blob.rotation.x = -Math.PI / 2;
blob.position.y = 0.05;
scene.add(blob);

function pine(x, z, s) {
  const g = new THREE.Group();
  const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.1, 0.4, 8), toon('#3b2a20'));
  trunk.position.y = 0.2; g.add(trunk);
  [[0.75, 0.9, 0.65], [0.58, 0.75, 1.15], [0.4, 0.6, 1.6]].forEach(([r, hgt, y]) => {
    const c = new THREE.Mesh(new THREE.ConeGeometry(r, hgt, 9), toon('#1f4a3b'));
    c.position.y = y; g.add(c);
    const s2 = new THREE.Mesh(new THREE.ConeGeometry(r * 0.78, hgt * 0.35, 9), toon('#d7e2e2'));
    s2.position.y = y + hgt * 0.33; g.add(s2);
  });
  g.position.set(x, 0, z); g.scale.setScalar(s);
  scene.add(g);
}
pine(-2.1, -2.4, 1.1); pine(2.3, -2.9, 1.3); pine(-3.8, -6, 1.8); pine(4.2, -6.5, 2); pine(0.4, -8.5, 2.4);

const stars = new THREE.Points(
  new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(
    Array.from({ length: 160 }, () => [(rand() - 0.5) * 40, 4 + rand() * 14, -18 - rand() * 6]).flat(), 3)),
  new THREE.PointsMaterial({ color: '#fff3d6', size: 0.09, transparent: true, opacity: 0.8, fog: false })
);
scene.add(stars);

const SNOW = 220;
const snowPos = new Float32Array(SNOW * 3);
for (let i = 0; i < SNOW; i++) {
  snowPos[i * 3] = (rand() - 0.5) * 12; snowPos[i * 3 + 1] = rand() * 8; snowPos[i * 3 + 2] = (rand() - 0.5) * 10 - 1;
}
const snow = new THREE.Points(
  new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(snowPos, 3)),
  new THREE.PointsMaterial({ map: glowSprite('rgba(255,255,255,1)'), size: 0.09, transparent: true, depthWrite: false, opacity: 0.75 })
);
scene.add(snow);

// ---------- 불씨 파티클 ----------
const EMBERS = 160;
const emberPos = new Float32Array(EMBERS * 3).fill(-100);
const emberVel = Array.from({ length: EMBERS }, () => new THREE.Vector3());
const emberLife = new Float32Array(EMBERS);
const embers = new THREE.Points(
  new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(emberPos, 3)),
  new THREE.PointsMaterial({ map: glowSprite('rgba(255,190,90,1)'), size: 0.16, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })
);
scene.add(embers);
let emberCursor = 0;
function spawnEmber(p, v, life = 1.4) {
  const i = emberCursor = (emberCursor + 1) % EMBERS;
  emberPos.set([p.x, p.y, p.z], i * 3);
  emberVel[i].copy(v);
  emberLife[i] = life;
}
function updateEmbers(dt) {
  for (let i = 0; i < EMBERS; i++) {
    if (emberLife[i] <= 0) continue;
    emberLife[i] -= dt;
    emberVel[i].y += 0.6 * dt;
    emberVel[i].multiplyScalar(1 - 0.9 * dt);
    emberPos[i * 3] += emberVel[i].x * dt;
    emberPos[i * 3 + 1] += emberVel[i].y * dt;
    emberPos[i * 3 + 2] += emberVel[i].z * dt;
    if (emberLife[i] <= 0) emberPos[i * 3 + 1] = -100;
  }
  embers.geometry.attributes.position.needsUpdate = true;
}

// ---------- 알 ----------
const EGG_H = 0.78;
const eggProfile = [];
for (let i = 0; i <= 32; i++) {
  const t = i / 32, y = -1 + 2 * t;
  const r = Math.sqrt(Math.max(0, 1 - y * y)) * (1 - 0.16 * y) * 0.72;
  eggProfile.push(new THREE.Vector2(r, y * EGG_H));
}
const eggBaseTex = spotTexture('#6a4637', '#c8622f', 70, 4, 9);

const crackCanvas = document.createElement('canvas');
crackCanvas.width = 1024; crackCanvas.height = 512;
const crackG = crackCanvas.getContext('2d');
const crackTex = new THREE.CanvasTexture(crackCanvas);
crackTex.colorSpace = THREE.SRGBColorSpace;

// 금은 앞쪽(u=0.5)에서 시작해 단계마다 번진다
const crackPaths = [
  [[0.39, 0.60], [0.42, 0.56], [0.40, 0.51], [0.44, 0.47]],
  [[0.42, 0.56], [0.47, 0.58], [0.50, 0.54], [0.54, 0.57], [0.57, 0.52]],
  [[0.40, 0.51], [0.36, 0.49], [0.33, 0.53], [0.29, 0.50], [0.26, 0.54], [0.22, 0.51]],
  [[0.44, 0.47], [0.46, 0.41], [0.50, 0.39]],
  [[0.54, 0.57], [0.56, 0.64], [0.53, 0.69]],
  [[0.33, 0.53], [0.34, 0.60], [0.31, 0.65]]
];
const crackStages = [[], [0], [0, 1, 3], [0, 1, 2, 3, 4, 5]];
function drawCracks(stage) {
  const g = crackG, w = 1024, h = 512;
  g.fillStyle = '#000'; g.fillRect(0, 0, w, h);
  g.lineCap = 'round'; g.lineJoin = 'round';
  crackStages[stage].forEach((idx) => {
    const path = crackPaths[idx];
    [[18, 'rgba(255,120,30,.35)'], [8, '#ff9a3c'], [3, '#fff1b8']].forEach(([lw, col]) => {
      g.strokeStyle = col; g.lineWidth = lw; g.beginPath();
      path.forEach(([u, v], j) => (j ? g.lineTo(u * w, (1 - v) * h) : g.moveTo(u * w, (1 - v) * h)));
      g.stroke();
    });
  });
  crackTex.needsUpdate = true;
}
drawCracks(0);

const eggMat = toon('#ffffff', { map: eggBaseTex, emissive: '#ffffff', emissiveMap: crackTex, emissiveIntensity: 1.6 });
const egg = withOutline(new THREE.Mesh(new THREE.LatheGeometry(eggProfile, 48), eggMat), 0.035);
egg.rotation.y = Math.PI;
const eggPivot = new THREE.Group();
eggPivot.add(egg);
egg.position.y = EGG_H;
scene.add(eggPivot);

const eggLight = new THREE.PointLight('#ff8a2a', 0, 4, 1.6);
eggLight.position.set(0, EGG_H + 0.15, 0.9);
scene.add(eggLight);

// 부화 후 남는 아래 껍질 (테두리를 들쭉날쭉하게)
function shellBottom() {
  const prof = eggProfile.filter((p) => p.y <= 0.05 * EGG_H);
  const geo = new THREE.LatheGeometry(prof, 48);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const y = pos.getY(i);
    if (y > -0.05) {
      const a = Math.atan2(pos.getX(i), pos.getZ(i));
      pos.setY(i, y + (Math.abs(Math.sin(a * 7)) * 0.16 - 0.05));
    }
  }
  geo.computeVertexNormals();
  const m = withOutline(new THREE.Mesh(geo, toon('#ffffff', { map: eggBaseTex, side: THREE.DoubleSide })), 0.03);
  m.position.y = EGG_H * 0.62;
  m.scale.set(1.0, 0.55, 1.0);
  return m;
}
const bottomShell = shellBottom();
bottomShell.visible = false;
scene.add(bottomShell);

const shards = [];
for (let i = 0; i < 5; i++) {
  const geo = new THREE.SphereGeometry(0.52, 12, 8, (i / 5) * Math.PI * 2, (Math.PI * 2) / 5, 0, 0.9);
  const m = withOutline(new THREE.Mesh(geo, toon('#ffffff', { map: eggBaseTex, side: THREE.DoubleSide })), 0.03);
  m.visible = false;
  scene.add(m);
  shards.push({ m, v: new THREE.Vector3(), w: new THREE.Vector3() });
}

// ---------- 이비 ----------
const ibi = new THREE.Group();
const skin = spotTexture('#2f2725', '#e0662a', 34, 5, 10);
const skinMat = toon('#ffffff', { map: skin });
const headSkin = spotTexture('#3a2e2b', '#e0662a', 9, 4, 7);
const headMat = toon('#ffffff', { map: headSkin });
const ibiBody = new THREE.Group();
ibi.add(ibiBody);

const body = withOutline(new THREE.Mesh(new THREE.CapsuleGeometry(0.42, 0.32, 8, 24), skinMat));
body.position.y = 0.62;
ibiBody.add(body);

const belly = new THREE.Mesh(new THREE.SphereGeometry(0.36, 24, 16), toon('#f29a3d'));
belly.scale.set(0.7, 0.85, 0.42);
belly.position.set(0, 0.52, 0.29);
ibiBody.add(belly);

// 조끼와 명찰
const vest = new THREE.Mesh(
  new THREE.CylinderGeometry(0.445, 0.47, 0.32, 32, 1, true, Math.PI * 0.2, Math.PI * 1.6),
  toon('#3c4a45', { side: THREE.DoubleSide })
);
vest.position.y = 0.72;
ibiBody.add(withOutline(vest, 0.02));

const badgeTex = canvasTex(160, 110, (g, w, h) => {
  g.fillStyle = '#efe2c2'; g.fillRect(0, 0, w, h);
  g.strokeStyle = '#8a6e4b'; g.lineWidth = 8; g.strokeRect(4, 4, w - 8, h - 8);
  g.fillStyle = '#2b2321'; g.font = 'bold 54px "Noto Sans KR", sans-serif';
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('E.B.', w / 2, h / 2 + 4);
});
const badge = withOutline(new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.14, 0.02), [
  toon('#efe2c2'), toon('#efe2c2'), toon('#efe2c2'), toon('#efe2c2'), toon('#ffffff', { map: badgeTex }), toon('#efe2c2')
]), 0.06);
badge.position.set(0.33, 0.8, 0.33);
badge.rotation.set(-0.05, 0.78, -0.06);
ibiBody.add(badge);

// 머리
const head = new THREE.Group();
head.position.set(0, 1.22, 0.04);
ibiBody.add(head);
const skull = withOutline(new THREE.Mesh(new THREE.SphereGeometry(0.5, 32, 24), headMat), 0.035);
skull.scale.set(1.18, 0.9, 1.0);
head.add(skull);

const eyes = [];
[-1, 1].forEach((s) => {
  const e = new THREE.Group();
  e.position.set(0.25 * s, 0.1, 0.4);
  const white = withOutline(new THREE.Mesh(new THREE.SphereGeometry(0.135, 24, 16), toon('#fff6e2')), 0.08);
  white.scale.set(0.95, 1.1, 0.7);
  const pupil = new THREE.Mesh(new THREE.SphereGeometry(0.09, 20, 14), new THREE.MeshBasicMaterial({ color: '#120d0b' }));
  pupil.position.set(-0.01 * s, -0.01, 0.07);
  const shine = new THREE.Mesh(new THREE.SphereGeometry(0.03, 10, 8), new THREE.MeshBasicMaterial({ color: '#ffffff' }));
  shine.position.set(-0.035 * s + 0.02, 0.04, 0.15);
  const shine2 = new THREE.Mesh(new THREE.SphereGeometry(0.014, 8, 6), new THREE.MeshBasicMaterial({ color: '#ffffff' }));
  shine2.position.set(0.03, -0.035, 0.15);
  e.add(white, pupil, shine, shine2);
  head.add(e);
  eyes.push(e);

  const cheek = new THREE.Mesh(new THREE.SphereGeometry(0.075, 16, 10), new THREE.MeshBasicMaterial({ color: '#ff8a4c', transparent: true, opacity: 0.75 }));
  cheek.scale.set(1.2, 0.6, 0.3);
  cheek.position.set(0.4 * s, -0.08, 0.33);
  cheek.rotation.y = 0.5 * s;
  head.add(cheek);
});

const mouth = new THREE.Mesh(new THREE.TorusGeometry(0.09, 0.022, 8, 20, Math.PI), new THREE.MeshBasicMaterial({ color: '#120d0b' }));
mouth.position.set(0, -0.11, 0.5);
mouth.rotation.z = Math.PI;
head.add(mouth);

// 팔, 발
const arms = [];
[-1, 1].forEach((s) => {
  const a = withOutline(new THREE.Mesh(new THREE.CapsuleGeometry(0.075, 0.2, 6, 12), skinMat), 0.08);
  a.position.set(0.44 * s, 0.72, 0.16);
  a.rotation.z = 0.75 * s;
  a.rotation.x = -0.4;
  ibiBody.add(a);
  arms.push(a);
  const f = withOutline(new THREE.Mesh(new THREE.SphereGeometry(0.15, 16, 12), skinMat), 0.06);
  f.scale.set(1, 0.55, 1.35);
  f.position.set(0.22 * s, 0.09, 0.18);
  ibi.add(f);
});

// 꼬리: 점점 가늘어지며 뒤로 말려 올라간다
const tail = new THREE.Group();
ibiBody.add(tail);
const tailCurve = new THREE.CatmullRomCurve3([
  new THREE.Vector3(0, 0.32, -0.3), new THREE.Vector3(-0.25, 0.22, -0.65),
  new THREE.Vector3(-0.62, 0.35, -0.7), new THREE.Vector3(-0.82, 0.72, -0.5), new THREE.Vector3(-0.74, 1.05, -0.35)
]);
const TAIL_N = 14;
const tailSegs = [];
for (let i = 0; i < TAIL_N; i++) {
  const t = i / (TAIL_N - 1);
  const m = withOutline(new THREE.Mesh(new THREE.SphereGeometry(0.2 * (1 - t * 0.7), 16, 12), skinMat), 0.06);
  m.position.copy(tailCurve.getPoint(t));
  tail.add(m);
  tailSegs.push({ m, base: m.position.clone(), t });
}

// 꼬리 끝 불꽃
const flame = new THREE.Group();
const tipBase = tailCurve.getPoint(1);
flame.position.copy(tipBase).add(new THREE.Vector3(0, 0.12, 0));
const flameOuter = new THREE.Mesh(new THREE.ConeGeometry(0.13, 0.36, 16), new THREE.MeshBasicMaterial({ color: '#ff5a24' }));
flameOuter.position.y = 0.12;
const flameMid = new THREE.Mesh(new THREE.ConeGeometry(0.09, 0.26, 16), new THREE.MeshBasicMaterial({ color: '#ff9a2e' }));
flameMid.position.y = 0.08;
const flameCore = new THREE.Mesh(new THREE.SphereGeometry(0.07, 12, 10), new THREE.MeshBasicMaterial({ color: '#fff0a8' }));
const flameBall = new THREE.Mesh(new THREE.SphereGeometry(0.13, 16, 12), new THREE.MeshBasicMaterial({ color: '#ff5a24' }));
flameBall.position.y = -0.02;
flame.add(flameBall, flameOuter, flameMid, flameCore);
const flameGlow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowSprite('rgba(255,140,50,1)'), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.8 }));
flameGlow.scale.setScalar(0.9);
flame.add(flameGlow);
ibiBody.add(flame);
const tailLight = new THREE.PointLight('#ff8a2a', 0, 3, 1.8);
tailLight.position.copy(flame.position);
ibiBody.add(tailLight);

ibi.visible = false;
ibi.position.set(0, 0.2, 0);
ibi.rotation.y = 0.18;
scene.add(ibi);

// ---------- 일러스트 이비 (2.5D) ----------
// 기본은 일러스트. ?ibi=3d 로 열면 코드로 만든 3D 이비를 쓴다.
const USE_ART = new URLSearchParams(location.search).get('ibi') !== '3d';
const ART = { src: './assets/ibi-idle.png', height: 2.35, flameU: 0.16, flameV: 0.29 };
const art = new THREE.Group();
const artMat = new THREE.MeshBasicMaterial({ transparent: true, alphaTest: 0.05 });
const artPlane = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), artMat);
art.add(artPlane);
const artFlame = new THREE.Group();
const artGlow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowSprite('rgba(255,140,50,1)'), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.85 }));
artGlow.scale.setScalar(0.75);
const artLight = new THREE.PointLight('#ff8a2a', 0, 3, 1.8);
artFlame.add(artGlow, artLight);
art.add(artFlame);

// 배경색을 지워 캐릭터만 남긴다 (투명 PNG면 그대로 통과)
function loadArt() {
  const img = new Image();
  img.onload = () => {
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, c.width, c.height);
    const px = d.data;
    const at = (x, y) => (y * c.width + x) * 4;
    const corners = [at(1, 1), at(c.width - 2, 1), at(1, c.height - 2), at(c.width - 2, c.height - 2)];
    const key = [0, 1, 2].map((k) => corners.reduce((a, i) => a + px[i + k], 0) / 4);
    if (px[corners[0] + 3] > 200) {
      for (let i = 0; i < px.length; i += 4) {
        const dist = Math.hypot(px[i] - key[0], px[i + 1] - key[1], px[i + 2] - key[2]);
        if (dist < 22) px[i + 3] = 0;
        else if (dist < 40) px[i + 3] = Math.round(255 * (dist - 22) / 18);
      }
      g.putImageData(d, 0, 0);
    }
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.magFilter = THREE.NearestFilter;
    tex.minFilter = THREE.LinearFilter;
    artMat.map = tex;
    artMat.needsUpdate = true;
    const w = ART.height * img.width / img.height;
    artPlane.scale.set(w, ART.height, 1);
    artPlane.position.set(0, ART.height / 2 - 0.3, -0.08);
    artFlame.position.set((ART.flameU - 0.5) * w, ART.height * (1 - ART.flameV) - 0.3, 0.02);
  };
  img.src = ART.src;
}

if (USE_ART) {
  ibi.children.forEach((ch) => { ch.visible = false; });
  ibi.rotation.y = 0;
  ibi.add(art);
  loadArt();
}

// ---------- 가방과 미확인 아이템 ----------
const bag = new THREE.Group();
const sack = withOutline(new THREE.Mesh(new THREE.SphereGeometry(0.34, 24, 18), toon('#7d4c2d')), 0.04);
sack.scale.set(1, 0.92, 0.95);
sack.position.y = 0.32;
const neck = withOutline(new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.17, 0.16, 16), toon('#6a3f25')), 0.05);
neck.position.y = 0.66;
const tie = withOutline(new THREE.Mesh(new THREE.TorusGeometry(0.13, 0.035, 8, 20), toon('#efe2c2')), 0.1);
tie.rotation.x = Math.PI / 2;
tie.position.y = 0.62;
const flap = withOutline(new THREE.Mesh(new THREE.SphereGeometry(0.14, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2), toon('#6a3f25')), 0.05);
flap.position.y = 0.72;
const patch = withOutline(new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.16, 0.03), toon('#c9a172')), 0.08);
patch.position.set(-0.1, 0.3, 0.31);
patch.rotation.set(-0.1, -0.3, 0.15);
const star = new THREE.Mesh(new THREE.SphereGeometry(0.045, 10, 8), new THREE.MeshBasicMaterial({ color: '#ffc04a' }));
star.position.set(0.12, 0.38, 0.3);
bag.add(sack, neck, tie, flap, patch, star);
bag.position.set(0.88, 0, 0.55);
bag.scale.setScalar(0);
scene.add(bag);
const bagGlow = new THREE.PointLight('#ffc04a', 0, 2.5, 1.5);
bagGlow.position.set(0.88, 0.95, 0.95);
scene.add(bagGlow);

const qTex = canvasTex(128, 128, (g) => {
  const grd = g.createRadialGradient(64, 64, 4, 64, 64, 62);
  grd.addColorStop(0, 'rgba(255,240,180,1)'); grd.addColorStop(0.55, 'rgba(255,176,60,.9)'); grd.addColorStop(1, 'rgba(255,120,30,0)');
  g.fillStyle = grd; g.fillRect(0, 0, 128, 128);
  g.fillStyle = '#5a2c10'; g.font = 'bold 64px Jua, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.fillText('?', 64, 68);
});
const items = [0, 1, 2].map((i) => {
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: qTex, transparent: true, depthWrite: false }));
  s.scale.setScalar(0);
  s.position.copy(bag.position).add(new THREE.Vector3(0, 0.7, 0));
  scene.add(s);
  return { s, target: new THREE.Vector3(-0.9 + i * 0.9, 1.95 + (i === 1 ? 0.22 : 0), 0.6), born: -1 };
});

// ---------- 트윈 ----------
const tweens = [];
const ease = {
  out: (t) => 1 - Math.pow(1 - t, 3),
  inOut: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
  back: (t) => { const c = 1.9; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); }
};
function tween(dur, fn, e = ease.out) {
  return new Promise((res) => tweens.push({ t: 0, dur, fn, e, res }));
}
const wait = (s) => tween(s, () => {});

// ---------- UI ----------
const $ = (id) => document.getElementById(id);
const ui = {
  dots: [...document.querySelectorAll('#dots li')], skip: $('skip'), hint: $('hint'),
  dialog: $('dialog'), speaker: $('speaker'), line: $('line'), next: $('next'), more: $('more'),
  paste: $('paste'), copy: $('copy'), copyText: $('copy-text'), inventory: $('inventory'), flash: $('flash')
};

let typing = null;
function say(speaker, text) {
  ui.speaker.textContent = speaker;
  ui.more.classList.remove('on');
  clearInterval(typing);
  return new Promise((res) => {
    let i = 0;
    ui.line.textContent = '';
    typing = setInterval(() => {
      i++;
      ui.line.textContent = text.slice(0, i);
      if (i >= text.length) { clearInterval(typing); typing = null; res(); }
    }, 55 / SPEED);
    ui.finish = () => { clearInterval(typing); typing = null; ui.line.textContent = text; res(); };
  });
}
function setStep(n) { ui.dots.forEach((d, i) => d.classList.toggle('on', i <= n)); }
function button(label) {
  ui.next.textContent = label;
  ui.next.hidden = false;
  return new Promise((res) => { ui.next.onclick = (e) => { e.stopPropagation(); ui.next.hidden = true; res(); }; });
}
function tapDialog() {
  ui.more.classList.add('on');
  return new Promise((res) => { ui.dialog.onclick = () => { ui.dialog.onclick = null; ui.more.classList.remove('on'); res(); }; });
}
ui.dialog.addEventListener('click', () => { if (typing && ui.finish) ui.finish(); });

// ---------- 상태 ----------
let phase = 'egg';
let crack = 0;
let wobble = 0;
let shake = 0;
let flicker = 1;
let talking = 0;
let ibiAlive = false;
let skipped = false;

function shakeCam(a) { shake = Math.max(shake, a); }

async function tapEgg() {
  if (phase !== 'egg') return;
  crack++;
  drawCracks(Math.min(crack, 3));
  wobble = 1;
  shakeCam(0.05 + crack * 0.03);
  for (let i = 0; i < 10 + crack * 8; i++) {
    spawnEmber(new THREE.Vector3((rand() - 0.5) * 0.5, EGG_H + 0.2 + rand() * 0.3, 0.55),
      new THREE.Vector3((rand() - 0.5) * 1.5, 0.6 + rand() * 1.4, 0.4 + rand() * 0.8), 0.9 + rand());
  }
  tween(0.35, (t) => { eggLight.intensity = (crack * 1.4) + 4 * (1 - t); });
  ui.hint.textContent = crack < 3 ? `톡${'.'.repeat(crack)}  (${crack}/3)` : '';
  if (crack >= 3) { phase = 'hatching'; await hatch(); }
}

async function hatch() {
  ui.hint.style.opacity = 0;
  // 터지기 직전의 떨림
  await tween(0.7, (t) => { wobble = 0.6 + t; eggLight.intensity = 4 + t * 10; shakeCam(0.04 * t); });
  ui.flash.style.transition = 'opacity .08s';
  ui.flash.style.opacity = 1;
  shakeCam(0.35);
  egg.visible = false;
  eggLight.intensity = 0;
  bottomShell.visible = true;
  shards.forEach((s, i) => {
    s.m.visible = true;
    s.m.position.set(0, EGG_H * 1.35, 0);
    s.m.rotation.set(0, (i / 5) * Math.PI * 2, 0);
    const a = (i / 5) * Math.PI * 2 + 0.3;
    s.v.set(Math.sin(a) * 1.6, 3.2 + rand() * 1.2, Math.cos(a) * 0.9 - 0.4);
    s.w.set(rand() * 8 - 4, rand() * 8 - 4, rand() * 8 - 4);
  });
  for (let i = 0; i < 70; i++) {
    const a = rand() * Math.PI * 2;
    spawnEmber(new THREE.Vector3(0, EGG_H, 0.2), new THREE.Vector3(Math.cos(a) * (1 + rand() * 2.5), 1 + rand() * 3, Math.sin(a) * 1.5 + 0.6), 1 + rand() * 1.2);
  }
  ibi.visible = true;
  ibiAlive = true;
  ibi.scale.setScalar(0.01);
  await wait(0.08);
  ui.flash.style.transition = 'opacity .9s ease-out';
  ui.flash.style.opacity = 0;
  tween(0.9, (t) => { ibi.scale.setScalar(Math.max(0.01, t)); ibi.position.y = 0.2 + Math.sin(t * Math.PI) * 0.35; }, ease.back);
  tween(1.2, (t) => { tailLight.intensity = 2.5 * t; });
  await wait(1.1);
  phase = 'talk';
  setStep(1);
  ui.dialog.classList.remove('hidden');
  talking = 1;
  await say('이비', '알을 깬 건 너야.\n빈손으로 나온 건 아니고.');
  talking = 0;
  await tapDialog();
  await bagScene();
}

async function bagScene() {
  if (phase === 'bag' || phase === 'inventory') return;
  phase = 'bag';
  setStep(2);
  ui.skip.hidden = true;
  tween(0.6, (t) => { bag.scale.setScalar(t); }, ease.back);
  tween(1.0, (t) => { camLook.y = 0.85 - 0.95 * t; }, ease.inOut);
  talking = 1;
  await say('이비', '네가 해낸 일부터 하나 꺼내 보자.\n가방은 네 AI 대화 기록이야.');
  talking = 0;
  ui.paste.hidden = false;
  ui.copy.onclick = () => { ui.copy.classList.add('done'); ui.copyText.textContent = '주문서 복사됨'; };
  bagGlow.intensity = 1.5;
  await button('가방 열기');
  ui.paste.hidden = true;
  await inventoryScene();
}

async function inventoryScene() {
  phase = 'inventory';
  setStep(3);
  shakeCam(0.08);
  tween(0.4, (t) => { flap.position.y = 0.72 + t * 0.25; flap.rotation.z = -t * 0.9; bagGlow.intensity = 1.5 + t * 4; });
  for (let i = 0; i < 3; i++) {
    await wait(0.28);
    const it = items[i];
    it.born = clock.elapsedTime;
    for (let k = 0; k < 16; k++) {
      spawnEmber(bag.position.clone().add(new THREE.Vector3(0, 0.8, 0)), new THREE.Vector3((rand() - 0.5) * 2, 1 + rand() * 2, (rand() - 0.5)), 0.8 + rand() * 0.6);
    }
    const from = it.s.position.clone();
    tween(0.8, (t) => {
      it.s.position.lerpVectors(from, it.target, t);
      it.s.position.y += Math.sin(t * Math.PI) * 0.8;
      it.s.scale.setScalar(0.62 * t);
    }, ease.out);
  }
  await wait(0.8);
  ui.inventory.hidden = false;
  talking = 1;
  await say('이비', '이게 다 네가 들고 온 거야.\n하나씩 감정하러 가자.');
  talking = 0;
  await button('마을로 가기');
  ui.hint.style.opacity = 1;
  ui.hint.textContent = '다음: 신입 마을 (준비 중)';
}

ui.skip.onclick = async () => {
  if (skipped || phase === 'bag' || phase === 'inventory') return;
  skipped = true;
  if (phase === 'egg') {
    phase = 'hatching';
    egg.visible = false;
    bottomShell.visible = true;
    ibi.visible = true; ibiAlive = true;
    ibi.scale.setScalar(1);
    tailLight.intensity = 2.5;
    ui.hint.style.opacity = 0;
  }
  ui.dialog.classList.remove('hidden');
  await bagScene();
};

const pointer = new THREE.Vector2(), ray = new THREE.Raycaster();
canvas.addEventListener('pointerdown', (e) => {
  if (phase !== 'egg') return;
  const r = canvas.getBoundingClientRect();
  pointer.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(pointer, camera);
  // 알 근처면 어디를 눌러도 인정한다
  if (ray.intersectObject(egg, false).length || Math.abs(pointer.x) < 0.5) tapEgg();
});

// ---------- 시작 ----------
const parallax = new THREE.Vector2();
frame.addEventListener('pointermove', (e) => {
  const r = frame.getBoundingClientRect();
  parallax.set(((e.clientX - r.left) / r.width - 0.5) * 2, ((e.clientY - r.top) / r.height - 0.5) * 2);
});

async function intro() {
  setStep(0);
  ui.dialog.classList.add('hidden');
  ui.hint.textContent = '';
  await tween(2.2, (t) => { camera.position.z = 13 - 2.8 * t; eggLight.intensity = 0.8 * t; }, ease.inOut);
  ui.dialog.classList.remove('hidden');
  await say('???', '신입이 처음이지,\n해본 일이 없는 건 아니잖아.');
  ui.hint.textContent = '알을 톡톡 두드려 보세요';
}

// ---------- 루프 ----------
const clock = new THREE.Clock();
const SPEED = Number(new URLSearchParams(location.search).get('speed')) || 1;
function loop() {
  const raw = Math.min(clock.getDelta(), 0.25) * SPEED;
  const dt = Math.min(raw, 0.1);
  const time = clock.elapsedTime;

  for (let i = tweens.length - 1; i >= 0; i--) {
    const tw = tweens[i];
    tw.t += raw / tw.dur;
    const k = Math.min(tw.t, 1);
    tw.fn(tw.e(k));
    if (k >= 1) { tweens.splice(i, 1); tw.res(); }
  }

  // 알: 숨쉬듯 흔들리고, 두드리면 크게 흔들린다
  if (egg.visible) {
    wobble *= Math.pow(0.04, dt);
    const idle = 0.02 + crack * 0.015;
    eggPivot.rotation.z = Math.sin(time * 2.4) * idle + Math.sin(time * 24) * wobble * 0.14;
    eggPivot.rotation.x = Math.sin(time * 1.7) * idle * 0.5;
    if (crack > 0 && rand() < 0.04 * crack) {
      spawnEmber(new THREE.Vector3((rand() - 0.5) * 0.4, EGG_H + 0.1 + rand() * 0.4, 0.5), new THREE.Vector3((rand() - 0.5) * 0.3, 0.4 + rand() * 0.5, 0.2), 1.6);
    }
  }

  // 껍질 조각
  shards.forEach((s) => {
    if (!s.m.visible) return;
    s.v.y -= 9 * dt;
    s.m.position.addScaledVector(s.v, dt);
    s.m.rotation.x += s.w.x * dt; s.m.rotation.y += s.w.y * dt; s.m.rotation.z += s.w.z * dt;
    const rr = Math.hypot(s.m.position.x, s.m.position.z);
    if (rr > 2.1) { s.m.position.x *= 2.1 / rr; s.m.position.z *= 2.1 / rr; s.v.x *= -0.2; s.v.z *= -0.2; }
    if (s.m.position.y < 0.08) { s.m.position.y = 0.08; s.v.y *= -0.3; s.v.x *= 0.6; s.v.z *= 0.6; s.w.multiplyScalar(0.6); }
  });

  // 이비: 숨쉬기, 눈 깜빡임, 꼬리 흔들기, 말할 때 입 움직임
  if (ibiAlive && USE_ART) {
    const b = Math.sin(time * 2.2);
    const talkBob = talking ? Math.abs(Math.sin(time * 9)) : 0;
    art.scale.set(1 + b * 0.018 + talkBob * 0.015, 1 - b * 0.022 + talkBob * 0.03, 1);
    art.rotation.z = Math.sin(time * 0.9) * 0.025 + (talking ? Math.sin(time * 7) * 0.02 : 0);
    flicker = 0.85 + Math.sin(time * 23) * 0.08 + Math.sin(time * 37) * 0.07;
    artGlow.scale.setScalar(0.75 * flicker);
    artLight.intensity = 2.4 * flicker;
    if (rand() < 0.22) {
      const wp = new THREE.Vector3();
      artFlame.getWorldPosition(wp);
      spawnEmber(wp.add(new THREE.Vector3(0, 0.08, 0.05)), new THREE.Vector3((rand() - 0.5) * 0.3, 0.6 + rand() * 0.5, 0.1), 0.7);
    }
  }
  if (ibiAlive && !USE_ART) {
    const b = Math.sin(time * 2.2);
    ibiBody.scale.set(1 + b * 0.012, 1 - b * 0.018, 1 + b * 0.012);
    head.rotation.z = Math.sin(time * 0.9) * 0.06;
    head.rotation.x = Math.sin(time * 1.3) * 0.03 - 0.04;
    const blink = (time % 3.6) < 0.12 ? 0.12 : 1;
    eyes.forEach((e) => { e.scale.y = blink; });
    mouth.scale.y = talking ? 1 + Math.abs(Math.sin(time * 18)) * 1.4 : 1;
    arms[1].rotation.z = 0.75 + (talking ? Math.sin(time * 6) * 0.25 : 0);
    tailSegs.forEach(({ m, base, t }) => {
      m.position.x = base.x + Math.sin(time * 2 - t * 3) * 0.05 * t;
      m.position.z = base.z + Math.cos(time * 2 - t * 3) * 0.03 * t;
    });
    flicker = 0.85 + Math.sin(time * 23) * 0.08 + Math.sin(time * 37) * 0.07;
    flame.scale.set(1, flicker * 1.1, 1);
    flame.position.x = tipBase.x + Math.sin(time * 2 - 3) * 0.05;
    flameOuter.rotation.z = Math.sin(time * 9) * 0.12;
    tailLight.intensity = Math.max(tailLight.intensity * 0.98, 2.2 * flicker);
    if (rand() < 0.25) {
      const wp = new THREE.Vector3();
      flame.getWorldPosition(wp);
      spawnEmber(wp.add(new THREE.Vector3(0, 0.15, 0)), new THREE.Vector3((rand() - 0.5) * 0.3, 0.6 + rand() * 0.5, (rand() - 0.5) * 0.2), 0.7);
    }
  }

  items.forEach((it, i) => {
    if (it.born < 0 || time - it.born < 0.8) return;
    it.s.position.y = it.target.y + Math.sin(time * 1.8 + i) * 0.07;
  });
  if (phase === 'bag') bagGlow.intensity = 1.2 + Math.sin(time * 3) * 0.6;

  // 눈송이
  for (let i = 0; i < SNOW; i++) {
    snowPos[i * 3 + 1] -= dt * (0.25 + (i % 5) * 0.05);
    snowPos[i * 3] += Math.sin(time + i) * dt * 0.08;
    if (snowPos[i * 3 + 1] < 0) snowPos[i * 3 + 1] = 8;
  }
  snow.geometry.attributes.position.needsUpdate = true;
  updateEmbers(dt);

  // 카메라: 살짝 따라오는 시차와 흔들림
  shake *= Math.pow(0.02, dt);
  const target = new THREE.Vector3(camBase.x + parallax.x * 0.25, camBase.y - parallax.y * 0.12, camera.position.z);
  camera.position.x += (target.x - camera.position.x) * 0.05;
  camera.position.y += (target.y - camera.position.y) * 0.05;
  camera.lookAt(camLook);
  camera.position.x += (rand() - 0.5) * shake;
  camera.position.y += (rand() - 0.5) * shake;

  renderer.render(scene, camera);
  requestAnimationFrame(loop);
}
loop();
document.fonts?.ready.then(intro) ?? intro();
window.__dbg = { tweens, camera, tapEgg, get phase() { return phase; } };
