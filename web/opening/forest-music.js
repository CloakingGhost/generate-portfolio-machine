const coachTracks = {record:'pin', workshop:'bolt', field:'met', link:'journal'};
const volumes = {selection:.18, journal:.14, workshop:.33, portfolio:.39,
  pin:.34, bolt:.30, met:.31, link:.33};

function sceneTrack(game) {
  const room = game.querySelector('#record-workshop[open]');
  if (room) return room.dataset.location === 'portfolio' ? 'selection' : 'journal';
  const mentor = game.querySelector('#mentor-note[open]');
  if (mentor) return coachTracks[mentor.dataset.coach] || 'journal';
  if (game.dataset.phase === 'selection') return 'selection';
  if (game.dataset.phase === 'guide' || game.querySelector('#village-note[open]')) return 'journal';
  return 'woodland';
}

// Start the score after a player's gesture has unlocked the game's audio context.
export function forestMusic(getContext) {
  const files = new Map(), positions = new Map(), playing = new Set();
  let transition;
  let current, desired = '', serial = 0, enabled = true;
  function fade(voice, level, seconds) {
    const now = voice.source.context.currentTime, gain = voice.gain.gain;
    gain.cancelAndHoldAtTime ? gain.cancelAndHoldAtTime(now) : gain.cancelScheduledValues(now);
    gain.linearRampToValueAtTime(level,now+seconds);
  }
  async function update() {
    const ctx = getContext();
    if (!ctx) return;
    const game = document.querySelector('#game'), phase = game.dataset.phase;
    const key = !enabled || document.hidden || phase === 'title' ? '' : sceneTrack(game);
    const level = volumes[key] ?? (['egg','hatch','chapter','trail'].includes(phase) ? .10 : .22);
    if (key === desired) {
      if (current && current.key === key) fade(current,level,1.2);
      return;
    }
    desired = key;
    const revision = ++serial;
    if (!key) {
      if (current) { positions.set(current.key,ctx.currentTime-current.origin); current = null; }
      for (const src of playing) src.stop();
      return;
    }
    if (!files.has(key)) files.set(key,fetch('./assets/music/'+key+'.m4a')
      .then(r=>{ if (!r.ok) throw Error('Music unavailable'); return r.arrayBuffer(); })
      .then(bytes=>ctx.decodeAudioData(bytes)).catch(error=>{ files.delete(key); throw error; }));
    try {
      const buffer = await files.get(key);
      if (revision !== serial) return;
      if (current?.key === key) { fade(current,level,1.2); return; }
      if (current) {
        positions.set(current.key,ctx.currentTime-current.origin);
        fade(current,0,2.6); current.source.stop(ctx.currentTime+2.65);
      }
      const source = ctx.createBufferSource(), gain = ctx.createGain();
      source.buffer = buffer; source.loop = true; gain.gain.value = 0;
      source.connect(gain).connect(ctx.destination);
      playing.add(source);
      source.onended = () => { playing.delete(source); source.disconnect(); gain.disconnect(); };
      const offset = (positions.get(key) || 0) % buffer.duration;
      current = {key,source,gain,origin:ctx.currentTime-offset};
      source.start(0,offset); fade(current,level,2.8);
    } catch { if (revision === serial) desired = ''; }
  }
  const observer = new MutationObserver(changes=>{
    if (changes.some(m=>m.type==='attributes' || [...m.addedNodes,...m.removedNodes].some(n=>n.nodeName==='DIALOG'))) {
      clearTimeout(transition); transition = setTimeout(update,350);
    }
  });
  observer.observe(document.querySelector('#game'),{subtree:true,attributes:true,attributeFilter:['open','data-phase','data-coach','data-location'],childList:true});
  document.addEventListener('visibilitychange',update);
  return on => { enabled = on; update(); };
}
