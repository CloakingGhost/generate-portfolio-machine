import { portfolioFormats } from './portfolio-formats.js';
import { apiUrl } from './journey-url.js';
import { mountWorkshopWalk } from './workshop-walk.js';
// The workshop reads the same journey snapshot as the board and coach scenes.
const slotLabels = {
  problem:'문제 상황', role:'내 역할', causes:'원인', actions:'직접 한 행동', decisions:'선택과 이유',
  results:'결과', collab:'함께 일한 방식', lessons:'배운 점'
};
const reviewQuestions = {
  problem:'누가 어떤 상황에서 불편을 겪었어? 처음 알아챈 장면을 떠올려 봐.',
  role:'팀이 한 일 중에서 네가 맡았던 범위는 어디까지였어?',
  causes:'무엇을 보고 문제의 원인을 짐작했어? 직접 확인한 단서가 있었어?',
  actions:'문제를 해결하려고 처음 한 일과 그다음에 한 일을 한 줄씩 적어 봐.',
  decisions:'어떤 방법들을 놓고 고민했어? 그 방법을 고른 이유는 뭐였어?',
  results:'바꾼 뒤 무엇을 보고 효과를 확인했어? 기억나는 변화나 피드백도 좋아.',
  collab:'누구와 의견을 맞췄어? 네가 건넨 말이나 함께 내린 결정을 떠올려 봐.',
  lessons:'돌아보니 어떤 점을 배웠어? 다음에는 무엇을 다르게 해 보고 싶어?'
};
const missingLabels = {problem:'문제 상황',role:'내 역할',causes:'원인',actions:'과정(내 행동)',decisions:'선택과 이유',results:'결과'};
const readyCard = card => card.missing?.length === 0 && Boolean(card.matches?.length);
const coachNames = {planner:'핀', senior:'볼트', number:'메트', people:'링크'};
const blockSections = [['원인','causes'],['과정','process'],['결과','results']];

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function button(text, callback, className) {
  const node = el('button',text,className);
  node.type = 'button';
  node.addEventListener('click',callback);
  return node;
}
function section(label, className) {
  const details = el('details',undefined,className);
  details.append(el('summary',label));
  return details;
}
function items(lines) {
  const list = el('ul');
  for (const line of lines) list.append(el('li',line));
  return list;
}
function saveFile(markdown) {
  const url = URL.createObjectURL(new Blob([markdown],{type:'text/markdown;charset=utf-8'}));
  const link = el('a');
  link.href = url; link.download = '이비의-포트폴리오.md';
  document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url),1000);
}

