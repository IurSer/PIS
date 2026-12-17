const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const date = s => s.slice(0,10).split('-').reverse().join('.');
const [review,fix,wait,done] = ['На проверке','Требуются исправления','Ожидает явки','Поставлены на учёт'];
let state, current, timer, busy = false;

function warn(message) {
  $('error').textContent = message;
  $('error').hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => $('error').hidden = true, 4300);
}
window.onunhandledrejection = event => warn(event.reason.message);
async function api(path, data) {
  const response = await fetch('/'+path, data ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  } : {});
  const result = await response.json();
  if (!response.ok) throw Error(result.error);
  return result;
}
async function run(action, data = {}) {
  if (busy) return;
  busy = true;
  try {
    const result = await api(action, data);
    await load(result.id);
  } finally { busy = false; }
}
const scene = `<svg viewBox="0 0 520 214" aria-hidden="true">
<circle cx="358" cy="94" r="67" fill="#ffca79"/>
<path fill="#28576b" d="M0 214L118 98L218 174L293 108L422 176L520 90V214"/>
<path fill="#418b89" d="M0 214Q140 100 320 163T520 128V214"/>
<path fill="#68c7ac" d="M100 214Q360 98 520 194V214"/>
<path fill="#f3f5e8" d="M253 171V103L303 66L354 103V171Z"/>
<path fill="#c2dbd4" d="M354 171V103H438V171Z"/>
<path fill="#e68755" d="M303 66H390L448 108H350Z"/>
<path fill="#134755" d="M291 171V130H315V171M373 125H391V144H373M402 125H420V144H402"/>
<path stroke="#fff1cd" stroke-width="9" fill="none" d="M303 171 Q246 189 319 214"/>
<path stroke="#d0ebe7" fill="none" stroke-width="2" stroke-dasharray="6 7" d="M0 98Q82 -24 168 65T274 30"/>
<path fill="#e4f8ef" d="M249 24L292 16L271 52L268 32Z"/></svg>`;
function show(html) {
  $('root').innerHTML = html;
  $('error').hidden = true;
  scrollTo(0,0);
}
function auth(signup = false) {
  show(`<div class="login"><div class="hero"><small>СЕМЕЙНЫЙ КАБИНЕТ　 /　 08</small>
    <h1>Постановка на учёт<br>по программе<br>переселения</h1>
    <p>Один комплект на всю семью.<br>От подготовки документов до личного приёма.</p>${scene}</div>
    <form class="card" id="auth"><h1>${signup?'Регистрация':'Вход'}</h1>
    <p>${signup?'Создайте кабинет заявителя':'Для заявителей и сотрудников'}</p>
    <label>Телефон<input id="phone" type="tel" placeholder="+7 900 000 00 00" required></label>
    <label>Код из SMS<input id="code" inputmode="numeric" placeholder="6 цифр" required maxlength="6"></label>
    <div class="hint">Учебный код　123456</div>
    <button class="wide">${signup?'Зарегистрироваться':'Войти'}</button>
    <button type="button" class="plain wide" onclick="auth(${!signup})">${signup?'Уже есть аккаунт':'Создать кабинет заявителя'}</button></form></div>`);
  $('auth').onsubmit = e => {
    e.preventDefault();
    run(signup?'signup':'login',{phone:$('phone').value,code:$('code').value});
  };
}
function badge(status) {
  return `<span class="tag ${status===fix?'warm':status===done?'':'blue'}">${status}</span>`;
}
async function load(id) {
  state = await api('state');
  const user = state.user;
  $('session').innerHTML = user ? `${user.officer?'Сотрудник УВМ МВД':'Заявитель'}　+${user.phone}
    <button class="light" onclick="run('logout')">Выйти</button>` : '';
  if (!user) return auth();
  if (id) return detail(id);
  dashboard();
}
function dashboard(archive=false) {
  const staff = state.user.officer;
  const list = state.cases.filter(c => (c.status===done)===archive);
  show(`<div class="hero"><small>${staff?'УВМ МВД　 /　 РАБОЧЕЕ МЕСТО':'ЛИЧНЫЙ КАБИНЕТ　 /　 УСЛУГИ'}</small>
    <h1>${staff?'Очередь заявлений':'Учёт по программе переселения'}</h1>
    <p>${staff?'Проверка комплекта, личный приём и выдача результата':'Подготовьте документы и пройдите очную сверку в УВМ МВД.'}</p>
    ${staff?'':'<button onclick="edit()">＋ Подать заявление</button>'}${scene}</div>
    <div class="row"><button class="${archive?'light':''}" onclick="dashboard()">В работе · ${state.cases.filter(c=>c.status!==done).length}</button>
    <button class="${archive?'':'light'}" onclick="dashboard(true)">Оказанные услуги · ${state.cases.filter(c=>c.status===done).length}</button>
    <button class="plain push" onclick="load()">Обновить ↻</button></div><br>
    ${list.map(c=>{
      const r=c.revisions[0];
      return `<div class="card"><div class="row"><strong>№ ${c.id}　${esc(r.people.find(p=>p.applicant).name)}</strong>
      ${badge(c.status)}<button class="push" onclick="detail(${c.id})">${archive?'Получить результат':'Открыть'} →</button></div>
      <div class="muted">Версия ${r.num}　·　Лиц в заявлении — ${r.people.length}　·　Прибытие ${date(r.arrival)}</div>
      ${limits(r.dates,archive)}</div>`;
    }).join('') || '<div class="card">Здесь пока нет заявлений</div>'}
    ${staff?'':`<div class="steps">${[['01　Документы','Соберите комплект за 5 рабочих дней с прибытия.'],['02　Личный приём','Явитесь с оригиналами в УВМ МВД в течение 10 рабочих дней с прибытия.'],['03　Результат','Откройте карточку семьи в разделе оказанных услуг.']].map(([a,b])=>`<div class="card"><b>${a}</b>${b}</div>`).join('')}</div>`}`);
}
function limits(d, closed=false) {
  return d.map((s,i)=>`<p style="margin:6px 0">${i?'Учёт':'Подготовка'} · ${i?10:5} раб. дн.　<b>${date(s)}</b>
    ${!closed && state.today>s?'<span class="tag warm">Срок истёк</span>':''}</p>`).join('');
}
function docFields(key,title,doc) {
  return `<div class="twocol"><label>${title} · номер<input required id="${key}Num" maxlength="80" value="${esc(doc?.number)}"></label>
    <label>${doc?'Заменить · '+esc(doc.filename):'Прикрепить файл'}<input type="file" id="${key}File" data-old="${doc?.id||''}" accept=".png,.jpg,.jpeg,.pdf" ${doc?'':'required'}></label></div>`;
}
let serial;
function addPerson(person={},docs=[]) {
  const i=serial++, key='p'+i;
  const find=kind=>docs.find(d=>d.holder===person.id && d.kind===kind);
  $('people').insertAdjacentHTML('beforeend',`<section class="card person" id="${key}" data-old="${person.id||''}">
    <div class="row"><h2>${i?'Член семьи':'Участник программы'}</h2>
    ${i?`<button type="button" class="plain push" onclick="this.closest('section').remove()">Убрать</button>`:''}</div>
    <label><input type="radio" name="applicant" required ${person.applicant || (!i&&!person.id)?'checked':''}> Подаёт заявление</label>
    <div class="twocol"><label>ФИО<input required maxlength="240" id="${key}Name" value="${esc(person.name)}"></label>
    <label>Дата рождения<input type="date" required id="${key}Birth" max="${state.today}" value="${esc(person.birth)}"></label></div>
    ${docFields(key+'id','Удостоверение',find('Удостоверение'))}
    ${i?docFields(key+'fam','Документ члена семьи',find('Документ члена семьи')):''}</section>`);
}
function edit(c=null) {
  const r=c?.revisions[0];
  serial=0;
  show(`<button class="plain" onclick="load()">← В кабинет</button><h1>${c?'Исправление заявления № '+c.id:'Новое заявление'}</h1>
    <form id="form" class="grid"><div><section class="card"><h2>Прибытие и свидетельство</h2>
    <div class="twocol"><label>Дата прибытия<input required type="date" id="arrival" max="${state.today}" value="${r?.arrival||state.today}"></label>
    <label>Адрес проживания<input required id="address" maxlength="240" value="${esc(r?.address)}"></label></div>
    ${docFields('cert','Свидетельство',r?.docs.find(d=>!d.holder))}</section>
    <div id="people"></div><button class="light" type="button" onclick="addPerson()">＋ Добавить члена семьи</button></div>
    <div class="card sticky">${r?`<div class="hint warm">Запрос № ${r.request.id} · ${esc(r.request.reason)}</div>`:''}
    <h2>Сроки от прибытия</h2><div id="dates"></div><hr>
    <h3>Что приложить</h3><p>Общее свидетельство и удостоверение каждого человека. Для членов семьи добавьте подтверждающие документы.</p>
    <p>Только учебные файлы · PDF, PNG, JPEG до 2 МБ каждый.</p>
    <button class="wide">${r?'Отправить исправления':'Отправить заявление'}</button></div></form>`);
  if (r) r.people.forEach(p=>addPerson(p,r.docs)); else addPerson();
  $('arrival').onchange=async()=>{
    $('dates').innerHTML='';
    $('dates').innerHTML=limits(await api('dates',{arrival:$('arrival').value}));
  };
  $('arrival').onchange();
  $('form').onsubmit=async e=>{
    e.preventDefault();
    const data={address:$('address').value,arrival:$('arrival').value,certificate:await fileData('cert'),people:[]};
    for (const section of document.querySelectorAll('.person')) {
      const k=section.id;
      if(section.querySelector('input[type=radio]').checked) data.applicant=data.people.length;
      const p={id:Number(section.dataset.old),name:$(k+'Name').value,birth:$(k+'Birth').value,identity:await fileData(k+'id')};
      if(data.people.length) p.family=await fileData(k+'fam');
      data.people.push(p);
    }
    if(c) Object.assign(data,{id:c.id,version:c.version,reply:r.request.id});
    await run(c?'reply':'submit',data);
  };
}
async function fileData(key) {
  const input=$(key+'File'), file=input.files[0];
  const doc={number:$(key+'Num').value,id:Number(input.dataset.old)};
  if(file) {
    if(file.size>2097152) throw Error('Размер файла превышает 2 МБ');
    doc.filename=file.name;
    doc.data=await new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve(reader.result.split(',')[1]);
      reader.onerror=()=>reject(Error('Не удалось прочитать файл'));
      reader.readAsDataURL(file);
    });
  }
  return doc;
}
function packageView(r) {
  function docs(id) {
    return r.docs.filter(d=>d.holder===id).map(d=>`<div>${d.kind} № ${esc(d.number)} · <a href="/file/${d.id}">${esc(d.filename)} ↓</a></div>`).join('');
  }
  return `<h2>Комплект · версия ${r.num}</h2><p>${esc(r.address)} · прибытие ${date(r.arrival)}</p>
    ${docs(null)}${r.people.map(p=>`<div class="line"><b>${esc(p.name)}</b> · ${date(p.birth)}
    <p>${p.participant?'Участник программы':'Член семьи'}${p.applicant?' · Заявитель':''}</p>${docs(p.id)}</div>`).join('')}
    ${r.reply?'Ответ на запрос № '+r.reply:''}`;
}
function decision(c) {
  if(!state.user.officer) return c.status===fix?'<button onclick="edit(current)">Исправить заявление</button>':'';
  if(![wait,review].includes(c.status)) return '';
  const visit=c.status===wait;
  return `<div class="card"><h2>${visit?'Личная сверка':'Проверка комплекта'}</h2>
    ${visit?`<label><input id="present" type="checkbox"> Личная явка подтверждена</label>
    <label><input id="matches" type="checkbox"> Оригиналы совпадают со сведениями</label>
    <button onclick="decide('register')">Поставить на учёт</button>`:
    `<label>Подразделение и адрес приёма<input id="office" maxlength="240" placeholder="Укажите место явки"></label>
    <button onclick="decide('invite')">Пригласить в УВМ МВД</button>`}
    <label>Причина возврата<input id="note" maxlength="240" placeholder="Какой документ нужно исправить?"></label>
    <button class="light" onclick="decide('correct')">Вернуть на исправление</button></div>`;
}
function decide(action) {
  if(action==='correct' && $('matches')?.checked) return warn('Снимите отметку о совпадении оригиналов');
  run(action,{id:current.id,version:current.version,note:$(action==='invite'?'office':'note')?.value,
    present:$('present')?.checked,matches:$('matches')?.checked});
}
function detail(id) {
  const c=current=state.cases.find(x=>x.id===id), r=c.revisions[0];
  show(`<button class="plain" onclick="load()">← В кабинет</button>
    <div class="row"><h1>Заявление № ${id}</h1>${badge(c.status)}</div>
    <div class="grid"><div>
    ${c.result?`<div class="hero"><small>РЕЗУЛЬТАТ УСЛУГИ　 /　 УЧЕБНЫЙ ОБРАЗЕЦ</small>
    <h1>${c.result.number}</h1><p>Дата постановки на учёт · ${date(c.result.created)}</p>
    ${r.people.map(p=>`<div>✓　${esc(p.name)} · ${date(p.birth)}</div>`).join('')}</div>`:
    `<div class="hint ${c.status===fix?'warm':''}">${esc(c.events.at(-1).details)}</div>`}
    ${decision(c)}<div class="card">${packageView(r)}
    ${c.revisions.slice(1).map(old=>`<details><summary>Предыдущая версия ${old.num}</summary>${packageView(old)}</details>`).join('')}</div></div>
    <div><div class="card"><h2>Сроки от прибытия</h2>${limits(r.dates,!!c.result)}</div>
    <div class="card"><h2>История статусов</h2>${[...c.events].reverse().map(e=>`<div class="event">
    <b>${e.status}</b><p>${esc(e.details)}</p><small>${date(e.created)} · ${e.created.slice(11,16)} · Версия ${e.num}</small></div>`).join('')}</div></div></div>`);
}
load();
