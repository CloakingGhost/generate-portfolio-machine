const query = document.querySelector('#query');
const field = document.querySelector('#field');
const list = document.querySelector('#list');
const count = document.querySelector('#count');
const normalize = text => text.toLowerCase().replace(/\s/g,'');
function item(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
function link(label, url) {
  const a = item('a', label);
  a.href = url;
  return a;
}
function show(catalog) {
  const needle = normalize(query.value);
  list.replaceChildren();
  let institutions = 0, courses = 0;
  for (const row of catalog) {
    if (field.value && !row.fields.includes(field.value)) continue;
    const match = normalize(row.name).includes(needle);
    const found = row.courses.filter(c => match || normalize(c.name+c.provider).includes(needle));
    const notes = (row.notes ?? []).filter(([name]) => match || normalize(name).includes(needle));
    if (!match && !found.length && !notes.length) continue;
    institutions++; courses += found.length;
    const details = item('details','');
    details.open = Boolean(needle);
    const title = item('summary',row.name);
    title.append(item('small',row.round+' 선정 · '+row.fields.join(' / ')+' · 고용24 '+found.length+'건'));
    details.append(title);
    const ul = item('ul','');
    for (const c of found) {
      const li = item('li','');
      li.append(link(c.name.trim(),c.link), item('small','고용24 훈련기관 · '+c.provider));
      ul.append(li);
    }
    for (const [name,url] of notes) {
      const li = item('li','');
      li.append(link(name,url),item('small','선정 발표·공개 자료에서 확인'));
      ul.append(li);
    }
    if (ul.children.length) details.append(ul);
    if (!row.courses.length) details.append(item('p','조회한 고용24 목록에서 이 기관과 대조되는 과정명을 확인하지 못했어.'));
    if (row.site) details.append(link('선정 공고에 기재된 기관 홈페이지',row.site));
    list.append(details);
  }
  count.textContent = institutions ? '선정 목록 '+institutions+'건 · 고용24 과정 '+courses+'건' : '검색 결과가 없어. 다른 기관명이나 과정명을 입력해 봐.';
}
try {
  const response = await fetch('./campus-catalog.json');
  if (!response.ok) throw new Error('catalog');
  const catalog = await response.json();
  show(catalog);
  query.oninput = field.onchange = () => show(catalog);
} catch {
  count.textContent = '목록을 불러오지 못했어. 페이지를 새로고침하거나 위의 고용24 과정 검색을 열어줘.';
}
