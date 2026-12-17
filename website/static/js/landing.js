(() => {
  const slides = [
    { src: "/static/images/desktop-home.png", alt: "Главная панель приложения LrnMath", title: "Главная панель LrnMath", heading: "Удобный интерфейс — всё под рукой", text: "Главная панель объединяет разделы высшей математики, прогресс обучения и ИИ-помощника." },
    { src: "/static/images/desktop-analytics.png", alt: "Раздел ИИ-аналитики и ошибок LrnMath", title: "Аналитика и ошибки", heading: "Возвращайтесь к сложным темам", text: "Раздел диагностики показывает сохранённые результаты и темы курса. Новые показатели появляются по мере обучения." },
    { src: "/static/images/desktop-math-lab.png", alt: "График функции в Math Lab", title: "Math Lab · 2D график", heading: "Исследуйте математические функции", text: "Стройте графики, меняйте масштаб и изучайте поведение функций в лаборатории LrnMath." },
    { src: "/static/images/desktop-geometry.png", alt: "3D-геометрическая модель в Math Lab", title: "Math Lab · 3D геометрия", heading: "Рассматривайте объекты в 3D", text: "Настраивайте параметры и вращайте геометрические модели, чтобы лучше понять их свойства." },
  ];
  const publicConfig = window.LRNMATH_CONFIG || {};
  const downloadSection = document.querySelector("#download");
  if (downloadSection && publicConfig.installerAvailable) {
    const downloadButton = downloadSection.querySelector("button[disabled]");
    if (downloadButton) { const link = document.createElement("a"); link.className = downloadButton.className; link.href = "/download/desktop"; link.textContent = "Скачать установщик Windows"; downloadButton.replaceWith(link); }
    const heroDownload = document.querySelector('.hero a[href="#download"]');
    if (heroDownload) heroDownload.href = "/download/desktop";
  }
  const image = document.querySelector("#product-screen");
  if (!image) return;
  let active = 0;
  const dots = document.querySelector("#screen-dots");
  function show(index) {
    active = (index + slides.length) % slides.length;
    const item = slides[active];
    image.style.opacity = "0";
    window.setTimeout(() => { image.src = item.src; image.alt = item.alt; image.style.opacity = "1"; }, 120);
    document.querySelector("#screen-title").textContent = item.title;
    document.querySelector("#screen-heading").textContent = item.heading;
    document.querySelector("#screen-description").textContent = item.text;
    window.LrnLanguage?.refresh?.();
    document.querySelector("#screen-count").textContent = `${String(active+1).padStart(2,"0")} / ${String(slides.length).padStart(2,"0")}`;
    [...dots.children].forEach((button,i) => { button.classList.toggle("active",i===active); button.setAttribute("aria-current",i===active?"true":"false"); });
  }
  slides.forEach((slide,index) => { const button=document.createElement("button"); button.type="button"; button.className=index===0?"active":""; button.setAttribute("aria-label",`Показать экран ${index+1}: ${slide.title}`); button.addEventListener("click",()=>show(index)); dots.append(button); });
  document.querySelector(".screen-prev").addEventListener("click",()=>show(active-1));
  document.querySelector(".screen-next").addEventListener("click",()=>show(active+1));
  const toggle=document.querySelector(".menu-toggle"), nav=document.querySelector(".main-nav");
  toggle?.addEventListener("click",()=>{const open=nav.classList.toggle("open");toggle.setAttribute("aria-expanded",String(open));});
  nav?.querySelectorAll("a").forEach(link=>link.addEventListener("click",()=>{nav.classList.remove("open");toggle?.setAttribute("aria-expanded","false");}));
  const reveal=new IntersectionObserver(entries=>entries.forEach(entry=>{if(entry.isIntersecting){entry.target.classList.add("in-view");reveal.unobserve(entry.target);}}),{threshold:.08});
  document.querySelectorAll(".feature-card,.split-section,.showcase,.benefit-grid article,.pet-banner,.download-section,.faq-section").forEach(node=>reveal.observe(node));
})();

// The landing page is public, but its account links reflect an existing Supabase session.
(() => {
  const cfg = window.LRNMATH_CONFIG || {};
  if (!cfg.authConfigured || !cfg.supabaseUrl || !cfg.supabasePublishableKey || !window.supabase) return;
  const storage = {
    getItem: async key => sessionStorage.getItem(key) || localStorage.getItem(key),
    setItem: async (key, value) => {
      const target = sessionStorage.getItem(key) ? sessionStorage : localStorage;
      target.setItem(key, value);
      (target === sessionStorage ? localStorage : sessionStorage).removeItem(key);
    },
    removeItem: async key => { sessionStorage.removeItem(key); localStorage.removeItem(key); },
  };
  const client = window.supabase.createClient(cfg.supabaseUrl, cfg.supabasePublishableKey,
    { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, storage } });
  function showAccount(session) {
    for (const link of document.querySelectorAll('.header-actions a,.site-footer a')) {
      if (!link.closest(".header-actions,.site-footer")) continue;
      if (!["/login", "/register"].includes(link.dataset.originalHref || link.getAttribute("href"))) continue;
      if (!link.dataset.originalHref) link.dataset.originalHref = link.getAttribute("href");
      link.href = session ? "/dashboard" : link.dataset.originalHref;
      link.classList.toggle("account-link", Boolean(session));
      link.textContent = session ? "Личный кабинет" : link.dataset.originalHref === "/login" ? "Войти" : "Регистрация";
      if (session && link.dataset.originalHref === "/register") link.hidden = true;
      else link.hidden = false;
    }
    const actions=document.querySelector(".header-actions");
    const language=actions?.querySelector("[data-language-host]");
    const account=actions?.querySelector(".account-link:not([hidden])")||actions?.querySelector('a[href="/login"]');
    if(language&&account)actions.insertBefore(language,account);
    window.LrnLanguage?.refresh?.();
  }
  client.auth.getSession().then(({ data, error }) => {
    if (error) { console.error("[LrnMath landing] session_restore", error.code || error.name); return; }
    showAccount(data.session);
  }).catch(error => console.error("[LrnMath landing] session_restore", error?.name || "network_error"));
  client.auth.onAuthStateChange((_event, session) => showAccount(session));
})();
