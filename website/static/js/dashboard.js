(() => {
  const $ = (s) => document.querySelector(s);
  const cfg = window.LRNMATH_CONFIG || {};
  if (!cfg.authConfigured || !cfg.supabaseUrl || !cfg.supabasePublishableKey || !window.supabase) { location.replace("/login"); return; }
  if (cfg.installerAvailable) {
    const panel = $("#download");
    const button = panel?.querySelector("button[disabled]");
    if (button) {
      const link = document.createElement("a");
      link.className = "button";
      link.href = "/download/desktop";
      link.textContent = "Скачать установщик Windows";
      button.replaceWith(link);
      const description = panel.querySelector("p");
      if (description) description.textContent = "Скачайте LrnMath Desktop для Windows.";
    }
  }
  const authStorage = {
    getItem: async (key) => window.sessionStorage.getItem(key) || window.localStorage.getItem(key),
    setItem: async (key,value) => { const target=window.sessionStorage.getItem(key) ? window.sessionStorage : window.localStorage;target.setItem(key,value);(target===window.sessionStorage?window.localStorage:window.sessionStorage).removeItem(key); },
    removeItem: async (key) => { window.sessionStorage.removeItem(key); window.localStorage.removeItem(key); },
  };
  const auth = window.supabase.createClient(cfg.supabaseUrl, cfg.supabasePublishableKey, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "pkce", storage: authStorage } });
  let activityDays = [];
  let session = null, profile = null, settings = {}, historyRows = [], progressRows = [], refreshHandle = null, selectedPet="Луми";
  let avatarVersion = null, avatarObjectUrl = null, previewObjectUrl = null, cropSource = null;
  let dashboardReady = false, historyVisible = 5, dashboardLoadPromise = null, dashboardReloadRequested = false, attemptsCursor = null;
  let cachedAwards=null;
  let usernameLoading = true;
  function showUsernameLoading() {
    if (usernameLoading) $("#top-username").textContent = window.LrnLanguage?.translate("Загрузка…") || "Загрузка…";
  }
  showUsernameLoading();
  function setDashboardLoading(busy) {
    const main=$("#dashboard"), skeleton=$("#dashboard-skeleton"), nav=document.querySelector(".dashboard-sidebar nav");
    main.setAttribute("aria-busy",String(busy));
    skeleton.hidden=!busy;
    nav.inert=busy||!dashboardReady;
    nav.setAttribute("aria-busy",String(busy));
  }
  function renderPetName(){
    const pet=settings.pet||"Луми", name=settings.pet_name||pet;
    const display=name===pet?(window.LrnLanguage?.translate(pet)||pet):name;
    $("#pet-name").textContent=display;
    $("#pet-image").alt=display;
  }
  function renderAchievements(){
    if(!cachedAwards)return;
    renderList($("#achievement-list"),cachedAwards,x=>{
      const translated=window.LrnLanguage?.achievement(x)||x;
      const el=document.createElement("article");el.className="achievement-item";
      const icon=document.createElement("i");icon.textContent=x.icon||"✦";
      const b=document.createElement("b");b.textContent=translated.name;b.dataset.noLocalize="";
      const small=document.createElement("small");small.dataset.noLocalize="";
      small.textContent=translated.description+" · "+(x.earned_at?LrnDates.formatDate(x.earned_at):x.progress+" / "+x.target);
      el.append(icon,b,small);return el;
    },"Полученных достижений пока нет.");
  }
  window.addEventListener("lrn-language-changed",()=>{showUsernameLoading();if(dashboardReady){renderPetName();renderAchievements();}});
  const clean = (value) => String(value || "").replace(/\b(?:sb_secret_[A-Za-z0-9_-]+|eyJ[A-Za-z0-9_.-]+)\b/g, "[REDACTED]").slice(0, 240);
  function log(stage, error) { console.error("[LrnMath dashboard]", { stage, status: error?.status || null, code: error?.code || null, message: clean(error?.message || error) }); }
  function message(node, text, error = false) { if (node) { node.textContent = text || ""; node.classList.toggle("error", error); } }
  async function api(path, options = {}) {
    const current = await auth.auth.getSession();
    if (current.error) throw current.error;
    session = current.data.session;
    if (!session?.access_token) throw new Error("Сессия не найдена.");
    const send = token => fetch(`/api/v1${path}`, { ...options, headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), Authorization: `Bearer ${token}`, ...(options.headers || {}) }, signal: AbortSignal.timeout(20000) });
    let response = await send(session.access_token);
    if (response.status === 401) {
      const refreshed = await auth.auth.refreshSession();
      if (refreshed.error || !refreshed.data.session) throw refreshed.error || new Error("Сессия истекла. Войдите снова.");
      session = refreshed.data.session;
      response = await send(session.access_token);
    }
    const body = response.status === 204 ? {} : await response.json().catch(() => ({}));
    if (!response.ok) {
      const retryAfter=Number(response.headers.get("Retry-After"));
      const wait=Number.isFinite(retryAfter)&&retryAfter>0?` Повторите через ${Math.ceil(retryAfter/60)} мин.`:" Попробуйте позже.";
      throw Object.assign(new Error(response.status===429?`Слишком много попыток.${wait}`:body.error || `Ошибка сервера (${response.status})`), { status: response.status, code: body.code });
    }
    return body;
  }
  window.LrnLanguage?.attachSave(language=>api("/me/settings",{method:"PATCH",body:JSON.stringify({preferences:{language}})}));
  async function apiBatch(entries) {
    const results = Object.create(null);
    for (const [key, path] of entries) results[key] = await api(path);
    return results;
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
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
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
      $("#avatar-delete").disabled=!version?.startsWith("storage:");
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
  function simpleRow(title, subtitle, content=false) { const el=document.createElement("article"); el.className="exam-row"; const strong=document.createElement("b"); strong.textContent=title; if(content)strong.dataset.noLocalize=""; const small=document.createElement("small"); small.className="muted"; small.textContent=subtitle; if(content)small.dataset.noLocalize=""; el.append(strong,document.createElement("br"),small); return el; }
  function load() {
    if (dashboardLoadPromise) {
      dashboardReloadRequested = true;
      return dashboardLoadPromise;
    }
    dashboardLoadPromise = (async () => {
      try {
        do {
          dashboardReloadRequested = false;
          await loadOnce();
        } while (dashboardReloadRequested);
      } finally {
        dashboardLoadPromise = null;
      }
    })();
    return dashboardLoadPromise;
  }
  async function loadOnce() {
    setDashboardLoading(true);
    message($("#dashboard-status"), "");
    try {
      // Load identity first, then serialize dashboard requests. Each serverless
      // function instance has a one-connection SQLAlchemy pool with no overflow.
      const me = await api("/me");
      $("#top-username").textContent = me.username || me.email || "Ученик";
      const dashboard = await apiBatch([
        ["stats","/me/stats"], ["progress","/me/progress"], ["exams","/me/exams"],
        ["achievements","/me/achievements"], ["history","/me/history"], ["prefs","/me/settings"],
        ["activity","/me/activity-days"], ["discipline","/me/subject-stats"],
        ["attempts","/me/attempts-page"], ["learningTime","/me/learning-time"],
      ]);
      const {stats,progress,exams,achievements,history,prefs,activity,discipline,attempts,learningTime}=dashboard;
      if (!me.onboarding_completed) { location.replace("/login"); return; }
      activityDays=activity.items || []; profile=me; settings=prefs; historyRows=history.items || []; progressRows=progress.items || [];
      if(prefs.preferences?.language)window.LrnLanguage?.choose(prefs.preferences.language,false);
      $("#website-theme").value=["dark","light","system"].includes(prefs.preferences?.theme)?prefs.preferences.theme:"dark";setWebsiteTheme($("#website-theme").value);
      $("#top-username").textContent=me.username || me.email || "Ученик";
      $("#profile-name").textContent=me.username || "Ученик LrnMath";
      $("#profile-caption").textContent=me.education ? `${me.education}${me.study_course ? ` · ${me.study_course}` : ""}` : "Ученик LrnMath";
      $("#profile-role").textContent=me.role==="admin"?"♛ Администратор":me.role==="manager"?"Руководитель":"Студент";
      await renderAvatar(me);
      const xp=Number(stats.xp)||0, level=Number(stats.level)||1, within=xp%100;
      $("#profile-level").textContent=level; $("#profile-xp").textContent=xp.toLocaleString("ru-RU"); $("#xp-fill").style.width=`${within}%`;
      $("#xp-next").textContent=`${100-within} XP до следующего уровня`;
      const lastPosition = prefs.learning_position;
      const oldResume = document.getElementById("dashboard-resume-lesson");
      oldResume?.remove();
      if (lastPosition?.subject_id && lastPosition?.topic_id) {
        const resume = document.createElement("a");
        resume.id = "dashboard-resume-lesson";
        resume.className = "button button-small button-ghost";
        resume.style.marginTop = "12px";
        resume.href = "/learn.html?" + new URLSearchParams({subject:lastPosition.subject_id, topic:lastPosition.topic_id});
        resume.textContent = window.LrnLanguage?.translate?.("Продолжить обучение") || "Продолжить обучение";
        $("#xp-next").after(resume);
      }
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
      $("#admin-shortcut").hidden=!["admin","manager"].includes(me.role);
      const petType=prefs.pet||"Луми";selectedPet=petType;
      const petChoice=document.querySelector(`input[name="account-pet"][value="${CSS.escape(petType)}"]`);if(petChoice)petChoice.checked=true;
      const petImages={"Луми":"lumi.svg","Луна":"luna.svg","Искра":"iskra.svg","Пиксель":"pixel-mascot.svg"};
      renderPetName();
      $("#pet-image").src="/static/images/"+(petImages[petType]||petImages["Луми"]);
      $("#pet-image").alt=`${prefs.pet_name || petType} — ${petType}`;
      $("#pet-icon").hidden=true;
      $("#pet-mode").textContent="Выбирайте тему и количество заданий в своём темпе.";
      const petState=prefs.pet_state || {}; $("#pet-state").textContent=`Уровень аккаунта ${level} · ${xp.toLocaleString("ru-RU")} XP`+(Object.keys(petState).length ? " · Состояние питомца сохранено" : "");
      $("#profile-email").textContent=`${me.email || "Email не указан"} · ${session.user?.email_confirmed_at ? "почта подтверждена" : "почта не подтверждена"}`;
      $("#profile-created").textContent=me.created_at ? LrnDates.formatDateTime(me.created_at) : "—";
      $("#profile-verified").textContent=session.user?.email_confirmed_at ? "Подтверждена" : "Не подтверждена";
      $("#profile-math").textContent=prefs.math_level || "Не указан";
      $("#username").value=me.username || ""; $("#birth-date").value=me.birth_date || "";
      const education=$("#education"); education.querySelector("[data-legacy]")?.remove();
      if(me.education && ![...education.options].some(option=>option.value===me.education)) { const option=new Option(me.education,me.education); option.dataset.legacy="true"; education.add(option); }
      education.value=window.LrnEducation?.canonical(me.education)||me.education||""; courseVisibility(); window.LrnEducation?.setValue("study-course",me.study_course || "");
      window.LrnCountries?.ready.then(() => { window.LrnCountries.setValue("country-code",me.country_code || ""); }).catch(() => message($("#profile-status"),"Не удалось загрузить список стран.",true));
      renderList($("#exam-list"), exams.items || [], x=>simpleRow(x.is_historical ? "Экзамен · результат не полностью подтверждён" : `${x.score}% · ${x.correct_answers}/${x.total_questions}`,LrnDates.formatDateTime(x.completed_at)), "Результатов экзаменов пока нет.");
      renderList($("#subject-performance"), (discipline.items || []).filter(item => item.completed_topics || item.verified_answers),
        item => simpleRow(item.name, `Изучено тем: ${item.completed_topics} · Верных: ${item.verified_correct} из ${item.verified_answers} проверенных`),
        "Статистика появится после прохождения темы или проверки ответов.");
      attemptsCursor=attempts.next||null;$("#attempts-more").hidden=!attemptsCursor;
      renderList($("#recent-attempts"), attempts.items || [],
        attemptRow,
        "Выполненных заданий пока нет.");
      const awards = new Map((achievements.catalog || []).map(x=>[x.id,x]));
      for(const earned of achievements.items || []) awards.set(earned.id,{...awards.get(earned.id),...earned});
      cachedAwards=[...awards.values()];renderAchievements();
      const enriched=await enrichTopics(progressRows);
      renderList($("#topic-list"), enriched, x=>{const el=document.createElement("article");el.className="topic-row";const head=document.createElement("div");head.className="topic-row-head";const name=document.createElement("b");name.textContent=x.name;name.dataset.noLocalize="";const val=document.createElement("span");val.textContent=`${x.completed?"Завершено · ":""}${Math.round(Number(x.progress)||0)}%`;head.append(name,val);const bar=document.createElement("div");bar.className="topic-bar";const fill=document.createElement("span");fill.style.width=`${Math.max(0,Math.min(100,Number(x.progress)||0))}%`;bar.append(fill);const status=document.createElement("small");status.className="muted";status.textContent=`Статус: ${x.completed?"завершена":x.answered?"изучается":"не начата"} · Последняя активность: ${x.last_activity?LrnDates.formatDateTime(x.last_activity):"нет"}`;const detail=document.createElement("small");detail.className="muted";detail.textContent=`Уникальных заданий: ${x.answered||0} из ${x.total||0} · Верно: ${x.correct||0} · Неверно: ${x.incorrect||0}`;const resume=document.createElement("a");resume.className="topic-continue";resume.textContent="Открыть тему";resume.href="/learn.html?"+new URLSearchParams({subject:x.subject_id,topic:x.topic_id});el.append(head,bar,status,detail,resume);return el;}, "Темы пока недоступны.");
      const sortedHistory=[...historyRows].sort((a,b)=>new Date(b.occurred_at)-new Date(a.occurred_at));
      historyRows=sortedHistory; historyVisible=5; renderList($("#history-list"), sortedHistory.slice(0,historyVisible), x=>{const title=({attempt:"Практическая попытка",exam:"Экзамен",progress:"Обновлён прогресс темы",lesson_complete:"Завершён урок",topic_reset:"Сброшен прогресс темы",mistake:"Работа над ошибкой"})[x.type]||"Событие аккаунта";return simpleRow(title,LrnDates.formatDateTime(x.occurred_at));}, "История появится после активности в LrnMath Desktop."); $("#history-more").hidden=historyRows.length<=historyVisible;
      renderChart(Number($("#activity-range").value)); message($("#dashboard-status"), "");
      dashboardReady=true;showPage();setDashboardLoading(false);loadNotifications();
    } catch(error) {
      log("load_dashboard",error);
      const msg=error.code==="database_schema_outdated"?"Схема облачной базы требует обновления. Обратитесь к администратору.":error.message||"Не удалось загрузить кабинет. Проверь соединение.";
      setDashboardLoading(false);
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
  $("#website-theme").addEventListener("change",async()=>{const theme=$("#website-theme").value;setWebsiteTheme(theme);try{await api("/me/settings",{method:"PATCH",body:JSON.stringify({preferences:{theme}})});settings.preferences={...(settings.preferences||{}),theme};message($("#settings-status"),"Тема сохранена в аккаунте.");}catch(error){log("theme_update",error);message($("#settings-status"),error.message,true);}});
  matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change",()=>{if($("#website-theme").value==="system")setWebsiteTheme("system");});
  $("#activity-range").addEventListener("change",()=>renderChart(Number($("#activity-range").value)));
  let notificationsRequest=null;
  $("#notification-bell").parentElement.append($("#notifications"));
  async function loadNotifications(){
    if(notificationsRequest)return notificationsRequest;
    notificationsRequest=(async()=>{
      const status=$("#notifications-status"),root=$("#notification-list");status.textContent="Загружаем уведомления…";
      try{
        const result=await api("/me/notifications"),items=(result.items||[]).filter(item=>!item.dismissed_at);
        root.replaceChildren(...(items.length?items.map(item=>{const card=document.createElement("article");card.className="exam-row";card.append(simpleRow(`${item.icon||"🔔"} ${item.title}`,item.body,true),document.createElement("small"));card.lastChild.textContent=LrnDates.formatDateTime(item.created_at);if(!item.read_at)card.classList.add("notification-unread");const remove=document.createElement("button");remove.type="button";remove.className="button-ghost";remove.textContent="Удалить";remove.setAttribute("aria-label",`Удалить уведомление «${item.title}»`);remove.onclick=async()=>{remove.disabled=true;try{await api(`/me/notifications/${item.id}`,{method:"DELETE"});await loadNotifications();}catch(error){status.textContent=error.message;remove.disabled=false;}};card.append(remove);return card;}):[simpleRow("Пока нет уведомлений","Новые сообщения платформы появятся здесь.")]));
        status.textContent=`Уведомлений: ${items.length} · непрочитанных: ${items.filter(item=>!item.read_at).length}`;
        const unread=items.filter(item=>!item.read_at).length,badge=$("#notification-count");
        badge.hidden=unread===0;badge.textContent=String(unread);
        $("#notification-bell").setAttribute("aria-label",`Уведомления, непрочитанных: ${unread}`);
      }catch(error){status.textContent=error.message||"Не удалось загрузить уведомления.";}
    })().finally(()=>{notificationsRequest=null;});
    return notificationsRequest;
  }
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
    if (!dashboardReady || $("#dashboard").getAttribute("aria-busy")==="true") { e.preventDefault(); return; }
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault(); openPage(link.href);
  };
  window.addEventListener("popstate",showPage);
  showPage();
  $("#notification-bell").onclick=async()=>{
    const panel=$("#notifications");panel.hidden=!panel.hidden;
    $("#notification-bell").setAttribute("aria-expanded",String(!panel.hidden));
    if(panel.hidden)return;
    await loadNotifications();
    try{await api("/me/notifications/read-all",{method:"POST"});await loadNotifications();}
    catch(error){$("#notifications-status").textContent=error.message||"Не удалось отметить уведомления прочитанными.";}
  };
  document.addEventListener("click",event=>{if(!event.target.closest("#notifications,#notification-bell")){$("#notifications").hidden=true;$("#notification-bell").setAttribute("aria-expanded","false");}});
  function attemptRow(item){return simpleRow(item.prompt||"Задание",`${item.verified?(item.is_correct?"Верно":"Неверно"):"Без серверной проверки"} · ${LrnDates.formatDateTime(item.created_at)}`);}
  $("#attempts-more").onclick=async event=>{
    const button=event.currentTarget;if(!attemptsCursor)return;button.disabled=true;
    try{const result=await api(`/me/attempts-page?before=${encodeURIComponent(attemptsCursor)}`);
      $("#recent-attempts").append(...(result.items||[]).map(attemptRow));attemptsCursor=result.next||null;button.hidden=!attemptsCursor;
    }catch(error){message($("#dashboard-status"),error.message,true);}finally{button.disabled=false;}
  };
  $("#notifications-clear-all").onclick=async event=>{
    if(!confirm(window.LrnLanguage.translate("Очистить все уведомления в вашем личном кабинете? История административных рассылок сохранится.")))return;
    const button=event.currentTarget;button.disabled=true;
    try{await api("/me/notifications",{method:"DELETE"});await loadNotifications();}
    catch(error){$("#notifications-status").textContent=error.message||"Не удалось очистить уведомления.";}
    finally{button.disabled=false;}
  };

  function courseVisibility() { const education=$("#education").value;const allowed=window.LrnEducation?.courses[education];$("#study-course-label").hidden=allowed!==null&&(!allowed||!allowed.length);const caption=$("#study-course-caption");if(caption)caption.textContent=education.includes("школа")?"Класс":"Курс или уточнение";window.LrnEducation?.refresh(); }
  $("#education").addEventListener("change",courseVisibility);
  const profileFieldSelectors={username:"#username",birth_date:"#birth-date",country_code:"#country-code",education:"#education",study_course:"#study-course"};
  async function saveProfileField(key){
    const field=$(profileFieldSelectors[key]),button=document.querySelector(`[data-profile-edit="${key}"]`),old=profile?.[key]??"";
    const value=key==="birth_date"?(field.value||null):key==="study_course"?(window.LrnEducation?.getValue("study-course")||""):field.value.trim();
    if(value===(old||null)){field.disabled=true;if(key==="country_code")window.LrnCountries?.disable("country-code");if(key==="study_course")window.LrnEducation?.setDisabled("study-course",true);button.disabled=false;return;}
    button.disabled=true;field.disabled=true;if(key==="study_course")window.LrnEducation?.setDisabled("study-course",true);message($("#profile-status"),"Сохраняем…");
    try{
      const saved=await api("/me",{method:"PATCH",body:JSON.stringify({[key]:value})});
      profile={...profile,...saved};
      if(key==="education")window.LrnEducation?.setValue("study-course",saved.study_course||"");
      if(key==="username"){$("#profile-name").textContent=value||"Ученик LrnMath";$("#top-username").textContent=value||profile.email||"Ученик";}
      if(key==="education"){$("#profile-caption").textContent=value?`${value}${profile.study_course?` · ${profile.study_course}`:""}`:"Ученик LrnMath";courseVisibility();}
      if(key==="study_course"){$("#profile-caption").textContent=profile.education?`${profile.education}${value?` · ${value}`:""}`:"Ученик LrnMath";}
      message($("#profile-status"),"Сохранено");
    }catch(error){if(key==="study_course")window.LrnEducation?.setValue("study-course",old||"");else field.value=old||"";log("profile_field_update",error);message($("#profile-status"),error.message||"Не удалось сохранить профиль.",true);}
    finally{field.disabled=true;if(key==="country_code")window.LrnCountries?.disable("country-code");if(key==="study_course")window.LrnEducation?.setDisabled("study-course",true);button.disabled=false;}
  }
  for(const [key,selector] of Object.entries(profileFieldSelectors)){
    const field=$(selector),button=document.querySelector(`[data-profile-edit="${key}"]`);
    button.addEventListener("click",()=>{field.disabled=false;if(key==="country_code")window.LrnCountries?.focus("country-code");else{if(key==="study_course")window.LrnEducation?.setDisabled("study-course",false);field.focus();if(field.select)field.select();}});
    field.addEventListener("change",()=>{if(field.disabled)return;if(key==="study_course"&&field.value==="__other__"){$("#study-course-custom").focus();return;}saveProfileField(key);});
    field.addEventListener("keydown",event=>{if(event.key==="Escape"){if(key==="study_course")window.LrnEducation?.setValue("study-course",profile?.[key]||"");else field.value=profile?.[key]||"";field.disabled=true;button.disabled=false;}});
  }
  const customCourse=$("#study-course-custom");
  customCourse?.addEventListener("blur",()=>{if(!$("#study-course").disabled&&customCourse.value.trim())saveProfileField("study_course");});
  customCourse?.addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();if(customCourse.value.trim())saveProfileField("study_course");}else if(event.key==="Escape"){window.LrnEducation?.setValue("study-course",profile?.study_course||"");window.LrnEducation?.setDisabled("study-course",true);}});
  $("#profile-form").addEventListener("submit",event=>event.preventDefault());
  $("#history-more").addEventListener("click",()=>{const start=historyVisible;historyVisible+=5;for(const row of historyRows.slice(start,historyVisible)){const title=({attempt:"Практическая попытка",exam:"Экзамен",progress:"Обновлён прогресс темы",lesson_complete:"Завершён урок",topic_reset:"Сброшен прогресс темы",mistake:"Работа над ошибкой"})[row.type]||"Событие аккаунта";$("#history-list").append(simpleRow(title,LrnDates.formatDateTime(row.occurred_at)));}$("#history-more").hidden=historyRows.length<=historyVisible;});
  async function saveAvatar(file){
    const button=$("#avatar-pencil");button.setAttribute("aria-busy","true");message($("#profile-status"),"Сохраняем фотографию…");
    try{const fresh=await auth.auth.getSession();if(fresh.error||!fresh.data.session)throw new Error("Сессия истекла. Войдите снова.");session=fresh.data.session;const form=new FormData();form.append("avatar",file,"profile.jpg");const response=await fetch("/api/v1/me/avatar",{method:"POST",headers:{Authorization:`Bearer ${session.access_token}`},body:form,signal:AbortSignal.timeout(25000)});const body=await response.json().catch(()=>({}));if(!response.ok)throw new Error(body.error||`Не удалось загрузить фотографию (${response.status})`);await load();message($("#profile-status"),"Сохранено");}
    catch(error){log("avatar_upload",error);message($("#profile-status"),error.message||"Не удалось загрузить фотографию.",true);}
    finally{button.removeAttribute("aria-busy");$("#avatar-file").value="";const menu=$("#avatar-pencil").closest("details");if(menu)menu.open=false;}
  }
  const cropDialog=$("#avatar-crop-dialog"), cropCanvas=$("#avatar-crop-canvas"), cropContext=cropCanvas.getContext("2d"), cropZoom=$("#avatar-crop-zoom");
  let cropScale=1,cropX=0,cropY=0,cropDrag=null;
  function drawCrop(){if(!cropSource)return;const size=cropCanvas.width,scale=Math.max(size/cropSource.width,size/cropSource.height)*cropScale,w=cropSource.width*scale,h=cropSource.height*scale;cropContext.clearRect(0,0,size,size);cropContext.fillStyle="#071019";cropContext.fillRect(0,0,size,size);cropContext.drawImage(cropSource,(size-w)/2+cropX,(size-h)/2+cropY,w,h);}
  $("#avatar-change").addEventListener("click",()=>$("#avatar-file").click());
  $("#avatar-file").addEventListener("change",event=>{
    const file=event.target.files?.[0];if(!file)return;
    if(!["image/jpeg","image/png","image/webp"].includes(file.type)||file.size>4*1024*1024){message($("#profile-status"),"Выберите JPEG, PNG или WebP размером до 4 МБ.",true);event.target.value="";return;}
    const image=new Image();image.onload=()=>{if(image.naturalWidth<96||image.naturalHeight<96){message($("#profile-status"),"Минимальный размер фотографии — 96×96 пикселей.",true);event.target.value="";return;}cropSource=image;cropScale=Number(cropZoom.value)||1;cropX=0;cropY=0;drawCrop();cropDialog.showModal();};image.onerror=()=>{message($("#profile-status"),"Не удалось прочитать выбранное изображение.",true);event.target.value="";};image.src=URL.createObjectURL(file);if(previewObjectUrl)URL.revokeObjectURL(previewObjectUrl);previewObjectUrl=image.src;
  });
  cropZoom.addEventListener("input",()=>{cropScale=Number(cropZoom.value);drawCrop();});
  cropCanvas.addEventListener("pointerdown",event=>{cropDrag={x:event.clientX,y:event.clientY,px:cropX,py:cropY};cropCanvas.setPointerCapture(event.pointerId);});
  cropCanvas.addEventListener("pointermove",event=>{if(!cropDrag)return;const bounds=cropCanvas.getBoundingClientRect(),ratio=cropCanvas.width/bounds.width,scale=Math.max(cropCanvas.width/cropSource.width,cropCanvas.height/cropSource.height)*cropScale,w=cropSource.width*scale,h=cropSource.height*scale,maxX=Math.max(0,(w-cropCanvas.width)/2),maxY=Math.max(0,(h-cropCanvas.height)/2);cropX=Math.max(-maxX,Math.min(maxX,cropDrag.px+(event.clientX-cropDrag.x)*ratio));cropY=Math.max(-maxY,Math.min(maxY,cropDrag.py+(event.clientY-cropDrag.y)*ratio));drawCrop();});
  cropCanvas.addEventListener("pointerup",()=>{cropDrag=null;});
  $("#avatar-crop-cancel").addEventListener("click",()=>{cropDialog.close();$("#avatar-file").value="";if(previewObjectUrl){URL.revokeObjectURL(previewObjectUrl);previewObjectUrl=null;}const menu=$("#avatar-pencil").closest("details");if(menu)menu.open=false;});
  $("#avatar-crop-apply").addEventListener("click",()=>{cropCanvas.toBlob(blob=>{if(!blob){message($("#profile-status"),"Не удалось подготовить фотографию.",true);return;}if(previewObjectUrl)URL.revokeObjectURL(previewObjectUrl);previewObjectUrl=URL.createObjectURL(blob);$("#avatar-preview").src=previewObjectUrl;$("#avatar-preview").hidden=false;$("#avatar-placeholder").hidden=true;cropDialog.close();saveAvatar(new File([blob],"profile.jpg",{type:"image/jpeg"}));},"image/jpeg",.9);});
  $("#avatar-delete").addEventListener("click",async()=>{const button=$("#avatar-delete");button.disabled=true;message($("#profile-status"),"Удаляем фотографию…");try{await api("/me/avatar",{method:"DELETE"});await load();message($("#profile-status"),"Сохранено");}catch(error){log("avatar_delete",error);message($("#profile-status"),error.message||"Не удалось удалить фотографию.",true);}finally{button.disabled=false;const menu=$("#avatar-pencil").closest("details");if(menu)menu.open=false;}});
  for(const option of document.querySelectorAll('input[name="account-pet"]'))option.addEventListener("change",async()=>{if(!option.checked)return;const status=$("#account-pet-status"),pet=option.value;message(status,"Сохраняем выбор…");for(const input of document.querySelectorAll('input[name="account-pet"]'))input.disabled=true;try{await api("/me/settings",{method:"PATCH",body:JSON.stringify({pet,pet_name:pet})});selectedPet=pet;const petImages={"Луми":"lumi.svg","Луна":"luna.svg","Искра":"iskra.svg","Пиксель":"pixel-mascot.svg"};settings={...settings,pet,pet_name:pet};renderPetName();$("#pet-image").src="/static/images/"+(petImages[pet]||petImages["Луми"]);message(status,"Выбранный питомец сохранён и синхронизируется с Desktop.");}catch(error){log("pet_update",error);for(const input of document.querySelectorAll('input[name="account-pet"]'))input.checked=input.value===selectedPet;message(status,error.message||"Не удалось сохранить выбор питомца.",true);}finally{for(const input of document.querySelectorAll('input[name="account-pet"]'))input.disabled=false;}});
  $("#change-password-form").addEventListener("submit",async event=>{event.preventDefault();const form=event.currentTarget,button=$("#change-password-submit"),oldPassword=$("#current-password").value,newPassword=$("#new-password").value;
    if(newPassword.length<8||!/[a-z]/.test(newPassword)||!/[A-Z]/.test(newPassword)||!/[0-9]/.test(newPassword)){message($("#settings-status"),"Пароль должен содержать не менее 8 символов, строчные и заглавные буквы и цифру.",true);return;}
    if(newPassword!==$("#confirm-new-password").value){message($("#settings-status"),"Новые пароли не совпадают.",true);return;}
    if(newPassword===oldPassword){message($("#settings-status"),"Новый пароль должен отличаться от текущего.",true);return;}
    button.disabled=true;message($("#settings-status"),"Проверяем текущий пароль…");
    try{const verified=await auth.auth.signInWithPassword({email:session.user.email,password:oldPassword});if(verified.error)throw new Error("Текущий пароль неверен или Supabase временно недоступен.");
      if(!verified.data.session||verified.data.user.id!==session.user.id)throw new Error("Не удалось подтвердить текущий аккаунт.");session=verified.data.session;
      const updated=await auth.auth.updateUser({password:newPassword});if(updated.error)throw updated.error;
      form.reset();const current=await auth.auth.getSession();if(current.error)throw current.error;if(current.data.session?.user.id===session.user.id)session=current.data.session;
      message($("#settings-status"),"Пароль успешно изменён через Supabase Auth.");
    }catch(error){log("password_change",error);message($("#settings-status"),error.message||"Не удалось изменить пароль.",true);}finally{button.disabled=false;}
  });
  $("#signout").addEventListener("click",async()=>{const button=$("#signout");button.disabled=true;try{const {error}=await auth.auth.signOut();if(error)throw error;location.replace("/login");}catch(error){log("sign_out",error);message($("#dashboard-status"),"Не удалось завершить сессию. Повтори попытку.",true);button.disabled=false;}});
  const deleteSection=document.createElement("section");deleteSection.className="account-pet-settings";
  const deleteTitle=document.createElement("h3");deleteTitle.textContent="Удаление аккаунта";
  const deleteDescription=document.createElement("p");deleteDescription.className="muted";deleteDescription.textContent="Личные данные и прогресс будут удалены без возможности восстановления.";
  const deleteButton=document.createElement("button");deleteButton.type="button";deleteButton.className="button-ghost";deleteButton.textContent="Удалить аккаунт";
  const deleteDialog=document.createElement("dialog");deleteDialog.className="account-delete-dialog";
  const deleteForm=document.createElement("form");deleteForm.method="dialog";
  const deleteHeading=document.createElement("h2");deleteHeading.textContent="Подтвердите удаление";
  const deleteWarning=document.createElement("p");deleteWarning.textContent="Введите УДАЛИТЬ и текущий пароль. Личные данные и файлы нельзя будет восстановить.";
  const deleteConfirmation=document.createElement("input");deleteConfirmation.placeholder="УДАЛИТЬ";deleteConfirmation.required=true;
  const deletePassword=document.createElement("input");deletePassword.type="password";deletePassword.autocomplete="current-password";deletePassword.placeholder="Текущий пароль";deletePassword.required=true;
  const googleReauth=document.createElement("button");googleReauth.type="button";googleReauth.className="button-ghost";googleReauth.textContent="Подтвердить через Google";
  let googleVerified=Boolean(sessionStorage.getItem("lrnmath_delete_google_verified"));
  sessionStorage.removeItem("lrnmath_delete_google_verified");
  if(googleVerified){deletePassword.required=false;deletePassword.hidden=true;deleteWarning.textContent="Повторный вход через Google подтверждён. Введите УДАЛИТЬ для окончательного удаления.";}
  googleReauth.onclick=async()=>{if(deletingAccount)return;googleReauth.disabled=true;try{
    const current=await auth.auth.getSession();if(!current.data.session?.user?.id)throw new Error("Войдите в аккаунт повторно.");
    sessionStorage.setItem("lrnmath_delete_google_reauth",current.data.session.user.id);
    const {error}=await auth.auth.signInWithOAuth({provider:"google",options:{redirectTo:`${location.origin}/auth/callback`,scopes:"email profile"}});
    if(error)throw error;
  }catch(error){sessionStorage.removeItem("lrnmath_delete_google_reauth");message($("#settings-status"),"Не удалось подтвердить вход через Google. Попробуйте ещё раз.",true);googleReauth.disabled=false;}};
  const deleteSubmit=document.createElement("button");deleteSubmit.type="submit";deleteSubmit.textContent="Удалить навсегда";
  const deleteCancel=document.createElement("button");deleteCancel.type="button";deleteCancel.textContent="Отмена";deleteCancel.onclick=()=>deleteDialog.close();
  deleteForm.append(deleteHeading,deleteWarning,deleteConfirmation,deletePassword,googleReauth,deleteSubmit,deleteCancel);deleteDialog.append(deleteForm);document.body.append(deleteDialog);
  deleteButton.onclick=()=>deleteDialog.showModal();deleteSection.append(deleteTitle,deleteDescription,deleteButton);$("#settings").append(deleteSection);
  if(googleVerified)deleteDialog.showModal();
  let deletingAccount=false;
  deleteForm.onsubmit=async event=>{event.preventDefault();if(deletingAccount)return;deletingAccount=true;deleteSubmit.disabled=true;deleteCancel.disabled=true;try{await api("/me/delete-account",{method:"POST",body:JSON.stringify({confirmation:deleteConfirmation.value,...(googleVerified?{oauth_reauthenticated:true}:{password:deletePassword.value})})});await auth.auth.signOut();location.replace("/");}catch(error){message($("#settings-status"),error.message,true);deleteDialog.close();}finally{deletePassword.value="";deleteSubmit.disabled=false;deleteCancel.disabled=false;deletingAccount=false;}};
  auth.auth.getSession().then(({data,error})=>{if(error)throw error;session=data.session;if(!session){location.replace("/login");return;}
    usernameLoading=false;
    $("#top-username").textContent=session.user?.email||"—";
    load();
  }).catch(error=>{log("restore_session",error);location.replace("/login");});
  auth.auth.onAuthStateChange((event,current)=>{session=current;if(!current&&event==="SIGNED_OUT")location.replace("/login");});
})();
