(() => {
  const $ = (s) => document.querySelector(s);
  const cfg = window.LRNMATH_CONFIG || {};
  if (!cfg.authConfigured || !cfg.supabaseUrl || !cfg.supabasePublishableKey || !window.supabase) { location.replace("/login"); return; }
  const authStorage = {
    getItem: async (key) => window.sessionStorage.getItem(key) || window.localStorage.getItem(key),
    setItem: async (key,value) => { const target=window.sessionStorage.getItem(key) ? window.sessionStorage : window.localStorage;target.setItem(key,value);(target===window.sessionStorage?window.localStorage:window.sessionStorage).removeItem(key); },
    removeItem: async (key) => { window.sessionStorage.removeItem(key); window.localStorage.removeItem(key); },
  };
  const auth = window.supabase.createClient(cfg.supabaseUrl, cfg.supabasePublishableKey, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, storage: authStorage } });
  let activityDays = [];
  // Avoid opening eleven authenticated DB requests at once on the compact
  // serverless connection pool. Each request still fails visibly on its own.
  let apiActive = 0; const apiWaiters = [];
  function acquireApiSlot() {
    return new Promise(resolve => {
      const release = () => { const next=apiWaiters.shift(); if(next) next(release); else apiActive--; };
      if(apiActive<3){apiActive++;resolve(release);} else apiWaiters.push(resolve);
    });
  }
  let session = null, profile = null, settings = {}, historyRows = [], progressRows = [], refreshHandle = null;
  let avatarVersion = null, avatarObjectUrl = null, previewObjectUrl = null, cropSource = null, croppedAvatar = null, avatarRemovalPending = false;
  let dashboardReady = false, historyVisible = 5;
  const clean = (value) => String(value || "").replace(/\b(?:sb_secret_[A-Za-z0-9_-]+|eyJ[A-Za-z0-9_.-]+)\b/g, "[REDACTED]").slice(0, 240);
  function log(stage, error) { console.error("[LrnMath dashboard]", { stage, status: error?.status || null, code: error?.code || null, message: clean(error?.message || error) }); }
  function message(node, text, error = false) { if (node) { node.textContent = error ? (window.LrnMathErrors?.message({message:text}, "Произошла ошибка. Попробуйте ещё раз.") || "Произошла ошибка. Попробуйте ещё раз.") : (text || ""); node.classList.toggle("error", error); } }
  async function api(path, options = {}) {
    const current = await auth.auth.getSession();
    if (current.error) throw current.error;
    session = current.data.session;
    if (!session?.access_token) throw new Error("Сессия не найдена.");
    const release=await acquireApiSlot();
    try {
      const send = token => fetch(`/api/v1${path}`, { ...options, headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), Authorization: `Bearer ${token}`, ...(options.headers || {}) }, signal: AbortSignal.timeout(20000) });
      let response = await send(session.access_token);
      if (response.status === 401) {
        const refreshed = await auth.auth.refreshSession();
        if (refreshed.error || !refreshed.data.session) throw refreshed.error || new Error("Сессия истекла. Войдите снова.");
        session = refreshed.data.session;
        response = await send(session.access_token);
      }
      const body = response.status === 204 ? {} : await response.json().catch(() => ({}));
      if (!response.ok) throw Object.assign(new Error(body.error || `Ошибка сервера (${response.status})`), { status: response.status, code: body.code });
      return body;
    } finally { release(); }
  }
  async function renderAvatar(me) {
    const version = me.avatar_url || null;
    if (version !== avatarVersion || (version?.startsWith("storage:") && !avatarObjectUrl)) {
      if (avatarObjectUrl) URL.revokeObjectURL(avatarObjectUrl);
      avatarObjectUrl = null; avatarVersion = version;
      if (version?.startsWith("storage:")) {
        try {
          const current=await auth.auth.getSession();if(current.error||!current.data.session)throw current.error||new Error("Сессия истекла");session=current.data.session;
          let response = await fetch("/api/v1/me/avatar", {headers:{Authorization:`Bearer ${session.access_token}`}, signal:AbortSignal.timeout(15000)});
          if(response.status===401){const refreshed=await auth.auth.refreshSession();if(refreshed.error||!refreshed.data.session)throw refreshed.error||new Error("Сессия истекла");session=refreshed.data.session;response=await fetch("/api/v1/me/avatar",{headers:{Authorization:`Bearer ${session.access_token}`},signal:AbortSignal.timeout(15000)});}
          if (!response.ok) throw Object.assign(new Error("Не удалось загрузить фотографию."), {status:response.status});
          avatarObjectUrl = URL.createObjectURL(await response.blob());
        } catch (error) { log("avatar_download", error); }
      }
    }
    for (const selector of ["#top-avatar", "#profile-avatar"]) {
      const node=$(selector); node.replaceChildren();
      if (avatarObjectUrl) { const img=document.createElement("img"); img.src=avatarObjectUrl; img.alt="Фотография пользователя"; node.append(img); }
      else node.textContent=(me.username||"L").slice(0,1).toUpperCase();
    }
    if (!previewObjectUrl) {
      $("#avatar-preview").hidden=!avatarObjectUrl;
      if (avatarObjectUrl) $("#avatar-preview").src=avatarObjectUrl;
      $("#avatar-placeholder").hidden=!!avatarObjectUrl;
    }
      $("#avatar-delete").disabled=!version?.startsWith("storage:")&&!croppedAvatar;
  }
  function renderChart(days) {
    const svg = $("#activity-chart"), labels = $("#chart-labels");
    const end = new Date(); end.setHours(0, 0, 0, 0);
    if (!days) days = activityDays.length ? Math.max(1,Math.round((end-new Date(activityDays[0].date+"T00:00:00"))/86400000)+1) : 1;
    const start = new Date(end); start.setDate(start.getDate() - days + 1);
    const counts = Array(days).fill(0);
    for (const row of activityDays) {
      const index = Math.round((new Date(row.date+"T00:00:00") - start)/86400000);
      if(index >= 0 && index < days) counts[index] = row.count;
    }
    const max = Math.max(1, ...counts), width = 700, height = 170, left = 18, right = 12, top = 15, bottom = 18;
    const points = counts.map((n, i) => `${left + (i * (width-left-right) / Math.max(days-1,1))},${height-bottom-(n/max)*(height-top-bottom)}`);
    const area = `M ${left},${height-bottom} L ${points.join(" L ")} L ${width-right},${height-bottom} Z`;
    const grids = [0, 1, 2, 3].map(i => { const y = top + (height-top-bottom)*i/3; return `<line x1="${left}" y1="${y}" x2="${width-right}" y2="${y}" stroke="#16405b" stroke-width="1"/>`; }).join("");
    const circles = counts.map((n,i) => n ? `<circle cx="${left + (i*(width-left-right)/Math.max(days-1,1))}" cy="${height-bottom-(n/max)*(height-top-bottom)}" r="3" fill="#27e1f5"><title>${LrnDates.formatDate(new Date(start.getTime()+i*86400000))}: ${n} событий</title></circle>` : "").join("");
    svg.innerHTML = `${grids}<defs><linearGradient id="activityFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#10c9ef" stop-opacity=".42"/><stop offset="1" stop-color="#10c9ef" stop-opacity="0"/></linearGradient></defs><path d="${area}" fill="url(#activityFill)"/><polyline points="${points.join(" ")}" fill="none" stroke="#19d9f1" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>${circles}`;
    const labelsCount = Math.min(7, days), labelTexts = Array.from({length:labelsCount}, (_,i) => {
      const index = Math.round(i*(days-1)/Math.max(labelsCount-1,1));
      return LrnDates.formatDate(new Date(start.getTime()+index*86400000));
    });
    labels.replaceChildren(...labelTexts.map(text => { const span=document.createElement("span"); span.textContent=text; return span; }));
    const active = counts.filter(Boolean).length;
    svg.hidden = !active;
    labels.hidden = !active;
    const metricDays = $("#metric-days"); if (metricDays) metricDays.textContent = String(active);
    $("#active-days").textContent = active ? `Активность за период: ${active} ${active === 1 ? "день" : "дней"} · ${counts.reduce((a,b)=>a+b,0)} событий` : "За этот период событий обучения пока нет.";
  }
  function renderList(node, rows, renderer, empty) {
    node.replaceChildren();
    if (!rows.length) { const p=document.createElement("div"); p.className="empty-state"; p.textContent=empty; node.append(p); return; }
    rows.forEach(row => node.append(renderer(row)));
  }
  function simpleRow(title, subtitle) { const el=document.createElement("article"); el.className="exam-row"; const strong=document.createElement("b"); strong.textContent=title; const small=document.createElement("small"); small.className="muted"; small.textContent=subtitle; el.append(strong,document.createElement("br"),small); return el; }
  async function load() {
    message($("#dashboard-status"), "Загружаем профиль и статистику…");
    try {
      const [me, stats, progress, exams, achievements, history, prefs, activity, discipline, attempts, learningTime] = await Promise.all([
        api("/me"), api("/me/stats"), api("/me/progress"), api("/me/exams"), api("/me/achievements"), api("/me/history"), api("/me/settings"), api("/me/activity-days"),
        api("/me/subject-stats"), api("/me/attempts"), api("/me/learning-time"),
      ]);
      if (!me.onboarding_completed) { location.replace("/login"); return; }
      activityDays=activity.items || []; profile=me; settings=prefs; historyRows=history.items || []; progressRows=progress.items || [];
      $("#website-theme").value=["dark","light","system"].includes(prefs.preferences?.theme)?prefs.preferences.theme:"dark";setWebsiteTheme($("#website-theme").value);
      dashboardReady = true;
      showPage();
      $("#top-username").textContent=me.username || me.email || "Ученик";
      $("#profile-name").textContent=me.username || "Ученик LrnMath";
      $("#profile-caption").textContent=me.education ? `${me.education}${me.study_course ? ` · ${me.study_course}` : ""}` : "Ученик LrnMath";
      $("#profile-role").textContent=me.role==="admin"?"♛ Администратор":"Студент";
      await renderAvatar(me);
      const xp=Number(stats.xp)||0, level=Number(stats.level)||1, within=xp%100;
      $("#profile-level").textContent=level; $("#profile-xp").textContent=xp.toLocaleString("ru-RU"); $("#xp-fill").style.width=`${within}%`;
      $("#xp-next").textContent=`${100-within} XP до следующего уровня`;
      const answered=Number(stats.answered)||0;
      $("#metric-topics").textContent=Number(stats.completed_topics)||0; $("#metric-answers").textContent=answered;
      const verified = Number(stats.verified_answers) || 0;
      $("#metric-verified").textContent = verified && Number.isFinite(stats.verified_correct)
        ? `Верно подтверждено: ${stats.verified_correct} из ${verified}` : "Нет подтверждённых ответов";
      $("#metric-accuracy").textContent = verified && stats.accuracy != null ? `${stats.accuracy}%` : "Нет данных";
      $("#metric-correct").textContent=Number(stats.verified_correct)||0;
      $("#metric-incorrect").textContent=Number(stats.verified_incorrect)||0;
      $("#metric-exams").textContent=Number(stats.exams)||0;
      $("#metric-exam-average").textContent=stats.average_exam_score==null?"Нет данных":`${stats.average_exam_score}%`;
      $("#metric-achievements").textContent=Number(stats.achievements)||0;
      for(const period of ["today","week","month","all"]){const node=$("#time-"+period);if(node)node.textContent=learningTime.has_data?formatDuration(learningTime.seconds?.[period]||0):"Нет данных";}
      $("#time-updated").textContent=`Учтено время при открытой вкладке и активности · ${LrnDates.formatDateTime(learningTime.updated_at)}`;
      $("#admin-shortcut").hidden=me.role!=="admin";
      const petType=prefs.pet||"Луми";
      const petChoice=document.querySelector(`input[name="account-pet"][value="${CSS.escape(petType)}"]`);if(petChoice)petChoice.checked=true;
      const petImages={"Луми":"lumi.svg","Луна":"luna.svg","Искра":"iskra.svg","Пиксель":"pixel-mascot.svg"};
      $("#pet-name").textContent=prefs.pet_name || petType;
      $("#pet-image").src="/static/images/"+(petImages[petType]||petImages["Луми"]);
      $("#pet-image").alt=`${prefs.pet_name || petType} — ${petType}`;
      $("#pet-icon").hidden=true;
      $("#pet-mode").textContent=`Режим обучения: ${prefs.preferences?.desktop_mode || "не указан"}`;
      const petState=prefs.pet_state || {}; $("#pet-state").textContent=`Уровень аккаунта ${level} · ${xp.toLocaleString("ru-RU")} XP`+(Object.keys(petState).length ? " · Состояние питомца сохранено" : "");
      $("#profile-email").textContent=me.email || "Email не указан";
      $("#profile-created").textContent=me.created_at ? LrnDates.formatDateTime(me.created_at) : "—";
      $("#profile-verified").textContent=session.user?.email_confirmed_at ? "Подтверждена" : "Не подтверждена";
      $("#profile-math").textContent=prefs.math_level || "Не указан";
      $("#username").value=me.username || ""; $("#birth-date").value=me.birth_date || "";
      const education=$("#education"); education.querySelector("[data-legacy]")?.remove();
      if(me.education && ![...education.options].some(option=>option.value===me.education)) { const option=new Option(me.education,me.education); option.dataset.legacy="true"; education.add(option); }
      education.value=me.education || ""; $("#study-course").value=me.study_course || ""; courseVisibility();
      renderList($("#exam-list"), exams.items || [], x=>simpleRow(x.is_historical ? "Экзамен · результат не полностью подтверждён" : `${x.score}% · ${x.correct_answers}/${x.total_questions}`,LrnDates.formatDateTime(x.completed_at)), "Результатов экзаменов пока нет.");
      renderList($("#subject-performance"), (discipline.items || []).filter(item => item.completed_topics || item.verified_answers),
        item => simpleRow(item.name, `Изучено тем: ${item.completed_topics} · Верных: ${item.verified_correct} из ${item.verified_answers} проверенных`),
        "Статистика появится после прохождения темы или проверки ответов.");
      renderList($("#recent-attempts"), (attempts.items || []).slice(0, 12),
        item => simpleRow(item.prompt || "Задание", `${item.verified ? (item.is_correct ? "Верно" : "Неверно") : "Без серверной проверки"} · ${LrnDates.formatDateTime(item.created_at)}`),
        "Выполненных заданий пока нет.");
      const awards = new Map((achievements.catalog || []).map(x=>[x.id,x]));
      for(const earned of achievements.items || []) awards.set(earned.id,{...awards.get(earned.id),...earned});
      const earnedIds=new Set((achievements.items||[]).filter(x=>x.earned_at).map(x=>x.id));
      renderList($("#achievement-list"), [...awards.values()], x=>{const earned=earnedIds.has(x.id);const el=document.createElement("article");el.className="achievement-item"+(earned?" earned":"");const icon=document.createElement("i");icon.textContent=x.icon||"✦";const b=document.createElement("b");b.textContent=x.name;const small=document.createElement("small");small.textContent=x.description+" · "+(earned&&x.earned_at?LrnDates.formatDate(x.earned_at):`${x.progress||0} / ${x.target||0}`);el.append(icon,b,small);if(earned){const check=document.createElement("span");check.className="achievement-earned-check";check.setAttribute("aria-label","Получено");check.textContent="✓";el.append(check);}return el;}, "Полученных достижений пока нет.");
      const enriched=await enrichTopics(progressRows);
      renderList($("#topic-list"), enriched, x=>{const el=document.createElement("article");el.className="topic-row";const head=document.createElement("div");head.className="topic-row-head";const name=document.createElement("b");name.textContent=x.name;const val=document.createElement("span");val.textContent=`${x.completed?"Завершено · ":""}${Math.round(Number(x.progress)||0)}%`;head.append(name,val);const bar=document.createElement("div");bar.className="topic-bar";const fill=document.createElement("span");fill.style.width=`${Math.max(0,Math.min(100,Number(x.progress)||0))}%`;bar.append(fill);const status=document.createElement("small");status.className="muted";status.textContent=`Статус: ${x.completed?"завершена":x.answered?"изучается":"не начата"} · Последняя активность: ${x.last_activity?LrnDates.formatDateTime(x.last_activity):"нет"}`;const detail=document.createElement("small");detail.className="muted";detail.textContent=`Уникальных заданий: ${x.answered||0} из ${x.total||0} · Верно: ${x.correct||0} · Неверно: ${x.incorrect||0}`;const resume=document.createElement("a");resume.className="topic-continue";resume.textContent=x.answered||x.completed?"Продолжить обучение":"Начать тему";resume.href="/learn.html?"+new URLSearchParams({subject:x.subject_id,topic:x.topic_id});el.append(head,bar,status,detail,resume);return el;}, "Темы пока недоступны.");
      const sortedHistory=[...historyRows].sort((a,b)=>new Date(b.occurred_at)-new Date(a.occurred_at));
      historyRows=sortedHistory; historyVisible=5; renderList($("#history-list"), sortedHistory.slice(0,historyVisible), x=>{const title=({attempt:"Практическая попытка",exam:"Экзамен",progress:"Обновлён прогресс темы",lesson_complete:"Завершён урок",topic_reset:"Сброшен прогресс темы",mistake:"Работа над ошибкой"})[x.type]||"Событие аккаунта";return simpleRow(title,LrnDates.formatDateTime(x.occurred_at));}, "История появится после активности в LrnMath Desktop."); $("#history-more").hidden=historyRows.length<=historyVisible;
      renderChart(Number($("#activity-range").value)); message($("#dashboard-status"), "");
    } catch(error) {
      log("load_dashboard",error);
      const msg=error.code==="database_schema_outdated"?"Профиль временно недоступен. Попробуйте позже.":(window.LrnMathErrors?.message(error,"Не удалось загрузить кабинет. Проверьте соединение.")||"Не удалось загрузить кабинет. Проверьте соединение.");
      message($("#dashboard-status"),msg,true);
      if(error.status===401) location.replace("/login");
    }
  }
  async function enrichTopics(rows) {
    try {
      const catalog=await fetch("/catalog/topics",{signal:AbortSignal.timeout(8000)}).then(r=>r.ok?r.json():{items:[]});
      const names=new Map((catalog.items||[]).map(topic=>[String(topic.id),`${topic.subject} · ${topic.name}`]));
      return rows.map(x=>({...x,name:names.get(String(x.topic_id))||`${x.subject||"Дисциплина"} · ${x.topic||x.topic_id}`}));
    } catch { return rows.map(x=>({...x,name:`${x.subject||"Дисциплина"} · ${x.topic||x.topic_id}`})); }
  }
  function formatDuration(seconds){const mins=Math.floor(Math.max(0,Number(seconds)||0)/60),hours=Math.floor(mins/60),rest=mins%60;return hours?`${hours} ч ${rest} мин`:`${rest} мин`;}
  function setWebsiteTheme(theme){const light=theme==="light"||theme==="system"&&!matchMedia("(prefers-color-scheme: dark)").matches;document.body.classList.toggle("theme-light",light);}
  $("#website-theme").addEventListener("change",async()=>{const theme=$("#website-theme").value;setWebsiteTheme(theme);try{await api("/me/settings",{method:"PATCH",body:JSON.stringify({preferences:{theme}})});settings.preferences={...(settings.preferences||{}),theme};message($("#settings-status"),"Тема сохранена в аккаунте.");}catch(error){log("theme_update",error);message($("#settings-status"),window.LrnMathErrors.message(error),true);}});
  matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change",()=>{if($("#website-theme").value==="system")setWebsiteTheme("system");});
  $("#activity-range").addEventListener("change",()=>renderChart(Number($("#activity-range").value)));
  const links = [...document.querySelectorAll('.dashboard-sidebar a[href^="?page="]')];
  function showPage() {
    const requested = new URL(location.href).searchParams.get("page");
    const page = links.some(a => a.search === "?page="+requested) ? requested : "overview";
    for (const section of document.querySelectorAll("[data-pages]"))
      section.hidden = !dashboardReady || !section.dataset.pages.split(" ").includes(page);
    for (const link of links) {
      const active = link.search === "?page="+page;
      link.classList.toggle("active", active);
      if (active) link.setAttribute("aria-current","page"); else link.removeAttribute("aria-current");
    }
  }
  function openPage(url) { history.pushState(null,"",url); showPage(); window.scrollTo(0,0); }
  for (const link of links) link.onclick = e => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault(); openPage(link.href);
  };
  window.addEventListener("popstate",showPage);
  showPage();
  document.querySelector("[data-scroll]").onclick=()=>{openPage("?page=profile");profileEdit(true);};
  function courseVisibility() { const education=$("#education").value; const relevant=["Средняя школа","Бакалавриат"].includes(education); $("#study-course-label").hidden=!relevant; const caption=$("#study-course-caption");if(caption)caption.textContent=education==="Средняя школа"?"Класс":"Курс"; }
  function profileEdit(active) { $("#profile-edit").hidden=active; $("#profile-form .profile-edit-actions").hidden=!active; $("#avatar-file").disabled=!active; $("#avatar-pencil").hidden=!active; $(".avatar-editor").hidden=!active; $("#avatar-delete").hidden=!active||(!avatarObjectUrl&&!croppedAvatar); $("#avatar-delete").disabled=!avatarObjectUrl&&!croppedAvatar; for(const field of $("#profile-form").querySelectorAll("input,select")) field.disabled=!active; courseVisibility(); }
  $("#education").addEventListener("change",courseVisibility);
  $("#profile-cancel").addEventListener("click",()=>{ if(profile){$("#username").value=profile.username||"";$("#birth-date").value=profile.birth_date||"";$("#education").value=profile.education||"";$("#study-course").value=profile.study_course||"";}$("#avatar-file").value="";croppedAvatar=null;avatarRemovalPending=false;if(previewObjectUrl)URL.revokeObjectURL(previewObjectUrl);previewObjectUrl=null;$("#avatar-preview").src=avatarObjectUrl||"";$("#avatar-preview").hidden=!avatarObjectUrl;$("#avatar-placeholder").hidden=!!avatarObjectUrl;profileEdit(false);message($("#profile-status"),"");});
  profileEdit(false);
  $("#history-more").addEventListener("click",()=>{const start=historyVisible;historyVisible+=5;for(const row of historyRows.slice(start,historyVisible)){const title=({attempt:"Практическая попытка",exam:"Экзамен",progress:"Обновлён прогресс темы",lesson_complete:"Завершён урок",topic_reset:"Сброшен прогресс темы",mistake:"Работа над ошибкой"})[row.type]||"Событие аккаунта";$("#history-list").append(simpleRow(title,LrnDates.formatDateTime(row.occurred_at)));}$("#history-more").hidden=historyRows.length<=historyVisible;});
  $("#profile-form").addEventListener("submit",async e=>{e.preventDefault();const button=e.currentTarget.querySelector("button[type=submit]");button.disabled=true;try{const education=$("#education").value.trim(),showCourse=["Средняя школа","Бакалавриат"].includes(education),previous={username:profile?.username||"",birth_date:profile?.birth_date||null,education:profile?.education||"",study_course:profile?.study_course||""};await api("/me",{method:"PATCH",body:JSON.stringify({username:$("#username").value.trim(),birth_date:$("#birth-date").value||null,education,study_course:showCourse?$("#study-course").value.trim():(profile?.study_course||"")})});try{if(croppedAvatar){const fresh=await auth.auth.getSession();if(fresh.error||!fresh.data.session)throw new Error("Сессия истекла. Войдите снова.");session=fresh.data.session;const form=new FormData();form.append("avatar",croppedAvatar,"profile.jpg");const response=await fetch("/api/v1/me/avatar",{method:"POST",headers:{Authorization:`Bearer ${session.access_token}`},body:form,signal:AbortSignal.timeout(25000)});const body=await response.json().catch(()=>({}));if(!response.ok)throw new Error(body.error||`Ошибка загрузки (${response.status})`);}else if(avatarRemovalPending)await api("/me/avatar",{method:"DELETE"});}catch(photoError){await api("/me",{method:"PATCH",body:JSON.stringify(previous)});throw photoError;}croppedAvatar=null;avatarRemovalPending=false;if(previewObjectUrl){URL.revokeObjectURL(previewObjectUrl);previewObjectUrl=null;}$("#avatar-file").value="";await load();profileEdit(false);message($("#profile-status"),"Изменения профиля сохранены.");}catch(error){log("profile_update",error);message($("#profile-status"),window.LrnMathErrors.message(error),true);}finally{button.disabled=false;}});
  const cropDialog=$("#avatar-crop-dialog"), cropCanvas=$("#avatar-crop-canvas"), cropContext=cropCanvas.getContext("2d"), cropZoom=$("#avatar-crop-zoom");
  let cropScale=1,cropX=0,cropY=0,cropDrag=null;
  function drawCrop(){if(!cropSource)return;const size=cropCanvas.width,scale=Math.max(size/cropSource.width,size/cropSource.height)*cropScale,w=cropSource.width*scale,h=cropSource.height*scale;cropContext.clearRect(0,0,size,size);cropContext.fillStyle="#071019";cropContext.fillRect(0,0,size,size);cropContext.drawImage(cropSource,(size-w)/2+cropX,(size-h)/2+cropY,w,h);}
  $("#avatar-pencil").addEventListener("click",()=>$("#avatar-file").click());
  $("#avatar-file").addEventListener("change",event=>{
    const file=event.target.files?.[0];croppedAvatar=null;if(!file)return;
    if(!["image/jpeg","image/png","image/webp"].includes(file.type)||file.size>4*1024*1024){message($("#profile-status"),"Выберите JPEG, PNG или WebP размером до 4 МБ.",true);event.target.value="";return;}
    const image=new Image();image.onload=()=>{if(image.naturalWidth<96||image.naturalHeight<96){message($("#profile-status"),"Минимальный размер фотографии — 96×96 пикселей.",true);event.target.value="";return;}cropSource=image;cropScale=Number(cropZoom.value)||1;cropX=0;cropY=0;drawCrop();cropDialog.showModal();};image.onerror=()=>{message($("#profile-status"),"Не удалось прочитать выбранное изображение.",true);event.target.value="";};image.src=URL.createObjectURL(file);if(previewObjectUrl)URL.revokeObjectURL(previewObjectUrl);previewObjectUrl=image.src;
  });
  cropZoom.addEventListener("input",()=>{cropScale=Number(cropZoom.value);drawCrop();});
  cropCanvas.addEventListener("pointerdown",event=>{cropDrag={x:event.clientX,y:event.clientY,px:cropX,py:cropY};cropCanvas.setPointerCapture(event.pointerId);});
  cropCanvas.addEventListener("pointermove",event=>{if(!cropDrag)return;const bounds=cropCanvas.getBoundingClientRect(),ratio=cropCanvas.width/bounds.width,scale=Math.max(cropCanvas.width/cropSource.width,cropCanvas.height/cropSource.height)*cropScale,w=cropSource.width*scale,h=cropSource.height*scale,maxX=Math.max(0,(w-cropCanvas.width)/2),maxY=Math.max(0,(h-cropCanvas.height)/2);cropX=Math.max(-maxX,Math.min(maxX,cropDrag.px+(event.clientX-cropDrag.x)*ratio));cropY=Math.max(-maxY,Math.min(maxY,cropDrag.py+(event.clientY-cropDrag.y)*ratio));drawCrop();});
  cropCanvas.addEventListener("pointerup",()=>{cropDrag=null;});
  $("#avatar-crop-cancel").addEventListener("click",()=>{cropDialog.close();$("#avatar-file").value="";if(previewObjectUrl){URL.revokeObjectURL(previewObjectUrl);previewObjectUrl=null;}});
  $("#avatar-crop-apply").addEventListener("click",()=>{cropCanvas.toBlob(blob=>{if(!blob){message($("#profile-status"),"Не удалось подготовить фотографию.",true);return;}croppedAvatar=new File([blob],"profile.jpg",{type:"image/jpeg"});avatarRemovalPending=false;$("#avatar-delete").hidden=false;$("#avatar-delete").disabled=false;if(previewObjectUrl)URL.revokeObjectURL(previewObjectUrl);previewObjectUrl=URL.createObjectURL(blob);$("#avatar-preview").src=previewObjectUrl;$("#avatar-preview").hidden=false;$("#avatar-placeholder").hidden=true;cropDialog.close();},"image/jpeg",.9);});
  $("#avatar-delete").addEventListener("click",()=>{avatarRemovalPending=true;croppedAvatar=null;$("#avatar-file").value="";$("#avatar-preview").hidden=true;$("#avatar-placeholder").hidden=false;$("#avatar-delete").hidden=true;$("#avatar-delete").disabled=true;message($("#profile-status"),"Фотография будет удалена после принятия изменений.");});
  $("#account-pet-save").addEventListener("click",async()=>{const pet=document.querySelector('input[name="account-pet"]:checked')?.value;if(!pet)return;const button=$("#account-pet-save");button.disabled=true;message($("#account-pet-status"),"Сохраняем выбор…");try{await api("/me/settings",{method:"PATCH",body:JSON.stringify({pet,pet_name:pet})});await load();message($("#account-pet-status"),"Выбор сохранён и будет синхронизирован с Desktop.");}catch(error){log("pet_update",error);message($("#account-pet-status"),window.LrnMathErrors.message(error),true);}finally{button.disabled=false;}});
  $("#change-password-form").addEventListener("submit",async event=>{event.preventDefault();const form=event.currentTarget,button=$("#change-password-submit"),oldPassword=$("#current-password").value,newPassword=$("#new-password").value;
    if(newPassword.length<8||!/[a-z]/.test(newPassword)||!/[A-Z]/.test(newPassword)||!/[0-9]/.test(newPassword)){message($("#settings-status"),"Пароль должен содержать не менее 8 символов, строчные и заглавные буквы и цифру.",true);return;}
    if(newPassword!==$("#confirm-new-password").value){message($("#settings-status"),"Новые пароли не совпадают.",true);return;}
    if(newPassword===oldPassword){message($("#settings-status"),"Новый пароль должен отличаться от текущего.",true);return;}
    button.disabled=true;message($("#settings-status"),"Проверяем текущий пароль…");
    try{const verified=await auth.auth.signInWithPassword({email:session.user.email,password:oldPassword});if(verified.error)throw verified.error;
      if(!verified.data.session||verified.data.user.id!==session.user.id)throw new Error("Не удалось подтвердить текущий аккаунт.");session=verified.data.session;
      const updated=await auth.auth.updateUser({password:newPassword});if(updated.error)throw updated.error;
      form.reset();const current=await auth.auth.getSession();if(current.error)throw current.error;if(current.data.session?.user.id===session.user.id)session=current.data.session;
      message($("#settings-status"),"Пароль успешно изменён.");
    }catch(error){log("password_change",error);message($("#settings-status"),window.LrnMathErrors.message(error,"Не удалось изменить пароль."),true);}finally{button.disabled=false;}
  });
  $("#signout").addEventListener("click",async()=>{const button=$("#signout");button.disabled=true;try{const {error}=await auth.auth.signOut();if(error)throw error;location.replace("/login");}catch(error){log("sign_out",error);message($("#dashboard-status"),"Не удалось завершить сессию. Повтори попытку.",true);button.disabled=false;}});
  auth.auth.getSession().then(({data,error})=>{if(error)throw error;session=data.session;if(!session){location.replace("/login");return;}load();}).catch(error=>{log("restore_session",error);location.replace("/login");});
  auth.auth.onAuthStateChange((event,current)=>{session=current;if(!current&&event==="SIGNED_OUT")location.replace("/login");});
})();
