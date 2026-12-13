const status = document.querySelector("#admin-status");
const config = window.LRNMATH_CONFIG || {};
let session;
let authClient;
let currentAdminRole = "";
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
const aiOperationLabels={ai_practice:"ИИ-практика",ai_practice_batch:"Генерация заданий",ai_practice_validation:"Проверка заданий",structured_generation:"Создание учебного материала"};
const aiErrorLabels={missing_key:"Не настроен доступ к ИИ",invalid_key:"Не удалось проверить доступ к ИИ",permissions:"Недостаточно прав у провайдера",invalid_model_format:"Неверно указан идентификатор модели",model_unavailable:"Выбранная модель недоступна",rate_limit_or_quota:"Достигнут лимит запросов",timeout:"Истекло время ожидания",invalid_json:"Ответ не удалось обработать",math_validation:"Задание не прошло математическую проверку",local_save:"Не удалось сохранить результат",api_or_operation_error:"Не удалось завершить операцию",network_error:"Ошибка соединения",provider_error:"Ошибка сервиса ИИ",empty_response:"Пустой ответ сервиса",rate_limited:"Временно ограничены запросы",authentication_error:"Не удалось проверить доступ",unknown:"Непредвиденная ошибка"};
const roleLabels={super_admin:"Супер-администратор",admin:"Администратор",moderator:"Модератор",analyst:"Аналитик",user:"Ученик",student:"Ученик",teacher:"Преподаватель"};
const button=(text,fn,kind="secondary")=>{const n=el("button",text);n.type="button";n.className=kind;n.onclick=()=>Promise.resolve(fn()).catch(fail);return n;};
const fail=e=>status.textContent=window.LrnMathErrors.message(e,"Не удалось выполнить действие. Попробуйте снова.");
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
  for (const name of ["Пользователь","Почта","Дата регистрации","Последняя активность","XP / уровень","Роль","Статус","Действия"]) headings.append(el("th",name));
  head.append(headings); table.append(head);
  const rows = el("tbody"); table.append(rows);
  const statusText = document.querySelector("#users-note");
  statusText.textContent = result.total ? `Найдено пользователей: ${result.total}` : "Пользователи не найдены.";
  for (const user of result.items) {
    const row = el("tr"), name = el("input");
    name.value = user.username || ""; name.maxLength = 32; name.setAttribute("aria-label","Никнейм");
    const role = el("select");
    role.setAttribute("aria-label","Роль");
    for(const [label,value] of [["Пользователь","user"],["Модератор","moderator"],["Аналитик","analyst"],["Администратор","admin"],["Супер-администратор","super_admin"]])role.append(new Option(label,value)); role.value = user.role;
    const state = el("select");
    state.setAttribute("aria-label","Состояние аккаунта");
    state.append(new Option("Активен","active"),new Option("Заблокирован","blocked")); state.value = user.is_active ? "active" : "blocked";
    name.disabled=currentAdminRole==="moderator"||currentAdminRole==="analyst"||Boolean(user.deleted_at);
    role.disabled=currentAdminRole==="moderator"||currentAdminRole==="analyst"||Boolean(user.deleted_at)||(currentAdminRole==="admin"&&["admin","super_admin"].includes(user.role));
    state.disabled=currentAdminRole==="analyst"||Boolean(user.deleted_at);
    const actions = el("td");
    actions.append(button("Сохранить",async () => {
      const active = state.value === "active";
      if(currentAdminRole==="analyst")return;
      const accessChanged=role.value!==user.role||active!==user.is_active;
      if(accessChanged&&!confirm("Сохранить изменение доступа?"))return;
      const reason=accessChanged?prompt("Укажите причину изменения роли или статуса:"):"";
      if(accessChanged&&!reason?.trim())return;
      if(currentAdminRole==="moderator"){
        if(active!==user.is_active)await api(`/admin/users/${encodeURIComponent(user.id)}/status`,{method:"PATCH",body:JSON.stringify({is_active:active,reason})});
      }else{
        const body = {role:role.value,is_active:active};
        if(accessChanged)body.reason=reason.trim();
        if (name.value !== (user.username || "")) body.username = name.value;
        await api(`/admin/users/${encodeURIComponent(user.id)}`,{method:"PATCH",body:JSON.stringify(body)});
      }
      await Promise.all([loadUsers(),loadOverview()]);
    }),button("Профиль", () => loadUserDetail(user.id),"button-ghost"));
    const identity=el("div");identity.className="admin-user-identity";
    if(user.avatar_url){const avatar=document.createElement("img");avatar.src=user.avatar_url;avatar.alt="";avatar.loading="lazy";avatar.referrerPolicy="no-referrer";identity.append(avatar);}
    const identityText=el("div");identityText.append(name,el("small",`ID: ${user.id}`));identity.append(identityText);
    for (const content of [identity, user.email || "—", user.created_at ? LrnDates.formatDateTime(user.created_at) : "—", user.last_activity ? LrnDates.formatDateTime(user.last_activity) : "Нет данных", `${Number(user.xp||0).toLocaleString("ru-RU")} XP · уровень ${user.level||1}`, role,state]){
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
  list("#admin-exams",data.exams,row => `${LrnDates.formatDateTime(row.completed_at)} · ${row.profile} · ${row.verified ? row.score + "%" : "Требуется проверка"}`);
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
    "Статус подтверждения Email временно недоступен. Число пользователей показано по данным профилей.";
  document.querySelector("#overview-note").textContent=`${authNote} Обновлено: ${LrnDates.formatDateTime(d.refreshed_at)}`;
}
const analyticsMetricIds={page_views:"#analytics-views",unique_visitors:"#analytics-visitors",active_users:"#analytics-active",registrations_today:"#analytics-reg-today",registrations_7d:"#analytics-reg-week",registrations_30d:"#analytics-reg-month",downloads:"#analytics-downloads",profiles_total:"#analytics-profiles"};
function renderAnalyticsChart(rows){
  const root=document.querySelector("#analytics-chart");root.replaceChildren();
  if(!rows?.length){root.append(el("p","История аналитики пока не накоплена."));return;}
  for(const [field,title,color] of [["page_views","Просмотры страниц","#12d8f4"],["registrations","Регистрации","#8b7bff"],["downloads","Загрузки установщика","#42e5ad"],["learning_events","Учебные события","#ffbd59"],["learning_seconds","Время обучения, секунды","#42e5ad"]]){
    const figure=el("figure"),caption=el("figcaption",title),svg=document.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox",`0 0 ${Math.max(500,rows.length*44)} 220`);svg.setAttribute("role","img");svg.setAttribute("aria-label",title+" по дням");
    const max=Math.max(1,...rows.map(x=>Number(x[field])||0));
    for(let i=0;i<rows.length;i++){
      const x=16+i*44,value=Number(rows[i][field])||0,height=value?Math.max(2,150*value/max):0;
      const bar=document.createElementNS(svg.namespaceURI,"rect");bar.setAttribute("x",x);bar.setAttribute("y",170-height);bar.setAttribute("width",22);bar.setAttribute("height",height);bar.setAttribute("rx",5);bar.setAttribute("fill",color);bar.setAttribute("opacity",".82");svg.append(bar);
      if(i%Math.max(1,Math.ceil(rows.length/12))===0||i===rows.length-1){const label=document.createElementNS(svg.namespaceURI,"text");label.setAttribute("x",x+11);label.setAttribute("y",195);label.setAttribute("text-anchor","middle");label.textContent=LrnDates.formatPeriod(String(rows[i].date||""));svg.append(label);}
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
    const formatDuration=seconds=>{const mins=Math.floor((Number(seconds)||0)/60),hours=Math.floor(mins/60);return hours?`${hours} ч ${mins%60} мин`:`${mins} мин`;};
    extra.replaceChildren(...[["Входы",d.metrics?.logins],["Проверенные ответы",d.metrics?.learning_answers],["Верно",d.metrics?.correct_answers],["Неверно",d.metrics?.incorrect_answers],["Завершённые экзамены",d.metrics?.completed_exams],["Средний результат экзамена",d.metrics?.average_exam_score==null?null:`${d.metrics.average_exam_score}%`],["Время обучения",d.metrics?.learning_seconds==null?null:formatDuration(d.metrics.learning_seconds)],["Среднее время на активного ученика",d.metrics?.average_learning_seconds==null?null:formatDuration(d.metrics.average_learning_seconds)]].map(([label,value])=>{const card=el("article");card.className="metric";card.append(el("span",label),el("strong",value===null||value===undefined?"Нет данных":typeof value==="number"?value.toLocaleString("ru-RU"):value));return card;}));
    let popular=document.querySelector("#analytics-popular");if(!popular){popular=el("section");popular.id="analytics-popular";popular.className="analytics-list";document.querySelector("#analytics-chart").after(popular);}
    popular.replaceChildren(el("h3","Популярные темы по числу ответов"),...(d.popular_topics?.length?d.popular_topics.map(item=>el("p",`${item.topic} · ${item.attempts} ответов`)):[el("p","За выбранный период нет данных по активным вопросам.")]));
    document.querySelector("#analytics-note").textContent=(d.has_history?"Показаны реальные события сайта и учебные записи аккаунтов.":"История просмотров ещё не накоплена; учебные метрики рассчитываются по сохранённым ответам и активности.")+` Время учитывается только при активной вкладке Website. Обновлено: ${LrnDates.formatDateTime(d.refreshed_at)}`;
    renderAnalyticsChart(d.days||[]);
    const renderRows=(selector,items,format,empty)=>{const root=document.querySelector(selector);root.replaceChildren(...(items?.length?items.map(x=>el("p",format(x))):[el("p",empty)]));};
    renderRows("#analytics-registrations",d.latest_registrations,x=>`${x.username||"Ученик"} · ${LrnDates.formatDateTime(x.created_at)}`,"Регистраций пока нет.");
    renderRows("#analytics-download-list",d.latest_downloads,x=>LrnDates.formatDateTime(x.created_at),"Загрузок установщика пока нет.");
  }catch(error){document.querySelector("#analytics-note").textContent=window.LrnMathErrors.message(error,"Не удалось загрузить аналитику.");for(const selector of Object.values(analyticsMetricIds))document.querySelector(selector).textContent="Нет данных";document.querySelector("#analytics-chart").replaceChildren();throw error;}
}
async function loadAiDiagnostics(){
  const period=document.querySelector("#ai-period").value;
  const operation=document.querySelector("#ai-operation").value;
  const statusFilter=document.querySelector("#ai-status-filter").value;
  const params=new URLSearchParams({period});
  if(operation)params.set("operation",operation);
  if(statusFilter)params.set("status",statusFilter);
  const note=document.querySelector("#ai-diagnostics-note");
  try{
    const data=await api(`/admin/ai-analytics?${params}`);
    const operationSelect=document.querySelector("#ai-operation"),previous=operationSelect.value;
    const options=[new Option("Все операции","") ,...(data.operations||[]).map(value=>new Option(value,value))];
    operationSelect.replaceChildren(...options);
    if((data.operations||[]).includes(previous))operationSelect.value=previous;
    for(const [id,value] of [["#ai-total",data.total],["#ai-success",data.successes],["#ai-failure",data.failures]])document.querySelector(id).textContent=Number(value||0).toLocaleString("ru-RU");
    document.querySelector("#ai-duration").textContent=data.average_duration_ms==null?"Нет данных":`${(data.average_duration_ms/1000).toFixed(1)} с`;
    const root=document.querySelector("#ai-diagnostic-rows");
    root.replaceChildren(...((data.items||[]).length?data.items.map(item=>{
      const row=el("article");row.className="exam-row";
      row.append(el("b",`${aiOperationLabels[item.operation]||"Операция ИИ"} · ${item.status==="success"?"успешно":"ошибка"}`));
      row.append(el("small",`${item.model||"модель не указана"} · ${item.error_type?(aiErrorLabels[item.error_type]||"Не удалось завершить операцию"):"без ошибки"} · ${LrnDates.formatDateTime(item.occurred_at)}`));
      return row;
    }):[el("p",data.has_data?"Нет событий для выбранных фильтров.":"Диагностические события ещё не синхронизированы.")]));
    note.textContent=`Показаны синхронизированные записи Desktop · последние ${data.items?.length||0} событий · обновлено ${LrnDates.formatDateTime(data.refreshed_at)}`;
  }catch(error){note.textContent=window.LrnMathErrors.message(error,"Не удалось загрузить диагностику.");for(const id of ["#ai-total","#ai-success","#ai-failure","#ai-duration"])document.querySelector(id).textContent="Нет данных";document.querySelector("#ai-diagnostic-rows").replaceChildren();throw error;}
}
async function loadUserDetail(id){
  const d=await api(`/admin/users/${encodeURIComponent(id)}`),root=document.querySelector("#user-detail");root.hidden=false;root.replaceChildren();
  root.append(el("h3",`Профиль: ${d.profile.username||d.profile.email}`),el("p",`${d.profile.email} · роль: ${roleLabels[d.profile.role]||"Пользователь"} · ${d.profile.is_active?"активен":"заблокирован"} · регистрация ${LrnDates.formatDateTime(d.profile.created_at,"не указана")}`),el("p",`${d.profile.email_verification_available?(d.profile.email_confirmed_at?"Email подтверждён":"Email не подтверждён"):"Статус подтверждения Email недоступен"} · первичная настройка ${d.profile.onboarding_completed?"завершена":"не завершена"}`),el("p",`Последняя активность: ${LrnDates.formatDateTime(d.last_activity,"нет данных")}`),el("p",`Синхронизация: последнее принятое событие ${LrnDates.formatDateTime(d.sync_status.last_server_event,"отсутствует")} · облачных событий ${d.sync_status.accepted_event_count}`),el("p",`Опыт: ${d.xp} XP · уровень ${d.level} · питомец: ${d.pet.name} (${d.pet.type})`),el("h4","Прогресс по дисциплинам и темам"));
  if(d.profile.block_reason)root.insertBefore(el("p",`Причина блокировки: ${d.profile.block_reason}`),root.children[1]);
  if(currentAdminRole!=="analyst"){
    const actions=el("div");actions.className="dashboard-actions";
    actions.append(button("Изменить XP",async()=>{const amount=Number(prompt("Изменение XP (может быть отрицательным):"));if(!Number.isInteger(amount)||!amount)return;const reason=prompt("Причина корректировки XP:");if(!reason?.trim())return;await api(`/admin/users/${encodeURIComponent(id)}/xp`,{method:"POST",body:JSON.stringify({amount,reason,idempotency_key:crypto.randomUUID()})});await loadUserDetail(id);await loadUsers();}));
    if(d.profile.deleted_at)actions.append(button("Восстановить аккаунт",async()=>{const reason=prompt("Причина восстановления:");if(reason?.trim()){await api(`/admin/users/${encodeURIComponent(id)}/restore`,{method:"POST",body:JSON.stringify({reason})});await loadUserDetail(id);await loadUsers();}}));
    else actions.append(button("Мягко удалить аккаунт",async()=>{const confirmation=prompt(`Для подтверждения введите ID: ${id}`);if(confirmation!==id)return;const reason=prompt("Причина удаления:");if(!reason?.trim())return;await api(`/admin/users/${encodeURIComponent(id)}/soft-delete`,{method:"POST",body:JSON.stringify({reason})});await loadUserDetail(id);await loadUsers();}));
    actions.append(button("Сбросить учебный прогресс",async()=>{const confirmation=prompt(`Для подтверждения введите ID: ${id}`);if(confirmation!==id)return;const reason=prompt("Причина сброса:");if(!reason?.trim())return;await api(`/admin/users/${encodeURIComponent(id)}/progress-reset`,{method:"POST",body:JSON.stringify({confirm_user_id:id,reason})});await loadUserDetail(id);}));
    root.append(actions);
  }
  for(const p of d.progress)root.append(el("p",`${p.subject_id} / ${p.topic_id}: ${p.progress}%${p.completed?" · завершено":""}`));
  root.append(el("h4","Завершённые уроки"));for(const x of d.completed_lessons)root.append(el("p",`${x.lesson_id} · ${LrnDates.formatDateTime(x.completed_at)}${x.is_historical?" · перенесено":""}`));
  root.append(el("h4","Экзамены"));for(const x of d.exams)root.append(el("p",`${LrnDates.formatDateTime(x.completed_at)}: ${x.correct_answers}/${x.total_questions}, результат ${x.score}`));
  root.append(el("h4","История попыток"));for(const x of d.attempts)root.append(el("p",`${LrnDates.formatDateTime(x.created_at)}: ${x.subject} / ${x.topic} · ${x.prompt} · ответ: ${x.answer}${x.verified?"":" · не проверено сервером"}`));
  root.append(el("h4","Подтверждённые ответы"));for(const x of d.answers)root.append(el("p",`${LrnDates.formatDateTime(x.created_at)}: вопрос ${x.question_id} · ответ ${JSON.stringify(x.answer)} · ${x.is_correct?"верно":"ошибка"}`));
  root.append(el("h4","Работа над ошибками"));for(const x of d.mistakes)root.append(el("p",`${x.subject} / ${x.topic}: ${x.prompt} · ${x.status==="resolved"?"разобрано":x.status==="later"?"отложено":"требует повторения"} · пропусков: ${x.times_missed||1}`));
  root.append(el("h4","Достижения"));for(const x of d.achievements)root.append(el("p",`${x.id} · получено ${LrnDates.formatDate(x.earned_at)}`));
  root.append(el("h4","История XP"));
  if(d.xp_history?.length){for(const x of d.xp_history)root.append(el("p",`${x.amount>0?"+":""}${x.amount} XP · ${x.reason} · ${LrnDates.formatDateTime(x.created_at)}${x.is_historical?" · историческая запись":""}`));}
  else root.append(el("p","Начисления XP ещё не записывались."));
  root.append(el("h4","Заметки"));for(const x of d.notes)root.append(el("p",`${x.title}: ${x.content}`));
  const filters=document.createElement("div");filters.className="inline-form";const type=document.createElement("select");for(const value of ["","profile","settings","progress","lesson_complete","attempt","exam","note","mistake","topic_reset","xp","achievement"]){const o=el("option",value||"Все события");o.value=value;type.append(o);}const after=document.createElement("input");after.type="datetime-local";const before=document.createElement("input");before.type="datetime-local";const events=el("div");
  const refresh=async()=>{const params=new URLSearchParams();if(type.value)params.set("type",type.value);if(after.value)params.set("after",new Date(after.value).toISOString());if(before.value)params.set("before",new Date(before.value).toISOString());const result=await api(`/admin/users/${encodeURIComponent(id)}/activity?${params}`);replace(events,result.items,x=>el("p",`${LrnDates.formatDateTime(x.occurred_at)} · ${x.type}`));};
  filters.append(type,after,before,button("Фильтровать историю",refresh));root.append(el("h4","Фильтр истории активности"),filters,events);await refresh();
}
async function loadAudit(){const data=await api("/admin/audit?limit=50"),root=document.querySelector("#admin-audit");root.replaceChildren(...(data.items.length?data.items.map(item=>el("p",`${LrnDates.formatDateTime(item.created_at)} · ${item.actor_id} · ${item.action} · ${item.target_id||"—"} · ${item.result} · ${item.reason||"причина не указана"}`)):[el("p","Записей пока нет.")]));}
async function start(){if(!config.authConfigured||!config.supabaseUrl||!config.supabasePublishableKey||!window.supabase)throw new Error("Панель управления временно недоступна.");authClient=window.supabase.createClient(config.supabaseUrl,config.supabasePublishableKey);const {data,error}=await authClient.auth.getSession();if(error)throw error;session=data.session;if(!session)throw new Error("Войдите в аккаунт с правами администратора.");const profile=await api("/me");if(!["admin","super_admin","moderator","analyst"].includes(profile.role)){document.querySelector("main").replaceChildren(el("section","Доступ запрещён. Панель доступна только сотрудникам с правами CRM."));throw new Error("Недостаточно прав для просмотра панели.");}currentAdminRole=profile.role;status.textContent=`${({super_admin:"Супер-администратор",admin:"Администратор",moderator:"Модератор",analyst:"Аналитик"})[profile.role]} · права проверяются сервером при каждой операции.`;const reads=[loadOverview(),loadUsers()];if(["admin","super_admin"].includes(profile.role))reads.push(loadPlatform(),loadSiteAnalytics(),loadAiDiagnostics());await Promise.all(reads);if(["admin","super_admin","analyst"].includes(profile.role))await loadAudit();}
document.querySelector("#reload").onclick=()=>{const reads=[loadOverview(),loadUsers()];if(["admin","super_admin"].includes(currentAdminRole))reads.push(loadPlatform(),loadSiteAnalytics(),loadAiDiagnostics());if(["admin","super_admin","analyst"].includes(currentAdminRole))reads.push(loadAudit());return Promise.all(reads).catch(fail);};document.querySelector("#search").oninput=()=>loadUsers().catch(fail);document.querySelector("#role-filter").onchange=()=>loadUsers().catch(fail);document.querySelector("#status-filter").onchange=()=>loadUsers().catch(fail);
document.querySelector("#analytics-period").onchange=()=>loadSiteAnalytics().catch(fail);document.querySelector("#analytics-reload").onclick=()=>loadSiteAnalytics().catch(fail);
for(const id of ["#ai-period","#ai-operation","#ai-status-filter"])document.querySelector(id).onchange=()=>loadAiDiagnostics().catch(fail);document.querySelector("#ai-diagnostics-reload").onclick=()=>loadAiDiagnostics().catch(fail);
for (const id of ["role-filter","status-filter","users-sort","search"]) document.getElementById(id).oninput = () => { usersPage = 1; loadUsers().catch(fail); };
document.querySelector("#users-prev").onclick = () => { usersPage = Math.max(1,usersPage-1); loadUsers().catch(fail); };
document.querySelector("#users-next").onclick = () => { usersPage++; loadUsers().catch(fail); };
start().catch(fail);
