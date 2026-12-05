# 디자인 자료

해커톤 프로토타입(아이디어 2 개정안: 경험 뽑아내기·정리하기)의 디자인 작업물입니다.

## 폴더

| 경로 | 내용 |
| --- | --- |
| `../web/opening/` | **실제로 플레이되는 오프닝** (Three.js). 트레이너 선택 → 알 두드리기 → 신이비와 코치에게 첫 훈련 → 경험 가방 |
| `canvas/` | Claude 디자인 캔버스 원본 (`.dc.html`). 화면 시안 |
| `assets/` | 이비 이미지를 잘라 둔 것 (기본, 불 뿜기 / 테두리 포함, 스프라이트용) |
| `reference/` | 원본 이비 이미지, 오프닝 기획 대화 캡처 |

## 오프닝 실행

저장소 루트에서 정적 서버를 실행합니다. 현재 오프닝은 Three.js와 글꼴, 그림을 모두 로컬 파일에서 읽습니다.

    python village_server.py

브라우저에서 [훈련소 오프닝](http://localhost:5173/)을 엽니다. [390 × 844 세로 맵 시안](reference/training-yard-mobile.png)을 기준으로 화면을 맞췄습니다. 검은 타이틀 화면 다음에 희망 직무에 맞춰 트레이너를 고릅니다. 이어지는 부화 장면은 통나무 안쪽의 단독 클로즈업입니다. 알이나 하단 버튼을 세 번 누르면 금이 자라고 그 모양대로 윗껍질이 들립니다. 이비와 두 줄의 대화를 나눈 후 ‘첫 훈련 가기’를 누르면 훈련소 맵이 열리고 선택한 트레이너 뒤를 신이비가 따라갑니다. 첫 답변과 붙여넣은 경험 카드는 현재 페이지를 열어 둔 동안 가방에 보관합니다.

- `?speed=8`로 동작을 빠르게 확인할 수 있습니다.
- 이전 겨울 장면은 [겨울 오프닝](http://localhost:5173/winter.html)으로 열 수 있습니다. 기존 `?ibi=3d` 링크도 겨울 장면의 3D 이비를 엽니다.

훈련소의 [배경](../web/opening/assets/training-yard.webp)에는 빈 통나무가 있습니다. 원본의 알 자리는 통나무를 비운 ImageGen 타일로 메웠습니다. [캐릭터 시트](../web/opening/assets/hatchling.png)는 원화에서 추출한 윗껍질, 얼굴, 아랫껍질을 왼쪽부터 담았습니다. [훈련소 장면 코드](../web/opening/training-yard.js)에서 세 조각의 위치와 회전을 제어합니다.

### 이전 겨울 오프닝 아트

[실제 플레이 화면](reference/opening-preview.jpg)에서 장면과 대화창 배치를 볼 수 있습니다. [눈 덮인 숲](../web/opening/assets/winter-clearing.jpg)과 [불씨 알](../web/opening/assets/ember-egg.png)은 내장 ImageGen으로 만들었습니다.

<details>
<summary>그림 생성에 사용한 프롬프트</summary>

**겨울 숲**

> Wide landscape background plate for a cozy 1990s Korean fantasy pixel RPG, pristine finely crafted 16-bit pixel art with visible immaculate square pixel clusters, cinematic widescreen composition. Moonlit snow-covered pine forest clearing, deep midnight ink blue sky with a few starry glints, layered indigo distant mountains lit in dusty lavender, tiny distant timber cottage with a single amber-lit window off to the right, snow-laden pine branches and charcoal bark frame both edges. Foreground at lower center is an EMPTY wide smooth patch of powdery blue snow with a subtle sprinkling of ochre light; a large interactive fire egg sprite will be added in code separately. Peaceful and intimate, as if discovering something just before dawn. Fine atmospheric snow and crisp woodcut-like silhouettes. Keep the middle open and walkable. Avoid bright center of sky, no people, no creatures, no eggs, no pedestals, no props in center, no writing, no UI, no border. Landscape format wide 16:9.

**불씨 알**

> Single item sprite for a beautiful hand-pixelled 1990s 16-bit fantasy RPG: one intact obsidian fire-salamander EGG, vertical ovoid tapered toward top plump rounded lower half. Silhouette is unmistakeably an egg. Near-black plum and dark oxblood shell, textured clumps of burgundy pentagonal scale plates and copper flecks, subtly lit with cold violet moonlight from above left. One hero feature: a big bold jagged zig-zag seam across shell middle, burning from within with yellow-white core and vermilion ember rim. Small narrow secondary ember veins branching off from seam. Clean pixel art, exquisitely hand placed chunky square pixel clusters, restricted palette, as if native resolution 64 x 76 pixels scaled up using nearest neighbor, no antialias, no smooth gradients. Side view facing camera, center full egg with minimal padding, floating isolated on fully transparent alpha background. No ground, no shadow, no nest, no external glow, no ornaments, no writing, no UI.

</details>

## 캔버스 시안 (`canvas/`)

Claude 디자인 캔버스 형식이라 브라우저에서 파일을 바로 열면 보이지 않습니다(`support.js` 런타임이 필요). 원본 캔버스는 claude.ai 아티팩트에 있고, 여기 파일은 화면 구성과 문구, 색을 참고하는 용도입니다.

- 크리스마스 에디션: `Main`(S1 시작) → `Paste`(S2 붙여넣기) → `Board`(S3 카드 보드) → `Interview`(S4 인터뷰) → `Detail`(S5 카드 상세) → `Gift`(S6 선물 포장), `Sheet`/`Iby`(루돌프 이비 캐릭터)
- 게임 버전: `GameOpening*`(오프닝 4장면), `GameVillage`(마을), `GameTalk`(NPC 대화), `GameQuest`(퀘스트), `GameForge`(카드 완성), `GameNpc`/`GameIby`(스프라이트)

## 아직 정할 것

- 게임 화면(마을, 대화, 완료)의 LV·불씨 점수는 오프닝 방향("점수가 아니라 찾아낸 근거")과 맞지 않아 바꿔야 합니다.
- 이비 포즈 이미지(기본, 말하기, 놀람, 불 뿜기)를 투명 배경 1024px 이상으로 받아야 합니다.
- 프론트엔드 프레임워크는 미정입니다(제안: Vite + React, 게임 장면은 Three.js 또는 Phaser, 백엔드는 기존 Python을 FastAPI로).
