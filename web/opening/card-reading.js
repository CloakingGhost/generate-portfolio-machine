import { coaches } from './village-coaches.js';

function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text) el.textContent = text;
  return el;
}

export function cardReadingView({topic, initialCoach, onSelect}) {
  const pane = element('section','card-reading');
  const heading = element('h3','reading-title',topic || '프로젝트 경험');
  heading.tabIndex = -1;
  const status = element('p','reading-status','기록에서 경험을 찾고 있어.');
  status.setAttribute('role','status');
  const progress = element('progress','reading-progress');
  progress.setAttribute('aria-label','경험 카드 만들기');
  const process = element('div','reading-process'); process.append(heading,status,progress);

  const journal = element('section','reading-journal');
  const label = element('h4',null,'어떤 장면이 떠올라?');
  const switches = element('div','reading-switches');
  switches.setAttribute('role','group'); switches.setAttribute('aria-label','코치의 관점 고르기');
  const scene = element('div','reading-dialogue');
  const portrait = element('img','reading-portrait'); portrait.alt = '';
  const portraitWell = element('div','reading-portrait-well'); portraitWell.append(portrait);
  const note = element('div','reading-speech');
  const speaker = element('strong'), line = element('p');
  note.setAttribute('aria-live','polite'); note.setAttribute('aria-atomic','true');
  note.append(speaker,line); scene.append(portraitWell,note);
  function select(art) {
    const coach = coaches[art];
    for (const b of switches.children) b.setAttribute('aria-pressed',String(b.dataset.art === art));
    portrait.src = './assets/coach-'+art+'.png';
    portraitWell.style.backgroundImage = 'linear-gradient(0deg,#192d1b44,transparent),url("./assets/place-'+art+'.webp")';
    speaker.textContent = coach.name+' · '+coach.role+' 코치';
    line.textContent = coach.reflection;
  }
  for (const [art,coach] of Object.entries(coaches)) {
    const b = element('button',null,coach.focus); b.type = 'button'; b.dataset.art = art;
    b.setAttribute('aria-label',coach.name+' · '+coach.focus);
    b.addEventListener('click',() => {select(art); onSelect(art);}); switches.append(b);
  }
  select(Object.hasOwn(coaches,initialCoach) ? initialCoach : 'record');
  const walk = element('button','quiet reading-walk','마을에서 면접 연습하기');
  walk.type = 'button';
  walk.onclick = () => pane.closest('dialog[open]')?.close();
  journal.append(label,switches,scene); pane.append(process,journal,
    element('p','reading-aside','네 코치가 마을에서 기다려. 연습하는 동안 카드가 도착하면 신이비가 알려 줄게.'),walk);
  function update(data) {
    const counting = data.stage === 'scoring' && data.total > 0;
    const message = data.stage === 'saving' ? '수첩에 카드를 담고 있어.' : counting
      ? '공고와 연결되는 경험을 살펴보고 있어. '+data.done+'/'+data.total
      : '기록에서 경험을 찾고 있어.';
    if (status.textContent !== message) status.textContent = message;
    if (counting) { progress.max = data.total; progress.value = data.done; }
    else progress.removeAttribute('value');
  }
  return {pane, heading, update};
}
