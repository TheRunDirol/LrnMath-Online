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
let subjects=[],topics=[];

let usersPage = 1;
let usersRequest = 0, usersSearchTimer = null;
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
  for (const name of ["Пользователь","Email","Регистрация","Подтверждение","XP / уровень","Активность","Роль","Статус","Действия"]) headings.append(el("th",name));
  head.append(headings); table.append(head);
  const rows = el("tbody"); table.append(rows);
  const statusText = document.querySelector("#users-note");
  statusText.textContent = result.total ? `Найдено пользователей: ${result.total}` : "Пользователи не найдены.";
  for (const user of result.items) {
    const row = el("tr"), name = el("input");
    name.value = user.username || ""; name.maxLength = 32; name.setAttribute("aria-label","Никнейм");
    const userCell=el("td"),userInfo=el("div"),avatar=el("span",(user.username||user.email||"?").slice(0,1).toUpperCase());
    userInfo.className="admin-user-cell";avatar.className="admin-user-avatar";
    if(typeof user.avatar_url==="string"&&/^https:\/\//i.test(user.avatar_url)){const image=document.createElement("img");image.src=user.avatar_url;image.alt="";avatar.replaceChildren(image);}
    userInfo.append(avatar,name);userCell.append(userInfo);
    const role = el("select");
    role.setAttribute("aria-label","Роль");
    role.append(new Option("Пользователь","user"),new Option("Руководитель","manager"),new Option("Администратор","admin")); role.value = user.role;
    const state = el("select");
    state.setAttribute("aria-label","Состояние аккаунта");
    state.append(new Option("Активен","active"),new Option("Заблокирован","blocked")); state.value = user.is_active ? "active" : "blocked";
    const actions = el("td");
    actions.append(button("Сохранить",async () => {
      const active = state.value === "active";
      if ((role.value !== user.role || active !== user.is_active) && !confirm(window.LrnLanguage.translate("Сохранить изменение доступа?"))) return;
      const body = {role:role.value,is_active:active};
      if (name.value !== (user.username || "")) body.username = name.value;
      await api(`/admin/users/${encodeURIComponent(user.id)}`,{method:"PATCH",body:JSON.stringify(body)});
      await loadUsers();
      await loadOverview();
    }),button("Профиль", () => window.location.assign(`/admin/users/${encodeURIComponent(user.id)}`),"button-ghost"));
    row.append(userCell);
    const emailCell=el("td"),email=el("span",user.email||"—");
    emailCell.append(email);row.append(emailCell);
    row.append(el("td",user.created_at?LrnDates.formatDateTime(user.created_at):"—"));
    row.append(el("td",result.email_verification_available?(user.email_confirmed_at?"Подтверждён":"Не подтверждён"):"Недоступно"));
    row.append(el("td",`${Number(user.xp||0).toLocaleString("ru-RU")} XP · ур. ${user.level||1}`));
    row.append(el("td",LrnDates.formatDateTime(user.last_activity,"Нет данных")));
    for(const content of [role,state]){const cell=el("td");cell.append(content);row.append(cell);}
    if(isManager){
      name.readOnly=true;
      role.disabled=state.disabled=true;
      actions.firstElementChild.remove();
    }
    row.append(actions); rows.append(row);
  }
  document.querySelector("#users").replaceChildren(table);
  const pages=Math.max(1, Math.ceil(result.total/result.page_size));
  document.querySelector("#users-page").textContent = `${result.page} / ${pages}`;
  document.querySelector("#users-prev").disabled = result.page <= 1;
  document.querySelector("#users-next").disabled = result.page >= pages;
}
let audienceRequest=0;
async function loadAudience(selectedPeriod){
  let root=document.querySelector("#audience-statistics");
  if(!root){root=el("section");root.id="audience-statistics";root.className="admin-panel";document.querySelector("#users-section").prepend(root);}
  const period=selectedPeriod||root.querySelector("select")?.value||"30";
  const requestId=++audienceRequest;
  const data=await api(`/admin/audience?period=${encodeURIComponent(period)}`);
  if(requestId!==audienceRequest)return;
  const regionNames=new Intl.DisplayNames(["ru"],{type:"region"});
  const countryName=code=>code==="Другие страны"||code==="Не указано"?code:(regionNames.of(code)||code);
  const mathNames={beginner:"Начальный",intermediate:"Средний",advanced:"Продвинутый"};
  const head=el("div");head.className="audience-head";
  const title=el("div");title.append(el("h2","Статистика аудитории"),el("p",`Новых профилей за период: ${data.total}. Категории отражают текущие данные профилей.`));
  const filter=el("label","Период "),select=el("select");
  for(const [value,label] of [["7","7 дней"],["30","30 дней"],["90","90 дней"],["all","Всё время"]])select.add(new Option(label,value));
  select.value=period;select.onchange=()=>loadAudience(select.value).catch(fail);filter.append(select);head.append(title,filter);
  const palette=["#18c8f5","#8c80fa","#38d6a1","#f7bb56","#f483a7","#70aaff","#d399ff","#7ec7a1"];
  const grid=el("div");grid.className="audience-grid";
  for(const [key,label] of [["countries","Страны"],["ages","Возраст"],["education_courses","Образование и курс/класс"],["math_levels","Уровень математики"]]){
    const source=data[key]||[],shown=source.slice(0,7),rest=source.slice(7);
    if(rest.length)shown.push({value:"Остальные",count:rest.reduce((sum,item)=>sum+item.count,0),percent:rest.reduce((sum,item)=>sum+item.percent,0)});
    const block=el("article");block.className="audience-card";block.append(el("h3",label));
    const content=el("div");content.className="audience-card-content";
    const pie=el("div");pie.className="audience-pie";pie.setAttribute("role","img");pie.setAttribute("aria-label",`${label}: ${source.map(item=>`${item.value} ${item.count}`).join(", ")}`);
    let offset=0;const stops=[];
    for(const [index,item] of shown.entries()){const end=offset+(data.total?item.count/data.total*100:0);stops.push(`${palette[index%palette.length]} ${offset}% ${end}%`);offset=end;}
    pie.style.background=data.total?`conic-gradient(${stops.join(",")})`:"#213753";
    pie.append(el("strong",String(data.total)));
    const legend=el("div");legend.className="audience-legend";
    for(const [index,item] of shown.entries()){
      const name=key==="countries"?countryName(item.value):key==="math_levels"?(mathNames[item.value]||item.value):item.value;
      const line=el("div");line.style.setProperty("--audience-color",palette[index%palette.length]);
      line.append(el("span",name),el("b",`${item.count} · ${Number(item.percent).toLocaleString("ru-RU",{maximumFractionDigits:1})}%`));legend.append(line);
    }
    content.append(pie,legend);block.append(content);grid.append(block);
  }
  const trend=el("article");trend.className="audience-card audience-trend";trend.append(el("h3","Регистрации по странам"));
  const entries=data.registration_trend||[],dates=[...new Set(entries.map(item=>item.date))].sort();
  const countries=[...new Set(entries.map(item=>item.country))];
  if(!dates.length){trend.append(el("p","За выбранный период регистраций нет."));}
  else{
    const lookup=new Map(entries.map(item=>[`${item.date}|${item.country}`,item.count]));
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"),ns=svg.namespaceURI;
    const make=(tag,attrs={})=>{const node=document.createElementNS(ns,tag);for(const [key,value] of Object.entries(attrs))node.setAttribute(key,String(value));return node;};
    const width=900,height=300,left=50,right=16,top=20,bottom=45,plotWidth=width-left-right,plotHeight=height-top-bottom;
    svg.setAttribute("viewBox",`0 0 ${width} ${height}`);svg.setAttribute("role","img");svg.setAttribute("aria-label","Динамика регистраций по странам");
    const maximum=Math.max(1,...entries.map(item=>item.count));
    for(let step=0;step<=4;step++){const y=top+plotHeight-step*plotHeight/4;svg.append(make("line",{x1:left,y1:y,x2:width-right,y2:y,class:"chart-grid"}));const text=make("text",{x:left-9,y:y+4,"text-anchor":"end",class:"chart-axis-label"});text.textContent=String(Math.round(maximum*step/4));svg.append(text);}
    const x=index=>left+(dates.length===1?plotWidth/2:index*plotWidth/(dates.length-1));
    const y=value=>top+plotHeight-value*plotHeight/maximum;
    const labelStep=Math.max(1,Math.ceil(dates.length/7));
    dates.forEach((date,index)=>{if(index%labelStep&&index!==dates.length-1)return;const text=make("text",{x:x(index),y:height-15,"text-anchor":"middle",class:"chart-axis-label"});text.textContent=LrnDates.formatPeriod(date);svg.append(text);});
    for(const [index,country] of countries.entries()){
      const color=palette[index%palette.length],points=dates.map((date,i)=>[x(i),y(lookup.get(`${date}|${country}`)||0)]);
      svg.append(make("path",{d:points.map(([px,py],i)=>`${i?"L":"M"}${px.toFixed(1)} ${py.toFixed(1)}`).join(" "),fill:"none",stroke:color,"stroke-width":2.5,"stroke-linecap":"round"}));
      for(const [i,[px,py]] of points.entries()){const dot=make("circle",{cx:px,cy:py,r:4,fill:color});const tooltip=make("title");tooltip.textContent=`${LrnDates.formatPeriod(dates[i])} · ${countryName(country)}: ${lookup.get(`${dates[i]}|${country}`)||0}`;dot.append(tooltip);svg.append(dot);}
    }
    const labels=el("div");labels.className="audience-series";
    countries.forEach((country,index)=>{const item=el("span",countryName(country));item.style.setProperty("--audience-color",palette[index%palette.length]);labels.append(item);});
    trend.append(svg,labels,el("small","Показана страна, указанная в текущем профиле зарегистрировавшегося пользователя. История изменения страны не восстанавливается."));
  }
  root.replaceChildren(head,grid,trend);
}
async function loadPlatform() {
  const data = await api("/admin/platform");
  const list = (id, rows, format) => {
    const root = document.querySelector(id);
    root.replaceChildren(...(rows.length ? rows.map(row => el("p",format(row))) : [el("p","Нет данных")]));
  };
  list("#admin-exams",data.exams,row => `${LrnDates.formatDateTime(row.completed_at)} · ${row.profile} · ${row.verified ? row.score + "%" : "Требуется проверка"}`);
  list("#admin-pets",data.pets,row => `${row.name} · выбрали: ${row.count}`);
  if(!isManager)list("#admin-platform",[data.settings],row => `Email Auth: ${row.email_auth ? "настроен" : "не настроен"} · общее хранилище лимитов: ${row.shared_rate_limits ? "Redis" : "не настроено"}`);
}
async function loadSystemHealth(){
  const root=document.querySelector("#admin-system-health"),note=document.querySelector("#system-health-note");
  note.textContent="Выполняется read-only проверка подключения к базе…";
  try{
    const health=await api("/admin/system-health");
    const cards=[
      ["API",health.api==="available"?"Доступен":"Недоступен"],
      ["PostgreSQL",health.database==="available"?`Подключена · ${health.database_latency_ms} мс`:"Недоступна"],
      ["Подключения пула",health.checked_out_connections==null?"Не сообщаются":`Занято сейчас: ${health.checked_out_connections}`],
      ["Supabase Auth",health.supabase_auth==="not_checked"?"Связь отдельно не проверялась":"Недоступен"],
    ];
    root.replaceChildren(...cards.map(([title,value])=>{const card=el("article");card.append(el("b",title),el("span",value));return card;}));
    note.textContent=`Состояние получено реальной проверкой ${LrnDates.formatDateTime(health.checked_at)}.`;
  }catch(error){
    root.replaceChildren();note.textContent=error.message||"Не удалось проверить подключение к базе данных.";throw error;
  }
}
let auditCursor=null,auditLoading=false;
async function loadAudit(reset=true){
  if(auditLoading)return;
  auditLoading=true;
  const note=document.querySelector("#audit-note"),root=document.querySelector("#audit-rows"),more=document.querySelector("#audit-more");
  if(reset){auditCursor=null;root.replaceChildren();}
  const params=new URLSearchParams();if(auditCursor)params.set("before",auditCursor);
  try{
    const result=await api(`/admin/audit?${params}`);
    const actionNames={change_user_role:"Изменение роли",block_user:"Блокировка пользователя",unblock_user:"Разблокировка пользователя",update_user_name:"Изменение имени",create_subject:"Создание дисциплины",update_subject:"Изменение дисциплины",deactivate_subject:"Отключение дисциплины",create_topic:"Создание темы",update_topic:"Изменение темы",deactivate_topic:"Отключение темы",create_lesson:"Создание урока",update_lesson:"Изменение урока",unpublish_lesson:"Снятие урока с публикации"};
    for(const item of result.items||[]){
      const row=el("article");row.className="admin-audit-row";
      row.append(el("span",LrnDates.formatDateTime(item.created_at)),el("span",actionNames[item.action]||item.action),el("small",`${item.target_type||"Объект"}: ${item.target_id||"—"} · администратор ${item.actor_id}`));
      root.append(row);
    }
    auditCursor=result.next||null;more.hidden=!auditCursor;
    if(reset)note.textContent=result.items?.length?`Загружено записей: ${result.items.length}`:"Записей журнала пока нет.";
    else note.textContent=`Загружено записей: ${root.children.length}`;
  }catch(error){note.textContent=error.message||"Не удалось загрузить журнал действий.";throw error;}
  finally{auditLoading=false;}
}
async function loadOverview(){
  const d=await api("/admin/overview");
  for(const [selector,value] of [["#ov-users",d.users_total],["#ov-active",d.users_active],["#ov-onboarded",d.users_onboarded],["#ov-confirmed",d.users_confirmed],["#ov-learners",d.active_learners],["#ov-registrations",d.registrations_recent],["#ov-xp",d.total_xp],["#ov-exams",d.exam_count]])document.querySelector(selector).textContent=value===null||value===undefined?"Нет данных":Number(value).toLocaleString("ru-RU");
  const extra=[["Активные сегодня",d.users_active_today],["Активные за 7 дней",d.users_active_7d],["Регистрации сегодня",d.registrations_today],["Регистрации за 30 дней",d.registrations_30d],["Средний результат экзаменов",d.average_exam_score==null?null:`${d.average_exam_score}%`],["Дисциплины",d.subjects_count],["Вопросы",d.questions_count],["Активные вопросы",d.questions_published],["Архивированные вопросы",d.questions_archived],["Экзамены",d.exam_definitions_count],["Активные экзамены",d.exam_definitions_active],["Ответы на задания",d.practice_attempts],["Точность проверенных ответов",d.practice_accuracy==null?null:`${d.practice_accuracy}%`],...(d.xp_distribution||[]).map(item=>[`Пользователей · ${item.range} XP`,item.users]),...(d.level_distribution||[]).slice(0,8).map(item=>[`Пользователей · уровень ${item.level}`,item.users])];
  let root=document.querySelector("#overview-extra");
  if(!root){root=el("section");root.id="overview-extra";root.className="admin-overview";document.querySelector("#overview-note").before(root);}
  root.replaceChildren(...extra.map(([label,value])=>{const card=el("article");card.className="metric";card.append(el("span",label),el("strong",value===null||value===undefined?"Нет данных":typeof value==="number"?value.toLocaleString("ru-RU"):value));return card;}));
  const authNote=d.email_verification_available?`Неподтверждённых аккаунтов: ${d.users_unconfirmed}.`:
    "Статус подтверждения Email недоступен: серверу нужен Supabase Secret Key. Число пользователей взято из профилей.";
  document.querySelector("#overview-note").textContent=`${authNote} Обновлено: ${LrnDates.formatDateTime(d.refreshed_at)}`;
}
const analyticsMetricIds={page_views:"#ov-views",unique_visitors:"#ov-visitors",active_users:"#ov-active",registrations_period:"#ov-registrations",downloads:"#ov-downloads"};
const metricHelp={page_views:"Количество открытий страниц за выбранный период. Повторные открытия учитываются.",unique_visitors:"Число разных анонимных идентификаторов посетителей за выбранный период.",registrations_period:"Число новых профилей, созданных за выбранный период."};
const hiddenChartLines=new Set();
function renderAnalyticsChart(rows,hourly=false){
  const root=document.querySelector("#analytics-chart");root.replaceChildren();
  if(!rows?.length){root.append(el("p","История аналитики пока не накоплена."));return;}
  const metrics=[["page_views","Просмотры","#12d8f4"],["unique_visitors","Посетители","#8b7bff"],["registrations","Регистрации","#a78bfa"],["exams","Экзамены","#ffbd59"],["downloads","Загрузки Desktop","#42e5ad"]];
  const legend=el("div");legend.className="analytics-line-legend";
  const frame=el("div");frame.className="analytics-line-frame";
  const tip=el("div");tip.className="analytics-line-tip";tip.hidden=true;
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  const ns=svg.namespaceURI,make=(tag,attrs={})=>{const node=document.createElementNS(ns,tag);for(const [key,value] of Object.entries(attrs))node.setAttribute(key,String(value));return node;};
  const width=900,height=330,left=52,right=20,top=18,bottom=48,plotWidth=width-left-right,plotHeight=height-top-bottom;
  svg.setAttribute("viewBox",`0 0 ${width} ${height}`);svg.setAttribute("role","img");svg.setAttribute("aria-label","Динамика показателей платформы");
  const active=metrics.filter(([key])=>!hiddenChartLines.has(key));
  const maximum=Math.max(1,...rows.flatMap(row=>active.map(([key])=>Number(row[key])||0)));
  const ceiling=Math.max(1,Math.ceil(maximum/4)*4);
  for(let step=0;step<=4;step++){const y=top+plotHeight-step*plotHeight/4;svg.append(make("line",{x1:left,y1:y,x2:width-right,y2:y,class:"chart-grid"}));const label=make("text",{x:left-10,y:y+4,"text-anchor":"end",class:"chart-axis-label"});label.textContent=String(Math.round(ceiling*step/4));svg.append(label);}
  const x=index=>left+(rows.length===1?plotWidth/2:index*plotWidth/(rows.length-1));
  const y=value=>top+plotHeight-(Number(value)||0)*plotHeight/ceiling;
  svg.append(make("line",{x1:left,y1:top+plotHeight,x2:width-right,y2:top+plotHeight,class:"chart-axis"}));
  const labelStep=Math.max(1,Math.ceil(rows.length/7));
  rows.forEach((row,index)=>{if(index%labelStep&&index!==rows.length-1)return;const label=make("text",{x:x(index),y:height-17,"text-anchor":"middle",class:"chart-axis-label"});label.textContent=hourly?`${String(row.hour).padStart(2,"0")}:00`:LrnDates.formatPeriod(String(row.date||""));svg.append(label);});
  for(const [key,title,color] of active){
    const points=rows.map((row,index)=>[x(index),y(row[key])]);
    const polyline=points.map(([px,py],index)=>`${index?"L":"M"}${px.toFixed(1)} ${py.toFixed(1)}`).join(" ");
    const fill=polyline+` L${points.at(-1)[0].toFixed(1)} ${(top+plotHeight).toFixed(1)} L${points[0][0].toFixed(1)} ${(top+plotHeight).toFixed(1)} Z`;
    svg.append(make("path",{d:fill,fill:color,"fill-opacity":"0.12"}),make("path",{d:polyline,fill:"none",stroke:color,"stroke-width":2.5,"stroke-linecap":"round","stroke-linejoin":"round"}));
  }
  rows.forEach((row,index)=>{const hit=make("rect",{x:Math.max(left,x(index)-plotWidth/Math.max(2,rows.length)/2),y:top,width:Math.max(12,plotWidth/Math.max(1,rows.length-1)),height:plotHeight,fill:"transparent"});hit.addEventListener("pointerenter",()=>{tip.hidden=false;tip.replaceChildren(el("b",hourly?`${String(row.hour).padStart(2,"0")}:00`:LrnDates.formatPeriod(String(row.date||""))),...active.map(([key,title])=>el("span",`${title}: ${Number(row[key]||0).toLocaleString("ru-RU")}`)));tip.style.left=`${Math.min(78,Math.max(2,x(index)/width*100))}%`;});hit.addEventListener("pointerleave",()=>{tip.hidden=true;});svg.append(hit);});
  for(const [key,title,color] of metrics){const control=el("button",title);control.type="button";control.className="analytics-legend-button";control.style.setProperty("--series-color",color);control.setAttribute("aria-pressed",String(!hiddenChartLines.has(key)));control.onclick=()=>{hiddenChartLines.has(key)?hiddenChartLines.delete(key):hiddenChartLines.add(key);renderAnalyticsChart(rows,hourly);};legend.append(control);}
  frame.append(svg,tip);root.append(legend,frame);
}
async function loadSiteAnalytics(){
  const period=document.querySelector("#analytics-period").value;
  try{
    const d=await api(`/admin/site-analytics?period=${encodeURIComponent(period)}`);
    for(const [key,selector] of Object.entries(analyticsMetricIds)){const node=document.querySelector(selector),value=d.metrics?.[key];node.textContent=value===null||value===undefined?"Нет данных":Number(value).toLocaleString("ru-RU");if(metricHelp[key]){node.parentElement.title=metricHelp[key];node.parentElement.setAttribute("aria-label",`${node.parentElement.querySelector("span")?.textContent}: ${metricHelp[key]}`);}}
    let extra=document.querySelector("#analytics-extra");
    if(!extra){extra=el("section");extra.id="analytics-extra";extra.className="admin-overview";document.querySelector("#analytics-chart").closest(".admin-analytics-grid").before(extra);}
    const formatDuration=seconds=>{const mins=Math.floor((Number(seconds)||0)/60),hours=Math.floor(mins/60);return hours?`${hours} ч ${mins%60} мин`:`${mins} мин`;};
    extra.replaceChildren(...[["Входы",d.metrics?.logins],["Проверенные ответы",d.metrics?.learning_answers],["Верно",d.metrics?.correct_answers],["Неверно",d.metrics?.incorrect_answers],["Завершённые экзамены",d.metrics?.completed_exams],["Средний результат экзамена",d.metrics?.average_exam_score==null?null:`${d.metrics.average_exam_score}%`],["Время обучения",d.metrics?.learning_seconds==null?null:formatDuration(d.metrics.learning_seconds)],["Среднее время на активного ученика",d.metrics?.average_learning_seconds==null?null:formatDuration(d.metrics.average_learning_seconds)]].map(([label,value])=>{const card=el("article");card.className="metric";card.append(el("span",label),el("strong",value===null||value===undefined?"Нет данных":typeof value==="number"?value.toLocaleString("ru-RU"):value));return card;}));
    let comparison=document.querySelector("#analytics-comparison");if(!comparison){comparison=el("section");comparison.id="analytics-comparison";comparison.className="admin-overview";document.querySelector("#analytics-note").after(comparison);}
    comparison.replaceChildren(...(d.comparison?Object.entries(d.comparison).map(([key,item])=>{const labels={page_views:"Просмотры",unique_visitors:"Посетители",active_users:"Активные",registrations:"Регистрации",learning_answers:"Ответы",completed_exams:"Экзамены",downloads:"Загрузки"};const card=el("article");card.className="metric";card.title="Предыдущий равный период — такой же промежуток времени непосредственно перед выбранным.";const delta=item.previous?`${item.delta>0?"+":""}${item.delta} · ${item.change_percent>0?"+":""}${item.change_percent}%`:"Нет базы для сравнения";card.append(el("span",labels[key]||key),el("strong",`Текущий: ${item.current}`),el("small",`Предыдущий равный период: ${item.previous}`),el("small",delta));return card;}):[el("p","Для периода «Всё время» равный предыдущий интервал не определён.")]));
    let popular=document.querySelector("#analytics-popular");if(!popular){popular=el("section");popular.id="analytics-popular";popular.className="analytics-list";document.querySelector("#analytics-chart").after(popular);}
    popular.replaceChildren(el("h3","Популярные темы по числу ответов"),...(d.popular_topics?.length?d.popular_topics.map(item=>el("p",`${item.topic} · ${item.attempts} ответов`)):[el("p","За выбранный период нет данных по активным вопросам.")]));
    let extraLists=document.querySelector("#analytics-site-details");if(!extraLists){extraLists=el("div");extraLists.id="analytics-site-details";extraLists.className="admin-analytics-grid";popular.after(extraLists);}
    const pageList=el("article"),pageTitle=el("h3","Популярные страницы"),hourList=el("div"),eventList=el("div");
    hourList.append(el("h3","Просмотры по времени суток"));
    if(d.hourly_activity?.length)for(const item of d.hourly_activity)hourList.append(el("p",`${String(item.hour).padStart(2,"0")}:00 · ${Number(item.events).toLocaleString("ru-RU")} просмотров`));else hourList.append(el("p","Нет данных по просмотрам."));
    pageList.append(pageTitle);if(d.popular_pages?.length)for(const item of d.popular_pages)pageList.append(el("p",`${item.path} · ${Number(item.views).toLocaleString("ru-RU")}`));else pageList.append(el("p","Данные о просмотрах страниц ещё не накоплены."));
    eventList.append(el("h3","Последние события сайта"));if(d.latest_events?.length)for(const item of d.latest_events)eventList.append(el("p",`${item.event_type} · ${item.path||"без страницы"} · ${LrnDates.formatDateTime(item.created_at)}`));else eventList.append(el("p","Событий сайта пока нет."));
    const hourCard=el("article");hourCard.append(hourList);const eventCard=el("article");eventCard.append(eventList);extraLists.replaceChildren(pageList,hourCard,eventCard);
    document.querySelector("#analytics-note").textContent=(d.has_history?"Показаны реальные события сайта и учебные записи аккаунтов.":"История просмотров ещё не накоплена; учебные метрики рассчитываются по сохранённым ответам и активности.")+` Периоды и часы графика: ${d.timezone||"UTC"}. Время обучения учитывается только при активной вкладке Website. Обновлено: ${LrnDates.formatDateTime(d.refreshed_at)}`;
    const hourlyRows=period==="today"?d.hourly_series:null;
    renderAnalyticsChart(hourlyRows||(period==="all"?d.chart_months:d.days)||[],Boolean(hourlyRows));
    const renderRows=(selector,items,format,empty)=>{const root=document.querySelector(selector);root.replaceChildren(...(items?.length?items.map(x=>el("p",format(x))):[el("p",empty)]));};
    renderRows("#analytics-registrations",d.latest_registrations,x=>`${x.username||"Ученик"} · ${LrnDates.formatDateTime(x.created_at)}`,"Регистраций пока нет.");
    renderRows("#analytics-download-list",d.latest_downloads,x=>LrnDates.formatDateTime(x.created_at),"Загрузок установщика пока нет.");
  }catch(error){document.querySelector("#analytics-note").textContent=error.message||"Не удалось загрузить аналитику.";for(const selector of Object.values(analyticsMetricIds))document.querySelector(selector).textContent="Нет данных";document.querySelector("#analytics-chart").replaceChildren();throw error;}
}
let aiCursor=null,aiLoading=false,aiShownCount=0;
async function loadAiDiagnostics(reset=true){
  if(aiLoading)return;
  aiLoading=true;
  if(reset){aiCursor=null;aiShownCount=0;document.querySelector("#ai-diagnostic-rows").replaceChildren();}
  const period=document.querySelector("#ai-period").value;
  const operation=document.querySelector("#ai-operation").value;
  const statusFilter=document.querySelector("#ai-status-filter").value;
  const params=new URLSearchParams({period});
  if(operation)params.set("operation",operation);
  if(statusFilter)params.set("status",statusFilter);
  if(aiCursor)params.set("before",aiCursor);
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
    const rows=(data.items||[]).map(item=>{
      const row=el("article");row.className="exam-row";
      row.append(el("b",`${item.operation||"Операция ИИ"} · ${item.status==="success"?"успешно":"ошибка"}`));
      row.append(el("small",`${item.model||"модель не указана"} · ${item.error_type||"без ошибки"} · ${LrnDates.formatDateTime(item.occurred_at)}`));
      return row;
    });
    if(rows.length){root.append(...rows);aiShownCount+=rows.length;}
    else if(reset){root.replaceChildren(el("p",data.has_data?"Нет событий для выбранных фильтров.":"Диагностические события ещё не синхронизированы."));}
    aiCursor=data.next||null;document.querySelector("#ai-more").hidden=!aiCursor;
    note.textContent=aiShownCount?`Показано ${aiShownCount} событий · обновлено ${LrnDates.formatDateTime(data.refreshed_at)}`:
      `Событий: 0 · обновлено ${LrnDates.formatDateTime(data.refreshed_at)}`;
  }catch(error){note.textContent=error.message||"Не удалось загрузить диагностику.";throw error;}
  finally{aiLoading=false;}
}
async function loadAchievements(){
  const data=await api("/admin/achievements"),root=document.querySelector("#admin-achievements");
  document.querySelector("#achievements-note").textContent=`Загружено достижений: ${data.items.length}. Получения существующими пользователями сохраняются.`;
  root.replaceChildren(...data.items.map(item=>{
    const row=el("article");row.className="exam-row";
    const title=el("b",`${item.icon||"✦"} ${item.name}`),description=el("p",item.description||"Без описания"),meta=el("small",`ID: ${item.id} · ${item.condition_type}: ${item.condition_target} · награда ${item.xp_reward} XP · получили ${item.earned_count} · ${item.is_active?"Активно":"Неактивно"}`);
    window.LrnLanguage.bindAchievement(title,item,"name",`${item.icon||"✦"} `);
    if(item.description)window.LrnLanguage.bindAchievement(description,item,"description");
    const actions=el("div");actions.className="dashboard-actions";
    actions.append(button("Редактировать",()=>{
      const form=el("form");form.className="admin-inline-edit";
      const fields=[];
      for(const [key,label,type,value] of [["name","Название","text",item.name],["description","Описание","text",item.description],["icon","Иконка","text",item.icon],["xp_reward","XP","number",item.xp_reward]]){
        const wrap=el("label",label),input=el("input");input.name=key;input.type=type;input.value=value??"";if(key==="xp_reward"){input.min="0";input.max="10000";}wrap.append(input);form.append(wrap);fields.push(input);
      }
      const rules=document.querySelector('#achievement-form select[name="condition_type"]');
      const condition=rules.cloneNode(true);condition.value=item.condition_type;
      const conditionWrap=el("label","Условие");conditionWrap.append(condition);form.append(conditionWrap);
      const targetWrap=el("label","Необходимое значение"),target=el("input");target.name="condition_target";target.type="number";target.min="1";target.max="1000000";target.value=item.condition_target;targetWrap.append(target);form.append(targetWrap);
      const activeWrap=el("label","Активно"),active=el("input");active.name="is_active";active.type="checkbox";active.checked=item.is_active;activeWrap.append(active);form.append(activeWrap);
      const save=el("button","Сохранить");save.type="submit";const cancel=button("Отмена",loadAchievements,"button-ghost");form.append(save,cancel);form.onsubmit=async event=>{event.preventDefault();save.disabled=true;try{const body=Object.fromEntries(new FormData(form));body.xp_reward=Number(body.xp_reward);body.condition_target=Number(body.condition_target);body.is_active=active.checked;await api(`/admin/achievements/${encodeURIComponent(item.id)}`,{method:"PATCH",body:JSON.stringify(body)});await loadAchievements();}catch(error){document.querySelector("#achievements-note").textContent=error.message;}finally{save.disabled=false;}};row.replaceChildren(form);
    }),button("Удалить",async()=>{if(!confirm(window.LrnLanguage.translate("Удалить это достижение? История уже получивших пользователей защищена.")))return;await api(`/admin/achievements/${encodeURIComponent(item.id)}`,{method:"DELETE"});await loadAchievements();},"button-ghost"));
    if(isManager)actions.replaceChildren();
    row.append(title,description,meta,actions);return row;
  }));
}
let xpCursor=null,xpLoading=false;
async function loadXp(reset=true){
  if(xpLoading)return;
  xpLoading=true;
  if(reset){xpCursor=null;document.querySelector("#xp-events").replaceChildren();}
  const params=new URLSearchParams({q:document.querySelector("#xp-search").value.trim(),page:"1",page_size:"25"});
  if(xpCursor)params.set("events_before",xpCursor);
  try{
  const data=await api(`/admin/xp?${params}`);
  document.querySelector("#xp-summary").replaceChildren(...[["Всего начислено XP",data.total_xp], ["Средний XP на аккаунт",data.average_xp]].map(([label,value])=>{const card=el("article");card.className="metric";card.append(el("span",label),el("strong",value==null?"Нет данных":Number(value).toLocaleString("ru-RU")));return card;}));
  const leaders=document.querySelector("#xp-leaders");leaders.replaceChildren(...(data.leaders.length?data.leaders.map((item,index)=>el("p",`${index+1}. ${item.name} · ${Number(item.xp).toLocaleString("ru-RU")} XP · уровень ${item.level}`)):[el("p","Пользователи не найдены.")]));
  const events=document.querySelector("#xp-events");events.append(...(data.events.length?data.events.map(item=>el("p",`${LrnDates.formatDateTime(item.created_at)} · ${item.name} · ${item.amount>0?"+":""}${item.amount} XP · ${item.reason}`)):reset?[el("p","Начислений XP пока нет.")]:[]));
  xpCursor=data.events_next||null;document.querySelector("#xp-more").hidden=!xpCursor;
  document.querySelector("#xp-note").textContent=`Рейтинг: ${data.total} пользователей. Показано ${events.children.length} начислений XP.`;
  }finally{xpLoading=false;}
}
async function loadAdminNotifications(){
  const data=await api("/admin/notifications"),root=document.querySelector("#admin-notification-history");
  root.replaceChildren(...(data.items.length?data.items.map(item=>{const row=el("article");row.className="exam-row";row.append(el("b",item.title),el("p",item.body),el("small",`${LrnDates.formatDateTime(item.created_at)} · получателей: ${item.recipient_count} · администратор ${item.actor_id}`));return row;}):[el("p","Отправленных уведомлений пока нет.")]));
}
let isManager=false;
const tabs=[
  ["overview","Обзор платформы",["overview"],[loadOverview,loadSiteAnalytics]],
  ["visits","Посещаемость",["site-analytics-section"],[loadSiteAnalytics]],
  ["users","Пользователи",["users-section"],[loadUsers,loadAudience]],
  ["learning","Учебная статистика",["exams-section","achievements-section","pets-section"],[loadPlatform,loadAchievements,loadXp]],
  ["ai","ИИ, аналитика и ошибки",["ai-diagnostics-section"],[loadAiDiagnostics]],
  ["notifications","Уведомления",["notifications-admin-section"],[loadAdminNotifications]],
  ["support","Служба поддержки",["support-admin-section"],[loadSupport]],
  ["audit","Журнал действий",["audit-section"],[loadAudit]],
  ["system","Состояние системы",["platform-section"],[loadPlatform,loadSystemHealth]],
];
const loadedTasks=new Set();let activeTab="overview",tabLoadQueue=Promise.resolve();
const managerTabs=new Set(["users","notifications","learning","visits"]);
function showAdminTab(name,force=false){
  if(isManager&&!managerTabs.has(name))name="users";
  const selected=tabs.find(tab=>tab[0]===name)||tabs[0];activeTab=selected[0];
  for(const tab of tabs)for(const id of tab[2])document.getElementById(id).hidden=!selected[2].includes(id);
  document.querySelector("#overview-note").hidden=activeTab!=="overview";
  document.querySelector("#overview-extra")?.toggleAttribute("hidden",activeTab!=="overview");
  document.querySelector(".admin-main > .admin-filters").hidden=!["overview","visits"].includes(activeTab);
  document.querySelector(".account-head h1").textContent=selected[1];
  for(const link of document.querySelectorAll(".admin-sidebar nav a")){
    const current=link.hash==="#"+activeTab;link.classList.toggle("active",current);
    if(current)link.setAttribute("aria-current","page");else link.removeAttribute("aria-current");
  }
  tabLoadQueue=tabLoadQueue.catch(()=>{}).then(async()=>{
    if(activeTab!==selected[0])return;
    let firstError=null;
    for(const task of selected[3])if(force||!loadedTasks.has(task)){
      try{await task();loadedTasks.add(task);}catch(error){if(!firstError)firstError=error;}
    }
    document.querySelector("#overview-extra")?.toggleAttribute("hidden",activeTab!=="overview");
    if(firstError)throw firstError;
  });
  return tabLoadQueue;
}
async function start(){
  if(!config.authConfigured||!config.supabaseUrl||!config.supabasePublishableKey||!window.supabase)throw new Error("Панель управления временно недоступна.");
  authClient=window.supabase.createClient(config.supabaseUrl,config.supabasePublishableKey);
  const {data,error}=await authClient.auth.getSession();if(error)throw error;session=data.session;
  if(!session)throw new Error("Войдите в аккаунт с правами администратора.");
  const profile=await api("/me");
  isManager=profile.role==="manager";
  if(!isManager && profile.role!=="admin"){document.querySelector("main").replaceChildren(el("section","Доступ запрещён. Панель доступна только администраторам."));throw new Error("Недостаточно прав для просмотра панели.");}
  status.textContent="Администратор · права проверяются сервером при каждой операции.";
  const nav=document.querySelector(".admin-sidebar nav");
  if(isManager){
    status.textContent="Руководитель";
    document.querySelectorAll('a[href="/admin/questions"]').forEach(link=>link.remove());
    for(const [id,,sections] of tabs){
      if(!managerTabs.has(id)) for(const section of sections) document.getElementById(section).hidden=true;
    }

    document.querySelector("#achievement-form").hidden=true;
  }
  nav.replaceChildren(...tabs.filter(([id])=>!isManager||managerTabs.has(id)).map(([id,title])=>{const link=el("a",title);link.href="#"+id;return link;}));
  nav.onclick=event=>{const link=event.target.closest("a[href^='#']");if(!link)return;event.preventDefault();history.replaceState(null,"",link.hash);showAdminTab(link.hash.slice(1)).catch(fail);};
  window.addEventListener("hashchange",()=>showAdminTab(location.hash.slice(1)).catch(fail));
  await showAdminTab(location.hash.slice(1));
}
document.querySelector("#reload").onclick=()=>showAdminTab(activeTab,true).catch(fail);
document.querySelector("#search").oninput=()=>{clearTimeout(usersSearchTimer);usersSearchTimer=setTimeout(()=>{usersPage=1;loadUsers().catch(fail);},250);};document.querySelector("#role-filter").onchange=()=>{usersPage=1;loadUsers().catch(fail);};document.querySelector("#status-filter").onchange=()=>{usersPage=1;loadUsers().catch(fail);};
document.querySelector("#analytics-period").onchange=()=>loadSiteAnalytics().catch(fail);
for(const id of ["#ai-period","#ai-operation","#ai-status-filter"])document.querySelector(id).onchange=()=>loadAiDiagnostics().catch(fail);document.querySelector("#ai-diagnostics-reload").onclick=()=>loadAiDiagnostics().catch(fail);
document.querySelector("#ai-more").onclick=()=>loadAiDiagnostics(false).catch(fail);
document.querySelector("#xp-more").onclick=()=>loadXp(false).catch(fail);
document.querySelector("#users-sort").onchange=()=>{usersPage=1;loadUsers().catch(fail);};
document.querySelector("#audit-more").onclick=()=>loadAudit(false).catch(fail);
document.querySelector("#system-health-reload").onclick=()=>loadSystemHealth().catch(fail);
document.querySelector("#achievement-form").onsubmit=async event=>{event.preventDefault();const form=event.currentTarget,button=form.querySelector("button[type=submit]");button.disabled=true;try{const body=Object.fromEntries(new FormData(form));body.xp_reward=Number(body.xp_reward);body.condition_target=Number(body.condition_target);body.is_active=form.elements.is_active.checked;await api("/admin/achievements",{method:"POST",body:JSON.stringify(body)});form.reset();form.elements.xp_reward.value="0";await loadAchievements();}catch(error){document.querySelector("#achievements-note").textContent=error.message;}finally{button.disabled=false;}};
let xpSearchTimer;document.querySelector("#xp-search").oninput=()=>{clearTimeout(xpSearchTimer);xpSearchTimer=setTimeout(()=>loadXp().catch(fail),250);};
const notificationMode=document.querySelector("#notification-recipient-mode"),userSearch=document.querySelector("#notification-user-search"),userSelect=document.querySelector("#notification-user-select");
notificationMode.onchange=()=>{const specific=notificationMode.value==="user";document.querySelector("#notification-user-search-wrap").hidden=!specific;document.querySelector("#notification-user-select-wrap").hidden=!specific;};
let recipientSearchTimer;userSearch.oninput=()=>{clearTimeout(recipientSearchTimer);recipientSearchTimer=setTimeout(async()=>{try{const result=await api(`/admin/users?q=${encodeURIComponent(userSearch.value.trim())}&page_size=25`);userSelect.replaceChildren(...(result.items||[]).map(item=>new Option(`${item.username||"Без имени"} · ${item.email||item.id}`,item.id)));}catch(error){document.querySelector("#notification-admin-status").textContent=error.message;}},250);};
document.querySelector("#notification-form").onsubmit=async event=>{event.preventDefault();const form=event.currentTarget,submit=form.querySelector("button[type=submit]"),status=document.querySelector("#notification-admin-status");if(notificationMode.value==="user"&&!userSelect.value){status.textContent="Выберите пользователя из результатов поиска.";return;}submit.disabled=true;try{const body=Object.fromEntries(new FormData(form));body.recipient=notificationMode.value==="all"?"all":userSelect.value;const result=await api("/admin/notifications",{method:"POST",body:JSON.stringify(body)});status.textContent=`Уведомление сохранено и отправлено ${result.recipient_count} получателям.`;form.reset();notificationMode.dispatchEvent(new Event("change"));userSelect.replaceChildren(new Option("Сначала выполните поиск",""));await loadAdminNotifications();}catch(error){status.textContent=error.message||"Не удалось отправить уведомление.";}finally{submit.disabled=false;}};
document.querySelector("#users-prev").onclick = () => { usersPage = Math.max(1,usersPage-1); loadUsers().catch(fail); };
document.querySelector("#users-next").onclick = () => { usersPage++; loadUsers().catch(fail); };
start().catch(fail);
