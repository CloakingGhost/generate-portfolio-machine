import * as THREE from 'three';

// ---------- 기본 설정 ----------
const canvas = document.getElementById('stage');
const frame = document.getElementById('frame');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

const scene = new THREE.Scene();
renderer.setClearColor(0x000000, 0);

const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
const camBase = new THREE.Vector3(0, 2.45, 7.7);
const camLook = new THREE.Vector3(0, 1.46, 0);
camera.position.copy(camBase);

function resize() {
  const w = frame.clientWidth, h = frame.clientHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(frame);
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

// ---------- 눈밭 위의 그림자와 눈송이 ----------
const shadowTex = canvasTex(128, 128, (g) => {
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, 'rgba(33,21,57,.84)'); grd.addColorStop(1, 'rgba(10,14,14,0)');
  g.fillStyle = grd; g.fillRect(0, 0, 128, 128);
});
const blob = new THREE.Mesh(new THREE.PlaneGeometry(2.5, 2.1), new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }));
blob.rotation.x = -Math.PI / 2;
blob.position.y = 0.05;
scene.add(blob);

const SNOW = 155;
const snowPos = new Float32Array(SNOW * 3);
for (let i = 0; i < SNOW; i++) {
  snowPos[i * 3] = (rand() - 0.5) * 12; snowPos[i * 3 + 1] = rand() * 8; snowPos[i * 3 + 2] = (rand() - 0.5) * 10 - 1;
}
const snow = new THREE.Points(
  new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(snowPos, 3)),
  new THREE.PointsMaterial({ map: glowSprite('rgba(255,255,255,1)'), size: 0.037, transparent: true, depthWrite: false, opacity: 0.7 })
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
const eggBaseTex = spotTexture('#3c203d', '#794353', 60, 3, 7);

const eggTex = new THREE.TextureLoader().load('./assets/ember-egg.png');
eggTex.colorSpace = THREE.SRGBColorSpace;
eggTex.magFilter = THREE.NearestFilter;
const egg = new THREE.Mesh(
  new THREE.PlaneGeometry(1.68, 2),
  new THREE.MeshBasicMaterial({ map: eggTex, transparent: true, alphaTest: 0.08, toneMapped: false })
);
const eggPivot = new THREE.Group();
eggPivot.add(egg);
egg.position.y = 1;
scene.add(eggPivot);

const aura = new THREE.Sprite(new THREE.SpriteMaterial({
  map: glowSprite('rgba(255,156,75,.65)'), transparent: true, depthWrite: false, toneMapped: false
}));
aura.position.set(0, 0.76, -0.15);
aura.scale.set(2.7, 2.1, 1);
scene.add(aura);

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
      // 바깥과 연결된 배경만 지워 조끼와 몸의 어두운 무늬를 보존한다.
      const seen = new Uint8Array(c.width * c.height);
      const queue = [];
      function visit(x, y) {
        if (x < 0 || x >= c.width || y < 0 || y >= c.height) return;
        const pixel = y * c.width + x;
        if (seen[pixel]) return;
        seen[pixel] = 1;
        const i = pixel * 4;
        if (Math.hypot(px[i] - key[0], px[i + 1] - key[1], px[i + 2] - key[2]) > 25) return;
        px[i + 3] = 0;
        queue.push(pixel);
      }
      for (let x = 0; x < c.width; x++) { visit(x, 0); visit(x, c.height - 1); }
      for (let y = 0; y < c.height; y++) { visit(0, y); visit(c.width - 1, y); }
      while (queue.length) {
        const pixel = queue.pop(), x = pixel % c.width, y = Math.floor(pixel / c.width);
        visit(x - 1, y); visit(x + 1, y); visit(x, y - 1); visit(x, y + 1);
      }
      g.putImageData(d, 0, 0);
    }
    document.documentElement.style.setProperty('--ibi-portrait', `url("${c.toDataURL()}")`);
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.magFilter = THREE.NearestFilter;
    tex.minFilter = THREE.LinearFilter;
    artMat.map = tex;
    artMat.needsUpdate = true;
    const w = ART.height * img.width / img.height;
    artPlane.scale.set(w, ART.height, 1);
    artPlane.position.set(0, ART.height / 2 - 0.58, -0.08);
    artFlame.position.set((ART.flameU - 0.5) * w, ART.height * (1 - ART.flameV) - 0.58, 0.02);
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
// 가방은 캔버스 시안의 24px 실루엣을 쓴다. 입구는 열 때 따로 움직인다.
const bagTex = canvasTex(24, 24, (g) => {
  const rect = (x, y, w, h, color) => { g.fillStyle = color; g.fillRect(x, y, w, h); };
  rect(9, 5, 6, 4, '#372333');
  rect(6, 8, 12, 2, '#372333');
  rect(4, 10, 16, 2, '#372333');
  rect(2, 12, 20, 9, '#372333');
  rect(4, 21, 16, 2, '#372333');
  rect(6, 22, 12, 2, '#372333');
  rect(6, 10, 12, 11, '#b67749');
  rect(4, 12, 4, 8, '#d79a64');
  rect(14, 12, 6, 9, '#955839');
  rect(6, 20, 11, 2, '#85503b');
  rect(9, 7, 6, 2, '#ffcf8c');
  rect(10, 9, 4, 2, '#75453c');
  rect(7, 14, 2, 4, '#edaf73');
  rect(12, 13, 2, 6, '#efb66e');
  rect(10, 15, 6, 2, '#efb66e');
});
function pixelSprite(texture) {
  texture.magFilter = THREE.NearestFilter;
  return new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false, toneMapped: false }));
}
const sack = pixelSprite(bagTex);
sack.center.set(0.5, 0);
sack.scale.setScalar(0.96);
const flapTex = canvasTex(8, 5, (g) => {
  g.fillStyle = '#432e39'; g.fillRect(0, 0, 8, 3); g.fillRect(1, 3, 6, 2);
  g.fillStyle = '#b77d50'; g.fillRect(1, 1, 6, 2);
});
const flap = pixelSprite(flapTex);
flap.scale.set(0.34, 0.21, 1);
flap.position.set(0, 0.78, 0.02);
bag.add(sack, flap);
bag.position.set(0.88, 0, 0.55);
bag.scale.setScalar(0);
scene.add(bag);
const bagGlow = new THREE.PointLight('#ffc04a', 0, 2.5, 1.5);
bagGlow.position.set(0.88, 0.95, 0.95);
scene.add(bagGlow);

