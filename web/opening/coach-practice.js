import { coaches } from './village-coaches.js';

// Each question has two ways to probe an answer. The player chooses which part
// to rehearse next, and can revise the first answer after the follow-up.
const rounds = {
  record: [
    ['프로젝트에서 처음 예상과 다른 문제를 발견한 장면을 들려줄래요?', '불편을 발견한 단서', '누구의 어떤 행동을 보고 문제라고 생각했나요?', '우선순위를 정한 이유', '해결할 일이 여럿이었을 텐데, 왜 이 문제를 먼저 골랐나요?'],
    ['사용자의 요청을 듣고 처음 생각했던 기능을 바꾼 적이 있나요?', '요청의 배경', '사용자가 하려던 일은 무엇이었나요?', '달라진 결정', '요청을 듣고 실제로 어떤 기능을 줄이거나 더했나요?']
  ],
  workshop: [
    ['작업대에 딱 하나 올려 봅시다. 직접 고친 문제를 처음부터 설명해 줄래요?', '원인을 좁힌 과정', '처음 의심한 원인과 실제 원인을 어떻게 구분했나요?', '기술 선택의 이유', '고려했던 다른 방법 하나와 최종 선택의 이유를 들려주세요.'],
    ['구현 방법 두 가지를 놓고 고민했던 순간이 있었나요?', '선택의 제약', '당시 시간이나 환경에서 꼭 지켜야 한 조건은 뭐였나요?', '검증 방법', '선택한 방법이 그 조건을 만족하는지 어떻게 확인했나요?']
  ],
  field: [
    ['개선한 뒤에 “달라졌다”고 말할 수 있었던 근거가 있나요?', '비교 기준', '바꾸기 전과 후를 비교할 때 어떤 조건을 같게 두었나요?', '관찰한 변화', '숫자든 직접 본 장면이든, 확인할 수 있었던 변화 하나를 들려주세요.'],
    ['프로젝트가 끝날 때 결과를 누구와 어떻게 확인했나요?', '기억나는 근거', '그때 다시 열어 본 기록이나 테스트는 무엇이었나요?', '확인의 한계', '그 확인만으로는 아직 알 수 없었던 부분이 있었나요?']
  ],
  link: [
    ['팀원과 생각이 달랐던 날을 떠올려 봐요. 그때 어떻게 이야기를 시작했나요?', '상대의 관점', '상대는 무엇을 가장 걱정했고, 그걸 어떻게 알게 됐나요?', '내가 건넨 말', '대화의 방향을 바꾼 내 말이나 행동 하나를 들려주세요.'],
    ['혼자 해결하기 어려운 일을 만났을 때 누구에게 어떻게 도움을 구했나요?', '도움을 구한 방식', '상대가 상황을 이해하도록 어떤 정보를 먼저 건넸나요?', '함께 확인한 결과', '협력한 뒤 두 사람이 같은 결과를 이해했는지 어떻게 확인했나요?']
  ]
};
const rehearsalNotes = {
  record:['문제를 겪은 사람과 처음 관찰한 장면을 짚었나요?', '듣는 사람이 그 상황을 떠올릴 수 있게 첫 문장에 누가, 언제, 무엇을 했는지 담아 봐요.'],
  workshop:['내가 선택한 방법과 그 이유가 이어지나요?', '“이 방법을 골랐어요” 뒤에 당시 제약이나 확인한 단서를 한 가지 붙여 봐요.'],
  field:['내가 무엇을 보고 변화를 확인했는지 들리나요?', '수치가 없어도 괜찮아요. 바꾸기 전과 후에 같은 조건에서 본 차이를 이어서 말해 봐요.'],
  link:['팀이 한 일 속에서 내가 건넨 말이나 행동이 들리나요?', '“같이 논의했어요” 다음에 내가 건넨 제안과 상대의 반응을 한 문장씩 이어 봐요.']
};

function element(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  if (className) result.className = className;
  return result;
}

function button(label, action, primary = false) {
  const control = element('button',label,primary ? 'primary' : 'practice-action');
  control.type = 'button';
  control.onclick = action;
  return control;
}

