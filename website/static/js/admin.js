const status = document.querySelector("#admin-status");
const config = window.LRNMATH_CONFIG || {};
let session;
let authClient;
const api = async (path, options = {}) => {
  if(authClient){
    const {data,error}=await authClient.auth.getSession();
    if(error)throw error;
    session=data.session;
  }
  if(!session?.access_token)throw new Error("Сессия завершилась. Войдите снова.");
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
  for(const [selector,value] of [["#ov-users",d.users_total],["#ov-active",d.users_active],["#ov-onboarded",d.users_onboarded],["#ov-confirmed",d.users_confirmed],["#ov-learners",d.active_learners],["#ov-registrations",d.registrations_recent],["#ov-xp",d.total_xp],["#ov-exams",d.exam_count]])document.querySelector(selector).textContent=value===null||value===undefined?"Нет данных":Number(value).toLocaleString("ru-RU");
  const extra=[["Дисциплины",d.subjects_count],["Вопросы",d.questions_count],["Активные вопросы",d.questions_published],["Архивированные вопросы",d.questions_archived],["Экзамены",d.exam_definitions_count],["Активные экзамены",d.exam_definitions_active],["Ответы на задания",d.practice_attempts],["Точность проверенных ответов",d.practice_accuracy===null?null:`${d.practice_accuracy}%`]];
  let root=document.querySelector("#overview-extra");
  if(!root){root=el("section");root.id="overview-extra";root.className="admin-overview";document.querySelector("#overview-note").before(root);}
  root.replaceChildren(...extra.map(([label,value])=>{const card=el("article");card.className="metric";card.append(el("span",label),el("strong",value===null||value===undefined?"Нет данных":typeof value==="number"?value.toLocaleString("ru-RU"):value));return card;}));
  const authNote=d.email_verification_available?`Неподтверждённых аккаунтов: ${d.users_unconfirmed}.`:
    "Статус подтверждения Email недоступен: серверу нужен Supabase Secret Key. Число пользователей взято из профилей.";
  document.querySelector("#overview-note").textContent=`${authNote} Обновлено: ${new Date(d.refreshed_at).toLocaleString("ru-RU")} (данные UTC).`;
}
const analyticsMetricIds={page_views:"#analytics-views",unique_visitors:"#analytics-visitors",active_users:"#analytics-active",registrations_today:"#analytics-reg-today",registrations_7d:"#analytics-reg-week",registrations_30d:"#analytics-reg-month",downloads:"#analytics-downloads",profiles_total:"#analytics-profiles"};
function renderAnalyticsChart(rows){
  const root=document.querySelector("#analytics-chart");root.replaceChildren();
  if(!rows?.length){root.append(el("p","История аналитики пока не накоплена."));return;}
  for(const [field,title,color] of [["page_views","Просмотры страниц","#12d8f4"],["registrations","Регистрации","#8b7bff"],["downloads","Загрузки установщика","#42e5ad"]]){
    const figure=el("figure"),caption=el("figcaption",title),svg=document.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox",`0 0 ${Math.max(500,rows.length*44)} 220`);svg.setAttribute("role","img");svg.setAttribute("aria-label",title+" по дням");
    const max=Math.max(1,...rows.map(x=>Number(x[field])||0));
    for(let i=0;i<rows.length;i++){
      const x=16+i*44,value=Number(rows[i][field])||0,height=value?Math.max(2,150*value/max):0;
      const bar=document.createElementNS(svg.namespaceURI,"rect");bar.setAttribute("x",x);bar.setAttribute("y",170-height);bar.setAttribute("width",22);bar.setAttribute("height",height);bar.setAttribute("rx",5);bar.setAttribute("fill",color);bar.setAttribute("opacity",".82");svg.append(bar);
      if(i%Math.max(1,Math.ceil(rows.length/12))===0||i===rows.length-1){const label=document.createElementNS(svg.namespaceURI,"text");label.setAttribute("x",x+11);label.setAttribute("y",195);label.setAttribute("text-anchor","middle");label.textContent=String(rows[i].date||"").slice(5);svg.append(label);}
    }
    figure.append(caption,svg);root.append(figure);
  }
}
async function loadSiteAnalytics(){
  const period=document.querySelector("#analytics-period").value;
  try{
    const d=await api(`/admin/site-analytics?period=${encodeURIComponent(period)}`);
    for(const [key,selector] of Object.entries(analyticsMetricIds)){const node=document.querySelector(selector),value=d.metrics?.[key];node.textContent=value===null||value===undefined?"Нет данных":Number(value).toLocaleString("ru-RU");}
    let extra=document.querySelector("#analytics-extra");
    if(!extra){extra=el("section");extra.id="analytics-extra";extra.className="admin-overview";document.querySelector("#analytics-chart").closest(".admin-analytics-grid").before(extra);}
    extra.replaceChildren(...[["Входы",d.metrics?.logins],["Регистрации (события)",d.metrics?.registration_events],["Активность Desktop",d.metrics?.desktop_activity]].map(([label,value])=>{const card=el("article");card.className="metric";card.append(el("span",label),el("strong",value===null||value===undefined?"Нет данных":Number(value).toLocaleString("ru-RU")));return card;}));
    document.querySelector("#analytics-note").textContent=(d.has_history?"Показаны события, реально записанные сайтом. IP-адреса не собираются.":"История событий ещё не накоплена или миграция аналитики не применена; существующие аккаунты показаны отдельно.")+" Активность Desktop нельзя отделить от других событий без признака источника."+` Обновлено: ${new Date(d.refreshed_at).toLocaleString("ru-RU")} (данные UTC).`;
    renderAnalyticsChart(d.days||[]);
    const renderRows=(selector,items,format,empty)=>{const root=document.querySelector(selector);root.replaceChildren(...(items?.length?items.map(x=>el("p",format(x))):[el("p",empty)]));};
    renderRows("#analytics-registrations",d.latest_registrations,x=>`${x.username||"Ученик"} · ${new Date(x.created_at).toLocaleString("ru-RU")}`,"Регистраций пока нет.");
    renderRows("#analytics-download-list",d.latest_downloads,x=>new Date(x.created_at).toLocaleString("ru-RU"),"Загрузок установщика пока нет.");
  }catch(error){document.querySelector("#analytics-note").textContent=error.message||"Не удалось загрузить аналитику.";for(const selector of Object.values(analyticsMetricIds))document.querySelector(selector).textContent="Нет данных";document.querySelector("#analytics-chart").replaceChildren();throw error;}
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
async function start(){if(!config.authConfigured||!config.supabaseUrl||!config.supabasePublishableKey||!window.supabase)throw new Error("Панель управления временно недоступна.");authClient=window.supabase.createClient(config.supabaseUrl,config.supabasePublishableKey);const {data,error}=await authClient.auth.getSession();if(error)throw error;session=data.session;if(!session)throw new Error("Войдите в аккаунт с правами администратора.");const profile=await api("/me");if(profile.role!=="admin"){document.querySelector("main").replaceChildren(el("section","Доступ запрещён. Панель доступна только администраторам."));throw new Error("Недостаточно прав для просмотра панели.");}status.textContent="Администратор · права проверяются сервером при каждой операции.";await Promise.all([loadOverview(),loadUsers(),loadPlatform(),loadSiteAnalytics()]);}
document.querySelector("#reload").onclick=()=>Promise.all([loadOverview(),loadUsers(),loadPlatform(),loadSiteAnalytics()]).catch(fail);document.querySelector("#search").oninput=()=>loadUsers().catch(fail);document.querySelector("#role-filter").onchange=()=>loadUsers().catch(fail);document.querySelector("#status-filter").onchange=()=>loadUsers().catch(fail);
document.querySelector("#analytics-period").onchange=()=>loadSiteAnalytics().catch(fail);document.querySelector("#analytics-reload").onclick=()=>loadSiteAnalytics().catch(fail);
for (const id of ["role-filter","status-filter","users-sort","search"]) document.getElementById(id).oninput = () => { usersPage = 1; loadUsers().catch(fail); };
document.querySelector("#users-prev").onclick = () => { usersPage = Math.max(1,usersPage-1); loadUsers().catch(fail); };
document.querySelector("#users-next").onclick = () => { usersPage++; loadUsers().catch(fail); };
start().catch(fail);
