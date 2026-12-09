const status = document.querySelector("#admin-status");
const config = window.LRNMATH_CONFIG || {};
let session;
const api = async (path, options = {}) => {
  const response = await fetch("/api/v1" + path, { ...options, headers: { Authorization: `Bearer ${session.access_token}`, "Content-Type": "application/json", ...options.headers } });
  const data = response.status === 204 ? null : await response.json();
  if (!response.ok) throw new Error(data?.error || "Операция не выполнена");
  return data;
};
const el=(tag,text="")=>{const n=document.createElement(tag);n.textContent=text??"";return n;};
const button=(text,fn,kind="secondary")=>{const n=el("button",text);n.type="button";n.className=kind;n.onclick=()=>Promise.resolve(fn()).catch(fail);return n;};
const fail=e=>status.textContent=e.message||String(e);
const replace=(root,items,render)=>root.replaceChildren(...items.map(render));
let subjects=[],topics=[];

async function loadUsers(){
  const params=new URLSearchParams(),roleFilter=document.querySelector("#role-filter").value,statusFilter=document.querySelector("#status-filter").value,term=document.querySelector("#search").value.trim();
  if(roleFilter)params.set("role",roleFilter);if(statusFilter)params.set("status",statusFilter);if(term)params.set("q",term);
  const result=await api(`/admin/users?${params}`),items=result.items,root=document.querySelector("#users");
  document.querySelector("#users-note").textContent=result.email_verification_available?"Почтовый статус получен из Supabase Auth Admin API.":"Статус подтверждения email недоступен: серверный Auth Admin API не настроен или временно недоступен.";
  replace(root,items,user=>{
    const row=el("article");row.className="admin-row admin-user-row";
    const info=el("div");info.className="admin-user-info";
    info.append(el("b",user.username||"Без никнейма"),el("span",user.email||"Email не указан"),el("small",`${user.created_at?new Date(user.created_at).toLocaleDateString("ru-RU"):"Дата неизвестна"} · ${user.email_confirmed_at?"почта подтверждена":result.email_verification_available?"почта не подтверждена":"статус почты неизвестен"} · ${user.onboarding_completed?"настройка завершена":"настройка не завершена"} · питомец: ${user.pet||"не выбран"}`));row.append(info);
    const role=document.createElement("select");for(const [v,title] of [["user","Пользователь"],["admin","Администратор"]]){const o=el("option",title);o.value=v;role.append(o);}role.value=user.role;
    const active=document.createElement("label");active.className="admin-active-switch";const activeInput=document.createElement("input");activeInput.type="checkbox";activeInput.checked=user.is_active;active.append(activeInput,el("span",user.is_active?"Активен":"Заблокирован"));
    row.append(role,active,button("Сохранить",async()=>{if(role.value!==user.role&&(role.value==="admin"||user.role==="admin")&&!confirm(`${role.value==="admin"?"Назначить":"Снять права администратора у"} ${user.email||user.username}?`))return;if(activeInput.checked!==user.is_active&&!activeInput.checked&&!confirm(`Заблокировать ${user.email||user.username}?`))return;await api(`/admin/users/${encodeURIComponent(user.id)}`,{method:"PATCH",body:JSON.stringify({role:role.value,is_active:activeInput.checked})});await Promise.all([loadUsers(),loadOverview()]);}),button("Профиль",()=>loadUserDetail(user.id),"button-ghost"));return row;
  });
}
async function loadOverview(){
  const d=await api("/admin/overview");
  for(const [selector,value] of [["#ov-users",d.users_total],["#ov-active",d.users_active],["#ov-onboarded",d.users_onboarded],["#ov-confirmed",d.users_confirmed===null?"—":d.users_confirmed],["#ov-learners",d.active_learners],["#ov-registrations",d.registrations_recent],["#ov-xp",d.total_xp],["#ov-exams",d.exam_count]])document.querySelector(selector).textContent=Number(value??0).toLocaleString("ru-RU");
  document.querySelector("#overview-note").textContent=d.email_verification_available?`Неподтверждённых аккаунтов: ${d.users_unconfirmed}.`:"Счётчики email доступны после настройки серверного Supabase Secret Key; секрет не передаётся в браузер.";
}
async function loadUserDetail(id){
  const d=await api(`/admin/users/${encodeURIComponent(id)}`),root=document.querySelector("#user-detail");root.hidden=false;root.replaceChildren();
  root.append(el("h3",`Профиль: ${d.profile.username||d.profile.email}`),el("p",`${d.profile.email} · роль: ${d.profile.role} · ${d.profile.is_active?"активен":"заблокирован"} · регистрация ${d.profile.created_at||"не указана"}`),el("p",`${d.profile.email_verification_available?(d.profile.email_confirmed_at?"Email подтверждён":"Email не подтверждён"):"Статус подтверждения Email недоступен"} · onboarding ${d.profile.onboarding_completed?"завершён":"не завершён"}`),el("p",`Последняя активность: ${d.last_activity||"нет данных"}`),el("p",`Синхронизация: последнее принятое событие ${d.sync_status.last_server_event||"отсутствует"} · облачных событий ${d.sync_status.accepted_event_count}`),el("p",`Опыт: ${d.xp} XP · уровень ${d.level} · питомец: ${d.pet.name} (${d.pet.type})`),el("h4","Прогресс по дисциплинам и темам"));
  for(const p of d.progress)root.append(el("p",`${p.subject_id} / ${p.topic_id}: ${p.progress}%${p.completed?" · завершено":""}`));
  root.append(el("h4","Завершённые уроки"));for(const x of d.completed_lessons)root.append(el("p",`${x.lesson_id} · ${x.completed_at}${x.is_historical?" · перенесено":""}`));
  root.append(el("h4","Экзамены"));for(const x of d.exams)root.append(el("p",`${x.completed_at}: ${x.correct_answers}/${x.total_questions}, результат ${x.score}`));
  root.append(el("h4","История попыток"));for(const x of d.attempts)root.append(el("p",`${x.created_at}: ${x.subject} / ${x.topic} · ${x.prompt} · ответ: ${x.answer}${x.verified?"":" · не проверено сервером"}`));
  root.append(el("h4","Подтверждённые ответы"));for(const x of d.answers)root.append(el("p",`${x.created_at}: вопрос ${x.question_id} · ответ ${JSON.stringify(x.answer)} · ${x.is_correct?"верно":"ошибка"}`));
  root.append(el("h4","Работа над ошибками"));for(const x of d.mistakes)root.append(el("p",`${x.subject} / ${x.topic}: ${x.prompt} · ${x.status==="resolved"?"разобрано":x.status==="later"?"отложено":"требует повторения"} · пропусков: ${x.times_missed||1}`));
  root.append(el("h4","Достижения"));for(const x of d.achievements)root.append(el("p",`${x.id} · получено ${x.earned_at}`));
  root.append(el("h4","Заметки"));for(const x of d.notes)root.append(el("p",`${x.title}: ${x.content}`));
  const filters=document.createElement("div");filters.className="inline-form";const type=document.createElement("select");for(const value of ["","profile","settings","progress","lesson_complete","attempt","exam","note","mistake","topic_reset","xp","achievement"]){const o=el("option",value||"Все события");o.value=value;type.append(o);}const after=document.createElement("input");after.type="datetime-local";const before=document.createElement("input");before.type="datetime-local";const events=el("div");
  const refresh=async()=>{const params=new URLSearchParams();if(type.value)params.set("type",type.value);if(after.value)params.set("after",new Date(after.value).toISOString());if(before.value)params.set("before",new Date(before.value).toISOString());const result=await api(`/admin/users/${encodeURIComponent(id)}/activity?${params}`);replace(events,result.items,x=>el("p",`${x.occurred_at} · ${x.type}`));};
  filters.append(type,after,before,button("Фильтровать историю",refresh));root.append(el("h4","Фильтр истории активности"),filters,events);await refresh();
}
async function loadCatalog(){
  const [s,t,l,q]=await Promise.all([api("/admin/subjects"),api("/admin/topics"),api("/admin/lessons"),api("/admin/questions")]);subjects=s.items;topics=t.items;
  for(const selector of ["#topic [name=subject_id]"]){const select=document.querySelector(selector);select.replaceChildren(...subjects.map(x=>{const o=el("option",x.name);o.value=x.id;return o;}));}
  const subjectFilter=document.querySelector("#topic-subject-filter"),selectedSubject=subjectFilter.value;subjectFilter.replaceChildren(el("option","Все дисциплины"),...subjects.map(x=>{const o=el("option",x.name);o.value=x.id;return o;}));subjectFilter.value=selectedSubject;
  for(const filter of document.querySelectorAll(".editor-subject")){
    const previous=filter.value;
    filter.replaceChildren(...subjects.map(x=>new Option(x.name,x.id)));
    if(subjects.some(x=>x.id===previous))filter.value=previous;
    const select=filter.form.elements.topic_id;
    filter.onchange=()=>select.replaceChildren(...topics.filter(x=>x.subject_id===filter.value).map(x=>new Option(x.name,x.id)));
    filter.onchange();
  }
  replace(document.querySelector("#subjects"),subjects,x=>{const row=el("article");row.className="admin-row";row.append(el("span",`${x.position}. ${x.name} · ${x.id}`),button("Изменить",async()=>{const name=prompt("Название",x.name);if(name===null)return;const description=prompt("Описание",x.description);if(description===null)return;const position=Number(prompt("Позиция",x.position));await api(`/admin/subjects/${encodeURIComponent(x.id)}`,{method:"PATCH",body:JSON.stringify({name,description,position})});await loadCatalog();}),button(x.is_active?"Снять с публикации":"Опубликовать",async()=>{if(x.is_active)await api(`/admin/subjects/${encodeURIComponent(x.id)}`,{method:"DELETE"});else await api(`/admin/subjects/${encodeURIComponent(x.id)}`,{method:"PATCH",body:JSON.stringify({is_active:true})});await loadCatalog();}));return row;});
  const topicQuery=document.querySelector("#topic-search").value.trim().toLocaleLowerCase(),topicSubject=subjectFilter.value;
  replace(document.querySelector("#topics"),topics.filter(x=>(!topicSubject||x.subject_id===topicSubject)&&`${x.name} ${x.id} ${x.subject_id}`.toLocaleLowerCase().includes(topicQuery)),x=>{const row=el("article");row.className="admin-row";row.append(el("span",`${x.subject_id} · ${x.position}. ${x.name} · ${x.id}${x.is_active?"":" · скрыта"}`),button("Изменить",async()=>{const name=prompt("Название темы",x.name);if(name===null)return;const description=prompt("Описание",x.description);if(description===null)return;const position=Number(prompt("Позиция",x.position));const subject_id=prompt("ID дисциплины",x.subject_id);if(subject_id===null)return;await api(`/admin/topics/${encodeURIComponent(x.id)}`,{method:"PATCH",body:JSON.stringify({name,description,position,subject_id})});await loadCatalog();}),button(x.is_active?"Скрыть тему":"Опубликовать тему",async()=>{if(x.is_active)await api(`/admin/topics/${encodeURIComponent(x.id)}`,{method:"DELETE"});else await api(`/admin/topics/${encodeURIComponent(x.id)}`,{method:"PATCH",body:JSON.stringify({is_active:true})});await loadCatalog();}));return row;});
  replace(document.querySelector("#lessons"),l.items,x=>{const row=el("article");row.className="admin-row";row.append(el("span",`${x.title} · ${x.topic_id} · ${x.is_published?"опубликован":"черновик"} · ${x.content_status}`),button("Редактировать",async()=>{const title=prompt("Заголовок",x.title);if(title===null)return;const topic_id=prompt("ID темы",x.topic_id);if(topic_id===null)return;const raw=prompt("Содержимое JSON",JSON.stringify(x.content,null,2));if(raw===null)return;let content;try{content=JSON.parse(raw);}catch{throw new Error("Содержимое должно быть корректным JSON");}const position=Number(prompt("Позиция",x.position));const is_published=confirm("Опубликовать урок?");await api(`/admin/lessons/${encodeURIComponent(x.id)}`,{method:"PATCH",body:JSON.stringify({title,topic_id,content,position,is_published})});await loadCatalog();}),button(x.is_published?"Снять с публикации":"Опубликовать",async()=>{await api(`/admin/lessons/${encodeURIComponent(x.id)}`,{method:"PATCH",body:JSON.stringify({is_published:!x.is_published})});await loadCatalog();}),button("Удалить",async()=>{if(confirm(`Удалить урок «${x.title}»?`)){await api(`/admin/lessons/${encodeURIComponent(x.id)}`,{method:"DELETE"});await loadCatalog();}}));return row;});
  replace(document.querySelector("#questions"),q.items,x=>{const row=el("article");row.className="admin-row";row.append(el("span",`${x.id} · ${x.topic_id} · ${x.question_type} · ${x.is_active?"опубликован":"черновик"}`),button("Изменить",async()=>{const topic_id=prompt("ID темы",x.topic_id);if(topic_id===null)return;const question_text=prompt("Условие",x.question_text);if(question_text===null)return;const question_type=prompt("Тип: choice, multi_choice, numeric, short_text",x.question_type);if(question_type===null)return;const difficulty=prompt("Сложность: easy, medium, hard",x.difficulty);if(difficulty===null)return;const answer=prompt("Ключ ответа (JSON)",JSON.stringify(x.answer_key));if(answer===null)return;let answer_key;try{answer_key=JSON.parse(answer);}catch{throw new Error("Ключ должен быть JSON");}const hint=prompt("Подсказка",x.hint);if(hint===null)return;const explanation=prompt("Объяснение",x.explanation);if(explanation===null)return;const points=Number(prompt("Награда XP (0–100)",x.points));const optionsRaw=prompt("Варианты ответа, по одному на строку",x.options.join("\n"));if(optionsRaw===null)return;const image_url=prompt("URL изображения (пусто — без изображения)",x.image_url||"");if(image_url===null)return;const formulasRaw=prompt("Формулы JSON",JSON.stringify(x.formulas||[]));if(formulasRaw===null)return;let formulas;try{formulas=JSON.parse(formulasRaw);}catch{throw new Error("Формулы должны быть корректным JSON");}const is_active=confirm("Опубликовать вопрос?");await api(`/admin/questions/${encodeURIComponent(x.id)}`,{method:"PATCH",body:JSON.stringify({topic_id,question_text,question_type,difficulty,answer_key,hint,explanation,points,image_url:image_url||null,formulas,options:optionsRaw.split("\n").filter(Boolean),is_active})});await loadCatalog();}),button("Снять с публикации",async()=>{await api(`/admin/questions/${encodeURIComponent(x.id)}`,{method:"DELETE"});await loadCatalog();}));return row;});
}
async function start(){if(!config.authConfigured||!config.supabaseUrl||!config.supabasePublishableKey||!window.supabase)throw new Error("Панель управления временно недоступна.");const client=window.supabase.createClient(config.supabaseUrl,config.supabasePublishableKey);const {data,error}=await client.auth.getSession();if(error)throw error;session=data.session;if(!session)throw new Error("Войдите в аккаунт с правами администратора.");const profile=await api("/me");if(profile.role!=="admin"){document.querySelector("main").replaceChildren(el("section","Доступ запрещён. Панель доступна только администраторам."));throw new Error("Недостаточно прав для просмотра панели.");}status.textContent="Администратор · права проверяются сервером при каждой операции.";await Promise.all([loadOverview(),loadUsers(),loadCatalog()]);}
document.querySelector("#reload").onclick=()=>Promise.all([loadOverview(),loadUsers(),loadCatalog()]).catch(fail);document.querySelector("#search").oninput=()=>loadUsers().catch(fail);document.querySelector("#role-filter").onchange=()=>loadUsers().catch(fail);document.querySelector("#status-filter").onchange=()=>loadUsers().catch(fail);document.querySelector("#topic-search").oninput=()=>loadCatalog().catch(fail);document.querySelector("#topic-subject-filter").onchange=()=>loadCatalog().catch(fail);
document.querySelector("#subject").onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(e.currentTarget));d.position=Number(d.position);try{await api("/admin/subjects",{method:"POST",body:JSON.stringify(d)});e.target.reset();await loadCatalog();}catch(x){fail(x);}};
document.querySelector("#topic").onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(e.currentTarget));d.position=Number(d.position);try{await api("/admin/topics",{method:"POST",body:JSON.stringify(d)});e.target.reset();await loadCatalog();}catch(x){fail(x);}};
document.querySelector("#lesson").onsubmit=async e=>{e.preventDefault();const f=new FormData(e.currentTarget),d=Object.fromEntries(f);try{d.content=JSON.parse(d.content);d.position=Number(d.position);d.is_published=f.get("is_published")==="on";await api("/admin/lessons",{method:"POST",body:JSON.stringify(d)});e.target.reset();await loadCatalog();}catch(x){fail(x instanceof SyntaxError?new Error("Содержимое урока должно быть корректным JSON"):x);}};
document.querySelector("#lesson-preview").onclick=()=>{const f=new FormData(document.querySelector("#lesson")),card=document.querySelector("#lesson-preview-card");try{const c=JSON.parse(f.get("content"));card.hidden=false;card.replaceChildren(el("h3",f.get("title")||"Предпросмотр урока"),el("p",c.definition||c.explanation||"Теория пока не заполнена"),el("p",`Формул: ${(c.formulas||[]).length} · разобранных примеров: ${(c.examples||[]).length} · упражнений: ${(c.practice_tasks||[]).length}`));}catch{fail(new Error("Содержимое урока должно быть корректным JSON"));}};
document.querySelector("#preview").onclick=()=>{const f=new FormData(document.querySelector("#question")),card=document.querySelector("#preview-card");card.hidden=false;card.replaceChildren(el("h3",f.get("question_text")),el("p",`Тип: ${f.get("question_type")} · сложность: ${f.get("difficulty")}`),el("p",f.get("options")),el("p",`Подсказка: ${f.get("hint")}`));};
document.querySelector("#question").onsubmit=async e=>{e.preventDefault();const f=new FormData(e.currentTarget),d=Object.fromEntries(f);try{d.answer_key=JSON.parse(d.answer_key);d.formulas=JSON.parse(d.formulas||"[]");d.points=Number(d.points);d.is_active=f.get("is_active")==="on";d.options=d.options.split("\n").map(x=>x.trim()).filter(Boolean);await api("/admin/questions",{method:"POST",body:JSON.stringify(d)});e.target.reset();await loadCatalog();}catch(x){fail(x instanceof SyntaxError?new Error("Ключ ответа и формулы должны быть корректным JSON"):x);}};
start().catch(fail);

