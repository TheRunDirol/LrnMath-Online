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

let usersPage = 1;
let usersRequest = 0;
async function loadUsers() {
  const requestId = ++usersRequest;
  const role = document.querySelector("#role-filter").value;
  const state = document.querySelector("#status-filter").value;
  const search = document.querySelector("#search").value.trim();
  const [sort, direction] = document.querySelector("#users-sort").value.split(":");
  const params = new URLSearchParams({role, status:state, q:search, sort, direction, page:usersPage});
  const result = await api(`/admin/users?${params}`);
  if (requestId !== usersRequest) return;
  const table = el("table"); table.className = "user-admin-table";
  const head = el("thead"), headings = el("tr");
  for (const name of ["Пользователь","Почта","Дата","Роль","Статус","Действия"]) headings.append(el("th",name));
  head.append(headings); table.append(head);
  const rows = el("tbody"); table.append(rows);
  const statusText = document.querySelector("#users-note");
  statusText.textContent = result.total ? `Найдено пользователей: ${result.total}` : "Пользователи не найдены.";
  for (const user of result.items) {
    const row = el("tr"), name = el("input");
    name.value = user.username || ""; name.maxLength = 32; name.setAttribute("aria-label","Никнейм");
    const role = el("select");
    role.setAttribute("aria-label","Роль");
    role.append(new Option("Пользователь","user"),new Option("Администратор","admin")); role.value = user.role;
    const state = el("select");
    state.setAttribute("aria-label","Состояние аккаунта");
    state.append(new Option("Активен","active"),new Option("Заблокирован","blocked")); state.value = user.is_active ? "active" : "blocked";
    const actions = el("td");
    actions.append(button("Сохранить",async () => {
      const active = state.value === "active";
      if ((role.value !== user.role || active !== user.is_active) && !confirm("Сохранить изменение доступа?")) return;
      const body = {role:role.value,is_active:active};
      if (name.value !== (user.username || "")) body.username = name.value;
      await api(`/admin/users/${encodeURIComponent(user.id)}`,{method:"PATCH",body:JSON.stringify(body)});
      await Promise.all([loadUsers(),loadOverview()]);
    }),button("Профиль", () => loadUserDetail(user.id),"button-ghost"));
    for (const content of [name, user.email || "—", user.created_at ? new Date(user.created_at).toLocaleDateString("ru-RU") : "—", role,state]){
      const cell=el("td"); if (typeof content === "string") cell.textContent = content; else cell.append(content); row.append(cell);
    }
    row.append(actions); rows.append(row);
  }
  document.querySelector("#users").replaceChildren(table);
  const pages=Math.max(1, Math.ceil(result.total/result.page_size));
  document.querySelector("#users-page").textContent = `${result.page} / ${pages}`;
  document.querySelector("#users-prev").disabled = result.page <= 1;
  document.querySelector("#users-next").disabled = result.page >= pages;
}
async function loadPlatform() {
  const data = await api("/admin/platform");
  const list = (id, rows, format) => {
    const root = document.querySelector(id);
    root.replaceChildren(...(rows.length ? rows.map(row => el("p",format(row))) : [el("p","Нет данных")]));
  };
  list("#admin-exams",data.exams,row => `${new Date(row.completed_at).toLocaleString("ru-RU")} · ${row.profile} · ${row.verified ? row.score + "%" : "Требуется проверка"}`);
  list("#admin-awards",data.achievements,row => `${row.name} · получено: ${row.count}`);
  list("#admin-pets",data.pets,row => `${row.name} · выбрали: ${row.count}`);
  list("#admin-platform",[data.settings],row => `Email Auth: ${row.email_auth ? "настроен" : "не настроен"} · общее хранилище лимитов: ${row.shared_rate_limits ? "Redis" : "не настроено"}`);
}
async function loadOverview(){
  const d=await api("/admin/overview");
  for(const [selector,value] of [["#ov-users",d.users_total],["#ov-active",d.users_active],["#ov-onboarded",d.users_onboarded],["#ov-confirmed",d.users_confirmed===null?"—":d.users_confirmed],["#ov-learners",d.active_learners],["#ov-registrations",d.registrations_recent],["#ov-xp",d.total_xp],["#ov-exams",d.exam_count],["#ov-subjects",d.subjects_count],["#ov-topics",d.topics_count],["#ov-lessons",d.lessons_published],["#ov-questions",d.questions_count],["#ov-drafts",d.content_drafts]])document.querySelector(selector).textContent=value===null?"—":Number(value??0).toLocaleString("ru-RU");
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
  const [s,t]=await Promise.all([api("/admin/subjects"),api("/admin/topics")]);subjects=s.items;topics=t.items;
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
}
async function start(){if(!config.authConfigured||!config.supabaseUrl||!config.supabasePublishableKey||!window.supabase)throw new Error("Панель управления временно недоступна.");const client=window.supabase.createClient(config.supabaseUrl,config.supabasePublishableKey);const {data,error}=await client.auth.getSession();if(error)throw error;session=data.session;if(!session)throw new Error("Войдите в аккаунт с правами администратора.");const profile=await api("/me");if(profile.role!=="admin"){document.querySelector("main").replaceChildren(el("section","Доступ запрещён. Панель доступна только администраторам."));throw new Error("Недостаточно прав для просмотра панели.");}status.textContent="Администратор · права проверяются сервером при каждой операции.";await Promise.all([loadOverview(),loadUsers(),loadCatalog(),loadPlatform()]);}
document.querySelector("#reload").onclick=()=>Promise.all([loadOverview(),loadUsers(),loadCatalog(),loadPlatform()]).catch(fail);document.querySelector("#search").oninput=()=>loadUsers().catch(fail);document.querySelector("#role-filter").onchange=()=>loadUsers().catch(fail);document.querySelector("#status-filter").onchange=()=>loadUsers().catch(fail);document.querySelector("#topic-search").oninput=()=>loadCatalog().catch(fail);document.querySelector("#topic-subject-filter").onchange=()=>loadCatalog().catch(fail);
document.querySelector("#subject").onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(e.currentTarget));d.position=Number(d.position);try{await api("/admin/subjects",{method:"POST",body:JSON.stringify(d)});e.target.reset();await loadCatalog();}catch(x){fail(x);}};
document.querySelector("#topic").onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(e.currentTarget));d.position=Number(d.position);try{await api("/admin/topics",{method:"POST",body:JSON.stringify(d)});e.target.reset();await loadCatalog();}catch(x){fail(x);}};
for (const id of ["role-filter","status-filter","users-sort","search"]) document.getElementById(id).oninput = () => { usersPage = 1; loadUsers().catch(fail); };
document.querySelector("#users-prev").onclick = () => { usersPage = Math.max(1,usersPage-1); loadUsers().catch(fail); };
document.querySelector("#users-next").onclick = () => { usersPage++; loadUsers().catch(fail); };
start().catch(fail);
