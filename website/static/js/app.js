const $ = (selector) => document.querySelector(selector);
const statusNode = $("#status");
const config = window.LRNMATH_CONFIG || {};
const authSection = $("#auth"), accountSection = $("#account");
let client, session;
function showStatus(message, isError=false){statusNode.textContent=message;statusNode.classList.toggle("error",isError);}
function setNav(profile=null){
  const signedIn=Boolean(profile);
  $("#account-nav").hidden=!signedIn;$("#admin-nav").hidden=profile?.role!=="admin";
  $("#login-nav").hidden=signedIn;$("#register-nav").hidden=signedIn;
}
async function request(path,options={}){
  const response=await fetch("/api/v1"+path,{...options,headers:{"Content-Type":"application/json",Authorization:`Bearer ${session.access_token}`,...options.headers}});
  const body=response.status===204?null:await response.json();if(!response.ok)throw new Error(body?.error||"Не удалось выполнить запрос");return body;
}
const make=(tag,text="")=>{const n=document.createElement(tag);n.textContent=text??"";return n;};
function drawRows(root,items,render){root.replaceChildren(...items.map(render));}
async function loadAccount(){
  if(!session)return;
  try{
    const [profile,stats,progress,lessons,notes,achievements,exams,history,settings,attempts,mistakes]=await Promise.all([
      request("/me"),request("/me/stats"),request("/me/progress"),request("/me/lessons"),request("/me/notes"),request("/me/achievements"),
      request("/me/exams"),request("/me/history"),request("/me/settings"),request("/me/attempts"),request("/me/mistakes")]);
    authSection.hidden=true;accountSection.hidden=false;setNav(profile);$("#name").textContent=profile.username||profile.email||"Мой профиль";$("#username").value=profile.username||"";
    $("#profile-email").textContent=profile.email||"Email не указан";$("#profile-role").textContent=`Роль: ${profile.role||"student"}`;$("#profile-created").textContent=profile.created_at?`С нами с ${new Date(profile.created_at).toLocaleDateString("ru-RU")}:`:"";
    const avatar=profile.avatar_url?$("#avatar"):null;if(avatar){avatar.src=profile.avatar_url;avatar.hidden=false;}else{$("#avatar").hidden=true;}$("#avatar-url").value=profile.avatar_url||"";
    $("#xp").textContent=stats.xp;$("#level").textContent=stats.level;$("#topics").textContent=stats.completed_topics;$("#completed-lessons").textContent=stats.completed_lessons;$("#accuracy").textContent=`${stats.accuracy}%`;
    $("#pet").value=settings.pet||"Луми";$("#pet-name").value=settings.pet_name||"Луми";
    const recent=history.items[0];$("#last-activity").textContent=recent?`Последняя активность: ${recent.occurred_at} · ${recent.type}`:"Активность пока не записана.";
    drawRows($("#progress"),progress.items,x=>make("article",`${x.subject_id} · ${x.topic_id} · ${Math.round(x.progress)}%${x.completed?" · завершено":""}`));
    drawRows($("#lessons"),lessons.items,x=>{
      const card=make("article"),heading=make("h4",x.title),context=make("p",`${x.subject} · ${x.topic}`),toggle=make("button",x.completed?"Повторно открыть материал":"Открыть материал"),body=make("div"),status=make("p",x.completed?`Завершено ${x.completed_at||""}${x.is_historical?" · перенесено":""}`:"Материал ещё не отмечен как изученный.");
      body.hidden=true;toggle.className="secondary";toggle.onclick=()=>{body.hidden=!body.hidden;toggle.textContent=body.hidden?"Открыть материал":"Свернуть материал";};
      const content=x.content||{};for(const [label,value] of [["Цели обучения",content.learning_objectives],["Предварительные знания",content.prerequisites],["Определение",content.definition],["Обозначения",content.notations],["Формулы",content.formulas],["Пошаговое объяснение",content.explanation],["Разобранные примеры",content.examples],["Типичные ошибки",content.common_mistakes],["Практика",content.practice_tasks],["Самопроверка",content.self_check]]){if(value===undefined||value===null||value===""||(Array.isArray(value)&&!value.length))continue;body.append(make("h5",label),make("p",typeof value==="string"?value:JSON.stringify(value)));}
      const complete=make("button",x.completed?"Урок завершён":"Отметить урок изученным");complete.className=x.completed?"secondary":"primary";complete.disabled=x.completed;complete.onclick=async()=>{try{await request(`/me/lessons/${encodeURIComponent(x.id)}/complete`,{method:"POST"});await loadAccount();}catch(e){showStatus(e.message,true);}};card.append(heading,context,status,toggle,body,complete);return card;
    });
    drawRows($("#achievements"),achievements.items,x=>make("article",`${x.name} · ${x.description}`));drawRows($("#exams"),exams.items,x=>make("article",`${x.completed_at} · ${x.correct_answers}/${x.total_questions} · ${x.score}${x.is_historical?" · перенесено":""}`));
    drawRows($("#attempts"),attempts.items.slice(0,100),x=>make("article",`${x.created_at} · ${x.prompt} · ответ: ${Array.isArray(x.answer)?x.answer.join(", "):x.answer} · ${x.is_correct?"верно":"ошибка/не проверено"}${x.is_historical?" · история":""}`));drawRows($("#mistakes"),mistakes.items,x=>make("article",`${x.created_at} · ${x.subject} / ${x.topic} · ${x.prompt} · ${x.status==="resolved"?"разобрано":x.status==="later"?"отложено":"повторить"} · пропусков: ${x.times_missed||1}${x.is_historical?" · история":""}`));drawRows($("#history"),history.items.slice(0,100),x=>make("article",`${x.occurred_at} · ${x.type}`));
    drawRows($("#notes"),notes.items,x=>{const card=make("article"),heading=make("h4",x.title),body=make("p",x.content),edit=make("button","Редактировать"),del=make("button","Удалить");edit.className="secondary";del.className="text-button";edit.onclick=async()=>{const title=prompt("Заголовок заметки",x.title);if(title===null)return;const content=prompt("Текст заметки",x.content);if(content===null)return;try{await request(`/me/notes/${x.id}`,{method:"PATCH",body:JSON.stringify({title,content})});await loadAccount();}catch(e){showStatus(e.message,true);}};del.onclick=async()=>{if(!confirm("Удалить заметку?"))return;try{await request(`/me/notes/${x.id}`,{method:"DELETE"});await loadAccount();}catch(e){showStatus(e.message,true);}};card.append(heading,body,edit,del);return card;});
    showStatus("Данные загружены из аккаунта.");
  }catch(error){showStatus(error.message,true);}
}
if(!config.authConfigured||!config.supabaseUrl||!config.supabasePublishableKey||!window.supabase){showStatus("Регистрация временно недоступна. Попробуйте позже.",true);setNav();$("#login").disabled=true;$("#reset").disabled=true;}
else{
  client=window.supabase.createClient(config.supabaseUrl,config.supabasePublishableKey,{auth:{persistSession:true,autoRefreshToken:true,detectSessionInUrl:true}});
  $("#login").onclick=async()=>{showStatus("Выполняется вход…");$("#login").disabled=true;try{const {error}=await client.auth.signInWithPassword({email:$("#email").value,password:$("#password").value});if(error)throw error;}catch(error){showStatus(error.message,true);}finally{$("#login").disabled=false;}};
  $("#reset").onclick=async()=>{if(!$("#email").value){showStatus("Введите email, чтобы отправить ссылку для восстановления.",true);return;}showStatus("Отправляем письмо…");try{const {error}=await client.auth.resetPasswordForEmail($("#email").value,{redirectTo:location.origin+"/reset-password"});if(error)throw error;showStatus("Если адрес зарегистрирован, инструкция по восстановлению придёт на почту.");}catch(error){showStatus(error.message,true);}};
  $("#logout").onclick=async()=>{const {error}=await client.auth.signOut();if(error)showStatus(error.message,true);};
  $("#profile-form").onsubmit=async e=>{e.preventDefault();const out=$("#profile-status");out.textContent="Сохраняем…";out.classList.remove("error");try{await request("/me",{method:"PATCH",body:JSON.stringify({username:$("#username").value,avatar_url:$("#avatar-url").value||null})});await loadAccount();out.textContent="Профиль сохранён.";}catch(x){out.textContent=x.message;out.classList.add("error");}};
  $("#settings-form").onsubmit=async e=>{e.preventDefault();try{await request("/me/settings",{method:"PATCH",body:JSON.stringify({pet:$("#pet").value,pet_name:$("#pet-name").value})});await loadAccount();}catch(x){showStatus(x.message,true);}};
  $("#note-form").onsubmit=async e=>{e.preventDefault();try{await request("/me/notes",{method:"POST",body:JSON.stringify({title:$("#note-title").value,content:$("#note-content").value})});e.currentTarget.reset();await loadAccount();}catch(x){showStatus(x.message,true);}};
  client.auth.onAuthStateChange((_event,next)=>{session=next;if(session)loadAccount();else{accountSection.hidden=true;authSection.hidden=false;setNav();}});
  client.auth.getSession().then(({data})=>{session=data.session;if(session)loadAccount();});
}