export function createCoachPractice({note, openWorkshop, openBoard, openCard}) {
  const panel = element('section');
  panel.id = 'coach-practice';
  panel.setAttribute('aria-label','면접 연습');
  const arrival = element('div',undefined,'practice-arrival');
  const message = element('p');
  message.setAttribute('role','status');
  arrival.append(message);
  const content = element('div',undefined,'practice-content');
  panel.append(arrival,content);
  document.getElementById('experience-meeting').after(panel);
  let art, key, state, draft;

  function save() { sessionStorage.setItem(key,JSON.stringify(draft)); }
  function draw(focus = false) {
    content.replaceChildren();
    const [question,left,leftPrompt,right,rightPrompt] = rounds[art][draft.round];
    const follow = draft.lens === 'left' ? leftPrompt : rightPrompt;
    const reviewing = draft.step === 'review', refining = draft.step === 'follow', done = draft.step === 'done';
    const title = element('h3',done ? '두 답변을 이어서 말해 봐요' : reviewing ? '어느 부분을 더 들려줄까요?' : refining ? follow : question);
    title.tabIndex = -1;
    const label = element('small',state.job?.position ? state.job.position+' · 면접 연습' : '면접 연습');
    content.append(label,title);
    if (reviewing || done) {
      const original = element('blockquote',draft.answer);
      content.append(element('h4','내 첫 답변'),original);
    }
    if (done) {
      const check = element('details',undefined,'practice-check');
      check.append(element('summary',coaches[art].name+'의 답변 점검'),element('h4',rehearsalNotes[art][0]),
        element('p',rehearsalNotes[art][1]));
      check.open = true;
      content.append(element('h4',follow),element('blockquote',draft.detail),check,
        button('다른 질문 연습하기',() => {
          draft = {round:(draft.round+1)%rounds[art].length,step:'answer',answer:'',detail:''};
          advance();
        },true),
        button('이 답변 다시 다듬기',()=>{draft.step='answer';advance();}));
    } else if (reviewing) {
      content.append(element('p',coaches[art].name+'와 이어서 연습할 질문을 골라 봐.'),
        button(left,()=>pick('left')),button(right,()=>pick('right')),
        button('첫 답변 다시 쓰기',()=>{draft.step='answer';advance();}));
    } else {
      const form = element('form'), field = element('label', refining ? '꼬리질문에 대한 내 답변' : '내 연습 답변');
      const area = element('textarea');
      area.rows = 3; area.maxLength = 4000; area.required = true;
      area.value = refining ? draft.detail : draft.answer;
      area.placeholder = refining ? '그때의 행동이나 근거를 짧게 들려줘.' : '면접에서 말하듯 기억나는 장면을 적어 봐.';
      const submit = element('button',refining ? '연습 답변 되짚기' : '꼬리질문으로 연습하기','primary');
      submit.type = 'submit'; submit.disabled = !area.value.trim();
      area.oninput = () => {
        draft[refining ? 'detail' : 'answer'] = area.value;
        if (refining) (draft.details ||= {})[draft.lens] = area.value;
        save(); submit.disabled = !area.value.trim();
      };
      form.onsubmit = e => {
        e.preventDefault();
        if (!area.value.trim()) return;
        draft.step = refining ? 'done' : 'review'; advance();
      };
      field.append(area); form.append(field,submit); content.append(form);
      if (refining) content.append(button('다른 꼬리질문 고르기',()=>{draft.step='review';advance();}));
    }
    if (state.question?.coach === art) content.append(button('하던 경험 카드 대화 이어가기',()=>openCard(art)));
    if (focus) title.focus();
  }
  function advance() { save(); draw(true); }
  function pick(lens) {
    if (draft.lens !== lens) draft.detail=draft.details?.[lens] || '';
    draft.lens=lens; draft.step='follow'; advance();
  }
  function notify(phase, next) {
    state=next;
    arrival.querySelector('button')?.remove();
    arrival.hidden = true; message.textContent='';
    if (phase === 'error') {
      message.textContent='신이비가 카드 만들기를 다시 시도하고 싶대.';
      arrival.append(button('게시판으로',openBoard));
    } else if (phase === 'ready') {
      if (next.cards?.length) {
        message.textContent='신이비가 기록 공방에 카드를 가져왔어!';
        arrival.append(button('공방 위치 보기',openWorkshop));
      } else {
        message.textContent='신이비가 기록을 다 읽었어. 다른 경험을 더 찾아볼까?';
        arrival.append(button('게시판으로',openBoard));
      }
    } else return;
    arrival.hidden=false;
  }
  function open(coachArt,current,phase) {
    art=coachArt; state=current;
    key='ibi-practice:'+current.posting_id+':'+art;
    try { draft=JSON.parse(sessionStorage.getItem(key)); } catch { draft=null; }
    if (!rounds[art][draft?.round] || !['answer','review','follow','done'].includes(draft.step)) {
      draft={round:0,step:'answer',answer:'',detail:''};
    }
    notify(phase,current); draw();
    if (!note.open) note.showModal();
    content.querySelector('h3').focus({preventScroll:true});
  }
  return {open,notify};
}
