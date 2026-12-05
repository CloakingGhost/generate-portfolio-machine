import { apiUrl } from './journey-url.js';
// The board and the coach's room read the same server-side cards and question.
// Text from an application or an AI session is always inserted as plain text.
import { coaches } from './village-coaches.js';
import { cardReadingView } from './card-reading.js';
const maxTurns = 5;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (className) element.className = className;
  return element;
}
function button(text, handler, main = false) {
  const element = node('button', text, main ? 'primary journey-main' : 'journey-action');
  element.type = 'button';
  element.onclick = handler;
  return element;
}
function detail(title) {
  const box = node('details', null, 'journey-details');
  box.append(node('summary', title));
  return box;
}
function labeledField(name, value, multiline = false) {
  const label = node('label', name, 'journey-field');
  const input = node(multiline ? 'textarea' : 'input');
  if (multiline) input.rows = 3;
  input.value = value ?? '';
  label.append(input);
  return {label, input};
}
function bullets(items) {
  const list = node('ul');
  for (const item of items) list.append(node('li', item));
  return list;
}

export function createExperienceJourney({
  board, meeting, getState, mutate, reload, guide, openWorkshop, onStage, onAddExperience
}) {
  let selected = '', room = '', busy = false;
  let reading;
  board.classList.add('journey-pane','journey-paper');
  meeting.classList.add('journey-pane');
  const state = () => getState() || {};

  function sortedCards() {
    return [...(state().cards || [])].sort((a,b) =>
      (b.top || 0)-(a.top || 0) || (b.process || 0)-(a.process || 0) || (b.total || 0)-(a.total || 0));
  }
  function currentCard() {
    const cards = sortedCards();
    const id = state().question?.card || selected;
    return cards.find(c => c.id === id) || cards[0];
  }
  function hasProgress() {
    const s = state();
    return Boolean(s.confirmed && (s.pending || s.cards?.length || Object.keys(s.report || {}).length));
  }

  async function work(host, message, fn, after) {
    if (busy) return false;
    busy = true;
    host.hidden = false;
    host.querySelector('.journey-status')?.remove();
    const status = node('p', message, 'journey-status');
    status.setAttribute('role','status');
    host.prepend(status);
    const protectedInputs = [...host.querySelectorAll('button,input,textarea,select')].filter(el => !el.disabled);
    protectedInputs.forEach(el => { el.disabled = true; });
    try {
      await fn();
    } catch (error) {
      status.textContent = error.message || '잠시 뒤 다시 눌러 줘. 입력한 내용은 그대로 있어.';
      return false;
    } finally {
      busy = false;
      protectedInputs.forEach(el => { el.disabled = false; });
    }
    status.remove();
    after?.();
    return true;
  }
  function refresh() {
    renderBoard();
    if (room && meeting.closest('dialog')?.open) renderMeeting(room);
    onStage?.();
  }
  async function importExperience(text, coach) {
    if (!text.trim()) return false;
    const next = await mutate('profile',{text});
    if (next.pending && Object.hasOwn(coaches,coach)) sessionStorage.setItem(profileKey(),JSON.stringify({coach}));
    return next.pending;
  }

  function focusBoard() {
    if (!board.closest('dialog[open]')) return;
    const heading = board.querySelector('h3');
    if (heading) { heading.tabIndex = -1; heading.focus({preventScroll:true}); heading.scrollIntoView({block:'nearest'}); }
  }
  function profileKey() { return 'ibi-profile:'+state().posting_id+':'+state().version; }
  function profileDraft(key) {
    try { return JSON.parse(sessionStorage.getItem(key)) || {}; } catch { return {}; }
  }
  async function readCards(draft, key, resume = false) {
    if (busy) return;
    busy = true;
    const {posting_id,version,coach} = state();
    const view = cardReadingView({topic:draft.fields.topic,initialCoach:draft.coach || coach,
      onSelect:art => { draft.coach = art; sessionStorage.setItem(key,JSON.stringify(draft)); }});
    const job = {key,view};
    reading = job; board.replaceChildren(view.pane);
    focusBoard();
    const notify = phase => board.dispatchEvent(new CustomEvent('card-reading-change',{bubbles:true,detail:{postingId:posting_id,phase}}));
    notify('started');
    draft.running = true; delete draft.error;
    sessionStorage.setItem(key,JSON.stringify(draft));
    const controller = new AbortController();
    let timer, completeRestore, verifyDelivery = false;
    const restored = new Promise(resolve => { completeRestore = resolve; });
    let missed = 0;
    async function poll() {
      if (controller.signal.aborted) return;
      try {
        const response = await fetch(apiUrl('/api/journey/card-progress'),{cache:'no-store',signal:controller.signal});
        if (!response.ok) throw Error('progress');
        const data = await response.json();
        if (controller.signal.aborted) return;
        if (data.active && data.posting_id === posting_id && data.version === version) view.update(data);
        else if (resume) { completeRestore(); return; }
        missed = 0;
      } catch {
        if (controller.signal.aborted) return;
        if (resume && ++missed >= 2) { completeRestore(); return; }
      }
      if (!controller.signal.aborted) timer = setTimeout(poll,document.hidden ? 3500 : 1200);
    }
    // A fast local or cached request can finish before progress needs to be fetched.
    timer = setTimeout(poll,resume ? 0 : 550);
    try {
      if (resume) {
        await restored;
        await reload();
        if (state().pending && profileKey() === key) throw Error('아직 카드를 담지 못했어. 다시 시도해 줘.');
      } else {
        await mutate('cards',{profile:draft.fields,...(draft.project ? {project_id:draft.project} : {})});
      }
      sessionStorage.removeItem(key);
    } catch (error) {
      // A reload or a lost response can disconnect the POST after the server started it.
      // Keep its marker and reconcile the result before making another request available.
      verifyDelivery = !resume && !error.status && !!reload;
      draft.running = verifyDelivery;
      if (!verifyDelivery) draft.error = error.message || '연결을 확인하고 다시 시도해 줘.';
      sessionStorage.setItem(key,JSON.stringify(draft));
    } finally {
      clearTimeout(timer); controller.abort(); busy = false; reading = null;
    }
    if (verifyDelivery && state().pending && profileKey() === key) { await readCards(draft,key,true); return; }
    refresh(); focusBoard();
    if (state().posting_id === posting_id) notify(draft.error ? 'error' : 'ready');
  }
  function showProfile() {
    const key = profileKey(), draft = profileDraft(key);
    if (reading?.key === key) { board.append(reading.view.pane); return; }
    if (draft.running && draft.fields && reload && !busy) { readCards(draft,key,true); return; }
    const profile = state().profile || {};
    const form = node('form',null,'reading-profile');
    const heading = node('h3', '이 프로젝트에서 맡은 일이 맞아?');
    heading.tabIndex = -1;
    form.append(heading); board.append(form);
    if (draft.error) {
      const warning = node('p',draft.error,'reading-error'); warning.setAttribute('role','alert'); form.append(warning);
    }
    const projects = state().projects || [];
    const suggested = projects.find(p => p.id === state().suggested_project_id);
    const projectList = node('select');
    const projectLabel = node('label',suggested ? '이전에 기록한 프로젝트가 맞아?' : '어느 프로젝트의 경험이야?', 'journey-field');
    const newProject = node('option','새 프로젝트로 담기');
    newProject.value = ''; projectList.append(newProject);
    for (const project of projects) {
      const option = node('option',[project.profile?.topic,project.profile?.org,project.profile?.period_start].filter(Boolean).join(' · ') || '제목 없는 프로젝트');
      option.value = project.id; projectList.append(option);
    }
    projectList.value = draft.project ?? suggested?.id ?? '';
    if (projects.length) { projectLabel.append(projectList); form.append(projectLabel); }
    const inputs = {};
    function addField(host, key, label) {
      const {input,label:wrapper} = labeledField(label,profile[key]);
      inputs[key] = input;
      host.append(wrapper);
    }
    addField(form,'topic','프로젝트');
    addField(form,'role','내가 맡은 일');
    const more = detail('팀과 기간 확인하기');
    const modeLabel = node('label','진행 방식','journey-field');
    const mode = node('select');
    for (const [value,text] of [['','선택하지 않음'],['solo','개인 프로젝트'],['team','팀 프로젝트']]) {
      const option = node('option',text);
      option.value = value; option.selected = (profile.mode || '') === value;
      mode.append(option);
    }
    modeLabel.append(mode); more.append(modeLabel); inputs.mode = mode;
    for (const [key, label] of Object.entries({org:'소속', team_size:'팀 인원',
      period_start:'시작 시기', period_end:'종료 시기'})) addField(more,key,label);
    function fillProfile() {
      const existing = projects.find(p => p.id === projectList.value)?.profile;
      for (const [key,input] of Object.entries(inputs)) {
        input.value = (existing && existing[key]) || profile[key] || '';
      }
    }
    fillProfile();
    for (const [name,value] of Object.entries(draft.fields || {})) if (inputs[name]) inputs[name].value = value;
    function currentDraft() {
      return {project:projectList.value,coach:draft.coach,fields:Object.fromEntries(Object.entries(inputs).map(([name,input]) => [name,input.value])),expanded:more.open};
    }
    function save() { sessionStorage.setItem(key,JSON.stringify(currentDraft())); }
    projectList.onchange = () => { fillProfile(); save(); };
    more.open = Boolean(draft.expanded);
    more.ontoggle = () => { if (form.isConnected && !reading) save(); };
    form.oninput = save;
    const go = node('button',draft.error ? '다시 카드 만들기' : '확인하고 카드 만들기','primary journey-main');
    go.type = 'submit'; form.append(more,go);
    form.onsubmit = e => { e.preventDefault(); if (!busy) readCards(currentDraft(),key); };
  }

  function recordHistory(card) {
    const notes = detail('이 카드로 나눈 대화 · '+card.qa.length+'번');
    for (const turn of card.qa) {
      const coach = Object.values(coaches).find(c => c.agent === turn.agent);
      notes.append(node('h4', (coach?.name || '코치')+' · '+turn.question),
        node('p',turn.answer === '(넘어감)' ? '다음 질문으로 넘어갔어.' : turn.answer));
    }
    return notes;
  }

  function cardNote(card, label) {
    const article = node('article',null,'discovery-note');
    const project = (state().projects || []).find(p => p.id === card.project_id);
    article.append(node('small',[label,project?.profile?.topic].filter(Boolean).join(' · ')),
      node('h3',card.title));
    const quote = card.source_quotes?.[0];
    const line = quote || card.actions?.[0] || card.results?.[0] || card.problem?.[0] || card.matches?.[0]?.quote;
    if (line) {
      const source = node('div',null,'discovery-source');
      source.append(node('small',quote ? '가져온 기록에서' : '카드에 담긴 기록'));
      if (line.length > 170) {
        const full = detail('전체 기록 읽기');
        full.append(node('blockquote',line));
        source.append(node('blockquote',line.slice(0,140)+'…'),full);
      } else source.append(node('blockquote',line));
      article.append(source);
    }
    if (card.missing?.length) {
      article.append(node('p','더 떠올려 볼 부분 · '+card.missing.slice(0,2).join(', '),'discovery-gap'));
    }
    return article;
  }

  function cardActions(card) {
    const options = detail('직접 코치 고르기');
    options.classList.add('discovery-picker');
    const group = node('span',null,'discovery-portraits');
    group.setAttribute('aria-hidden','true');
    const grid = node('div',null,'discovery-coaches');
    for (const [art,perspective] of Object.entries(coaches)) {
      const option = button('',()=>ask(board,card,art));
      option.className = 'discovery-person';
      const portrait = node('img'); portrait.src = './assets/coach-'+art+'.png'; portrait.alt = '';
      group.append(portrait.cloneNode());
      const text = node('span');
      text.append(node('strong',coaches[art].name),node('small',perspective.focus));
      option.append(portrait,text); grid.append(option);
    }
    options.querySelector('summary').append(group); options.append(grid);
    return options;
  }
  function supportingEvidence(card) {
    const best = [...(card.matches || [])].sort((a,b)=> b.score-a.score)[0];
    const requirement = state().reqs?.find(r => r.id === best?.req_id)?.text;
    if (!best || !requirement) return null;
    const box = detail('이 경험과 연결된 공고 요건');
    box.append(node('p',requirement));
    if (best.quote) box.append(node('blockquote',best.quote));
    if (best.reason) box.append(node('p',best.reason));
    return box;
  }

  function visit(art) {
    return guide(art);
  }
  function ask(host, card, forced = '') {
    const payload = {card_id:card.id};
    if (forced) payload.agent = coaches[forced].agent;
    return work(host, '카드에서 함께 떠올려 볼 질문을 고르고 있어…',
      () => mutate('ask',payload), () => {
        selected = card.id;
        const q = state().question;
        const follow = host.closest('dialog')?.open && q && (host === board || room !== q.coach);
        refresh();
        if (follow) visit(q.coach);
      });
  }
  function routePreview(host, q) {
    const person = coaches[q.coach];
    if (!person) return;
    const invitation = node('div',null,'discovery-invite');
    const portrait = node('img'); portrait.src = './assets/coach-'+q.coach+'.png'; portrait.alt = '';
    const text = node('div');
    text.append(node('small',person.place),node('h3',person.name+'의 질문'));
    if (q.why) text.append(node('p',q.why));
    else text.append(node('p',q.question));
    invitation.append(portrait,text);
    host.append(invitation,button(person.name+' 만나러 가기',() => visit(q.coach),true));
  }
  function renderBoard() {
    board.replaceChildren();
    board.hidden = !hasProgress();
    if (board.hidden) return false;
    if (state().pending) { showProfile(); return true; }
    const all = sortedCards();
    const relevant = all.filter(c => c.matches?.length);
    const complete = relevant.filter(c => c.missing?.length === 0);
    const q = state().question;
    if (q) {
      const card = all.find(c => c.id === q.card);
      if (card) board.append(cardNote(card,'함께 보던 카드'));
      routePreview(board,q);
      if (card?.qa?.length) board.append(recordHistory(card));
      board.append(button('공방 위치 보기',openWorkshop));
      return true;
    }
    if (complete.length >= 3) {
      board.append(node('h3','공방에 가져갈 경험이 모였어'),
        node('p','이 공고에 맞는 카드 '+complete.length+'장이 준비됐어. 공방에서 세 장을 골라 보자.'),
        cardNote(complete[0],'준비된 카드 중 한 장'),button('공방 위치 보기',openWorkshop,true),
        button('다른 경험 가져오기',onAddExperience));
      return true;
    }
    const key = 'ibiPassedCards:'+state().posting_id;
    const passed = JSON.parse(sessionStorage.getItem(key) || '[]');
    const pool = relevant.filter(c => c.missing?.length !== 0 && (c.qa?.length || 0) < maxTurns).slice(0,5);
    const candidates = pool.filter(c => !passed.includes(c.id));
    const card = candidates.find(c => c.id === selected) || candidates[0];
    if (!card) {
      board.append(node('h3',complete.length ? '공방에 가져갈 카드를 더 모아 보자' : '다른 경험도 펼쳐 볼까?'));
      if (complete.length) {
        board.append(cardNote(complete[0],'완성한 카드'),
          node('p','완성한 카드가 '+complete.length+'장 있어. '+(3-complete.length)+'장이 더 모이면 포트폴리오로 엮을 수 있어.'));
      } else if (pool.length) {
        board.append(node('p','추천 카드를 모두 살펴봤어. 다른 경험을 가져오거나 앞서 본 카드를 다시 고를 수 있어.'));
      } else if (relevant.length) {
        board.append(node('p','이 공고에 맞는 카드로 코치와 다섯 번씩 이야기했어. 공방에서 카드를 다듬거나 다른 경험을 가져와 줘.'));
      } else {
        const example = state().report?.excluded?.[0];
        if (example) board.append(node('p','가져온 기록에서 찾은 경험'),node('strong',example,'discovery-excluded'));
        board.append(node('p',example || all.length
          ? '지금 살펴본 경험은 공고 요건과 연결할 단서가 부족해. 프로젝트에서 직접 결정하거나 바꾼 일을 하나 더 들려줘.'
          : '지금 기록에서는 카드로 묶을 장면을 찾기 어려웠어. 프로젝트에서 직접 결정하거나 바꾼 일을 하나 들려줘.'));
      }
      board.append(button('경험 가져오기',onAddExperience,true));
      if (pool.length) board.append(button('지난 추천 다시 보기',() => { sessionStorage.removeItem(key); selected=''; renderBoard(); }));
      if (all.length) board.append(button('공방 위치 보기',openWorkshop));
      return true;
    }
    const label = pool.length > 1 ? '추천 카드 '+(pool.indexOf(card)+1)+' / '+pool.length : '같이 다듬을 카드';
    board.append(cardNote(card,label));
    board.append(button('공방 위치 보기',openWorkshop,true),
      button('이 카드로 코치 만나기',() => ask(board,card)),cardActions(card));
    const basis = supportingEvidence(card);
    if (basis) board.append(basis);
    const other = node('div',null,'discovery-links');
    other.append(button(candidates.length > 1 ? '다른 카드 보기' : '이 카드는 다음에',() => {
      sessionStorage.setItem(key,JSON.stringify([...passed,card.id])); selected = ''; renderBoard();
    }),button('새 경험 가져오기',onAddExperience));
    board.append(other);
    if (card.qa?.length) board.append(recordHistory(card));
    return true;
  }

  function lastReply(host, turn) {
    if (turn.answer === '(넘어감)') {
      host.append(node('p','이 질문은 건너뛰었어. 다음에 어떤 이야기를 해 볼까?'));
      return;
    }
    const result = node('section',null,'discovery-update');
    result.append(node('h3',turn.added?.length ? '카드에 이렇게 담았어' : '답변을 대화 기록에 남겼어'));
    if (turn.added?.length) {
      const lines = node('ul');
      for (const entry of turn.added) {
        const item = node('li'), split = entry.indexOf(': ');
        if (split > 0) item.append(node('small',entry.slice(0,split)),node('p',entry.slice(split+2)));
        else item.append(node('p',entry));
        lines.append(item);
      }
      result.append(lines);
    }
    if (turn.feedback) result.append(node('p',turn.feedback,'discovery-feedback'));
    host.append(result);
  }

  function showQuestion(q) {
    const card = currentCard();
    const sourceFields = [...(card.source_quotes || []), ...(card.actions || []), ...(card.results || []),
      ...(card.problem || []), ...(card.decisions || []), ...(card.collab || []), ...(card.causes || []), ...(card.role || [])];
    const source = sourceFields.find(line => q.basis_quote && line.includes(q.basis_quote));
    const excerpt = source ? q.basis_quote : sourceFields[0];
    if (excerpt) {
      const line = node('div',null,'discovery-anchor');
      line.append(node('small','함께 읽는 기록'),node('blockquote',excerpt.length > 140 ? excerpt.slice(0,140)+'…' : excerpt));
      meeting.append(line);
    }
    meeting.append(node('p',q.question,'journey-question'));
    const context = detail('그때의 기록과 질문 단서');
    const facts = node('dl',null,'journey-context');
    for (const [key,label] of [['problem','그때 상황'],['actions','내가 한 일'],['results','확인한 결과']]) {
      facts.append(node('dt',label),node('dd',card[key]?.join(' · ') || '아직 기록하지 않았어.'));
    }
    context.append(facts);
    if (excerpt && excerpt.length > 140) context.append(node('blockquote',excerpt));
    if (q.why) context.append(node('p',q.why));
    if (q.think_about?.length) context.append(bullets(q.think_about));
    if (q.guide?.[1]) context.append(node('p',q.guide[1]));
    const req = state().reqs?.find(r => r.id === q.req_id);
    if (req) context.append(node('small','연결된 공고 요건'),node('p',req.text));
    meeting.append(context);
    const draftKey = 'ibiAnswer:'+q.id;
    const input = labeledField('내 답변',sessionStorage.getItem(draftKey) || '',true);
    input.input.placeholder = q.handoff ? 'AI와 나눈 인터뷰 결과를 여기에 붙여 넣어 줘.' : '그때 기억나는 일부터 적어 줘.';
    const reply = button('답변을 카드에 담기',() => {
      const answer = input.input.value.trim();
      if (!answer) { input.input.focus(); return; }
      work(meeting,'답변에서 새로 확인한 내용을 카드에 담고 있어…',
        () => mutate('answer',{question_id:q.id,answer}), () => {
          sessionStorage.removeItem(draftKey); selected = q.card; refresh();
        });
    },true);
    reply.disabled = !input.input.value.trim();
    input.input.oninput = () => {
      sessionStorage.setItem(draftKey,input.input.value);
      reply.disabled = !input.input.value.trim();
    };
    meeting.append(input.label,reply);
    if (q.handoff) {
      const prompt = detail('인터뷰 프롬프트 보기');
      const source = node('textarea'); source.readOnly = true; source.rows = 5;
      source.value = q.handoff; source.setAttribute('aria-label','인터뷰 프롬프트'); prompt.append(source);
      const copied = node('p',null,'journey-hint');
      copied.setAttribute('role','status');
      meeting.append(button('인터뷰 프롬프트 복사',async () => {
        try {
          await navigator.clipboard.writeText(q.handoff);
          copied.textContent = '복사했어. 작업했던 AI 대화창에 붙여 넣고, 인터뷰 결과를 답변 칸에 가져와 줘.';
        } catch {
          prompt.open = true; source.focus(); source.select();
          copied.textContent = '선택된 프롬프트를 복사해 줘.';
        }
      }),prompt,copied);
    } else {
      meeting.append(button('작업했던 AI와 기억 되짚기',() => work(meeting,'이 질문에 맞는 인터뷰 프롬프트를 쓰고 있어…',
        () => mutate('handoff',{question_id:q.id}),refresh)));
    }
    meeting.append(button('이번 질문 건너뛰기', () => work(meeting,'다음 대화를 준비하고 있어…',
      () => mutate('skip',{question_id:q.id}), () => {
        sessionStorage.removeItem(draftKey); selected = q.card; refresh();
      })));
  }

  function renderMeeting(art) {
    room = art;
    const card = currentCard(), q = state().question;
    meeting.replaceChildren();
    meeting.hidden = !card || !coaches[art];
    if (meeting.hidden) return false;
    const scene = [art,card.id,q?.id || 'reply',card.qa?.length || 0].join('/');
    if (meeting.dataset.scene !== scene) {
      meeting.dataset.scene = scene;
      const scroller = meeting.closest('.meeting-talk');
      if (scroller) scroller.scrollTop = 0;
    }
    meeting.append(node('small',card.title,'discovery-card-title'));
    if (q) {
      if (q.coach === art) showQuestion(q);
      else routePreview(meeting,q);
      return true;
    }
    const last = card.qa?.at(-1);
    if (last && coaches[art].agent === last.agent) lastReply(meeting,last);
    const full = card.missing?.length === 0;
    const moreTurns = (card.qa?.length || 0) < maxTurns;
    if (full || !moreTurns) {
      meeting.append(node('p',full ? '상황부터 결과까지 이 카드에 모였어.' : '이 카드로 다섯 번 대화했어. 공방에서 이어서 다듬을 수 있어.'),
        button('공방 위치 보기',openWorkshop,true));
    }
    if (moreTurns) {
      meeting.append(button(last ? '다음 질문 찾기' : coaches[art].name+'에게 질문받기',
        () => ask(meeting,card,last ? '' : art),!full));
      if (!full) meeting.append(button('공방 위치 보기',openWorkshop));
    }
    if (card.qa?.length) meeting.append(recordHistory(card));
    return true;
  }
  async function coachCard(cardId) {
    const q = state().question;
    selected = cardId;
    if (q) {
      // A pending answer or external interview belongs to its current card.
      await visit(q.coach);
      return;
    }
    const card = currentCard();
    if (!card || card.id !== cardId) throw Error('경험 카드를 다시 골라 줘.');
    if ((card.qa?.length || 0) >= maxTurns) throw Error('이 카드는 다섯 번 대화했어. 기록 공방에서 직접 다듬을 수 있어.');
    const next = await mutate('ask',{card_id:cardId});
    refresh();
    await visit(next.question.coach);
  }
  return {importExperience, renderBoard, renderMeeting, hasProgress, coachCard};
}
