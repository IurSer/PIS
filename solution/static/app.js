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
const shapes = {
  user:'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2 M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  phone:'M8 2h8q3 0 3 3v14q0 3-3 3H8q-3 0-3-3V5q0-3 3-3M11 18h2',
  lock:'M6 10h12q2 0 2 2v7q0 2-2 2H6q-2 0-2-2v-7q0-2 2-2M7 10V7a5 5 0 1 1 10 0v3M12 14v3',
  info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v5m0-9v.3',
  next:'M4 12h16m-7-7 7 7-7 7',
  exit:'M10 3H4v18h6M9 12h13m-5-5 5 5-5 5',
  file:'M5 2h9l5 5v15H5zM14 2v6h5M9 12h6m-6 5h4',
  calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M3 10h18M8 3v4m8-4v4M8 15h2',
  ok:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M8 12l3 3 6-7',
  refresh:'M20 10a8 8 0 1 0-2 8M20 4v6h-6',
  folder:'M2 7V5q0-2 2-2h6l3 4h7q2 0 2 2v10q0 2-2 2H4q-2 0-2-2zM2 10h20',
  plus:'M4 12h16M12 4v16',
  pin:'M20 10q0 5-8 12-8-7-8-12a8 8 0 1 1 16 0M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  time:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
  upload:'M4 15v5h16v-5M12 3v12M6 9l6-6 6 6'
};
const icon = key => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${shapes[key]}"/></svg>`;
const scene = '<div class="scene" aria-hidden="true"></div>';
function show(html) {
  $('root').innerHTML = html;
  $('error').hidden = true;
  scrollTo(0,0);
}
function auth(signup = false) {
  $('session').innerHTML='<span class="demo">Учебная версия</span>';
  show(`<div class="login"><div class="hero">
    <small>Программа переселения</small>
    <h1>Постановка на учёт<br>для всей семьи</h1>
    <p>Подайте одно заявление на всех, подготовьте документы и получите приглашение на приём.</p>${scene}</div>
    <form class="card" id="auth">
    <h1>${signup?'Регистрация':'Вход в кабинет'}</h1>
    <p>${signup?'Создайте личный кабинет заявителя':'Для заявителей и сотрудников УВМ МВД'}</p>
    <label>Номер телефона<span class="field">${icon('phone')}<input id="phone" type="tel" autocomplete="tel" placeholder="+7 000 000-00-00" required></span></label>
    <label>Код из SMS<span class="field">${icon('lock')}<input id="code" inputmode="numeric" autocomplete="one-time-code" placeholder="Введите 6 цифр" required maxlength="6"></span></label>
    <div class="note">${icon('info')}Учебный код <b>123456</b></div>
    <button class="wide">${signup?'Зарегистрироваться':'Войти'} ${icon('next')}</button>
    <button type="button" class="plain wide" onclick="auth(${!signup})">${signup?'Уже есть аккаунт':'Создать кабинет заявителя'}</button></form></div>`);
  $('auth').onsubmit = e => {
    e.preventDefault();
    run(signup?'signup':'login',{phone:$('phone').value,code:$('code').value});
  };
}
function badge(status) {
  return `<span class="tag ${status===fix?'warm':status===done?'green':status===wait?'violet':''}">${status}</span>`;
}
async function load(id) {
  state = await api('state');
  const user = state.user;
  if (!user) return auth();
  $('session').innerHTML = `<span class="tile">${icon('user')}</span><div><b>${user.officer?'Сотрудник УВМ МВД':'Заявитель'}</b>
    <div class="muted">+${user.phone}</div></div><button class="light" onclick="run('logout')">${icon('exit')}Выйти</button>`;
  if (id) return detail(id);
  dashboard();
}
function dashboard(archive=false) {
  const staff = state.user.officer;
  const list = archive ? state.archive : state.cases;
  const completed = state.archive.length;
  const steps = [
    ['file','Сбор документов','Подготовьте комплект за 5 рабочих дней с прибытия.'],
    ['pin','Личный приём','Явитесь в УВМ МВД с оригиналами в течение 10 рабочих дней с прибытия.'],
    ['ok','Получение результата','Откройте карточку семьи в разделе оказанных услуг.']
  ];
  show(`<div class="hero banner"><small>${staff?'УВМ МВД · Сотрудник':'Программа переселения'}</small>
    <h1>${staff?'Очередь заявлений':'Постановка семьи на учёт'}</h1>
    <p>${staff?'Проверьте документы, назначьте приём и оформите результат.':'Одно заявление для участника программы и членов его семьи.'}</p>
    ${staff?`<div class="metrics">${[review,wait,fix].map(s=>`<span><b>${state.cases.filter(c=>c.status===s).length}</b> ${s}</span>`).join('')}</div>`:
    `<button onclick="edit()">${icon('plus')} Подать заявление</button>`}${scene}</div>
    <div class="section-title"><h2>${staff?'Заявления':'Мои заявления'}</h2>
    <button class="plain push" onclick="load()">${icon('refresh')} Обновить</button></div>
    <div class="tabs"><button class="${archive?'':'active'}" onclick="dashboard()">${staff?'Текущая очередь':'В работе'} <b>${state.cases.length}</b></button>
    <button class="${archive?'active':''}" onclick="dashboard(true)">Оказанные услуги <b>${completed}</b></button></div>
    ${list.map(c=>{
      const r=c.revisions[0];
      return `<div class="card record"><div class="row"><strong>№ ${c.id}　${esc(r.people.find(p=>p.applicant).name)}</strong>
      ${badge(c.status)}<button class="push" onclick="detail(${c.id})">${archive?'Получить результат':'Открыть'} ${icon('next')}</button></div>
      <div class="muted">Версия ${r.num}　·　Лиц в заявлении — ${r.people.length}　·　Прибытие ${date(r.arrival)}</div>
      <div class="deadlines">${limits(r.dates,c)}</div><small class="muted">Календарь РФ · переносы учтены за 2025–2027 гг.</small></div>`;
    }).join('') || `<div class="card empty"><span class="tile">${icon('folder')}</span><div><b>${archive?'Завершённых заявлений пока нет':'Заявлений в работе пока нет'}</b>
      <div class="muted">${archive?'Здесь будут храниться результаты регистрации.':staff?'Новые заявления появятся здесь после отправки.':'После подачи здесь появится статус заявления.'}</div></div></div>`}
    ${staff?'':`<h2>Как получить услугу</h2><div class="steps">${steps.map(([k,a,b],i)=>`<div class="card"><span class="tile">${icon(k)}</span><small>0${i+1}</small><h3>${a}</h3>${b}</div>`).join('')}</div>`}`);
}
function limits(dates, application=null) {
  const actual = [application?.revisions?.[0]?.preparedOn, application?.result?.created?.slice(0,10)];
  return dates.map((due,i) => {
    const completed = actual[i];
    const late = (completed || state.today) > due;
    const label = i ? 'Учёт · 10 раб. дн.' : 'Подготовка · 5 раб. дн.';
    const status = !i && !completed && application ? 'Дата неизвестна' : completed ? (late ? 'С опозданием' : 'В срок') : (late ? 'Срок истёк' : '');
    const fact = completed ? (i ? 'Учёт ' : 'Готово ') + date(completed) : '';
    return `<div class="deadline">${icon(i?'pin':'calendar')}
      <div>${label}<b>${date(due)}</b>${fact}</div>
      ${status ? `<span class="tag ${late?'warm':'green'}">${status}</span>` : ''}
    </div>`;
  }).join('');
}
let targets=[], requirements=[];
function docFields(key,title,doc) {
  const replace=targets.includes(doc?.id);
  if(replace) title='Обязательная замена · '+title;
  return `<div class="twocol"><label>${title} · номер<input required id="${key}Num" maxlength="80" value="${esc(doc?.number)}"></label>
    <label>${doc?'Заменить файл':'Вложение'}<span class="upload">${icon('upload')}<span>${doc?esc(doc.filename):'Выберите файл'}</span>
    <input type="file" id="${key}File" data-old="${doc?.id||''}" accept=".png,.jpg,.jpeg,.pdf" ${doc&&!replace?'':'required'}></span></label></div>`;
}
document.addEventListener('change', e => {
  const input = e.target;
  if (input.type !== 'file') return;
  const label = input.previousElementSibling;
  const empty = input.files[0]?.size === 0;
  input.setCustomValidity(empty ? 'Пустой файл (0 байт). Выберите другой файл.' : '');
  if (empty) {
    label.textContent = 'Пустой файл (0 байт)';
    label.parentElement.classList.remove('filled');
    warn(input.validationMessage);
    return;
  }
  $('error').hidden = true;
  label.textContent = input.files[0]?.name || (input.dataset.old?'Текущий файл':'Выберите файл');
  label.parentElement.classList.toggle('filled',!!input.files[0]);
});
let extraSerial = 0;
function addExtra(key) {
  const ref = 'extra' + extraSerial++;
  $(key+'Extras').insertAdjacentHTML('beforeend', `<div class="line extra" data-ref="${ref}">
    ${docFields(ref,'Доп. документ')}
    <button class="plain" type="button" onclick="this.closest('.extra').remove()">Убрать вложение</button>
  </div>`);
  $(ref+'Num').focus();
}

