const config=window.LRNMATH_CONFIG||{};
const status=document.querySelector("#admin-status");
const pageStatus=document.querySelector("#user-page-status");
const root=document.querySelector("#user-profile");
const node=(tag,text="")=>{const value=document.createElement(tag);value.textContent=text??"";return value;};
const rawNode=(tag,text)=>{const result=node(tag,text);result.dataset.noLocalize="";return result;};
let auth,session,userId;
async function api(path,options={}){
  const latest=await auth.auth.getSession();
  if(latest.error)throw latest.error;
  session=latest.data.session;
  if(!session?.access_token)throw new Error("Сессия завершилась. Войдите снова.");
  const response=await fetch(`/api/v1${path}`,{...options,headers:{Authorization:`Bearer ${session.access_token}`,"Content-Type":"application/json",...options.headers}});
  const body=response.headers.get("content-type")?.includes("application/json")?await response.json():null;
  if(!response.ok){const retry=Number(response.headers.get("Retry-After"));throw new Error(response.status===429?`Слишком много попыток. ${Number.isFinite(retry)&&retry>0?`Повторите через ${Math.ceil(retry/60)} мин.`:"Попробуйте позже."}`:body?.error||"Не удалось загрузить профиль пользователя.");}
  return {response,body};
}
function section(title,items){
  const card=node("article");card.className="admin-panel";card.append(node("h2",title));
  const list=node("div");list.className="admin-profile-list";
  if(!items.length)list.append(node("p","Нет сохранённых данных."));
  for(const item of items){const row=node("p",item);list.append(row);}
  card.append(list);return card;
}
function cardValue(label,value){const card=node("article");card.className="metric";card.append(node("span",label),node("strong",value??"Нет данных"));return card;}
async function load(){
  if(!config.authConfigured||!config.supabaseUrl||!config.supabasePublishableKey||!window.supabase)throw new Error("Панель управления временно недоступна.");
  auth=window.supabase.createClient(config.supabaseUrl,config.supabasePublishableKey);
  const current=await auth.auth.getSession();if(current.error)throw current.error;session=current.data.session;
  if(!session)throw new Error("Войдите в аккаунт администратора.");
  const me=await api("/me");if(!["admin","manager"].includes(me.body.role))throw new Error("Просмотр доступен только администраторам.");
  status.textContent=me.body.role==="manager"?"Руководитель":"Администратор · профиль открыт только для чтения";
  userId=decodeURIComponent(location.pathname.split("/").filter(Boolean).at(-1)||"");
  if(!userId)throw new Error("Не указан пользователь.");
  const {body:d}=await api(`/admin/users/${encodeURIComponent(userId)}`),p=d.profile;
  root.hidden=false;root.replaceChildren();
  const hero=node("section");hero.className="admin-panel admin-user-hero";
  const age=p.birth_date?(()=>{const now=new Date(),year=Number(p.birth_date.slice(0,4)),month=Number(p.birth_date.slice(5,7)),day=Number(p.birth_date.slice(8,10));return now.getFullYear()-year-((now.getMonth()+1<month||(now.getMonth()+1===month&&now.getDate()<day))?1:0);})():null;
  const avatar=node("div",(p.username||p.email||"?").slice(0,1).toUpperCase());avatar.className="admin-user-avatar-large";
  if(p.avatar_url){
    if(/^https:\/\//i.test(p.avatar_url)){const image=document.createElement("img");image.src=p.avatar_url;image.alt="Аватар пользователя";avatar.replaceChildren(image);}
    else if(p.avatar_url.startsWith("storage:")){const image=document.createElement("img");image.alt="Аватар пользователя";image.src=`/api/v1/admin/users/${encodeURIComponent(userId)}/avatar`;image.onload=()=>{};avatar.replaceChildren(image);}
  }
  const identity=node("div");identity.append(node("span",p.role==="admin"?"АДМИНИСТРАТОР":p.role==="manager"?"Руководитель":"ПОЛЬЗОВАТЕЛЬ"),(p.username?rawNode:node)("h1",p.username||(!p.email?"Удалённый пользователь":"Без имени")),(p.email?rawNode:node)("p",p.email||"Email не указан"),node("p",`${p.email_verification_available?(p.email_confirmed_at?"Email подтверждён":"Email не подтверждён"):"Статус Email недоступен"} · ${p.is_active?"Активен":"Заблокирован"}`));
  hero.append(avatar,identity);root.append(hero);
  if(me.body.role==="admin"){
  const deletion=section("Удаление аккаунта",["Учебные материалы и журнал действий сохранятся. Личные данные будут удалены без возможности восстановления."]);
  const remove=node("button","Удалить аккаунт");remove.type="button";remove.className="button-ghost";
  const dialog=document.createElement("dialog");dialog.className="account-delete-dialog";
  const form=document.createElement("form");form.method="dialog";form.append(node("h2","Подтвердите удаление аккаунта"),node("p","Профиль, прогресс и личные файлы будут удалены. Введите УДАЛИТЬ и свой пароль администратора."));
  const confirmation=document.createElement("input");confirmation.placeholder="УДАЛИТЬ";confirmation.required=true;
  const password=document.createElement("input");password.type="password";password.autocomplete="current-password";password.placeholder="Пароль администратора";password.required=true;
  const submit=node("button","Подтвердить удаление");submit.type="submit";const cancel=node("button","Отмена");cancel.type="button";cancel.onclick=()=>dialog.close();
  form.append(confirmation,password,submit,cancel);dialog.append(form);document.body.append(dialog);remove.onclick=()=>dialog.showModal();
  let deleting=false;form.onsubmit=async event=>{event.preventDefault();if(deleting)return;deleting=true;submit.disabled=true;cancel.disabled=true;try{await api(`/admin/users/${encodeURIComponent(userId)}/delete-account`,{method:"POST",body:JSON.stringify({confirmation:confirmation.value,password:password.value})});dialog.close();location.replace("/admin#users");}catch(error){pageStatus.textContent=error.message;dialog.close();}finally{password.value="";submit.disabled=false;cancel.disabled=false;deleting=false;}};
  deletion.append(remove);root.append(deletion);
  }
  root.append(section("Основная информация",[
    `Регистрация: ${LrnDates.formatDateTime(p.created_at,"не указана")}`,
    `Последняя активность: ${LrnDates.formatDateTime(d.last_activity,"нет данных")}`,
    `Страна: ${p.country_code?new Intl.DisplayNames(["ru"],{type:"region"}).of(p.country_code):"Не указано"}`,
    `Возраст: ${age??"Не указано"}`,
    `Образование: ${p.education?`${p.education}${p.study_course?` — ${p.study_course}`:""}`:"Не указано"}`,
    `Уровень математики: ${p.math_level||"Не указано"}`,
    `Настройка профиля: ${p.onboarding_completed?"завершена":"не завершена"}`,
    `Питомец: ${d.pet.name} (${d.pet.type})`,
  ]));
  const metrics=node("section");metrics.className="admin-overview";
  for(const [label,value] of [["XP",Number(d.xp||0).toLocaleString("ru-RU")],["Уровень",d.level],["Ответы",d.solved_answers],["Правильные ответы",d.correct_answers],["Изучено тем",d.progress.filter(x=>x.completed).length],["Экзамены",d.exams.length]])metrics.append(cardValue(label,value));
  root.append(metrics);
  root.append(section("Прогресс по темам",d.progress.map(x=>`${x.subject_id} · ${x.topic_id}: ${x.progress}%${x.completed?" · завершено":""}`)));
  root.append(section("Завершённые уроки",d.completed_lessons.map(x=>`${x.lesson_id} · ${LrnDates.formatDateTime(x.completed_at)}${x.is_historical?" · историческая запись":""}`)));
  root.append(section("История экзаменов",d.exams.map(x=>`${LrnDates.formatDateTime(x.completed_at)} · ${x.correct_answers}/${x.total_questions} · ${x.score}%`)));
  root.append(section("Результаты и попытки",[
    ...d.answers.map(x=>`${LrnDates.formatDateTime(x.created_at)} · ${x.question_id} · ${x.is_correct?"верно":"ошибка"} · ${JSON.stringify(x.answer)}`),
    ...d.attempts.map(x=>`${LrnDates.formatDateTime(x.created_at)} · ${x.subject} / ${x.topic} · ${x.prompt} · ${x.answer}`),
  ]));
  root.append(section("Достижения",d.achievements.map(x=>`${x.icon||"✦"} ${x.name} · ${LrnDates.formatDate(x.earned_at)}`)));
  const xpText=x=>`${LrnDates.formatDateTime(x.created_at)} · ${x.amount>0?"+":""}${x.amount} XP · ${x.reason}${x.is_historical?" · историческая запись":""}`;
  const xpSection=section("История XP",d.xp_history.map(xpText));
  let xpCursor=d.xp_history_next||null;
  const xpMore=node("button","Показать ещё");xpMore.type="button";xpMore.className="button-ghost";xpMore.hidden=!xpCursor;
  xpMore.onclick=async()=>{xpMore.disabled=true;try{const {body}=await api(`/admin/users/${encodeURIComponent(userId)}/xp-history?before=${encodeURIComponent(xpCursor)}`);
    xpSection.querySelector(".admin-profile-list").append(...body.items.map(item=>node("p",xpText(item))));xpCursor=body.next||null;xpMore.hidden=!xpCursor;
  }catch(error){pageStatus.textContent=error.message;}finally{xpMore.disabled=false;}};
  xpSection.append(xpMore);root.append(xpSection);
  root.append(section("Работа над ошибками",d.mistakes.map(x=>`${x.subject} / ${x.topic} · ${x.prompt} · ${x.status} · пропусков ${x.times_missed||1}`)));
  root.append(section("Заметки",d.notes.map(x=>`${x.title} · ${LrnDates.formatDateTime(x.updated_at)} · ${x.content}`)));
  const activity=section("Последняя активность",d.activity.map(x=>`${LrnDates.formatDateTime(x.occurred_at)} · ${x.type}`));
  const filters=document.createElement("div");filters.className="admin-filters";
  const type=document.createElement("select");for(const value of ["","profile","settings","progress","lesson_complete","attempt","exam","note","mistake","topic_reset","xp","achievement"]){const option=node("option",value||"Все события");option.value=value;type.append(option);}
  const after=document.createElement("input");after.type="datetime-local";after.setAttribute("aria-label","События после даты");
  const before=document.createElement("input");before.type="datetime-local";before.setAttribute("aria-label","События до даты");
  const filterButton=node("button","Фильтровать");filterButton.type="button";const events=node("div");events.className="admin-profile-list";
  filterButton.onclick=async()=>{filterButton.disabled=true;try{const params=new URLSearchParams();if(type.value)params.set("type",type.value);if(after.value)params.set("after",new Date(after.value).toISOString());if(before.value)params.set("before",new Date(before.value).toISOString());const {body}=await api(`/admin/users/${encodeURIComponent(userId)}/activity?${params}`);events.replaceChildren(...(body.items||[]).map(x=>node("p",`${LrnDates.formatDateTime(x.occurred_at)} · ${x.type}`)));}catch(error){pageStatus.textContent=error.message;}finally{filterButton.disabled=false;}};
  filters.append(type,after,before,filterButton);activity.append(filters,events);root.append(activity);
  await filterButton.onclick();
  pageStatus.textContent="Профиль загружен в режиме только для чтения.";
}
load().catch(error=>{pageStatus.textContent=error.message||"Не удалось загрузить профиль.";root.hidden=true;});
