# 디자인 자료

해커톤 프로토타입(아이디어 2 개정안: 경험 뽑아내기·정리하기)의 디자인 작업물입니다.

## 폴더

| 경로 | 내용 |
| --- | --- |
| `../web/opening/` | **실제로 플레이되는 오프닝** (Three.js). 알 두드리기 → 부화 → 가방 열기 → 인벤토리 |
| `canvas/` | Claude 디자인 캔버스 원본 (`.dc.html`). 화면 시안 |
| `assets/` | 이비 이미지를 잘라 둔 것 (기본, 불 뿜기 / 테두리 포함, 스프라이트용) |
| `reference/` | 원본 이비 이미지, 오프닝 기획 대화 캡처 |

## 오프닝 실행

설치할 것은 없습니다. Python만 있으면 됩니다. Three.js와 폰트는 인터넷에서 불러옵니다.

    python3 -m http.server 5173 --directory web/opening

브라우저에서 http://localhost:5173 을 엽니다. 개발자 도구에서 모바일 화면 크기로 보면 됩니다.

- `?speed=8` 연출을 빠르게 돌려 확인할 때
- `?ibi=3d` 일러스트 대신 코드로 만든 3D 이비로 볼 때

캐릭터 이미지는 `web/opening/assets/ibi-idle.png` 입니다. 투명 배경 PNG로 바꿔 넣으면 그대로 쓰입니다. 배경이 단색이면 코드가 그 색을 지웁니다. 꼬리 불꽃 위치는 `main.js`의 `ART.flameU`, `ART.flameV`(이미지 안의 비율 좌표)로 맞춥니다.

## 캔버스 시안 (`canvas/`)

Claude 디자인 캔버스 형식이라 브라우저에서 파일을 바로 열면 보이지 않습니다(`support.js` 런타임이 필요). 원본 캔버스는 claude.ai 아티팩트에 있고, 여기 파일은 화면 구성과 문구, 색을 참고하는 용도입니다.

- 크리스마스 에디션: `Main`(S1 시작) → `Paste`(S2 붙여넣기) → `Board`(S3 카드 보드) → `Interview`(S4 인터뷰) → `Detail`(S5 카드 상세) → `Gift`(S6 선물 포장), `Sheet`/`Iby`(루돌프 이비 캐릭터)
- 게임 버전: `GameOpening*`(오프닝 4장면), `GameVillage`(마을), `GameTalk`(NPC 대화), `GameQuest`(퀘스트), `GameForge`(카드 완성), `GameNpc`/`GameIby`(스프라이트)

## 아직 정할 것

- 게임 화면(마을, 대화, 완료)의 LV·불씨 점수는 오프닝 방향("점수가 아니라 찾아낸 근거")과 맞지 않아 바꿔야 합니다.
- 이비 포즈 이미지(기본, 말하기, 놀람, 불 뿜기)를 투명 배경 1024px 이상으로 받아야 합니다.
- 프론트엔드 프레임워크는 미정입니다(제안: Vite + React, 게임 장면은 Three.js 또는 Phaser, 백엔드는 기존 Python을 FastAPI로).