function addPerson(person={},docs=[]) {
  const i=serial++, key='p'+i;
  const saved = docs.filter(d=>d.holder===person.id && d.kind==='Дополнительный документ');
  const find=kind=>docs.find(d=>d.holder===person.id && d.kind===kind);
  $('people').insertAdjacentHTML('beforeend',`<section class="card person" id="${key}" data-old="${person.id||''}">
    <div class="row"><h2>${icon('user')} ${i?'Член семьи':'Участник программы'}</h2>
    ${i?`<button type="button" class="plain push" onclick="this.closest('section').remove()">Убрать</button>`:''}</div>
    <label><input type="radio" name="applicant" required ${person.applicant || (!i&&!person.id)?'checked':''}> Подаёт заявление</label>
    <div class="twocol"><label>ФИО<input required maxlength="240" id="${key}Name" value="${esc(person.name)}"></label>
    <label>Дата рождения<input type="date" required id="${key}Birth" max="${state.today}" value="${esc(person.birth)}"></label></div>
    ${docFields(key+'id','Удостоверение',find('Удостоверение'))}
    ${i?docFields(key+'fam','Документ члена семьи',find('Документ члена семьи')):''}
    ${saved.map(d=>targets.includes(d.id)||requirements.includes('number:'+d.id)?`<div class="extra" data-ref="saved${d.id}">${docFields('saved'+d.id,'Доп. документ',d)}</div>`:`<p>Сохранён документ № ${esc(d.number)} · <a href="/file/${d.id}">${esc(d.filename)}</a></p>`).join('')}
    ${requirements.includes('extra:'+person.id)?'<p class="hint warm">Добавьте новый документ для этого человека.</p>':''}
    <div id="${key}Extras"></div>
    <button type="button" class="plain" onclick="addExtra('${key}')">${icon('plus')} Добавить документ этому человеку</button>
  </section>`);
}
function edit(c=null) {
  const r=c?.revisions[0];
  targets=r?.request?.targets||[];
  requirements=r?.request?.requirements||[];
  serial=0;
  show(`<button class="plain" onclick="load()">← В кабинет</button><h1>${c?'Исправление заявления № '+c.id:'Новое заявление'}</h1>
    <form id="form" class="grid"><div><section class="card"><h2>${icon('pin')} Прибытие и свидетельство</h2>
    <div class="twocol"><label>Дата прибытия<input required type="date" id="arrival" max="${state.today}" value="${r?.arrival||state.today}"></label>
    <label>Дата готовности комплекта<input required id="preparedOn" type="date" max="${state.today}" value="${r?.preparedOn||''}"></label></div>
    ${r ? `<p class="muted">Готовность в версии ${r.num} · ${r.preparedOn ? date(r.preparedOn) : 'не указана'}. При исправлении прежняя дата останется в истории.</p>` : ''}
    <div><label>Адрес проживания<input required id="address" maxlength="240" value="${esc(r?.address)}"></label></div>
    ${docFields('cert','Свидетельство',r?.docs.find(d=>!d.holder))}</section>
    <div id="people"></div><button class="light" type="button" onclick="addPerson()">${icon('plus')} Добавить члена семьи</button></div>
    <div class="card sticky">${r?`<div class="hint warm">Запрос № ${r.request.id} · ${esc(r.request.reason)}${requestList(r)}</div>`:''}
    <h2>${icon('calendar')} Сроки от прибытия</h2><p class="muted">Со следующего дня после прибытия по пятидневке РФ. Учтены праздники и переносы 2025–2027 годов. За пределами периода расчёт ориентировочный.</p><div id="dates"></div><hr>
    <h3>Что приложить</h3><p>Общее свидетельство и удостоверение каждого человека. Для членов семьи добавьте подтверждающие документы.</p>
    <p>Чтобы дополнить комплект без замены, нажмите «Добавить документ этому человеку». Можно приложить несколько файлов.</p><p>Учебные PDF, PNG, JPEG от 1 байта до 2 МБ каждый.</p>
    <button class="wide">${r?'Отправить исправления':'Отправить заявление'}</button></div></form>`);
  if (r) r.people.forEach(p=>addPerson(p,r.docs)); else addPerson();
  const showDates=dates=>{
    const preview={...c,revisions:[{preparedOn:$('preparedOn').value}]};
    $('dates').innerHTML=limits(dates,preview);
  };
  $('arrival').onchange=async()=>{
    $('preparedOn').min=$('arrival').value;
    if (!$('arrival').value) { $('dates').innerHTML=''; return; }
    $('dates').innerHTML='';
    const arrival=$('arrival').value;
    const dates=await api('dates',{arrival});
    if ($('arrival').value===arrival) showDates(dates);
  };
  $('preparedOn').onchange=$('arrival').onchange;
  $('arrival').onchange();
  $('form').onsubmit=async e=>{
    e.preventDefault();
    const data={address:$('address').value,arrival:$('arrival').value,preparedOn:$('preparedOn').value,certificate:await fileData('cert'),people:[]};
    for (const section of document.querySelectorAll('.person')) {
      const k=section.id;
      if(section.querySelector('input[type=radio]').checked) data.applicant=data.people.length;
      const p={id:Number(section.dataset.old),name:$(k+'Name').value,birth:$(k+'Birth').value,identity:await fileData(k+'id')};
      if(data.people.length) p.family=await fileData(k+'fam');
      p.extras = [];
      for (const row of section.querySelectorAll('.extra')) {
        p.extras.push(await fileData(row.dataset.ref));
      }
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
    if(file.size===0) throw Error('Пустой файл (0 байт). Выберите другой файл.');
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
function requestList(revision) {
  const request = revision.request;
  if (!request) return '';
  const items = [...request.labels];
  for (const doc of revision.docs) {
    if (request.targets.includes(doc.id)) items.push('Заменить · ' + doc.filename);
  }
  return `<ul>${items.map(item=>`<li>${esc(item)}</li>`).join('')}</ul>`;
}

function requirementGroup(title, options) {
  const rows = Object.entries(options).map(([code, label]) =>
    `<label><input type="checkbox" name="requirement" value="${esc(code)}"> ${esc(label)}</label>`);
  return `<details class="line"><summary>${title}</summary>${rows.join('')}</details>`;
}

function packageView(r) {
  function docs(id) {
    return r.docs.filter(d=>d.holder===id).map(d=>`<div>${r.request?.targets.includes(d.id)?'<b>К замене · </b>':''}${d.kind} № ${esc(d.number)} · <a href="/file/${d.id}">${esc(d.filename)} ↓</a></div>`).join('');
  }
  return `<h2>${icon('folder')} Комплект · версия ${r.num}</h2><p>${esc(r.address)} · прибытие ${date(r.arrival)} · комплект готов ${r.preparedOn?date(r.preparedOn):"—"}</p>
    ${requestList(r)}${docs(null)}${r.people.map(p=>`<div class="line"><b>${esc(p.name)}</b> · ${date(p.birth)}
    <p>${p.participant?'Участник программы':'Член семьи'}${p.applicant?' · Заявитель':''}</p>${docs(p.id)}</div>`).join('')}
    ${r.reply?'Ответ на запрос № '+r.reply:''}`;
}
function decision(c) {
  if(!state.user.officer) return c.status===fix?'<button onclick="edit(current)">Исправить заявление</button>':'';
  if(![wait,review].includes(c.status)) return '';
  const visit=c.status===wait;
  return `<div class="card"><h2>${icon('file')} ${visit?'Личная сверка':'Проверка комплекта'}</h2>
    ${visit?`<label><input id="present" type="checkbox"> Личная явка подтверждена</label>
    <label><input id="matches" type="checkbox"> Оригиналы совпадают со сведениями</label>
    <button onclick="decide('register')">Поставить на учёт</button>`:
    `<label><input type="checkbox" id="verified"> Состав семьи совпадает со свидетельством</label><label>Подразделение и адрес приёма<input id="office" maxlength="240" placeholder="Укажите место явки"></label>
    <button onclick="decide('invite')">Пригласить в УВМ МВД</button>`}
    <hr><h3>Что нужно исправить?</h3>
    <p class="muted">Выберите один или несколько пунктов. Для правки анкеты и добавления справки замена копий не нужна.</p>
    ${requirementGroup('Исправить данные анкеты', c.options.fields)}
    ${requirementGroup('Добавить документ', c.options.extras)}
    <details class="line"><summary>Заменить существующие файлы</summary>
    ${c.revisions[0].docs.map(d=>`<label><input type="checkbox" name="target" value="${d.id}"> ${esc(c.revisions[0].people.find(p=>p.id===d.holder)?.name||'Семья')} · ${esc(d.kind)} № ${esc(d.number)} · ${esc(d.filename)}</label>`).join('')}
    </details><label>Причина возврата<input id="note" maxlength="240" placeholder="Опишите ошибку или назовите нужную справку"></label>
    <button class="light" onclick="decide('correct')">Вернуть на исправление</button></div>`;
}
function decide(action) {
  if(action==='correct' && $('matches')?.checked) return warn('Снимите отметку о совпадении оригиналов');
  run(action,{id:current.id,version:current.version,note:$(action==='invite'?'office':'note')?.value,
    requirements:[...document.querySelectorAll('input[name=requirement]:checked')].map(e=>e.value),
    verified:$('verified')?.checked,targets:[...document.querySelectorAll('input[name=target]:checked')].map(e=>Number(e.value)),
    present:$('present')?.checked,matches:$('matches')?.checked});
}
function detail(id) {
  const c=current=[...state.cases,...state.archive].find(x=>x.id===id), r=c.revisions[0];
  show(`<button class="plain" onclick="load()">← В кабинет</button>
    <div class="row"><h1>Заявление № ${id}</h1>${badge(c.status)}</div>
    <div class="grid"><div>
    ${c.result?`<div class="hero result"><small>${icon('ok')} РЕЗУЛЬТАТ УСЛУГИ　 /　 УЧЕБНЫЙ ОБРАЗЕЦ</small>
    <h1>${c.result.number}</h1><p>Дата постановки на учёт · ${date(c.result.created)}</p>
    ${r.people.map(p=>`<div>✓　${esc(p.name)} · ${date(p.birth)}</div>`).join('')}</div>`:
    `<div class="hint ${c.status===fix?'warm':''}">${esc(c.events.at(-1).details)}</div>`}
    ${decision(c)}<div class="card">${packageView(r)}
    ${c.revisions.slice(1).map(old=>`<details><summary>Предыдущая версия ${old.num}</summary>${packageView(old)}</details>`).join('')}</div></div>
    <div><div class="card"><h2>${icon('calendar')} Сроки от прибытия</h2><p class="muted">Со следующего дня после прибытия по пятидневке РФ. Учтены праздники и переносы 2025–2027 годов. За пределами периода расчёт ориентировочный.</p>${limits(r.dates,c)}</div>
    <div class="card"><h2>${icon('time')} История статусов</h2>${[...c.events].reverse().map(e=>`<div class="event">
    <b>${e.status}</b><p>${esc(e.details)}</p><small>${date(e.created)} · ${e.created.slice(11,16)} · Версия ${e.num}</small></div>`).join('')}</div></div></div>`);
}
load();