const qTex = canvasTex(24, 28, (g) => {
  g.fillStyle = '#32283b'; g.fillRect(3, 1, 18, 26); g.fillRect(1, 3, 22, 22);
  g.fillStyle = '#efbc80'; g.fillRect(4, 3, 16, 22); g.fillRect(3, 4, 18, 20);
  g.fillStyle = '#423746'; g.fillRect(5, 5, 14, 18);
  g.fillStyle = '#ffc482';
  g.fillRect(9, 8, 6, 2); g.fillRect(8, 10, 2, 2); g.fillRect(14, 10, 2, 4);
  g.fillRect(12, 13, 3, 2); g.fillRect(11, 15, 2, 2); g.fillRect(11, 19, 2, 2);
});
const items = [0, 1, 2].map((i) => {
  const s = pixelSprite(qTex);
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
  dots: [...document.querySelectorAll('#dots li')], skip: $('skip'), meter: $('touch-meter'),
  dialog: $('dialog'), speaker: $('speaker'), line: $('line'), tap: $('tap'), next: $('next'),
  paste: $('paste'), copy: $('copy'), inventory: $('inventory'), flash: $('flash'),
  title: $('title'), portrait: $('portrait'), page: $('page-number'), actions: $('actions')
};
const chapters = [
  ['눈 속의 작은 불씨', '알 속의 목소리', '신입이 처음이지,\n해본 일이 없는 건 아니잖아.', '눈밭 위의 알'],
  ['이비와의 첫 만남', '이비', '알을 깬 건 너야.\n빈손으로 나온 건 아니고.', '알에서 깨어난 이비'],
  ['경험 가방 열기', '이비', '네가 해낸 일부터 하나 꺼내 보자.\n가방은 네 AI 대화 기록이야.', '눈밭 위의 이비와 경험 가방'],
  ['나의 첫 인벤토리', '이비', '이게 다 네가 들고 온 거야.\n하나씩 감정하러 가자.', '가방에서 꺼낸 세 개의 아이템']
];
function setStep(n) {
  const [title, speaker, line, sceneLabel] = chapters[n];
  ui.title.textContent = title;
  ui.speaker.textContent = speaker;
  ui.line.textContent = line;
  canvas.setAttribute('aria-label', sceneLabel);
  frame.dataset.step = n;
  ui.page.textContent = String(n + 1).padStart(2, '0');
  ui.portrait.classList.toggle('known', n > 0);
  ui.dots.forEach((item, i) => {
    if (i === n) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
    item.classList.toggle('done', i < n);
  });
  ui.meter.hidden = ui.tap.hidden = n !== 0;
  ui.skip.hidden = n > 1;
}
function showAction(label, action) {
  ui.next.textContent = label;
  ui.next.hidden = false;
  ui.next.onclick = action;
}
const orderText = '이 대화에서 내가 실제로 해결한 일을 찾아 포트폴리오용으로 정리해 줘. 한 경험마다 문제, 내가 한 행동, 선택한 이유, 확인한 결과, 배운 점을 써 줘. 내 발화에서 근거를 찾아 주고, 기록에 없는 내용은 추측하지 마. 실명이나 비밀값은 제외해 줘.';
ui.copy.addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(orderText);
    ui.copy.textContent = '복사했어요 ✓';
  } catch {
    window.prompt('아래 주문서를 복사하세요.', orderText);
  }
});