async function encodePhoto(file) {
  if (file.size > 12000000) throw Error("Выберите изображение до 12 МБ");
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1,1200/bitmap.width,1200/bitmap.height);
  const canvas = document.createElement("canvas");
  canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));
  const ctx=canvas.getContext("2d");ctx.fillStyle="white";ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);bitmap.close();
  const result=canvas.toDataURL("image/jpeg",0.82);
  if(result.length>600000)throw Error("Уменьшите размер изображения");
  return result;
}
for (const [id,field] of [["question-photo","image_url"],["lesson-photos","content"]]) {
  const input=document.getElementById(id);
  input.onchange=async()=>{
    const form=input.form, target=form.elements[field], submit=form.querySelector("button:not([type=button]):last-of-type");
    submit.disabled=true;
    try {
      const files=[...input.files];
      if(files.length>3)throw Error("Выберите до трёх иллюстраций");
      const images=await Promise.all(files.map(encodePhoto));
      target.value=field==="image_url"?(images[0]||""):JSON.stringify({...JSON.parse(target.value),images},null,2);
    } catch(error){fail(error)} finally{submit.disabled=false}
  };
}
for(const [button,card,form] of [["preview","preview-card","question"],["lesson-preview","lesson-preview-card","lesson"]]){
  document.getElementById(button).addEventListener("click",()=>{
    const fields=document.getElementById(form).elements;
    let images;try{images=fields.image_url?[fields.image_url.value]:JSON.parse(fields.content.value).images||[]}catch{return}
    for(const src of images.filter(s=>typeof s==="string" && (s.startsWith("data:image/jpeg;base64,")||s.startsWith("https://")))){
      const img=new Image();img.src=src;img.alt="Иллюстрация";img.style.cssText="max-width:100%;max-height:480px;object-fit:contain";document.getElementById(card).append(img)
    }
  });
}
