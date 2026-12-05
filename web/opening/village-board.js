import { apiUrl, postingDraftKey } from './journey-url.js';
import { createExperienceJourney } from './experience-journey.js';
import { openRecordWorkshop } from './record-workshop.js';
import { coaches } from './village-coaches.js';

const el = id => document.getElementById(id);
const visible = (id, show) => { el(id).hidden = !show; };

async function request(path, body) {
  let response;
  try {
    response = await fetch(apiUrl(path), body === undefined ? {cache:'no-store'} : {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
    });
  } catch {
    throw Error('게시판과 연결이 끊겼어. 잠시 뒤 다시 시도해 줘.');
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = Error(data.error || '지금은 기록을 열 수 없어. 잠시 뒤 다시 시도해 줘.');
    error.status = response.status;
    throw error;
  }
  return data;
}

function encodeImage(file) {
  return new Promise((resolve,reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({mime:file.type,data:reader.result.split(',')[1]});
    reader.onerror = () => reject(Error('캡처를 열 수 없어. 파일을 다시 골라 줘.'));
    reader.readAsDataURL(file);
  });
}

export function createVillageBoard({getCareer, guide, openDoor, guideToWorkshop, onWorkshopExit, syncMentors, onAnalysis, onGrowth}) {
  let state = {}, mode = 'link', replacing = false, adding = false;
  let authorized = true, working = false, loadError = false;
  const note = el('village-note');
  let cardNews = null;
  function updateNews() {
    const show = cardNews && state.posting_id === cardNews.postingId;
    visible('card-news',!!show);
    if (!show) return;
    el('card-news-message').textContent = {
      started:'카드를 만드는 동안 코치와 연습할 수 있어.',
      ready:state.report?.added?.length ? '경험 카드 '+state.report.added.length+'장을 새로 담았어!' : '코치가 네 기록을 다 읽었어.',
      error:'카드를 담지 못했어. 수첩에서 다시 시도해 줘.'
    }[cardNews.phase];
    el('card-news-open').textContent = cardNews.phase === 'started' ? '진행 보기'
      : cardNews.phase === 'ready' && state.cards?.length ? '공방 위치 보기' : '수첩 열기';
  }
  el('experience-board').addEventListener('card-reading-change',({detail}) => {
    if (detail.postingId !== state.posting_id) return;
    if(detail.phase==='ready' && note.open && state.cards?.length){
      status('경험 카드가 준비됐어. 마을 오른쪽 위의 기록 공방으로 걸어가 봐.');
    }
    cardNews = detail.phase === 'started' || !note.open ? detail : null;
    updateNews();
  });
  el('card-news-open').onclick = () => cardNews?.phase === 'ready' && state.cards?.length ? archive() : open();
  const postingInput = el('village-posting');
  postingInput.value = sessionStorage.getItem(postingDraftKey) || '';
  postingInput.oninput = () => sessionStorage.setItem(postingDraftKey,postingInput.value);
  const draftKey = () => 'ibi-import:'+state.posting_id;
  function getDraft() {
    try { return JSON.parse(sessionStorage.getItem(draftKey())) || {stage:'copy',text:''}; }
    catch { return {stage:'copy',text:''}; }
  }
  const saveDraft = draft => sessionStorage.setItem(draftKey(),JSON.stringify(draft));
  const status = text => { el('posting-status').textContent = text; };

  function setState(next) {
    if (state.posting_id !== next?.posting_id) {
      adding = false; cardNews = null;
      visible('manual-copy',false); el('posting-result').open = false;
    }
    state = next || {};
    syncMentors(state);
    updateNews();
  }
  async function reload() {
    try { setState(await request('/api/journey')); authorized = true; loadError = false; }
    catch (error) { authorized = error.status !== 401; loadError = authorized; if (loadError) status(error.message); }
  }
  async function mutate(action, payload = {}) {
    try {
      const next = await request('/api/journey/'+action,{...payload,version:state.version || 0});
      setState(next);
      return next;
    } catch (error) {
      if (error.status === 409 || error.status === 401) {
        await reload(); render();
      }
      throw error;
    }
  }
  function addExperience() {
    adding = true;
    if (state.job) saveDraft({...getDraft(),collecting:true});
    status(''); open(); if (state.job) el('memory-title').focus();
  }
  let entering=false;
  async function archive(location) {
    if(entering || el('record-workshop')?.open) return;
    if (cardNews?.phase === 'ready') { cardNews = null; updateNews(); }
    if (note.open) note.close();
    if (el('mentor-note').open) el('mentor-note').close();
    if (!authorized) { open(); return; }
    if(location!=='glade' && location!=='threshold'){guideToWorkshop(); return;}
    if(location==='threshold'){
      entering=true;
      try {await openDoor();} finally {entering=false;}
    }
    openRecordWorkshop({
      initialRoom:location === 'glade' ? 'glade' : 'hall', onState:setState, onGrowth, onClose:reason=>{if(reason==='workshop-exit')onWorkshopExit();}, onBoard:addExperience,
      onCoachCard:async id => {
        open();
        if (cardNews?.phase === 'started') return;
        status('코치가 이 카드에서 함께 떠올릴 질문을 찾고 있어.');
        try { await experience.coachCard(id); status(''); }
        catch (error) { status(error.message); }
      }
    });
  }
  const experience = createExperienceJourney({
    board:el('experience-board'), meeting:el('experience-meeting'), getState:()=>state,
    mutate,guide,reload,openWorkshop:archive,onAddExperience:addExperience,
    onStage:() => { adding = false; render(); }
  });
  function showJob() {
    const panel = el('posting-detail');
    panel.replaceChildren();
    for (const [key,label] of [['duties','담당 업무'],['eligibility','지원 자격'],['requirements','필수 요건'],['preferred','우대 사항'],['unreadable_parts','확인이 필요한 부분']]) {
      if (!state.job[key]?.length) continue;
      const heading = document.createElement('strong'), list = document.createElement('ul');
      heading.textContent = label;
      for (const line of state.job[key]) { const li=document.createElement('li'); li.textContent=line; list.append(li); }
      panel.append(heading,list);
    }
    if (state.from_duties) {
      const hint = document.createElement('p');
      hint.textContent = '필수 요건이 따로 적혀 있지 않아 담당 업무를 기준으로 경험을 살펴볼게.';
      panel.append(hint);
    }
    const analysis = document.createElement('details'), summary = document.createElement('summary');
    summary.textContent = '요건별 평가 기준'; analysis.append(summary);
    for (const item of state.decomposition || []) {
      const title = document.createElement('strong'), criteria = document.createElement('ul');
      title.textContent = state.reqs.find(req => req.id === item.req_id)?.text || item.req_id;
      for (const [i,line] of (item.rubric || []).entries()) {
        const li = document.createElement('li'); li.textContent = (i+1)+'점 · '+line; criteria.append(li);
      }
      analysis.append(title,criteria);
      const link = document.createElement('p');
      link.textContent = item.type === '지원조건' ? '지원 조건은 경험 점수에서 제외해.' :
        'NCS 연결 · '+item.grade+(item.gap_note ? ' · '+item.gap_note : '');
      analysis.append(link);
    }
    if (state.decomposition?.length) panel.append(analysis);
  }
  function render() {
    const input = authorized && (!state.job || replacing);
    const hasJob = authorized && !!state.job && !replacing;
    const collect = hasJob && !state.pending && (adding || getDraft().collecting || !experience.hasProgress());
    visible('board-unlock',!authorized); visible('posting-entry',input);
    visible('cancel-posting',replacing);
    visible('experience-import',collect); visible('experience-board',hasJob && !collect);
    visible('posting-result',hasJob); visible('replace-posting',hasJob && !working);
    visible('board-notebook',authorized);
    visible('notebook-login',!state.account); visible('notebook-logout',!!state.account);
    el('notebook-summary').textContent = (state.account ? state.account.user+'의 수첩' : '이 브라우저에 저장한 수첩') + ' · 경험 카드 '+(state.cards?.length || 0)+'장' + (state.blocks?.length ? ' · 포트폴리오 완성' : '');
    el('village-note-title').textContent = hasJob ? '경험 수첩' : '공고 게시판';
    el('village-description').classList.toggle('current-posting',hasJob);
    el('village-description').textContent = !authorized ? '초대 코드를 입력하면 네 수첩을 열 수 있어.' :
      input ? '지원할 공고를 골라 줘. 신이비랑 그 일에 어울리는 경험을 찾아보자.' : '준비 중인 공고 · '+state.job.position;
    visible('notebook-workshop',!!state.cards?.length);
    if (hasJob) showJob();
    if (collect) {
      const draft = getDraft();
      const direct = draft.stage === 'direct', copy = draft.stage === 'copy';
      const guide = Object.hasOwn(coaches,draft.coach) ? draft.coach : (Object.hasOwn(coaches,state.coach) ? state.coach : 'record');
      el('memory-portrait').src = direct ? './assets/coach-'+guide+'.png' : './assets/baby-ibi.png';
      el('memory-speaker').textContent = direct ? coaches[guide].role+' 코치 '+coaches[guide].name : '신이비';
      el('memory-title').textContent = direct ? '한 장면부터 떠올려 볼까요?' : copy ? '어떤 경험을 꺼내 볼까?' : '그때 대화에서 뭘 찾았어?';
      el('prompt-intro').textContent = direct ? coaches[guide].cue : copy ?
        '이 프롬프트를 프로젝트 때 쓰던 AI 대화창에 붙여 넣어 봐. 네가 직접 결정하고 해 본 일을 찾아줄 거야.' :
        'AI가 찾아준 경험을 아래에 붙여 넣어 줘. 코치랑 함께 카드로 펼쳐 보자.';
      el('recall-coach').value = guide;
      visible('recall-coach-label',direct);
      visible('experience-return',!copy);
      visible('direct-experience',copy);
      visible('switch-experience',direct);
      visible('copy-experience',!direct);
      el('copy-experience').className = copy ? 'primary' : 'quiet';
      el('copy-experience').textContent = copy ? '경험 찾기 프롬프트 복사' : '프롬프트 다시 복사';
      visible('back-to-cards',experience.hasProgress());
      el('experience-label').textContent = draft.stage === 'direct' ? '직접 해 본 프로젝트 경험' : 'AI가 정리해 준 경험';
      if (el('experience-output').value !== draft.text) el('experience-output').value = draft.text;
      el('import-output').disabled = !draft.text.trim();
      el('experience-output').placeholder = draft.stage === 'direct' ? '어떤 문제를 맡았고, 직접 무엇을 했어?' : '원래 AI 대화창에서 받은 답을 여기에 붙여 넣어 줘.';
    }
    if (hasJob && !collect) experience.renderBoard();
  }
  function open() {
    if (el('mentor-note').open) el('mentor-note').close();
    render();
    if (!note.open) note.showModal();
    if (cardNews && cardNews.phase !== 'started') { cardNews = null; updateNews(); }
    if (loadError) reload().then(render);
    if (el('board-notebook').open) listPostings();
  }
  function source(type) {
    mode = type;
    for (const button of el('posting-entry').querySelectorAll('[data-source]')) button.setAttribute('aria-pressed',String(button.dataset.source===type));
    for (const [key,wrapper,id] of [['link','posting-label','village-posting'],['image','posting-images-label','posting-images']]) {
      visible(wrapper,key===type); el(id).required = key===type; el(id).disabled = key!==type;
    }
  }
  async function submit(form,waiting,task) {
    if (working) return;
    working = true; form.inert = true; form.setAttribute('aria-busy','true'); status(waiting);
    try { await task(); }
    catch (error) { status(error.message); }
    finally { working = false; form.inert = false; form.removeAttribute('aria-busy'); visible('replace-posting',authorized && !!state.job && !replacing); }
  }
  el('posting-entry').querySelectorAll('[data-source]').forEach(b=>b.onclick=()=>source(b.dataset.source));
  for (const [art,coach] of Object.entries(coaches)) el('recall-coach').add(new Option(coach.name+' · '+coach.role,art));
  el('recall-coach').onchange = e => { saveDraft({...getDraft(),coach:e.target.value}); render(); };
  source('link');
  el('my-notebook').onclick = () => {
    open(); el('board-notebook').open = true;
    el('board-notebook').scrollIntoView({block:'start'});
  };
  el('notebook-workshop').onclick = archive;
  el('village-note-close').onclick = () => note.close();
  el('replace-posting').onclick = () => { replacing=true; status('새 공고를 읽으면 진행할 공고가 바뀌어.'); render(); };
  el('cancel-posting').onclick = () => { replacing=false; status(''); render(); };
  el('back-to-cards').onclick = () => { adding=false; saveDraft({...getDraft(),collecting:false}); status(''); render(); };
  el('board-unlock').onsubmit = event => {
    event.preventDefault(); submit(event.currentTarget,'수첩을 여는 중…',async()=>{
      await request('/api/unlock',{code:el('village-code').value}); el('village-code').value='';
      await reload(); render(); status('');
    });
  };
  el('posting-entry').onsubmit = event => {
    event.preventDefault(); submit(event.currentTarget,'신이비가 공고를 읽고 있어…',async()=>{
      const payload = {version:state.version || 0, career:getCareer()};
      if (mode === 'link') {
        const ids = new Set();
        for (const link of postingInput.value.trim().split(/\s+/)) {
          let url;
          try { url = new URL(link); } catch {}
          const number = url?.pathname.match(/^\/Recruit\/GI_Read\/(\d{1,15})\/?$/i);
          if (!number || !['http:','https:'].includes(url.protocol) || !['www.jobkorea.co.kr','jobkorea.co.kr'].includes(url.hostname)) throw Error('잡코리아 상세 공고 링크를 한 줄에 하나씩 넣어 줘.');
          ids.add(number[1]);
        }
        payload.ids = [...ids];
      } else {
        const files = [...el('posting-images').files];
        if (files.length > 3 || files.some(f=>f.size>4*1024*1024)) throw Error('캡처는 한 장에 4MB까지, 한 번에 세 장까지 읽을 수 있어.');
        payload.images = await Promise.all(files.map(encodeImage));
      }
      const ids = payload.ids || [null];
      delete payload.ids;
      onAnalysis(true);
      try {
        for (const [i,id] of ids.entries()) {
          status('공고를 읽고 있어 ('+(i+1)+'/'+ids.length+'). 마을에서 코치와 면접을 연습해 봐.');
          setState(await request('/api/posting',{...payload,...(id ? {id} : {}),version:state.version || 0}));
          if (id) {
            postingInput.value=ids.slice(i+1).map(n=>'https://www.jobkorea.co.kr/Recruit/GI_Read/'+n).join('\n');
            postingInput.oninput();
          }
        }
      }
      catch (error) {
        open();
        if (error.status === 422 && mode === 'link') source('image');
        if ([409,401].includes(error.status)) { await reload(); replacing=false; render(); }
        throw error;
      }
      finally { onAnalysis(false); }
      postingInput.value = ''; sessionStorage.removeItem(postingDraftKey);
      replacing=adding=false; status(ids.length>1 ? ids.length+'개 공고를 수첩에 담았어. 진행할 공고를 골라 봐.' : '');
      if(ids.length>1) { el('board-notebook').open=true; listPostings(); }
      onGrowth('posting','공고 분석 완료','신이비가 공고에서 경험의 단서를 찾았어.');
      render(); note.scrollTop=0;
    });
  };
  el('copy-experience').onclick = async () => {
    const prompt=state.prompt, id=state.posting_id;
    let copied=true;
    try { await navigator.clipboard.writeText(prompt); } catch { copied=false; }
    if (state.posting_id!==id) return;
    saveDraft({...getDraft(),stage:'return'}); render(); visible('manual-copy',!copied);
    if (copied) status('경험 찾기 프롬프트를 복사했어.');
    else { el('manual-copy').value=prompt; el('manual-copy').focus(); el('manual-copy').select(); status('선택된 프롬프트를 복사해 줘.'); }
  };
  el('direct-experience').onclick=()=>{ saveDraft({...getDraft(),stage:'direct'}); render(); status(''); el('memory-title').focus(); };
  el('switch-experience').onclick=()=>{ saveDraft({...getDraft(),stage:'copy'}); visible('manual-copy',false); render(); status(''); el('copy-experience').focus(); };
  el('experience-output').oninput=e=>{saveDraft({...getDraft(),text:e.target.value}); el('import-output').disabled=!e.target.value.trim();};
  el('experience-return').onsubmit=async event=>{
    event.preventDefault();
    await submit(event.currentTarget,'프로젝트의 기본 정보를 정리하고 있어…',async()=>{
      const coach = getDraft().stage === 'direct' ? el('recall-coach').value : null;
      const imported = await experience.importExperience(el('experience-output').value.trim(),coach);
      if (imported && state.pending) {
        adding=false; sessionStorage.removeItem(draftKey()); status(''); render();
        if (note.open) el('experience-board').querySelector('h3')?.focus();
      }
      else status('경험을 읽지 못했어. 입력한 내용을 확인하고 다시 시도해 줘.');
    });
  };
  async function listPostings() {
    const host=el('notebook-postings');
    try {
      const {postings} = await request('/api/postings');
      host.replaceChildren();
      for (const saved of postings) {
        const button=document.createElement('button'); button.type='button'; button.className='quiet';
        button.disabled=saved.active; button.textContent=saved.position+(saved.active ? ' · 현재 공고' : ' 이어하기');
        button.onclick=()=>submit(host,'수첩을 펼치고 있어…',async()=>{
          await mutate('restore',{posting_id:saved.posting_id});
          el('board-notebook').open=false; replacing=adding=false; status(''); render();
        });
        host.append(button);
      }
    } catch(error) { host.textContent=error.message; }
  }
  el('board-notebook').ontoggle=()=>{if(el('board-notebook').open) listPostings();};
  el('notebook-login').onsubmit=event=>{
    event.preventDefault();
    const form=event.currentTarget, action=event.submitter?.value || 'login';
    submit(form,'수첩을 여는 중…',async()=>{
      setState(await request('/api/account/'+action,{user:el('notebook-user').value.trim(),password:el('notebook-password').value}));
      postingInput.value = ''; sessionStorage.removeItem(postingDraftKey);
      el('notebook-password').value=''; replacing=adding=false; render(); await listPostings(); status('수첩을 열었어.');
    });
  };
  el('notebook-logout').onclick=()=>submit(el('board-notebook'),'수첩을 닫는 중…',async()=>{
    await request('/api/account/logout',{}); postingInput.value = ''; sessionStorage.removeItem(postingDraftKey);
    await reload(); replacing=adding=false; el('board-notebook').open=false; render(); status('');
  });
  return {open,archive,load:reload,getState:()=>state,renderMeeting:art=>experience.renderMeeting(art)};
}