// ---------- 상태 ----------
let phase = 'egg';
let crack = 0;
let wobble = 0;
let shake = 0;
let flicker = 1;
let talking = 0;
let ibiAlive = false;


function shakeCam(a) { shake = Math.max(shake, a); }

async function tapEgg() {
  if (phase !== 'egg') return;
  crack++;
  ui.meter.children[crack - 1].classList.add('lit');
  ui.meter.setAttribute('aria-label', `알 두드리기 ${crack} / 3`);
  ui.tap.setAttribute('aria-label', `알 두드리기, ${crack} / 3회 완료`);
  wobble = 1;
  shakeCam(0.05 + crack * 0.03);
  for (let i = 0; i < 10 + crack * 8; i++) {
    spawnEmber(new THREE.Vector3((rand() - 0.5) * 0.5, EGG_H + 0.2 + rand() * 0.3, 0.55),
      new THREE.Vector3((rand() - 0.5) * 1.5, 0.6 + rand() * 1.4, 0.4 + rand() * 0.8), 0.9 + rand());
  }
  if (crack >= 3) { phase = 'hatching'; await hatch(); }
}

async function hatch() {
  ui.tap.disabled = true;
  ui.skip.hidden = true;
  // 터지기 직전의 떨림
  await tween(0.7, (t) => { wobble = 0.6 + t; aura.material.opacity = 0.45 + 0.55 * t; shakeCam(0.04 * t); });
  ui.flash.style.transition = 'opacity .08s';
  ui.flash.style.opacity = 1;
  shakeCam(0.35);
  egg.visible = false;
  aura.visible = false;
  ui.meter.hidden = true;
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
  talking = 1;
  showAction('대화 계속하기', bagScene);
  ui.next.focus({ preventScroll: true });
}

function bagScene() {
  if (phase === 'bag' || phase === 'inventory') return;
  phase = 'bag';
  egg.visible = aura.visible = false;
  bottomShell.visible = false;
  shards.forEach(({ m }) => { m.visible = false; });
  ibi.visible = ibiAlive = true;
  ibi.scale.setScalar(1);
  tailLight.intensity = 2.5;
  setStep(2);
  tween(0.6, (t) => { bag.scale.setScalar(t); }, ease.back);
  talking = 0;
  ui.paste.hidden = false;
  ui.paste.append(ui.actions);
  bagGlow.intensity = 1.5;
  showAction('가방 열기', inventoryScene);
  ui.copy.focus({ preventScroll: true });
}

async function inventoryScene() {
  if (phase !== 'bag') return;
  phase = 'inventory';
  setStep(3);
  ui.next.hidden = ui.paste.hidden = true;
  ui.dialog.append(ui.actions);
  shakeCam(0.08);
  tween(0.4, (t) => { flap.position.y = 0.78 + t * 0.14; flap.material.rotation = -t * 0.65; bagGlow.intensity = 1.5 + t * 4; });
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
      it.s.scale.set(0.51 * t, 0.6 * t, 1);
    }, ease.out);
  }
  await wait(0.8);
  ui.inventory.hidden = false;
  showAction('마을로 가기', () => {
    ui.line.textContent = '신입 마을은 아직 준비 중이야. 다음 모험에서 만나!';
    showAction('처음부터 보기', () => location.reload());
  });
  ui.next.focus({ preventScroll: true });
}

ui.skip.addEventListener('click', bagScene);
ui.tap.addEventListener('click', tapEgg);
ui.dialog.addEventListener('click', (event) => {
  if (phase === 'talk' && !event.target.closest('button')) bagScene();
});

const pointer = new THREE.Vector2(), ray = new THREE.Raycaster();
canvas.addEventListener('pointerdown', (e) => {
  if (phase !== 'egg') return;
  const r = canvas.getBoundingClientRect();
  pointer.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(pointer, camera);
  if (ray.intersectObject(egg, false).length) tapEgg();
});

// ---------- 시작 ----------
const parallax = new THREE.Vector2();
frame.addEventListener('pointermove', (e) => {
  const r = frame.getBoundingClientRect();
  parallax.set(((e.clientX - r.left) / r.width - 0.5) * 2, ((e.clientY - r.top) / r.height - 0.5) * 2);
});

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
    aura.material.opacity = 0.34 + 0.09 * Math.sin(time * 2.2) + crack * 0.09;
    wobble *= Math.pow(0.04, dt);
    const idle = 0.02 + crack * 0.015;
    eggPivot.rotation.z = Math.sin(time * 2.4) * idle + Math.sin(time * 24) * wobble * 0.14;
    eggPivot.rotation.x = Math.sin(time * 1.7) * idle * 0.5;
    if (rand() < 0.035 + 0.035 * crack) {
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
setStep(0);
window.__dbg = { tweens, camera, tapEgg, get phase() { return phase; } };
