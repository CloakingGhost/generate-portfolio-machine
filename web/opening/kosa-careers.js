const bulletin = 'https://www.sw.or.kr/site/sw/ex/board/View.do?bcIdx=65926&cbIdx=292';
const march = 'https://www.sw.or.kr/site/sw/ex/board/View.do?bcIdx=65206&cbIdx=379';
const catalog = 'https://boottent.com/partners/kosa';
export const careers = [
  {art:0, name:'이비 조련사', job:'AI 에이전트 개발자', gear:'도구 주머니', lesson:'도구를 쓴 뒤 결과 확인하기', question:'에이전트가 엉뚱한 답을 했을 때 무엇부터 확인했어?', courses:[
    ['NIPA–NVIDIA GPU 가속 기반 AI Agent 엔지니어','https://boottent.com/camps/ksta-nvidiaai_20260527174249535'],
    ['Spring AI 기반 멀티 AI에이전트 서비스 개발자',bulletin]]},
  {art:1, name:'서비스 제작자', job:'AI 응용 개발자', gear:'휴대 단말기', lesson:'쓰는 사람의 불편을 먼저 묻기', question:'누군가의 불편을 덜어 주려고 만든 AI 기능이 있어?', courses:[
    ['비스텔리전스 생성형 AI·프롬프트 활용 AI 응용개발자',march],
    ['GenAI 기반 풀스택 인공지능 서비스 개발 전문가','https://www.sw.or.kr/site/sw/ex/board/View.do?bcIdx=66465&cbIdx=292'],
    ['아이티센 AIE 부트캠프',march],['NIPA–Google Study Jam PBL 기반 프로젝트',catalog]]},
  {art:4, name:'웹 건축가', job:'풀스택 개발자', gear:'설계 수첩', lesson:'화면에서 보낸 요청이 서버에 도착하는 과정 살펴보기', question:'화면과 서버를 연결하며 직접 해결한 문제는 뭐였어?', courses:[
    ['현대퓨처넷 MSA 기반 Full Stack 개발 전문가',march],
    ['오티아이·엑사아이엔티 MSA 기반 Full Stack 개발 전문가','https://www.hknu.ac.kr/bbs/kor/597/96792/artclView.do']]},
  {art:2, name:'서버 장인', job:'백엔드 개발자', gear:'연산 모듈', lesson:'요청이 멈춘 곳 찾기', question:'서버에서 응답이 오지 않았을 때 어디를 살펴봤어?', courses:[
    ['Gen AI 기반 BackEnd 개발자 양성과정','https://boottent.com/camps/kosa-backend_20260821133402265'],['JAVA 개발자',bulletin]]},
  {art:5, name:'구름지기', job:'인프라 엔지니어', gear:'서버 점검기', lesson:'배포 후 상태 확인하기', question:'배포한 서비스가 계속 작동하는지 어떻게 확인했어?', courses:[
    ['클라우드 인프라 엔지니어',bulletin],['2027 메타넷그룹 AI 인프라플랫폼 엔지니어','https://www.sw.or.kr/site/sw/edu/selectEduView.do?eduNo=2380']]},
  {art:3, name:'로봇 조율사', job:'로봇 SW 개발자', gear:'로봇 조종기', lesson:'모의 환경에서 움직임 시험하기', question:'로봇의 움직임을 시험하며 어떤 설정을 바꿔 봤어?', courses:[
    ['Physical AI 로봇 시뮬레이션 실무','https://boottent.com/camps/kosa-robotsim_20261028093001148'],
    ['Physical AI 로봇 액션 모델링','https://boottent.com/camps/seoulict-physicalai_20260904092528968'],['NIPA–Intel AI for Current Workforce PBL 기반 프로젝트',catalog]]}
];