export function openRecordWorkshop({initialRoom = 'hall', onBoard, onCoachCard, onClose, onState, onGrowth} = {}) {
  if (document.querySelector('#record-workshop[open]')) return;
  const dialog = el('dialog');
  dialog.id = 'record-workshop';
  dialog.dataset.location = 'workshop';
  dialog.setAttribute('aria-labelledby','record-workshop-title');
  document.querySelector('#game').append(dialog);
  const header = el('header',undefined,'rw-header');
  const heading = el('h2','기록 공방');
  heading.id = 'record-workshop-title';
  const back = button('마을로',goBack,'rw-back');
  header.append(heading,back);
  const status = el('p','경험 가방을 열고 있어…','rw-status');
  status.setAttribute('role','status');
  const body = el('div',undefined,'rw-body');
  dialog.append(header,status,body);
  let state = {}, selected = new Set(), view = initialRoom, pending = false, readNumber = 0;
  let currentId, field, from = null, cleanWalk, reviewFrom = 'desks';
  let bindingVisited = false, format = portfolioFormats[0].id;
  const current = () => state.cards?.find(card => card.id === currentId);
  function visit(next) {
    if (pending) return;
    if (next==='binding' && !bindingVisited) {
      selected = new Set([...selected,...state.cards.filter(readyCard).map(c=>c.id)].slice(0,3));
      bindingVisited = true;
    }
    from = view; view = next; message(''); render(); body.scrollTop = 0;
    heading.tabIndex = -1; heading.focus({preventScroll:true});
  }
  function goBack() {
    if (pending) return;
    if(view==='ending') visit('portfolio');
    else if (view === 'hall' && body.querySelector('[data-destination=village]')) body.querySelector('[data-destination=village]').click();
    else if (view === 'hall' || view === 'glade') dialog.close();
    else if (view === 'review') visit(reviewFrom);
    else if (view === 'cards' || view === 'desks') visit('upstairs');
    else if (view === 'binding' || view === 'portfolio') visit('glade');
    else visit('hall');
  }
  function onCardArrival(event) {
    if (event.detail?.phase !== 'ready' || !dialog.open || pending || body.querySelector('.ww-leaving')) return;
    if (state.posting_id && state.posting_id !== event.detail.postingId) return;
    if (view==='hall' || view==='upstairs' || view==='desks' || view==='cards' && !body.querySelector('.rw-editor')) {
      load().catch(failedLoad);
    }
  }
  document.addEventListener('card-reading-change',onCardArrival);
  dialog.addEventListener('close',()=>document.removeEventListener('card-reading-change',onCardArrival),{once:true});
  function message(text) { status.textContent = text; status.hidden = !text; }
  function go(callback,...args) { dialog.close(); callback?.(...args); }
  dialog.addEventListener('cancel',event => { event.preventDefault(); goBack(); });
  dialog.addEventListener('close',() => { cleanWalk?.(); dialog.remove(); onClose?.(dialog.returnValue); },{once:true});
  dialog.show();

  function adopt(snapshot,initialize=false) {
    state = snapshot;
    onState?.(snapshot);
    const ids = (state.cards || []).filter(readyCard).map(card => card.id);
    const initial = state.portfolio_ids?.length ? state.portfolio_ids : state.recommended_ids || [];
    selected = new Set([...(initialize ? [...initial,...ids] : selected)].filter(id => ids.includes(id)).slice(0,3));
    if (initialize) format = portfolioFormats.find(item => item.id === state.portfolio_format)?.id || portfolioFormats[0].id;
  }
  async function load({conflict = false} = {}) {
    const number = ++readNumber;
    const response = await fetch(apiUrl('/api/journey'),{cache:'no-store'});
    if (!response.ok) throw new Error('경험 가방을 열지 못했어. 다시 열어 줘.');
    const snapshot = await response.json();
    if (!dialog.open || number !== readNumber || (pending && !conflict)) return;
    if ((state.posting_id && snapshot.posting_id !== state.posting_id)
      || (view === 'portfolio' && !snapshot.blocks?.length)
      || (view === 'binding' && (snapshot.cards || []).filter(readyCard).length < 3)) {
      from = null; view = 'hall'; currentId = null; bindingVisited = false;
    }
    adopt(snapshot,true); message(''); render();
  }
  function failedLoad() {
    if (!dialog.open) return;
    message('경험 가방을 열지 못했어. 연결 상태를 확인하고 다시 시도해 줘.');
    body.replaceChildren(button('다시 열기',() => load().catch(failedLoad),'primary'));
  }
  async function change(action, data, progress, nextView) {
    if (pending) return false;
    ++readNumber;
    pending = true; back.disabled = true; body.inert = true; body.setAttribute('aria-busy','true'); message(progress);
    try {
      const response = await fetch(apiUrl('/api/journey/'+action),{
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...data,version:state.version})
      });
      const snapshot = await response.json();
      if (!response.ok) {
        if (response.status === 409 && dialog.open) {
          const was = current()?.rev;
          const priorPosting = state.posting_id;
          await load({conflict:true});
          if (action === 'edit' && state.posting_id === priorPosting && (view !== 'review' || current()?.rev !== was)) {
            const draft = section('방금 입력했던 내용 다시 보기','rw-revision-result');
            draft.append(el('p',data.title));
            for (const [key,lines] of Object.entries(data.slots)) {
              if (lines.length) draft.append(el('strong',slotLabels[key]),items(lines));
            }
            body.prepend(draft); body.scrollTop = 0;
          }
        }
        throw new Error(snapshot.error || '저장하지 못했어. 다시 시도해 줘.');
      }
      if (!dialog.open) { onState?.(snapshot); return false; }
      const scroll = body.scrollTop;
      const previouslyReady=(state.cards || []).filter(readyCard).length;
      adopt(snapshot); if(action==='portfolio') onGrowth?.('portfolio','포트폴리오 완성','신이비의 꼬리와 잎에 불꽃이 피었어.'); view = action === 'portfolio' ? 'ending' : nextView; render(); message('');
      body.scrollTop = action === 'portfolio' ? 0 : scroll;
      if (action==='edit' && previouslyReady<3 && state.cards.filter(readyCard).length>=3) {
        const mission=el('dialog',undefined,'room-mission');
        const title=el('h2','북쪽 숲길로 가자!');
        mission.setAttribute('aria-label','신이비의 제본소 안내');
        mission.append(el('small','신이비'),title,el('p','세 장 다 다듬었어! 공방을 나가서 광장 북쪽 숲길 끝까지 걸어가자. 제본소에서 네 이야기를 한 권으로 엮어 보자.'),
          button('알겠어',()=>mission.close(),'primary'));
        dialog.append(mission);mission.showModal();
        mission.addEventListener('close',()=>mission.remove(),{once:true});
      }
      if (action === 'interview') {
        const questions = body.querySelector('.rw-interview');
        questions?.scrollIntoView({block:'nearest'}); questions?.querySelector('summary')?.focus({preventScroll:true});
      }
      return true;
    } catch (error) {
      if (dialog.open) message(error instanceof TypeError || error instanceof SyntaxError ? '연결이 끊겼어. 다시 시도해 줘.' : error.message);
      return false;
    } finally {
      pending = false; back.disabled = false; body.inert = false; body.removeAttribute('aria-busy');
    }
  }

  function coverageSection() {
    const rows = state.coverage || [];
    const direct = rows.filter(row => row.score >= 2).length;
    const details = section('직접 해 본 요건 '+direct+' / '+rows.length,'rw-coverage');
    if (state.coverage_skipped) details.append(el('p','경력·학력 등 지원 조건 '+state.coverage_skipped+'개는 경험 평가에서 제외했어.','rw-hint'));
    for (const row of rows) {
      const line = el('div',undefined,'rw-coverage-row');
      line.append(el('strong',row.text),el('p',row.card ? row.card+' · '+['근거 없음','관련 경험','직접 수행','판단과 결과 확인'][row.score] : '연결된 경험이 아직 없어.'));
      details.append(line);
    }
    return details;
  }
  function cardDetails(card, editable = true) {
    const details = section('카드 내용과 근거 보기','rw-evidence');
    const slots = el('dl',undefined,'rw-slots');
    for (const [key,label] of Object.entries(slotLabels)) {
      if (!card[key]?.length) continue;
      slots.append(el('dt',label));
      const desc = el('dd'); desc.append(items(card[key])); slots.append(desc);
    }
    if (slots.childElementCount) details.append(slots);
    if (card.ai_delegated?.length) {
      details.append(el('h4','AI에 맡긴 일'),items(card.ai_delegated));
    }
    if (card.source_quotes?.length) {
      const source = section('대화에서 가져온 내 말');
      source.append(items(card.source_quotes)); details.append(source);
    }
    if (card.matches?.length) {
      details.append(el('h4','공고와 연결되는 근거'));
      const requirements = new Map((state.reqs || []).map(req => [req.id,req.text]));
      for (const match of card.matches) {
        const evidence = el('div',undefined,'rw-quote');
        evidence.append(el('strong',requirements.get(match.req_id) || match.req_id),el('blockquote',match.quote),el('p',match.reason));
        details.append(evidence);
      }
    }
    if (card.thinking?.length) {
      const thinking = section('내 판단과 행동 살펴보기');
      for (const point of card.thinking) {
        const item = el('div',undefined,'rw-quote');
        item.append(el('strong',point.criterion+' · '+['기록 없음','일부 기록','구체적인 기록'][point.level]));
        if (point.quote) item.append(el('blockquote',point.quote));
        if (point.missing) item.append(el('p',point.missing));
        thinking.append(item);
      }
      details.append(thinking);
    }
    if (card.checks?.length) details.append(el('h4','더 확인할 내용'),items(card.checks.map(check=>check.note)));
    if (card.missing?.length) details.append(el('p','더 채울 내용 · '+card.missing.join(', '),'rw-hint'));
    if (card.qa?.length) {
      const history = section('이 경험으로 나눈 대화 · '+card.qa.length+'번');
      for (const turn of card.qa) history.append(el('h4',(coachNames[turn.agent] || '코치')+' · '+turn.question),el('p',turn.answer==='(넘어감)'?'이번 질문은 건너뛰었어.':turn.answer));
      details.append(history);
    }
    if (editable) {
      if (onCoachCard) details.append(button('코치와 카드 보완하기',()=>go(onCoachCard,card.id),'rw-link'));
      editCard(details,card);
    }
    return details;
  }

  function editCard(parent,card) {
    const controls = el('div',undefined,'rw-controls');
    controls.append(button('내용 수정',() => {
      const editor = el('form',undefined,'rw-editor');
      const heading = el('label','카드 제목'), title = el('input');
      title.value = card.title; title.required = true; heading.append(title); editor.append(heading);
      const fields = new Map();
      for (const [key,label] of Object.entries(slotLabels)) {
        const field = el('label',label), input = el('textarea'); input.rows = 2;
        input.value = (card[key] || []).join('\n'); field.append(input); editor.append(field);
        fields.set(key,input);
      }
      const submit = el('button','저장하고 다시 채점','primary');
      submit.type = 'submit'; editor.append(submit,button('취소',()=>{editor.remove(); controls.hidden=false;}));
      editor.onsubmit = e => {
        e.preventDefault();
        if (!title.value.trim()) { title.focus(); return; }
        const slots = Object.fromEntries([...fields].map(([k,input])=>[k,input.value.split('\n').map(v=>v.trim()).filter(Boolean)]));
        change('edit',{card_id:card.id,title:title.value.trim(),slots},'수정한 카드의 근거를 다시 살펴보고 있어…','cards');
      };
      parent.append(editor); controls.hidden = true; title.focus();
    }));
    controls.append(button('카드 삭제',() => {
      const confirm = el('div',undefined,'rw-confirm');
      confirm.append(el('p','이 카드와 여기에 담긴 답변을 지울까?'),
        button('카드 삭제하기',()=>change('delete',{card_id:card.id},'카드를 정리하고 있어…','cards')),
        button('취소',()=>{confirm.remove(); controls.hidden=false;}));
      parent.append(confirm); controls.hidden = true; confirm.querySelector('button:last-child').focus();
    }));
    parent.append(controls);
  }

  function walkScene(enabled, compact = false) {
    const scene = el('div',undefined,(compact ? 'rw-room-walk rw-' : 'rw-map rw-')+view);
    body.append(scene);
    cleanWalk = mountWorkshopWalk(scene,{
      scene:view, from, career:state.career, enabled,
      onEnter:destination => {
        if (!enabled.includes(destination)) return;
        if (destination === 'village') dialog.close('workshop-exit');
        else if (view === 'glade' && destination === 'hall') dialog.close();
        else visit(destination);
      }
    });
  }
  const introduced = new Set();
  function rooms() {
    const cards = state.cards || [];
    const count = cards.filter(readyCard).length;
    const enabled = view === 'glade' ? ['hall'] : view === 'upstairs' ? ['hall','cards','desks'] : ['upstairs','village'];

    if (view === 'glade' && count >= 3) enabled.push('binding');
    if (view === 'glade' && state.blocks?.length) enabled.push('portfolio');

    walkScene(enabled);
    const lead = el('div',undefined,'rw-guide');
    if (view === 'glade') {
      lead.append(el('h3','숲속 제본소에 도착했어'),el('p',state.blocks?.length
        ? '완성한 포트폴리오는 서가에 있어. 다른 구성으로 엮고 싶으면 제본대로 가 봐.'
        : '제본대로 가 보자. 공고에 맞는 경험 세 장을 골라 포트폴리오로 엮을 수 있어.'));
    } else if (view === 'upstairs') {
      lead.append(el('h3','어느 방에 들러 볼까?'),el('p','왼쪽 자료실에서는 프로젝트별로 카드를 펼쳐 볼 수 있어. 오른쪽 작업실에서는 그때의 경험을 한 가지씩 더 떠올려 봐.'));
    } else if (state.blocks?.length) {
      lead.append(el('h3','제본소 서가에 네 책이 있어'),el('p','마을 북쪽 끝 숲길로 나가면 완성한 포트폴리오를 다시 볼 수 있어. 카드를 더 다듬고 싶으면 계단으로 올라가 봐.'));
    } else if (cards.length) {
      lead.append(el('h3',count>=3?'신이비 · 북쪽 숲길로 가자!':'카드가 공방에 도착했어'),el('p',count >= 3
        ? '공고와 연결되는 완성 카드가 '+count+'장이야. 마을 북쪽 끝 숲길을 따라 제본소로 가 보자.'
        : '계단 위 작업실에서 카드를 다듬어 봐. 이번 공고에 맞는 완성 카드가 세 장 모이면 마을 북쪽 제본소로 가는 길이 열려.'));
      lead.append(el('p','보관한 카드 '+cards.length+'장 · 제본할 수 있는 카드 '+count+'장','rw-hint'));
    } else {
      lead.append(el('h3',state.pending?'첫 카드가 도착할 자리야':'아직 수첩이 비어 있어'),el('p',state.pending?'신이비가 카드를 가져오면 위층에서 한 장씩 펼쳐 볼 수 있어.':'마을 게시판에서 프로젝트 경험을 가져오면 이곳에 카드가 쌓여.'));
      if (onBoard && !state.pending) lead.append(button('게시판으로 가기',()=>go(onBoard),'rw-link'));
    }
    if (!introduced.has(view)) {
      introduced.add(view);
      const mission=el('dialog',undefined,'room-mission');
      mission.append(el('small','탐험 미션'),lead,button('둘러보기',()=>mission.close(),'primary'));
      body.append(mission); mission.showModal();
      mission.addEventListener('close',()=>{mission.remove();body.querySelector('.ww-map')?.focus();},{once:true});
    }
  }
  function openReview(card) {
    currentId = card.id;
    reviewFrom = view === 'cards' ? 'cards' : 'desks';
    field = Object.keys(missingLabels).find(key => card.missing?.includes(missingLabels[key])) || (card.matches?.length ? 'decisions' : 'actions');
    visit('review');
  }
  function projectList(mode) {
    const cards = (state.cards || []).filter(c=>mode!=='binding'||readyCard(c));
    const projects = new Map((state.projects || []).map(p => [p.id,p.profile?.topic?.trim() || '제목 없는 프로젝트']));
    const groups = new Map(), choices = new Map();
    const count = el('h3'), generate = button('세 장으로 포트폴리오 만들기',
      ()=>change('portfolio',{card_ids:[...selected],format},'선택한 세 장을 포트폴리오로 엮고 있어…','portfolio'),'primary');
    function reflect() {
      count.textContent='담을 경험 · '+selected.size+' / 3'; generate.disabled=selected.size!==3;
      for (const [id,input] of choices) {
        input.checked=selected.has(id); input.disabled=!input.checked && selected.size>=3;
      }
    }
    if (mode==='binding') body.append(count);
    else if (mode==='cards' && state.coverage?.length) body.append(coverageSection());
    if (!cards.length) body.append(el('p','이 방에 펼칠 카드가 아직 없어. 게시판에서 경험을 가져와 줘.','rw-intro'));
    for (const card of cards) {
      const id=projects.has(card.project_id)?card.project_id:null;
      if (!groups.has(id)) {
        const group=el('section',undefined,'rw-project'), title=projects.get(id)||'프로젝트 미지정';
        group.setAttribute('aria-label',title); group.append(el('h4',title)); groups.set(id,group); body.append(group);
      }
      const article=el('article',undefined,'rw-card');
      if (mode==='binding') {
        const label=el('label',undefined,'rw-choice'), input=el('input');
        input.type='checkbox'; choices.set(card.id,input);
        input.onchange=()=>{if(input.checked) selected.add(card.id);else selected.delete(card.id); reflect();};
        label.append(input,el('strong',card.title)); article.append(label,cardDetails(card,false));
      } else {
        article.append(el('strong',card.title));
        const text = readyCard(card)?'제본할 수 있어':card.missing?.length?'더 채울 부분 · '+card.missing.join(', '):'공고와 연결할 근거가 필요해';
        article.append(el('p',text,'rw-hint'),button('이 경험 다듬기',()=>openReview(card),'rw-link'));
        if (mode==='cards') article.append(cardDetails(card));
      }
      groups.get(id).append(article);
    }
    if (mode==='binding') {
      const formats=el('fieldset',undefined,'rw-formats'); formats.append(el('legend','어떤 이야기를 먼저 보여줄까?'));
      for (const entry of portfolioFormats) {
        const option=el('div'), label=el('label'), radio=el('input'); radio.type='radio'; radio.name='portfolio-format'; radio.value=entry.id; radio.checked=format===entry.id;
        radio.onchange=()=>{format=entry.id;};
        label.append(radio,el('strong',entry.label)); option.append(label,el('p',entry.description));
        const example=section('사례와 작성 기준');
        const references = [{note:entry.caseNote,title:entry.sourceTitle,url:entry.sourceUrl}];
        if (entry.hiringCase) references.push(entry.hiringCase);
        for (const reference of references) {
          const source=el('div',undefined,'rw-source');
          const link=el('a',reference.title);
          link.href=reference.url; link.target='_blank'; link.rel='noopener noreferrer';
          source.append(el('p',reference.note),link); example.append(source);
        }
        option.append(example); formats.append(option);
      }
      body.append(formats,generate); reflect();
    } else if(onBoard && mode==='cards') body.append(button('게시판에서 경험 더 가져오기',()=>go(onBoard),'rw-link'));
  }
  function reviewRoom() {
    const card=current();
    if (!card) { view='desks'; render(); return; }
    const article=el('article',undefined,'rw-review');
    article.append(el('h3',card.title));
    if (card.source_quotes?.length) {
      const quoted=el('blockquote',card.source_quotes[0]); article.append(el('small','처음 가져온 내 말'),quoted);
    }
    if (!card.matches?.length && state.reqs?.length) {
      const requirements = section('이 경험과 이어지는 공고 요건 찾아보기');
      requirements.append(el('p','직접 해 본 일이 있는지 떠올려 봐. 이어지는 경험이 있다면 그때 한 일을 카드에 적어 줘.'),items(state.reqs.map(req=>req.text)));
      article.append(requirements);
    }
    const selectLabel=el('label','다듬을 부분'), chooser=el('select');
    for (const [key,name] of Object.entries(slotLabels)) {
      const label=name+(card.missing?.includes(missingLabels[key])?' · 보완 필요':'');
      chooser.add(new Option(label,key));
    }
    chooser.value=field;selectLabel.append(chooser);
    chooser.onchange=()=>{field=chooser.value;visit('review');};
    article.append(selectLabel);
    const form=el('form',undefined,'rw-review-form'), input=el('textarea'), label=el('label',reviewQuestions[field]);
    const saved=(card[field]||[]).join('\n');
    const key='ibi-revision:'+state.posting_id+':'+card.id+':'+(card.rev||0)+':'+field;
    input.value=sessionStorage.getItem(key)??saved;input.rows=4;input.placeholder='그때 직접 한 일과 확인한 내용을 한 줄씩 적어 줘.';
    label.append(input);form.append(label);
    const submit=el('button','이 부분 저장하고 확인하기','primary');submit.type='submit';
    function update() {submit.disabled=input.value.trim()===saved.trim();}
    input.oninput=()=>{sessionStorage.setItem(key,input.value);update();};update();
    form.onsubmit=async event=>{
      event.preventDefault();
      const prev=card[field]||[], lines=input.value.split('\n').map(x=>x.trim()).filter(Boolean);
      if(!await change('edit',{card_id:card.id,title:card.title,slots:{[field]:lines}},'카드에 담은 내용을 공고와 다시 대조하고 있어…','review')) return;
      sessionStorage.removeItem(key);
      const now=current(); if (!now) return;
      const next=Object.keys(missingLabels).find(k=>now.missing?.includes(missingLabels[k]));
      const result=el('section',undefined,'rw-revision-result');result.setAttribute('role','status');
      result.append(el('h3','카드에 담았어'),el('p',slotLabels[field]+' · '+prev.length+'줄 → '+(now[field]?.length||0)+'줄'));
      if (now[field]?.length) result.append(items(now[field]));
      if (next) {
        result.append(el('p','더 채울 부분 · '+now.missing.join(', ')),
          button(next===field?'이 부분 이어서 다듬기':slotLabels[next]+'도 다듬기',()=>{field=next;visit('review');},'primary'));
      } else {
        result.append(el('p',readyCard(now)?'이 카드는 이제 제본대에 가져갈 수 있어.':'카드의 필수 항목을 다 채웠어. 공고와 연결되는 근거를 더 살펴보자.'),
          button(reviewFrom==='cards'?'자료실로 돌아가기':'작업실로 돌아가기',()=>visit(reviewFrom),'primary'));
      }
      body.prepend(result);body.scrollTop=0;
    };
    form.append(submit); article.append(form,cardDetails(card));body.append(article);
  }
  function renderPortfolio() {
    const edition = portfolioFormats.find(entry=>entry.id===state.portfolio_format);
    if (edition) body.append(el('h3',edition.label+' 포트폴리오'));
    const download = button('마크다운 내려받기',()=>saveFile(state.markdown),'primary');
    download.disabled = !state.markdown;
    body.append(download);
    for (const block of state.blocks) {
      const article = el('article',undefined,'rw-page');
      article.append(el('h3',block.title));
      const code = block.visual?.code || '';
      const steps = Array.from(code.matchAll(/n\d+\["([^"]*)"\]/g),match=>match[1]);
      if(steps.length) {
        const flow = el('ol',undefined,'rw-flow');
        for(const step of steps) flow.append(el('li',step));
        article.append(flow);
      }
      for(const [label,key] of state.portfolio_sections || blockSections) {
        const lines = block[key] || [];
        const list = el('ul',undefined,'rw-lines');
        lines.forEach((line,i) => {
          if (line === '(보완 필요)') return;
          const item = el('li',line);
          const audit = block.audit?.[key]?.[i];
          if (audit) {
            const details = section(audit.notes.length ? '근거 · 확인할 점 '+audit.notes.length+'개' : '카드 원문 보기','rw-provenance');
            for (const row of audit.sources) {
              details.append(el('small',row.field),el('blockquote',row.text));
            }
            if (audit.notes.length) details.append(items(audit.notes));
            item.append(details);
          }
          list.append(item);
        });
        if(list.childElementCount) article.append(el('h4',label),list);
        else article.append(el('p',label+'에 관한 기록을 더 모아 보자.','rw-hint'));
      }
      body.append(article);
    }
    const questions = state.interview?.all;
    if(questions?.length) {
      const box = section('네 코치의 모의면접','rw-interview'); box.open = true;
      for(const turn of questions) {
        box.append(el('h4',coachNames[turn.agent]+'의 질문'), el('p',turn.question));
        const refs = section('질문에 연결된 경험');
        for(const ref of turn.references) refs.append(el('strong',ref.title+' · '+ref.field),el('blockquote',ref.text));
        box.append(refs);
      }
      body.append(box);
    } else {
      body.append(button('포트폴리오로 모의면접 준비하기',()=>change('interview',{},'네 코치가 세 경험을 함께 읽고 있어…','portfolio'),'primary'));
    }
  }

  function render() {
    cleanWalk?.(); cleanWalk = null;
    body.replaceChildren();
    if(view==='ending'){
      dialog.dataset.location='portfolio';dialog.dataset.room='ending';
      heading.textContent='에필로그 · 신이비의 첫 불꽃';back.textContent='완성본 보기';
      const scene=el('section',undefined,'ibi-ending');
      const hatch=el('img');hatch.src='./assets/ibi-young.png';hatch.alt='';
      const adult=el('img');adult.src='./assets/ibi-flame.png';adult.alt='꼬리와 등에 난 잎에 불꽃을 피운 신이비';
      scene.append(hatch,adult);body.append(scene,el('h3','네 이야기가 한 권이 됐어.'),el('p','마지막 장을 덮자 신이비의 꼬리에 작은 불이 붙었어. 등 위의 잎에도 따뜻한 빛이 번져.'),button('완성한 포트폴리오 펼치기',()=>visit('portfolio'),'primary'));return;
    }
    const outdoors=['glade','binding','portfolio'].includes(view);
    dialog.dataset.location=outdoors?'portfolio':'workshop'; dialog.dataset.room=view;
    const titles={hall:'기록 공방 · 1층 현관',upstairs:'기록 공방 · 2층 복도',cards:'카드 자료실',desks:'보완 작업실',review:'보완 작업실',glade:'숲속 제본소',binding:'숲속 제본대',portfolio:'완성본 서가'};
    heading.textContent=titles[view];
    const returnNames = {hall:'마을로',upstairs:'1층 현관으로',cards:'2층 복도로',desks:'2층 복도로',glade:'마을로',binding:'제본소로',portfolio:'제본소로'};
    back.textContent = view==='review' ? (reviewFrom==='cards'?'자료실로':'작업실로') : returnNames[view];
    if (view==='hall'||view==='upstairs'||view==='glade') rooms();
    else {
      if (view==='cards'||view==='desks') walkScene(['upstairs'],true);
      if (view==='binding'||view==='portfolio') walkScene(['glade'],true);
      if(state.job?.position) body.append(el('p','준비 중인 공고 · '+state.job.position,'rw-job'));
      if (view==='portfolio') renderPortfolio();
      else if (view==='review') reviewRoom();
      else projectList(view);
    }

  }
  load().catch(failedLoad);
}
