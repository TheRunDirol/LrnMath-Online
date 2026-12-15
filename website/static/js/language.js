(() => {
  const names={ru:"Русский",kk:"Қазақша",en:"English"};
  const copy={ru:{login:"Войти в аккаунт",register:"Создать аккаунт",signIn:"Войти",create:"Создать аккаунт",settings:"Настройки и безопасность"},kk:{login:"Аккаунтқа кіру",register:"Аккаунт ашу",signIn:"Кіру",create:"Аккаунт ашу",settings:"Баптаулар және қауіпсіздік"},en:{login:"Sign in to your account",register:"Create an account",signIn:"Sign in",create:"Create an account",settings:"Settings and security"}};
  const ui={
    ru:{learn:"Обучение",dashboardLink:"Личный кабинет",loadingCatalog:"Загрузка каталога…",subject:"Дисциплина",topic:"Тема",startExam:"Начать экзамен",material:"Материал",noMaterials:"В этой теме пока нет опубликованных материалов.",progress:"Прогресс темы",ofTasks:"из",correct:"верно",incorrect:"неверно",topicDone:"тема завершена",topicActive:"тема изучается",topicNew:"не начата",completeTopic:"Завершить тему при результате от 70%",completeLesson:"Отметить урок изученным",lessonDone:"Урок изучен",checkAnswer:"Проверить ответ",pendingAnswer:"Предыдущий ответ ожидает отправки.",enterAnswer:"Укажите ответ",right:"Верно",wrong:"Ответ неверный",exam:"Экзамен",question:"Вопрос",finishExam:"Завершить экзамен",answerAll:"Ответьте на все вопросы",result:"Результат экзамена",backCatalog:"Вернуться в каталог",abort:"Прервать",abortConfirm:"Прервать экзамен и вернуться в каталог?",translationFallback:"Перевод этой версии неполный; показан исходный текст.",videoLesson:"Видеоурок",watchYoutube:"Открыть на YouTube",hint:"Подсказка",selectPair:"Выберите пару",blank:"Пропуск",answerPlaceholder:"Введите ответ"},
    kk:{learn:"Оқу",dashboardLink:"Жеке кабинет",loadingCatalog:"Каталог жүктелуде…",subject:"Пән",topic:"Тақырып",startExam:"Емтиханды бастау",material:"Материал",noMaterials:"Бұл тақырыпта әзірге жарияланған материал жоқ.",progress:"Тақырып бойынша үлгерім",ofTasks:"ішінен",correct:"дұрыс",incorrect:"қате",topicDone:"тақырып аяқталды",topicActive:"тақырып оқылуда",topicNew:"басталмаған",completeTopic:"Нәтиже 70%-дан асса, тақырыпты аяқтау",completeLesson:"Сабақты оқылды деп белгілеу",lessonDone:"Сабақ оқылды",checkAnswer:"Жауапты тексеру",pendingAnswer:"Алдыңғы жауап жіберілуді күтуде.",enterAnswer:"Жауапты енгізіңіз",right:"Дұрыс",wrong:"Жауап қате",exam:"Емтихан",question:"Сұрақ",finishExam:"Емтиханды аяқтау",answerAll:"Барлық сұраққа жауап беріңіз",result:"Емтихан нәтижесі",backCatalog:"Каталогқа оралу",abort:"Тоқтату",abortConfirm:"Емтиханды тоқтатып, каталогқа ораласыз ба?",translationFallback:"Бұл тілдегі аударма толық емес; бастапқы мәтін көрсетілді.",videoLesson:"Бейнесабақ",watchYoutube:"YouTube-та ашу",hint:"Көмек",selectPair:"Жұпты таңдаңыз",blank:"Бос орын",answerPlaceholder:"Жауапты енгізіңіз"},
    en:{learn:"Learning",dashboardLink:"Dashboard",loadingCatalog:"Loading catalog…",subject:"Subject",topic:"Topic",startExam:"Start exam",material:"Material",noMaterials:"No published material for this topic yet.",progress:"Topic progress",ofTasks:"of",correct:"correct",incorrect:"incorrect",topicDone:"topic completed",topicActive:"in progress",topicNew:"not started",completeTopic:"Complete topic after reaching 70%",completeLesson:"Mark lesson as studied",lessonDone:"Lesson completed",checkAnswer:"Check answer",pendingAnswer:"Previous answer is waiting to be sent.",enterAnswer:"Enter an answer",right:"Correct",wrong:"Incorrect answer",exam:"Exam",question:"Question",finishExam:"Finish exam",answerAll:"Answer every question",result:"Exam result",backCatalog:"Back to catalog",abort:"Leave",abortConfirm:"Leave the exam and return to the catalog?",translationFallback:"This translation is incomplete; source text is shown.",videoLesson:"Video lesson",watchYoutube:"Open on YouTube",hint:"Hint",selectPair:"Choose a match",blank:"Blank",answerPlaceholder:"Enter an answer"},
  };
  let current=localStorage.getItem("lrnmath_language")||"ru";if(!names[current])current="ru";
  const host=document.querySelector(".header-actions,.site-top .user-menu,.site-top nav");if(!host)return;
  const menu=document.createElement("div");menu.className="language-menu";
  const toggle=document.createElement("button");toggle.type="button";toggle.className="button-ghost";toggle.setAttribute("aria-label","Выбрать язык");toggle.setAttribute("aria-expanded","false");
  const options=document.createElement("div");options.className="language-options";options.hidden=true;
  function apply(){
    document.documentElement.lang=current;toggle.textContent=`🌐 ${current.toUpperCase()}`;
    for(const [selector,key] of [["#login-panel h2","login"],["#register-card h2","register"],["#login","signIn"],["#create-account","create"],["#settings h2","settings"]]){
      const node=document.querySelector(selector);if(node)node.textContent=copy[current][key];
    }
    document.querySelectorAll("[data-i18n]").forEach(node=>{const value=ui[current]?.[node.dataset.i18n];if(value)node.textContent=value;});
    window.dispatchEvent(new CustomEvent("lrn-language-changed",{detail:{language:current}}));
  }
  function choose(code,save=true){
    if(!names[code])return;current=code;localStorage.setItem("lrnmath_language",code);apply();options.hidden=true;toggle.setAttribute("aria-expanded","false");
    if(save&&window.LrnLanguage?.save)window.LrnLanguage.save(code).catch(()=>{
      const status=document.querySelector("#settings-status,#dashboard-status");
      if(status)status.textContent="Не удалось синхронизировать язык. Выбор сохранён на этом устройстве.";
    });
  }
  for(const [code,name] of Object.entries(names)){const button=document.createElement("button");button.type="button";button.textContent=name;button.onclick=()=>choose(code);options.append(button);}
  toggle.onclick=()=>{options.hidden=!options.hidden;toggle.setAttribute("aria-expanded",String(!options.hidden));};
  document.addEventListener("pointerdown",event=>{if(!menu.contains(event.target)){options.hidden=true;toggle.setAttribute("aria-expanded","false");}});
  menu.append(toggle,options);host.prepend(menu);apply();
  window.LrnLanguage={choose,attachSave:callback=>{window.LrnLanguage.save=callback;},get:()=>current,t:key=>ui[current]?.[key]||ui.ru[key]||key};
})();
