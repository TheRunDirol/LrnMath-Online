(() => {
  const names={ru:"Русский",kk:"Қазақша",en:"English"};
  const copy={ru:{login:"Войти в аккаунт",register:"Создать аккаунт",signIn:"Войти",create:"Создать аккаунт",settings:"Настройки и безопасность"},kk:{login:"Аккаунтқа кіру",register:"Аккаунт ашу",signIn:"Кіру",create:"Аккаунт ашу",settings:"Баптаулар және қауіпсіздік"},en:{login:"Sign in to your account",register:"Create an account",signIn:"Sign in",create:"Create an account",settings:"Settings and security"}};
  const ui={
    ru:{learn:"Обучение",dashboardLink:"Личный кабинет",loadingCatalog:"Загрузка каталога…",subject:"Дисциплина",topic:"Тема",startExam:"Начать экзамен",material:"Материал",noMaterials:"В этой теме пока нет опубликованных материалов.",progress:"Прогресс темы",ofTasks:"из",correct:"верно",incorrect:"неверно",topicDone:"тема завершена",topicActive:"тема изучается",topicNew:"не начата",completeTopic:"Завершить тему при результате от 70%",completeLesson:"Отметить урок изученным",lessonDone:"Урок изучен",checkAnswer:"Проверить ответ",pendingAnswer:"Предыдущий ответ ожидает отправки.",enterAnswer:"Укажите ответ",right:"Верно",wrong:"Ответ неверный",exam:"Экзамен",question:"Вопрос",finishExam:"Завершить экзамен",answerAll:"Ответьте на все вопросы",result:"Результат экзамена",backCatalog:"Вернуться в каталог",abort:"Прервать",abortConfirm:"Прервать экзамен и вернуться в каталог?",translationFallback:"Перевод этой версии неполный; показан исходный текст.",videoLesson:"Видеоурок",watchYoutube:"Открыть на YouTube",hint:"Подсказка",selectPair:"Выберите пару",blank:"Пропуск",answerPlaceholder:"Введите ответ"},
    kk:{learn:"Оқу",dashboardLink:"Жеке кабинет",loadingCatalog:"Каталог жүктелуде…",subject:"Пән",topic:"Тақырып",startExam:"Емтиханды бастау",material:"Материал",noMaterials:"Бұл тақырыпта әзірге жарияланған материал жоқ.",progress:"Тақырып бойынша үлгерім",ofTasks:"ішінен",correct:"дұрыс",incorrect:"қате",topicDone:"тақырып аяқталды",topicActive:"тақырып оқылуда",topicNew:"басталмаған",completeTopic:"Нәтиже 70%-дан асса, тақырыпты аяқтау",completeLesson:"Сабақты оқылды деп белгілеу",lessonDone:"Сабақ оқылды",checkAnswer:"Жауапты тексеру",pendingAnswer:"Алдыңғы жауап жіберілуді күтуде.",enterAnswer:"Жауапты енгізіңіз",right:"Дұрыс",wrong:"Жауап қате",exam:"Емтихан",question:"Сұрақ",finishExam:"Емтиханды аяқтау",answerAll:"Барлық сұраққа жауап беріңіз",result:"Емтихан нәтижесі",backCatalog:"Каталогқа оралу",abort:"Тоқтату",abortConfirm:"Емтиханды тоқтатып, каталогқа ораласыз ба?",translationFallback:"Бұл тілдегі аударма толық емес; бастапқы мәтін көрсетілді.",videoLesson:"Бейнесабақ",watchYoutube:"YouTube-та ашу",hint:"Көмек",selectPair:"Жұпты таңдаңыз",blank:"Бос орын",answerPlaceholder:"Жауапты енгізіңіз"},
    en:{learn:"Learning",dashboardLink:"Dashboard",loadingCatalog:"Loading catalog…",subject:"Subject",topic:"Topic",startExam:"Start exam",material:"Material",noMaterials:"No published material for this topic yet.",progress:"Topic progress",ofTasks:"of",correct:"correct",incorrect:"incorrect",topicDone:"topic completed",topicActive:"in progress",topicNew:"not started",completeTopic:"Complete topic after reaching 70%",completeLesson:"Mark lesson as studied",lessonDone:"Lesson completed",checkAnswer:"Check answer",pendingAnswer:"Previous answer is waiting to be sent.",enterAnswer:"Enter an answer",right:"Correct",wrong:"Incorrect answer",exam:"Exam",question:"Question",finishExam:"Finish exam",answerAll:"Answer every question",result:"Exam result",backCatalog:"Back to catalog",abort:"Leave",abortConfirm:"Leave the exam and return to the catalog?",translationFallback:"This translation is incomplete; source text is shown.",videoLesson:"Video lesson",watchYoutube:"Open on YouTube",hint:"Hint",selectPair:"Choose a match",blank:"Blank",answerPlaceholder:"Enter an answer"},
  };
  // The public landing page is static HTML. Keep its source text in one place so
  // switching back to Russian restores the original nodes without a reload.
  const publicText={
    "Скачать установщик Windows":["Windows орнатқышын жүктеу","Download Windows installer"],
    "Скачайте LrnMath Desktop для Windows.":["Windows үшін LrnMath Desktop жүктеп алыңыз.","Download LrnMath Desktop for Windows."],
    "Обзор":["Шолу","Overview"],
    "Приложение":["Қолданба","Application"],
    "Расскажите о проблеме. Мы ответим на указанную почту.":["Мәселе туралы айтыңыз. Көрсетілген электрондық поштаға жауап береміз.","Tell us about the issue. We will reply to the email address you provide."],
    "Отправить заявку":["Өтінім жіберу","Submit a request"],
    "Тема":["Тақырып","Topic"],
    "Выберите тему":["Тақырыпты таңдаңыз","Select a topic"],
    "Ошибки и сбои Desktop":["Desktop қателері мен ақаулары","Desktop errors and crashes"],
    "Не загружается сайт":["Сайт жүктелмейді","Website won't load"],
    "Вход и аккаунт":["Кіру және аккаунт","Sign-in and account"],
    "Учебные материалы":["Оқу материалдары","Learning materials"],
    "Другое":["Басқа","Other"],
    "Сообщение":["Хабарлама","Message"],
    "До 3 изображений, каждое до 1 МБ (PNG, JPEG, WebP).":["3 суретке дейін, әрқайсысы 1 МБ дейін (PNG, JPEG, WebP).","Up to 3 images, 1 MB each (PNG, JPEG, WebP)."],
    "Отправляем заявку…":["Өтінім жіберілуде…","Submitting request…"],
    "Заявка отправлена. После рассмотрения администратор ответит на указанную почту.":["Өтінім жіберілді. Қаралғаннан кейін әкімші көрсетілген поштаға жауап береді.","Request submitted. An administrator will reply to your email after reviewing it."],
    "Не удалось отправить заявку.":["Өтінімді жіберу мүмкін болмады.","Could not submit the request."],
    "Ошибка отправки. Попробуйте позже.":["Жіберу қатесі. Кейінірек қайталап көріңіз.","Submission failed. Please try again later."],
    "Слишком много попыток. Подождите и повторите действие.":["Әрекет тым көп қайталанды. Күтіп, қайта көріңіз.","Too many attempts. Please wait and try again."],
    "Проверьте email, тему и сообщение (10–5000 символов).":["Email, тақырып пен хабарламаны тексеріңіз (10–5000 таңба).","Check the email, topic and message (10–5000 characters)."],
    "Можно прикрепить до трёх изображений.":["Үш суретке дейін тіркеуге болады.","You can attach up to three images."],
    "Допустимы корректные PNG, JPEG и WebP.":["PNG, JPEG және WebP суреттерін пайдаланыңыз.","Use valid PNG, JPEG or WebP images."],
    "Служба поддержки временно недоступна. Попробуйте позже.":["Қолдау қызметі уақытша қолжетімсіз. Кейінірек қайталаңыз.","Support is temporarily unavailable. Please try again later."],
    "Выбрать изображения":["Суреттерді таңдау","Choose images"],
    "Удалить вложение":["Тіркемені жою","Remove attachment"],
    "Изображения (до 3 файлов по 1 МБ)":["Суреттер (3 файлға дейін, әрқайсысы 1 МБ)","Images (up to 3 files, 1 MB each)"],
    "Служба поддержки":["Қолдау қызметі","Support"],
    "Возможности":["Мүмкіндіктер","Features"],"О проекте":["Жоба туралы","About"],"Интерфейс":["Интерфейс","Interface"],"Скачать":["Жүктеу","Download"],"Войти":["Кіру","Sign in"],"Регистрация":["Тіркелу","Register"],"Личный кабинет":["Жеке кабинет","Dashboard"],
    "Изучай математику":["Математиканы үйрен","Learn mathematics"],"с ИИ и своим":["ЖИ және өз","with AI and your"],"питомцем":["серігіңмен","companion"],
    "LrnMath Desktop · высшая математика":["LrnMath Desktop · жоғары математика","LrnMath Desktop · higher mathematics"],
    "Интерактивные уроки, практика, экзамены и математическая лаборатория — в одном приложении. А личный кабинет поможет следить за своим прогрессом.":["Интерактивті сабақтар, жаттығулар, емтихандар және математикалық зертхана бір қолданбада. Жеке кабинет жетістігіңізді бақылауға көмектеседі.","Interactive lessons, practice, exams and a math lab in one app. Your dashboard helps you track your progress."],
    "Скачать для Windows":["Windows үшін жүктеу","Download for Windows"],"Смотреть обзор":["Шолуды көру","View overview"],"Учись в своём темпе":["Өз қарқыныңмен оқы","Learn at your own pace"],"2D и 3D лаборатория":["2D және 3D зертхана","2D and 3D lab"],"ИИ-помощник":["ЖИ көмекшісі","AI assistant"],"Твой ИИ-помощник":["Сенің ЖИ көмекшің","Your AI assistant"],
    "Теория и практика":["Теория және жаттығу","Theory and practice"],"От основ к сложным темам":["Негіздерден күрделі тақырыптарға дейін","From basics to advanced topics"],"Графики и 3D-геометрия":["Графиктер және 3D геометрия","Graphs and 3D geometry"],"Мини-игры":["Шағын ойындар","Mini games"],"Фибоначчи 2584 и другие":["Фибоначчи 2584 және басқалары","Fibonacci 2584 and more"],"Объясняет и подсказывает":["Түсіндіреді және көмектеседі","Explains and guides"],
    "О ПРОЕКТЕ":["ЖОБА ТУРАЛЫ","ABOUT"],"Сложные темы становятся ближе":["Күрделі тақырыптар түсінікті болады","Complex topics become clearer"],
    "LrnMath объединяет учебные материалы по высшей математике с инструментами для самостоятельной работы. Изучайте тему, закрепляйте знания и исследуйте математические объекты в приложении для Windows.":["LrnMath жоғары математика материалдарын өз бетінше оқуға арналған құралдармен біріктіреді. Windows қолданбасында тақырыптарды оқып, біліміңізді бекітіп, математикалық нысандарды зерттеңіз.","LrnMath combines higher mathematics materials with tools for independent study. Explore topics, strengthen your knowledge and investigate mathematical objects in the Windows app."],
    "Последовательные объяснения и формулы":["Жүйелі түсіндірмелер мен формулалар","Step-by-step explanations and formulas"],"Практические задания и экзамены":["Жаттығулар мен емтихандар","Practice tasks and exams"],"Инструменты визуализации функций и геометрии":["Функциялар мен геометрияны көрнекілеу құралдары","Tools for visualizing functions and geometry"],"Посмотреть интерфейс":["Интерфейсті көру","Explore the interface"],
    "ВОЗМОЖНОСТИ":["МҮМКІНДІКТЕР","FEATURES"],"Всё для уверенного обучения":["Сенімді оқуға қажеттінің бәрі","Everything for confident learning"],"Основные учебные инструменты доступны в LrnMath Desktop.":["Негізгі оқу құралдары LrnMath Desktop қолданбасында қолжетімді.","The main learning tools are available in LrnMath Desktop."],
    "Учебные темы, определения, формулы, примеры и задания для закрепления знаний.":["Тақырыптар, анықтамалар, формулалар, мысалдар және білімді бекіту тапсырмалары.","Topics, definitions, formulas, examples and tasks to reinforce learning."],"Стройте графики функций, выполняйте вычисления и исследуйте объёмные фигуры.":["Функция графиктерін құрыңыз, есептеулер жасаңыз және кеңістіктегі фигураларды зерттеңіз.","Plot functions, perform calculations and explore 3D shapes."],"Короткие математические испытания, включая игру «Фибоначчи 2584».":["Қысқа математикалық сынақтар, соның ішінде «Фибоначчи 2584» ойыны.","Short math challenges, including the Fibonacci 2584 game."],"Задавайте вопросы по теме и получайте объяснения от ИИ-помощника.":["Тақырып бойынша сұрақ қойып, ЖИ көмекшісінен түсіндірме алыңыз.","Ask questions about a topic and get explanations from the AI assistant."],
    "ЗНАКОМСТВО С LRNMATH":["LRNMATH-ПЕН ТАНЫСУ","DISCOVER LRNMATH"],"Рабочее пространство для математики":["Математикаға арналған жұмыс кеңістігі","A workspace for mathematics"],"Реальные экраны приложения LrnMath Desktop.":["LrnMath Desktop қолданбасының нақты экрандары.","Real screens from the LrnMath Desktop app."],
    "ПРИЛОЖЕНИЕ ДЛЯ WINDOWS":["WINDOWS ҚОЛДАНБАСЫ","WINDOWS APP"],"Единая среда обучения":["Бірыңғай оқу ортасы","One learning space"],"Теория, практика и экзамены":["Теория, жаттығу және емтихандар","Theory, practice and exams"],"Инструменты для графиков и геометрии":["Графиктер мен геометрия құралдары","Tools for graphs and geometry"],"Питомец Пиксель":["Пиксель серігі","Pixel the companion"],"ИИ-помощник в процессе обучения":["Оқу кезіндегі ЖИ көмекшісі","An AI assistant while you learn"],"Создать аккаунт":["Аккаунт ашу","Create account"],
    "ВАШ ПУТЬ В МАТЕМАТИКЕ":["МАТЕМАТИКАДАҒЫ ЖОЛЫҢЫЗ","YOUR MATH JOURNEY"],"Учитесь. Практикуйтесь. Возвращайтесь.":["Оқыңыз. Жаттығыңыз. Қайта оралыңыз.","Learn. Practice. Come back."],"В своём темпе":["Өз қарқыныңызбен","At your own pace"],"Выбирайте тему и возвращайтесь к материалам, когда удобно.":["Тақырыпты таңдап, материалдарға өзіңізге ыңғайлы уақытта оралыңыз.","Choose a topic and return to it whenever it suits you."],"Видимый прогресс":["Көрінетін ілгерілеу","Visible progress"],"XP, уровни и завершённые темы помогают замечать пройденный путь.":["XP, деңгейлер және аяқталған тақырыптар жетістігіңізді көрсетеді.","XP, levels and completed topics show how far you have come."],"На ваших устройствах":["Құрылғыларыңызда","Across your devices"],"Один аккаунт LrnMath для приложения и онлайн-кабинета.":["Қолданба мен онлайн кабинет үшін бір LrnMath аккаунты.","One LrnMath account for the app and online dashboard."],
    "ТВОЙ ИИ-ПОМОЩНИК":["СЕНІҢ ЖИ КӨМЕКШІҢ","YOUR AI ASSISTANT"],"Знакомься, это Пиксель":["Танысыңыз, бұл Пиксель","Meet Pixel"],"Пиксель сопровождает обучение в Desktop-приложении: спроси о формуле, попроси объяснение проще или подсказку к задаче.":["Пиксель Desktop қолданбасында оқу кезінде көмектеседі: формула туралы сұраңыз, қарапайым түсіндірме не тапсырмаға көмек сұраңыз.","Pixel supports you in the Desktop app: ask about a formula, request a simpler explanation or get a hint for a task."],"Узнать о LrnMath":["LrnMath туралы білу","Learn about LrnMath"],
    "Продолжи обучение":["Оқуды жалғастыр","Continue learning"],"в приложении":["қолданбада","in the app"],"Установщик Windows появится здесь после публикации официальной сборки.":["Ресми жинақ жарияланғаннан кейін Windows орнатқышы осында шығады.","The Windows installer will appear here after the official build is published."],"Установщик пока не опубликован":["Орнатқыш әзірге жарияланбады","Installer not published yet"],"Создай аккаунт заранее — он будет общим для сайта и Desktop.":["Алдын ала аккаунт ашыңыз: ол сайт пен Desktop үшін ортақ болады.","Create an account in advance for both the website and Desktop."],
    "Частые вопросы":["Жиі қойылатын сұрақтар","Frequently asked questions"],"Для чего нужен сайт?":["Сайт не үшін керек?","What is the website for?"],"Где я буду изучать математику?":["Математиканы қайда үйренемін?","Where will I study mathematics?"],"Можно ли сохранить прогресс?":["Ілгерілеуді сақтауға бола ма?","Can I save my progress?"],"Когда появится установщик?":["Орнатқыш қашан шығады?","When will the installer be available?"],"Математика становится понятнее":["Математика түсініктірек болады","Mathematics made clearer"],
    "ИИ-питомец Пиксель":["ЖИ серігі Пиксель","Pixel the AI companion"],"Главная панель LrnMath":["LrnMath басты панелі","LrnMath dashboard"],"Аналитика и ошибки":["Талдау және қателер","Analytics and errors"],"Math Lab · 2D график":["Math Lab · 2D график","Math Lab · 2D graph"],"Math Lab · 3D геометрия":["Math Lab · 3D геометрия","Math Lab · 3D geometry"],
    "Удобный интерфейс — всё под рукой":["Ыңғайлы интерфейс — бәрі қол астында","A convenient interface at your fingertips"],"Главная панель объединяет разделы высшей математики, прогресс обучения и ИИ-помощника.":["Басты панель жоғары математика бөлімдерін, оқу барысын және ЖИ көмекшісін біріктіреді.","The dashboard brings together higher mathematics, learning progress and the AI assistant."],
    "Возвращайтесь к сложным темам":["Күрделі тақырыптарға қайта оралыңыз","Revisit challenging topics"],"Раздел диагностики показывает сохранённые результаты и темы курса. Новые показатели появляются по мере обучения.":["Талдау бөлімі сақталған нәтижелер мен курс тақырыптарын көрсетеді. Жаңа көрсеткіштер оқу барысында пайда болады.","Diagnostics shows saved results and course topics. New metrics appear as you study."],"Исследуйте математические функции":["Математикалық функцияларды зерттеңіз","Explore mathematical functions"],"Стройте графики, меняйте масштаб и изучайте поведение функций в лаборатории LrnMath.":["LrnMath зертханасында графиктер құрып, масштабты өзгертіп, функциялардың әрекетін зерттеңіз.","Plot graphs, adjust the scale and explore how functions behave in the LrnMath lab."],"Рассматривайте объекты в 3D":["Нысандарды 3D-де қараңыз","Explore objects in 3D"],"Настраивайте параметры и вращайте геометрические модели, чтобы лучше понять их свойства.":["Параметрлерді баптап, геометриялық үлгілерді айналдыру арқылы олардың қасиеттерін жақсырақ түсініңіз.","Adjust parameters and rotate geometric models to understand their properties."],
    "На сайте можно управлять аккаунтом и просматривать синхронизированный прогресс. Обучение и задания проходят в Desktop-приложении.":["Сайтта аккаунтты басқаруға және синхрондалған ілгерілеуді көруге болады. Сабақтар мен тапсырмалар Desktop қолданбасында орындалады.","Use the website to manage your account and view synced progress. Lessons and tasks are in the Desktop app."],"В приложении LrnMath для Windows: там находятся учебные темы, практика, экзамены и Math Lab.":["Windows-қа арналған LrnMath қолданбасында: онда тақырыптар, жаттығулар, емтихандар және Math Lab бар.","In LrnMath for Windows, where you will find lessons, practice, exams and Math Lab."],"Да. Войдите в Desktop и сайт с одним аккаунтом, чтобы просматривать данные, которые приложение синхронизировало с сервером.":["Иә. Қолданба сервермен синхрондаған деректерді көру үшін Desktop пен сайтқа бір аккаунтпен кіріңіз.","Yes. Sign in to Desktop and the website with the same account to view synced data."],"Ссылка на загрузку будет опубликована после размещения официальной Windows-сборки.":["Жүктеу сілтемесі ресми Windows жинағы жарияланғаннан кейін пайда болады.","The download link will appear after the official Windows build is published."],"© LrnMath · образовательный проект":["© LrnMath · білім беру жобасы","© LrnMath · educational project"]
  };
  const authText={
    "Пароль":["Құпиясөз","Password"],"Показать пароль":["Құпиясөзді көрсету","Show password"],"Скрыть пароль":["Құпиясөзді жасыру","Hide password"],
    "Запомнить меня":["Мені есте сақтау","Remember me"],"Забыли пароль?":["Құпиясөзді ұмыттыңыз ба?","Forgot password?"],
    "Продолжить с Google":["Google арқылы жалғастыру","Continue with Google"],"или":["немесе","or"],
    "Регистрация":["Тіркелу","Register"],"Уже есть аккаунт?":["Аккаунтыңыз бар ма?","Already have an account?"],
    "Нет аккаунта?":["Аккаунтыңыз жоқ па?","No account?"],"Создать аккаунт":["Аккаунт ашу","Create an account"],
    "Войти":["Кіру","Sign in"],"Войти в аккаунт":["Аккаунтқа кіру","Sign in to your account"],
    "С возвращением!":["Қайта қош келдіңіз!","Welcome back!"],
    "Войди в аккаунт, чтобы увидеть свой прогресс и продолжить обучение в LrnMath.":["Үлгеріміңізді көру және LrnMath-та оқуды жалғастыру үшін аккаунтыңызға кіріңіз.","Sign in to see your progress and continue learning in LrnMath."],
    "Используй тот же аккаунт, что и в Desktop-приложении.":["Desktop қолданбасындағы аккаунтыңызды пайдаланыңыз.","Use the same account as in the Desktop app."],
    "Твой пароль":["Құпиясөзіңіз","Your password"],"Повтори пароль":["Құпиясөзді қайталаңыз","Repeat password"],
    "Новый пароль":["Жаңа құпиясөз","New password"],"Повторите пароль":["Құпиясөзді қайталаңыз","Repeat password"],
    "Сохранить новый пароль":["Жаңа құпиясөзді сақтау","Save new password"],
    "Восстановить пароль":["Құпиясөзді қалпына келтіру","Reset password"],
    "Отправить ссылку":["Сілтемені жіберу","Send link"],"Отправить код":["Кодты жіберу","Send code"],
    "Отправить код повторно":["Кодты қайта жіберу","Resend code"],"Подтвердить код":["Кодты растау","Confirm code"],
    "Код из письма":["Хаттағы код","Email code"],"Задайте новый пароль":["Жаңа құпиясөз орнатыңыз","Set a new password"],
    "Вернуться ко входу":["Кіру бетіне оралу","Back to sign in"],"Вернуться к входу":["Кіру бетіне оралу","Back to sign in"],
    "ТВОЁ ОБУЧЕНИЕ ПРОДОЛЖАЕТСЯ":["ОҚУЫҢЫЗ ЖАЛҒАСАДЫ","YOUR LEARNING CONTINUES"],
    "ВОССТАНОВЛЕНИЕ АККАУНТА":["АККАУНТТЫ ҚАЛПЫНА КЕЛТІРУ","ACCOUNT RECOVERY"],
    "ВОССТАНОВЛЕНИЕ ДОСТУПА":["ҚОЛЖЕТІМДІЛІКТІ ҚАЛПЫНА КЕЛТІРУ","ACCESS RECOVERY"],
    "ТВОЙ СТАРТ В LRNMATH":["LRNMATH-ТАҒЫ АЛҒАШҚЫ ҚАДАМЫҢЫЗ","YOUR START IN LRNMATH"],
    "Начни свой путь в математике":["Математикадағы жолыңызды бастаңыз","Start your mathematics journey"],
    "Создай единый аккаунт для сайта и Desktop-приложения. Настрой профиль и выбери питомца.":["Сайт пен Desktop қолданбасы үшін ортақ аккаунт ашыңыз. Профильді баптап, серігіңізді таңдаңыз.","Create one account for the website and Desktop app. Set up your profile and choose a companion."],
    "Сначала подтверди email, затем пройди короткую настройку профиля.":["Алдымен email-ді растаңыз, содан кейін профильді қысқаша баптаңыз.","Confirm your email, then complete a short profile setup."],
    "Никнейм":["Лақап ат","Nickname"],"Электронная почта":["Электрондық пошта","Email"],
    "Не менее 8 символов":["Кемінде 8 таңба","At least 8 characters"],
    "Строчные и заглавные буквы, а также цифра.":["Кіші және бас әріптер, сондай-ақ сан.","Use lowercase and uppercase letters and a number."],
    "Проверь почту":["Поштаңызды тексеріңіз","Check your email"],"Проверь свою почту":["Поштаңызды тексеріңіз","Check your email"],
    "Подтвердить Email":["Email-ді растау","Confirm email"],
    "Проверяем ссылку восстановления…":["Қалпына келтіру сілтемесі тексерілуде…","Checking recovery link…"],
    "Вход через Google":["Google арқылы кіру","Google sign-in"],"Завершаем вход…":["Кіру аяқталуда…","Completing sign-in…"],
    "Выбрать язык":["Тілді таңдау","Choose language"],
    "Войти · LrnMath":["Кіру · LrnMath","Sign in · LrnMath"],
    "Регистрация · LrnMath":["Тіркелу · LrnMath","Register · LrnMath"],
    "Восстановление · LrnMath":["Қалпына келтіру · LrnMath","Recovery · LrnMath"],
    "Новый пароль · LrnMath":["Жаңа құпиясөз · LrnMath","New password · LrnMath"],
    "Подтверждение Email · LrnMath":["Email растау · LrnMath","Confirm email · LrnMath"],
    "Вход через Google · LrnMath":["Google арқылы кіру · LrnMath","Google sign-in · LrnMath"],
    "АККАУНТ LRNMATH":["LRNMATH АККАУНТЫ","LRNMATH ACCOUNT"],
    "ЕДИНЫЙ АККАУНТ":["БІРЫҢҒАЙ АККАУНТ","ONE ACCOUNT"],
    "ЗАЩИТА АККАУНТА":["АККАУНТ ҚАУІПСІЗДІГІ","ACCOUNT SECURITY"],
    "НАСТРОЙКА АККАУНТА":["АККАУНТТЫ БАПТАУ","ACCOUNT SETUP"],
    "ПОДТВЕРЖДЕНИЕ EMAIL":["EMAIL РАСТАУ","EMAIL CONFIRMATION"],
    "Завершим настройку":["Баптауды аяқтайық","Complete setup"],
    "Повторить загрузку":["Қайта жүктеу","Retry loading"],
    "Шаг 1 из 3":["3 қадамның 1-і","Step 1 of 3"],
    "Расскажи о себе":["Өзіңіз туралы айтыңыз","Tell us about yourself"],
    "Имя или никнейм":["Аты немесе лақап аты","Name or nickname"],
    "Дата рождения":["Туған күні","Date of birth"],
    "Уровень образования":["Білім деңгейі","Education level"],
    "Курс":["Курс","Year"],
    "Уровень математики":["Математика деңгейі","Mathematics level"],
    "Выбери уровень":["Деңгейді таңдаңыз","Choose a level"],
    "Начальный":["Бастапқы","Beginner"],"Средний":["Орта","Intermediate"],
    "Продвинутый":["Жоғары","Advanced"],
    "Сохранить и продолжить":["Сақтау және жалғастыру","Save and continue"],
    "Выбери ИИ-питомца":["ЖИ серігін таңдаңыз","Choose an AI companion"],
    "Твой спутник будет доступен в Desktop-приложении.":["Серігіңіз Desktop қолданбасында қолжетімді болады.","Your companion will be available in the Desktop app."],
    "Сохранить питомца":["Серікті сақтау","Save companion"],
    "Проверь настройки":["Баптауларды тексеріңіз","Review settings"],
    "Подтвердить и открыть кабинет":["Растау және кабинетті ашу","Confirm and open dashboard"],
    "Луми":["Луми","Lumi"],"Луна":["Луна","Luna"],
    "Искра":["Искра","Iskra"],"Пиксель":["Пиксель","Pixel"],
    "Спокойно объясняет сложные темы":["Күрделі тақырыптарды байыппен түсіндіреді","Explains difficult topics calmly"],
    "Помогает искать решения":["Шешім табуға көмектеседі","Helps find solutions"],
    "Поддерживает интерес к практике":["Жаттығуға қызығушылықты арттырады","Keeps practice engaging"],
    "Помогает разбираться в математике":["Математиканы түсінуге көмектеседі","Helps you understand mathematics"],
    "Укажи email, и если аккаунт существует, мы отправим код.":["Email-ді енгізіңіз. Егер аккаунт бар болса, код жібереміз.","Enter your email. If the account exists, we will send a code."],
    "Закрыть":["Жабу","Close"],"Закрыть окно":["Терезені жабу","Close window"],
    "Например, 2 курс":["Мысалы, 2-курс","For example, Year 2"],
    "Например, бакалавриат":["Мысалы, бакалавриат","For example, bachelor's degree"],
    "Например, AyanMath":["Мысалы, AyanMath","For example, AyanMath"],
    "О программе":["Қолданба туралы","About the app"],
    "Продолжить подтверждение Email":["Email растауды жалғастыру","Continue email confirmation"],
    "Не видите письмо? Проверьте папку «Спам».":["Хатты көрмедіңіз бе? «Спам» қалтасын тексеріңіз.","Can't see the email? Check your spam folder."],
    "Введи шестизначный код":["Алты таңбалы кодты енгізіңіз","Enter the six-digit code"],
    "Изменить email":["Email-ді өзгерту","Change email"],
    "Шестизначный код":["Алты таңбалы код","Six-digit code"],
    "Шестизначный код подтверждения Email":["Email растаудың алты таңбалы коды","Six-digit email confirmation code"],
    "Письмо подтверждения от Supabase Auth.":["Supabase Auth растау хаты.","Confirmation email from Supabase Auth."],
    "Пароль изменится только после проверки ссылки Supabase из письма.":["Құпиясөз хаттағы Supabase сілтемесі тексерілгеннен кейін ғана өзгереді.","Your password will change only after the Supabase link in your email is verified."],
    "Мы отправили одноразовый код подтверждения на указанный адрес. Код нельзя передавать другим людям.":["Көрсетілген мекенжайға бір реттік растау коды жіберілді. Кодты ешкімге бермеңіз.","We sent a one-time confirmation code to your email. Do not share it with anyone."],
    "Мы отправили шестизначный код на адрес":["Алты таңбалы код мына мекенжайға жіберілді:","We sent a six-digit code to"],
    ". Введите его ниже.":[". Оны төменде енгізіңіз.",". Enter it below."],
    "3–32 символа: латинские буквы, цифры, точка, дефис или подчёркивание.":["3–32 таңба: латын әріптері, сандар, нүкте, дефис немесе астын сызу.","3–32 characters: Latin letters, digits, a dot, hyphen or underscore."],
    "Я соглашаюсь на создание аккаунта и хранение профиля и учебного прогресса в LrnMath.":["LrnMath-та аккаунт ашуға және профилім мен оқу үлгерімімді сақтауға келісемін.","I agree to create an account and store my profile and learning progress in LrnMath."],
    "Цифра 1":["1-сан","Digit 1"],"Цифра 2":["2-сан","Digit 2"],"Цифра 3":["3-сан","Digit 3"],
    "Цифра 4":["4-сан","Digit 4"],"Цифра 5":["5-сан","Digit 5"],"Цифра 6":["6-сан","Digit 6"],
    "Пиксель — помощник LrnMath":["Пиксель — LrnMath көмекшісі","Pixel — LrnMath assistant"],
    "Пиксель — спутник обучения":["Пиксель — оқу серігі","Pixel — learning companion"],
    "Пиксель приветствует нового ученика":["Пиксель жаңа оқушыны қарсы алады","Pixel welcomes a new student"]
  };
  // Interface labels only. Content, identifiers and form values remain unchanged.
  const siteCopy=Object.fromEntries(`Личный кабинет|Жеке кабинет|Dashboard
ЛИЧНЫЙ КАБИНЕТ|ЖЕКЕ КАБИНЕТ|DASHBOARD
Администрирование|Әкімшілік басқару|Administration
Администрирование · LrnMath|Әкімшілік басқару · LrnMath|Administration · LrnMath
ПАНЕЛЬ АДМИНИСТРАТОРА|ӘКІМШІ ПАНЕЛІ|ADMIN PANEL
Панель|Панель|Panel
На сайт|Сайтқа|Visit site
Выйти|Шығу|Sign out
Уведомления|Хабарландырулар|Notifications
Загрузка…|Жүктелуде…|Loading…
Загружаем профиль…|Профиль жүктелуде…|Loading profile…
Проверка доступа…|Қолжетімділік тексерілуде…|Checking access…
Проверяем доступ…|Қолжетімділік тексерілуде…|Checking access…
Профиль пользователя · LrnMath Admin|Пайдаланушы профилі · LrnMath Admin|User profile · LrnMath Admin
← К списку пользователей|← Пайдаланушылар тізіміне|← Back to users
ПРОФИЛЬ УЧЕНИКА|ОҚУШЫ ПРОФИЛІ|STUDENT PROFILE
ЛИЧНЫЕ ДАННЫЕ|ЖЕКЕ ДЕРЕКТЕР|PERSONAL DETAILS
Личные данные|Жеке деректер|Personal details
Профиль ученика|Оқушы профилі|Student profile
Профиль|Профиль|Profile
Статистика|Статистика|Statistics
⌂ Обзор|⌂ Шолу|⌂ Overview
▥ Статистика|▥ Статистика|▥ Statistics
♙ Профиль|♙ Профиль|♙ Profile
♕ Достижения|♕ Жетістіктер|♕ Achievements
◉ ИИ-помощник|◉ ЖИ көмекшісі|◉ AI assistant
Достижения|Жетістіктер|Achievements
Достижения и XP|Жетістіктер және XP|Achievements and XP
Настройки|Баптаулар|Settings
Настройки и безопасность|Баптаулар және қауіпсіздік|Settings and security
АККАУНТ|АККАУНТ|ACCOUNT
Оформление кабинета|Кабинеттің көрінісі|Dashboard appearance
Тема сайта|Сайт тақырыбы|Site theme
Тёмная|Қараңғы|Dark
Светлая|Жарық|Light
Как в системе|Жүйе бойынша|System default
Настройка сохраняется в аккаунте и синхронизируется с Desktop.|Баптау аккаунтта сақталып, Desktop-пен синхрондалады.|This setting is saved to your account and synced with Desktop.
ИИ-питомец|ЖИ серігі|AI companion
Выбранный помощник синхронизируется с LrnMath Desktop.|Таңдалған көмекші LrnMath Desktop-пен синхрондалады.|Your selected assistant syncs with LrnMath Desktop.
Дружелюбный помощник для спокойной учёбы.|Байыпты оқуға арналған достық көмекші.|A friendly companion for calm study.
Внимательный спутник для вдумчивых занятий.|Зейінді оқуға арналған мұқият серік.|An attentive companion for focused study.
Энергичный помощник для новых задач.|Жаңа тапсырмаларға жігерлі көмекші.|An energetic companion for new challenges.
Любознательный спутник цифрового мира.|Цифрлық әлемнің білуге құмар серігі.|A curious companion from the digital world.
Текущий пароль|Қазіргі құпиясөз|Current password
Новый пароль|Жаңа құпиясөз|New password
Подтвердите новый пароль|Жаңа құпиясөзді растаңыз|Confirm new password
Изменить пароль|Құпиясөзді өзгерту|Change password
Изменить email|Email-ді өзгерту|Change email
Изменить дату рождения|Туған күнді өзгерту|Change date of birth
Изменить имя|Атты өзгерту|Change name
Изменить класс или курс|Сыныпты немесе курсты өзгерту|Change class or year
Изменить образование|Білімді өзгерту|Change education
Изменить фотографию|Фотосуретті өзгерту|Change photo
Изменить фотографию профиля|Профиль фотосуретін өзгерту|Change profile photo
Настройка фотографии|Фотосуретті баптау|Adjust photo
Перемещай изображение внутри рамки и настрой масштаб.|Суретті жақтау ішінде жылжытып, масштабын реттеңіз.|Move the image within the frame and adjust the zoom.
Масштаб|Масштаб|Zoom
Применить обрезку|Қиюды қолдану|Apply crop
Отмена|Бас тарту|Cancel
Предпросмотр фотографии|Фотосуретті алдын ала көру|Photo preview
Предпросмотр обрезки фотографии|Қиылған фотосуретті алдын ала көру|Photo crop preview
Выбрать фото|Фото таңдау|Choose photo
Удалить фото|Фотоны жою|Delete photo
Дата рождения|Туған күні|Date of birth
Дата регистрации|Тіркелген күні|Registration date
Образование|Білім|Education
Класс|Сынып|Grade
Курс|Курс|Year
Уровень образования|Білім деңгейі|Education level
Уровень математики|Математика деңгейі|Mathematics level
Уровень аккаунта|Аккаунт деңгейі|Account level
Уровень|Деңгей|Level
Средняя школа|Орта мектеп|Middle school
Высшая школа|Жоғары мектеп|High school
Бакалавриат|Бакалавриат|Bachelor's degree
Магистратура|Магистратура|Master's degree
Другое|Басқа|Other
Начальный|Бастапқы|Beginner
Средний|Орта|Intermediate
Продвинутый|Жоғары|Advanced
Не указано|Көрсетілмеген|Not specified
Статус почты|Пошта күйі|Email status
Темы обучения|Оқу тақырыптары|Learning topics
Изучено тем|Оқылған тақырыптар|Topics studied
Завершённые темы|Аяқталған тақырыптар|Completed topics
Завершённые дисциплины|Аяқталған пәндер|Completed subjects
Статистика по дисциплинам|Пәндер бойынша статистика|Subject statistics
Последние выполненные задания|Соңғы орындалған тапсырмалар|Recent completed tasks
Последние начисления XP|Соңғы XP есептеулері|Recent XP awards
Решённые задания|Шешілген тапсырмалар|Solved tasks
Дни подряд|Қатарынан күндер|Day streak
Точность ответов, %|Жауап дәлдігі, %|Answer accuracy, %
Сдано экзаменов|Тапсырылған емтихандар|Exams passed
Статус|Күй|Status
Результат|Нәтиже|Result
Попытки|Әрекеттер|Attempts
График событий обучения|Оқу оқиғаларының графигі|Learning events chart
Время обучения · UTC|Оқу уақыты · UTC|Learning time · UTC
Время, мин|Уақыт, мин|Time, min
Сегодня|Бүгін|Today
Неделя|Апта|Week
Месяц|Ай|Month
Всё время|Барлық уақыт|All time
7 дней|7 күн|7 days
30 дней|30 күн|30 days
90 дней|90 күн|90 days
Показать ещё|Тағы көрсету|Show more
Очистить все|Барлығын тазалау|Clear all
СООБЩЕНИЯ ПЛАТФОРМЫ|ПЛАТФОРМА ХАБАРЛАРЫ|PLATFORM MESSAGES
Обучение продолжается в приложении|Оқу қолданбада жалғасады|Learning continues in the app
Установщик пока недоступен|Орнатқыш әзірге қолжетімсіз|Installer currently unavailable
Официальный установщик ещё не опубликован. После публикации здесь появится ссылка на Windows-сборку.|Ресми орнатқыш әлі жарияланбаған. Жарияланған соң Windows нұсқасының сілтемесі осында болады.|The official installer has not been published yet. A link to the Windows build will appear here when available.
Редактор материалов · LrnMath|Материалдар редакторы · LrnMath|Content editor · LrnMath
Учебные материалы|Оқу материалдары|Learning materials
Теория и видео|Теория және бейне|Theory and videos
Структура дисциплин и тем|Пәндер мен тақырыптар құрылымы|Subject and topic structure
Порядок, видимость и привязка темы сохраняются в общем каталоге.|Рет, көріну және тақырып байланысы ортақ каталогта сақталады.|Order, visibility and topic associations are saved in the shared catalog.
Новый урок|Жаңа сабақ|New lesson
Создать дисциплину|Пән құру|Create subject
Раздел / тема|Бөлім / тақырып|Section / topic
Раздел и тема|Бөлім және тақырып|Section and topic
Порядок|Рет|Order
Тип|Түрі|Type
Материал|Материал|Material
Материал каталога|Каталог материалы|Catalog material
Тип материала|Материал түрі|Material type
Тип содержимого|Мазмұн түрі|Content type
Теория|Теория|Theory
Заголовок|Тақырып атауы|Title
Название|Атауы|Name
Дополнительное описание|Қосымша сипаттама|Additional description
Добавить блок|Блок қосу|Add block
Убрать|Алып тастау|Remove
Убрать изображение|Суретті алып тастау|Remove image
Предпросмотр|Алдын ала көру|Preview
Предпросмотр изображения|Суретті алдын ала көру|Image preview
Предпросмотр иллюстрации|Иллюстрацияны алдын ала көру|Illustration preview
Предпросмотр карточки|Карточканы алдын ала көру|Card preview
Загрузить в хранилище|Сақтауға жүктеу|Upload to storage
Загрузить изображение|Сурет жүктеу|Upload image
Иллюстрация (необязательно)|Иллюстрация (міндетті емес)|Illustration (optional)
Изображение к заданию|Тапсырма суреті|Task image
Изображение не выбрано|Сурет таңдалмаған|No image selected
Формула LaTeX|LaTeX формуласы|LaTeX formula
Формулы LaTeX|LaTeX формулалары|LaTeX formulas
Формулы и материалы задания|Тапсырма формулалары мен материалдары|Task formulas and materials
Python-код|Python коды|Python code
Код Python показывается как текст и не запускается. Графики рассчитываются безопасно на сервере при сохранении.|Python коды мәтін ретінде көрсетіліп, орындалмайды. Графиктер сақтау кезінде серверде есептеледі.|Python code is displayed as text and is not executed. Graphs are calculated on the server when saved.
График функции|Функция графигі|Function graph
Математическая поверхность|Математикалық бет|Mathematical surface
Координатные точки|Координаталық нүктелер|Coordinate points
Видим студентам|Студенттерге көрінеді|Visible to students
Опубликованные|Жарияланған|Published
Черновики|Жобалар|Drafts
Опубликовать|Жариялау|Publish
Снять с публикации|Жарияланымнан алу|Unpublish
Сохранить|Сақтау|Save
Сохранить и опубликовать|Сақтау және жариялау|Save and publish
Сохранить черновик|Жобаны сақтау|Save draft
История версий|Нұсқалар тарихы|Version history
Конструктор вопросов · LrnMath|Сұрақтар конструкторы · LrnMath|Question builder · LrnMath
Конструктор вопросов|Сұрақтар конструкторы|Question builder
Вопросы|Сұрақтар|Questions
Новый вопрос|Жаңа сұрақ|New question
Создать вопрос|Сұрақ құру|Create question
Вопрос|Сұрақ|Question
Текст задания|Тапсырма мәтіні|Task text
Условие|Шарт|Problem statement
Объяснение|Түсіндірме|Explanation
Подсказка|Кеңес|Hint
Правильные ответы|Дұрыс жауаптар|Correct answers
Сложность|Қиындық|Difficulty
Баллы|Ұпайлар|Points
Максимальный балл|Ең жоғары балл|Maximum score
Тип и сложность|Түрі мен қиындығы|Type and difficulty
Количество вопросов|Сұрақтар саны|Number of questions
Поиск материала|Материалды іздеу|Search materials
Найти|Табу|Find
Название или ID|Атау немесе ID|Name or ID
Название, текст или ID|Атау, мәтін немесе ID|Name, text or ID
По теме|Тақырып бойынша|By topic
По сложности|Қиындық бойынша|By difficulty
По названию|Атауы бойынша|By name
По активности|Белсенділік бойынша|By activity
По ID|ID бойынша|By ID
По XP|XP бойынша|By XP
По никнейму|Лақап ат бойынша|By nickname
По почте|Пошта бойынша|By email
Сортировка|Сұрыптау|Sort
Сначала новые|Алдымен жаңалары|Newest first
Сначала старые|Алдымен ескілері|Oldest first
Сначала изменённые|Алдымен өзгертілгендері|Recently edited first
Выбрать вопросы на странице|Беттегі сұрақтарды таңдау|Select questions on page
Архив|Мұрағат|Archive
Архивировать выбранные|Таңдалғандарын мұрағаттау|Archive selected
Сменить сложность в черновиках|Жобалардың қиындығын өзгерту|Change draft difficulty
Импорт, экспорт и пакетные изменения|Импорт, экспорт және топтық өзгерістер|Import, export and bulk changes
Импорт JSON|JSON импорттау|Import JSON
Импорт вопросов|Сұрақтарды импорттау|Import questions
Импортировать новые как черновики|Жаңаларын жоба ретінде импорттау|Import new items as drafts
Подтвердить импорт|Импортты растау|Confirm import
Файл JSON|JSON файлы|JSON file
Файл импорта|Импорт файлы|Import file
Проверить файл|Файлды тексеру|Validate file
Экспорт по фильтрам|Сүзгілер бойынша экспорт|Export by filters
Экспортировать вопросы|Сұрақтарды экспорттау|Export questions
Экспорт зависит от фильтров. Импорт сохраняет вопросы как черновики по их ID.|Экспорт сүзгілерге тәуелді. Импорт сұрақтарды ID бойынша жоба ретінде сақтайды.|Export follows the filters. Import saves questions as drafts by ID.
Конструктор экзаменов · LrnMath|Емтихан конструкторы · LrnMath|Exam builder · LrnMath
Конструктор экзаменов|Емтихан конструкторы|Exam builder
Экзамены|Емтихандар|Exams
Экзамен|Емтихан|Exam
Создать экзамен|Емтихан құру|Create exam
Темы экзамена|Емтихан тақырыптары|Exam topics
Проходной балл|Өту балы|Passing score
Порядок выбранных вопросов|Таңдалған сұрақтардың реті|Selected question order
Случайная выборка и порядок|Кездейсоқ таңдау және рет|Random selection and order
Карточки запоминания|Есте сақтау карточкалары|Flashcards
Карточки запоминания · LrnMath|Есте сақтау карточкалары · LrnMath|Flashcards · LrnMath
Каталог карточек|Карточкалар каталогы|Card catalog
Новая карточка|Жаңа карточка|New card
Создать карточку|Карточка құру|Create card
Лицевая сторона|Алдыңғы жағы|Front
Вопрос — лицевая сторона|Сұрақ — алдыңғы жағы|Question — front
Ответ — обратная сторона|Жауап — артқы жағы|Answer — back
Текст лицевой или обратной стороны|Алдыңғы немесе артқы жақ мәтіні|Front or back text
Вопрос, термин или понятие. Поддерживаются Markdown и LaTeX.|Сұрақ, термин немесе ұғым. Markdown және LaTeX қолданылады.|Question, term or concept. Markdown and LaTeX are supported.
Проверка доступа…|Қолжетімділік тексерілуде…|Checking access…
Администрирование · LrnMath|Әкімшілік басқару · LrnMath|Administration · LrnMath
Обзор платформы|Платформаға шолу|Platform overview
УПРАВЛЕНИЕ ПЛАТФОРМОЙ|ПЛАТФОРМАНЫ БАСҚАРУ|PLATFORM MANAGEMENT
Администраторы|Әкімшілер|Administrators
Пользователи|Пайдаланушылар|Users
Пользователь|Пайдаланушы|User
Пользователи и роли|Пайдаланушылар мен рөлдер|Users and roles
Все активные пользователи|Барлық белсенді пайдаланушылар|All active users
Все роли|Барлық рөлдер|All roles
Все типы|Барлық түрлер|All types
Все операции|Барлық операциялар|All operations
Любой статус|Кез келген күй|Any status
Активно|Белсенді|Active
Активные|Белсенділер|Active
Неактивные|Белсенді емес|Inactive
Заблокированные|Бұғатталғандар|Blocked
Поиск пользователя|Пайдаланушыны іздеу|Search users
Поиск по email или никнейму|Email немесе лақап ат бойынша іздеу|Search by email or nickname
Поиск получателя|Алушыны іздеу|Search recipients
Получатели|Алушылар|Recipients
Отправить уведомление|Хабарландыру жіберу|Send notification
История отправки|Жіберу тарихы|Send history
Журнал действий|Әрекеттер журналы|Audit log
Более ранние действия|Бұрынғы әрекеттер|Earlier actions
Загружаем записи журнала…|Журнал жазбалары жүктелуде…|Loading audit entries…
ИИ, аналитика и ошибки|ЖИ, талдау және қателер|AI, analytics and errors
Загружаем синхронизированные диагностические события…|Синхрондалған диагностикалық оқиғалар жүктелуде…|Loading synced diagnostic events…
Обновить диагностику|Диагностиканы жаңарту|Refresh diagnostics
Загружаем аналитику…|Талдау жүктелуде…|Loading analytics…
Учебная статистика|Оқу статистикасы|Learning statistics
Динамика платформы|Платформа динамикасы|Platform trends
График активности сайта|Сайт белсенділігінің графигі|Site activity chart
Активные пользователи|Белсенді пайдаланушылар|Active users
Активные за 30 дней|Соңғы 30 күндегі белсенділер|Active in 30 days
Просмотры страниц|Бет қаралымдары|Page views
Уникальные посетители|Бірегей келушілер|Unique visitors
Регистрации за период|Кезеңдегі тіркелулер|Registrations in period
Подтверждённые почты|Расталған пошталар|Confirmed emails
Загрузки Desktop|Desktop жүктеулері|Desktop downloads
Последние загрузки|Соңғы жүктеулер|Recent downloads
Последние регистрации|Соңғы тіркелулер|Recent registrations
Средний результат экзамена|Емтиханның орташа нәтижесі|Average exam score
Средняя длительность|Орташа ұзақтық|Average duration
Общий XP|Жалпы XP|Total XP
Накопленный XP|Жиналған XP|Accumulated XP
Рейтинг пользователей|Пайдаланушылар рейтингі|User ranking
Получено достижений|Алынған жетістіктер|Achievements earned
Учебная активность|Оқу белсенділігі|Learning activity
Учебные события|Оқу оқиғалары|Learning events
Состояние системы|Жүйе күйі|System status
Конфигурация платформы|Платформа конфигурациясы|Platform configuration
Проверить подключение к базе|Дерекқор байланысын тексеру|Check database connection
Проверка ещё не выполнялась.|Тексеру әлі орындалған жоқ.|No check has been run yet.
Нет данных о проверке|Тексеру деректері жоқ|No check data
Успешно|Сәтті|Success
Ошибки|Қателер|Errors
Действия|Әрекеттер|Actions
Активные|Белсенділер|Active
Период|Кезең|Period
Период графика|График кезеңі|Chart period
Интерфейс|Интерфейс|Interface
Выбор экрана|Экранды таңдау|Screen selection
Защищённая панель · изменения проверяются сервером|Қорғалған панель · өзгерістерді сервер тексереді|Protected panel · changes are checked by the server
Сначала выполните поиск|Алдымен іздеңіз|Run a search first
Текст|Мәтін|Text
Курс|Курс|Year
Сохранить питомца|Серікті сақтау|Save companion
Редактор|Редактор|Editor
Сессия не найдена.|Сессия табылмады.|Session not found.
Сессия истекла|Сессия мерзімі аяқталды|Session expired
Сессия истекла.|Сессия мерзімі аяқталды.|Session expired.
Сессия завершилась. Войдите снова.|Сессия аяқталды. Қайта кіріңіз.|Your session ended. Sign in again.
Сессия истекла. Войдите снова.|Сессия мерзімі аяқталды. Қайта кіріңіз.|Your session expired. Sign in again.
Операция не выполнена|Операция орындалмады|Operation failed
Попробуйте позже.|Кейінірек қайталап көріңіз.|Try again later.
Не удалось загрузить профиль пользователя.|Пайдаланушы профилін жүктеу мүмкін болмады.|Could not load the user profile.
Не удалось загрузить профиль.|Профильді жүктеу мүмкін болмады.|Could not load the profile.
Панель управления временно недоступна.|Басқару панелі уақытша қолжетімсіз.|The control panel is temporarily unavailable.
Войдите в аккаунт с правами администратора.|Әкімші құқығы бар аккаунтқа кіріңіз.|Sign in with an administrator account.
Войдите в аккаунт администратора.|Әкімші аккаунтына кіріңіз.|Sign in to an administrator account.
Просмотр доступен только администраторам.|Қарау тек әкімшілерге қолжетімді.|Only administrators can view this page.
Доступ запрещён. Панель доступна только администраторам.|Қолжетімділік тыйым салынған. Панель тек әкімшілерге қолжетімді.|Access denied. This panel is for administrators only.
Недостаточно прав для просмотра панели.|Панельді көруге құқық жеткіліксіз.|You do not have permission to view this panel.
Администратор · права проверяются сервером при каждой операции.|Әкімші · құқықтарды сервер әр операцияда тексереді.|Administrator · permissions are checked on every operation.
Администратор · профиль открыт только для чтения|Әкімші · профиль тек оқуға ашық|Administrator · read-only profile
АДМИНИСТРАТОР|ӘКІМШІ|ADMINISTRATOR
ПОЛЬЗОВАТЕЛЬ|ПАЙДАЛАНУШЫ|USER
Администратор|Әкімші|Administrator
♛ Администратор|♛ Әкімші|♛ Administrator
Студент|Студент|Student
Ученик|Оқушы|Student
Ученик LrnMath|LrnMath оқушысы|LrnMath student
Без имени|Аты жоқ|Unnamed
Удалённый пользователь|Жойылған пайдаланушы|Deleted user
Email не указан|Email көрсетілмеген|Email not provided
Email подтверждён|Email расталған|Email confirmed
Email не подтверждён|Email расталмаған|Email not confirmed
Статус Email недоступен|Email күйі қолжетімсіз|Email status unavailable
почта подтверждена|пошта расталған|email confirmed
почта не подтверждена|пошта расталмаған|email not confirmed
Подтверждена|Расталған|Confirmed
Не подтверждена|Расталмаған|Not confirmed
Активен|Белсенді|Active
Заблокирован|Бұғатталған|Blocked
Не указан|Көрсетілмеген|Not specified
Нет данных|Деректер жоқ|No data
нет|жоқ|none
Загружаем профиль и статистику…|Профиль мен статистика жүктелуде…|Loading profile and statistics…
За этот период событий обучения пока нет.|Бұл кезеңде оқу оқиғалары әзірге жоқ.|No learning events for this period yet.
Полученных достижений пока нет.|Алынған жетістіктер әзірге жоқ.|No achievements earned yet.
Темы пока недоступны.|Тақырыптар әзірге қолжетімсіз.|Topics are currently unavailable.
Открыть тему|Тақырыпты ашу|Open topic
Практическая попытка|Жаттығу әрекеті|Practice attempt
Обновлён прогресс темы|Тақырып үлгерімі жаңартылды|Topic progress updated
Завершён урок|Сабақ аяқталды|Lesson completed
Сброшен прогресс темы|Тақырып үлгерімі қалпына келтірілді|Topic progress reset
Работа над ошибкой|Қатемен жұмыс|Review mistake
Событие аккаунта|Аккаунт оқиғасы|Account event
История появится после активности в LrnMath Desktop.|Тарих LrnMath Desktop белсенділігінен кейін пайда болады.|History will appear after activity in LrnMath Desktop.
Тема сохранена в аккаунте.|Тақырып аккаунтта сақталды.|Theme saved to your account.
Загружаем уведомления…|Хабарландырулар жүктелуде…|Loading notifications…
Удалить|Жою|Delete
Пока нет уведомлений|Хабарландырулар әзірге жоқ|No notifications yet
Новые сообщения платформы появятся здесь.|Платформаның жаңа хабарлары осында пайда болады.|New platform messages will appear here.
Не удалось загрузить уведомления.|Хабарландыруларды жүктеу мүмкін болмады.|Could not load notifications.
Не удалось отметить уведомления прочитанными.|Хабарландыруларды оқылды деп белгілеу мүмкін болмады.|Could not mark notifications as read.
Очистить все уведомления в вашем личном кабинете? История административных рассылок сохранится.|Жеке кабинеттегі барлық хабарландыруды тазалау керек пе? Әкімшілік хабарлар тарихы сақталады.|Clear all dashboard notifications? Administrative delivery history will be preserved.
Не удалось очистить уведомления.|Хабарландыруларды тазалау мүмкін болмады.|Could not clear notifications.
Сохраняем…|Сақталуда…|Saving…
Сохранено|Сақталды|Saved
Сохраняем фотографию…|Фотосурет сақталуда…|Saving photo…
Удаляем фотографию…|Фотосурет жойылуда…|Deleting photo…
Не удалось загрузить фотографию.|Фотосуретті жүктеу мүмкін болмады.|Could not upload photo.
Не удалось подготовить фотографию.|Фотосуретті дайындау мүмкін болмады.|Could not prepare photo.
Не удалось удалить фотографию.|Фотосуретті жою мүмкін болмады.|Could not delete photo.
Выберите JPEG, PNG или WebP размером до 4 МБ.|Көлемі 4 МБ-тан аспайтын JPEG, PNG немесе WebP таңдаңыз.|Choose a JPEG, PNG or WebP up to 4 MB.
Минимальный размер фотографии — 96×96 пикселей.|Фотосуреттің ең кіші өлшемі — 96×96 пиксель.|The minimum photo size is 96×96 pixels.
Сохраняем выбор…|Таңдау сақталуда…|Saving selection…
Выбранный питомец сохранён и синхронизируется с Desktop.|Таңдалған серік сақталды және Desktop-пен синхрондалады.|Your companion was saved and will sync with Desktop.
Не удалось сохранить выбор питомца.|Серікті таңдау сақталмады.|Could not save companion selection.
Пароль должен содержать не менее 8 символов, строчные и заглавные буквы и цифру.|Құпиясөзде кемінде 8 таңба, кіші және бас әріптер мен сан болуы керек.|Password must contain at least 8 characters, lowercase and uppercase letters, and a digit.
Новые пароли не совпадают.|Жаңа құпиясөздер сәйкес емес.|New passwords do not match.
Новый пароль должен отличаться от текущего.|Жаңа құпиясөз қазіргі құпиясөзден өзгеше болуы керек.|The new password must differ from the current one.
Проверяем текущий пароль…|Қазіргі құпиясөз тексерілуде…|Checking current password…
Текущий пароль неверен или Supabase временно недоступен.|Қазіргі құпиясөз қате немесе қызмет уақытша қолжетімсіз.|The current password is incorrect or the service is temporarily unavailable.
Не удалось подтвердить текущий аккаунт.|Қазіргі аккаунтты растау мүмкін болмады.|Could not verify the current account.
Пароль успешно изменён через Supabase Auth.|Құпиясөз сәтті өзгертілді.|Password changed successfully.
Не удалось изменить пароль.|Құпиясөзді өзгерту мүмкін болмады.|Could not change password.
Не удалось завершить сессию. Повтори попытку.|Сессияны аяқтау мүмкін болмады. Қайталап көріңіз.|Could not end the session. Try again.
Удаление аккаунта|Аккаунтты жою|Account deletion
Личные данные и прогресс будут удалены без возможности восстановления.|Жеке деректер мен үлгерімді қалпына келтіру мүмкіндігінсіз жояды.|Personal data and progress will be permanently deleted.
Удалить аккаунт|Аккаунтты жою|Delete account
Подтвердите удаление|Жоюды растаңыз|Confirm deletion
Подтвердите удаление аккаунта|Аккаунтты жоюды растаңыз|Confirm account deletion
Введите УДАЛИТЬ и текущий пароль. Личные данные и файлы нельзя будет восстановить.|УДАЛИТЬ сөзін және қазіргі құпиясөзді енгізіңіз. Жеке деректер мен файлдар қалпына келтірілмейді.|Enter УДАЛИТЬ and your current password. Personal data and files cannot be restored.
Текущий пароль|Қазіргі құпиясөз|Current password
Пароль администратора|Әкімші құпиясөзі|Administrator password
Подтвердить через Google|Google арқылы растау|Confirm with Google
Повторный вход через Google подтверждён. Введите УДАЛИТЬ для окончательного удаления.|Google арқылы қайта кіру расталды. Біржола жою үшін УДАЛИТЬ сөзін енгізіңіз.|Google reauthentication confirmed. Enter УДАЛИТЬ to permanently delete.
Войдите в аккаунт повторно.|Аккаунтқа қайта кіріңіз.|Sign in again.
Не удалось подтвердить вход через Google. Попробуйте ещё раз.|Google арқылы кіруді растау мүмкін болмады. Қайталап көріңіз.|Could not verify Google sign-in. Try again.
Удалить навсегда|Біржола жою|Delete permanently
Профиль, прогресс и личные файлы будут удалены. Введите УДАЛИТЬ и свой пароль администратора.|Профиль, үлгерім және жеке файлдар жойылады. УДАЛИТЬ сөзін және әкімші құпиясөзіңізді енгізіңіз.|Profile, progress and personal files will be deleted. Enter УДАЛИТЬ and your administrator password.
Учебные материалы и журнал действий сохранятся. Личные данные будут удалены без возможности восстановления.|Оқу материалдары мен әрекеттер журналы сақталады. Жеке деректер біржола жойылады.|Learning materials and audit logs will be retained. Personal data will be permanently deleted.
Подтвердить удаление|Жоюды растау|Confirm deletion
Не указан пользователь.|Пайдаланушы көрсетілмеген.|No user specified.
Профиль загружен в режиме только для чтения.|Профиль тек оқу режимінде жүктелді.|Profile loaded in read-only mode.
Пользователи не найдены.|Пайдаланушылар табылмады.|No users found.
Сохранить изменение доступа?|Қолжетімділік өзгерісін сақтау керек пе?|Save access change?
Выполняется read-only проверка подключения к базе…|Дерекқор байланысы тек оқуға тексерілуде…|Checking database connection in read-only mode…
Не удалось проверить подключение к базе данных.|Дерекқор байланысын тексеру мүмкін болмады.|Could not check database connection.
Записей журнала пока нет.|Журнал жазбалары әзірге жоқ.|No audit entries yet.
Не удалось загрузить журнал действий.|Әрекеттер журналын жүктеу мүмкін болмады.|Could not load audit log.
Показаны реальные события сайта и учебные записи аккаунтов.|Сайт оқиғалары мен аккаунттардың оқу жазбалары көрсетілген.|Showing actual site events and account learning records.
История просмотров ещё не накоплена; учебные метрики рассчитываются по сохранённым ответам и активности.|Қаралым тарихы әлі жиналмаған; оқу көрсеткіштері сақталған жауаптар мен белсенділік бойынша есептеледі.|View history has not accumulated yet; learning metrics use saved answers and activity.
Не удалось загрузить аналитику.|Талдауды жүктеу мүмкін болмады.|Could not load analytics.
Операция ИИ|ЖИ операциясы|AI operation
успешно|сәтті|successful
ошибка|қате|error
Не удалось загрузить диагностику.|Диагностиканы жүктеу мүмкін болмады.|Could not load diagnostics.
Удалить это достижение? История уже получивших пользователей защищена.|Бұл жетістікті жою керек пе? Оны алған пайдаланушылардың тарихы қорғалады.|Delete this achievement? Existing award history is protected.
Выберите пользователя из результатов поиска.|Іздеу нәтижелерінен пайдаланушыны таңдаңыз.|Select a user from the search results.
Сначала выполните поиск.|Алдымен іздеңіз.|Run a search first.
Все темы|Барлық тақырыптар|All topics
Все дисциплины|Барлық пәндер|All subjects
Изменить|Өзгерту|Edit
Создать|Құру|Create
дисциплину|пәнді|subject
тему|тақырыпты|topic
Структура сохранена.|Құрылым сақталды.|Structure saved.
Конструктор теории|Теория конструкторы|Theory builder
Редактор вопроса|Сұрақ редакторы|Question editor
Проверяются файлы и совпадения в базе…|Файлдар мен дерекқордағы сәйкестіктер тексерілуде…|Checking files and database matches…
Импортировать новые материалы как закрытые черновики? Опубликованные версии не изменятся.|Жаңа материалдарды жабық жоба ретінде импорттау керек пе? Жарияланған нұсқалар өзгермейді.|Import new materials as private drafts? Published versions will remain unchanged.
Открыть Production-конструктор|Production конструкторын ашу|Open production builder
Архивировать вопрос? Его ID и история ответов сохранятся.|Сұрақты мұрағаттау керек пе? ID мен жауаптар тарихы сақталады.|Archive this question? Its ID and answer history will be preserved.
Проверьте диапазон X.|X аралығын тексеріңіз.|Check the X range.
Изображение добавлено|Сурет қосылды|Image added
Загружаем и проверяем изображение…|Сурет жүктеліп, тексерілуде…|Uploading and checking image…
Архивировать выбранные вопросы?|Таңдалған сұрақтарды мұрағаттау керек пе?|Archive selected questions?
Сохранить проверенный пакет вопросов?|Тексерілген сұрақтар тобын сақтау керек пе?|Save the validated question batch?
Архивировать экзамен? Начатые попытки сохранятся.|Емтиханды мұрағаттау керек пе? Басталған әрекеттер сақталады.|Archive this exam? Started attempts will be preserved.
Показать лицевую сторону|Алдыңғы жағын көрсету|Show front
Показать обратную сторону|Артқы жағын көрсету|Show back
Иллюстрация загружена|Иллюстрация жүктелді|Illustration uploaded
Редактирование карточки|Карточканы өңдеу|Edit card
Опубликована|Жарияланған|Published
Черновик|Жоба|Draft
Архивировать|Мұрағаттау|Archive
Архивировать карточку? История изучения пользователей сохранится.|Карточканы мұрағаттау керек пе? Оқу тарихы сақталады.|Archive this card? Learning history will be preserved.
Удалить карточку? При наличии истории изучения сервер не позволит удалить её.|Карточканы жою керек пе? Оқу тарихы болса, сервер жоюға рұқсат бермейді.|Delete this card? The server prevents deletion when learning history exists.
Дисциплина|Пән|Subject
Тема|Тақырып|Topic
Предмет|Пән|Subject
Поиск|Іздеу|Search
Студент LrnMath|LrnMath студенті|LrnMath student
Уведомления|Хабарландырулар|Notifications
Не удалось загрузить кабинет. Проверь соединение.|Кабинет жүктелмеді. Байланысты тексеріңіз.|Could not load the dashboard. Check your connection.
Схема облачной базы требует обновления. Обратитесь к администратору.|Бұлттық дерекқор құрылымын жаңарту қажет. Әкімшіге хабарласыңыз.|The cloud database schema needs updating. Contact an administrator.
Выбирайте тему и количество заданий в своём темпе.|Тақырып пен тапсырма санын өз қарқыныңызбен таңдаңыз.|Choose a topic and the number of tasks at your own pace.
Состояние питомца сохранено|Серіктің күйі сақталды|Companion state saved
Завершено|Аяқталды|Completed
Статус|Күй|Status
завершена|аяқталған|completed
изучается|оқылуда|in progress
не начата|басталмаған|not started
Последняя активность|Соңғы белсенділік|Last activity
Уникальных заданий|Бірегей тапсырмалар|Unique tasks
Верно|Дұрыс|Correct
Неверно|Қате|Incorrect
из|ішінен|of
Состояние|Күй|State
Администратор|Әкімші|Administrator
Руководитель|Жетекші|Manager
Активен|Белсенді|Active
Заблокирован|Бұғатталған|Blocked
Пользователь|Пайдаланушы|User
Сохранить|Сақтау|Save
Удалить|Жою|Delete
Архив|Мұрағат|Archive
Отмена|Бас тарту|Cancel
Операция ИИ|ЖИ операциясы|AI operation
успешно|сәтті|successful
ошибка|қате|error
Загружаем|Жүктелуде|Loading
Обновить данные|Деректерді жаңарту|Refresh data
Проверить файл|Файлды тексеру|Validate file
Загружаем и проверяем изображение…|Сурет жүктеліп, тексерілуде…|Uploading and checking image…
Изображение не выбрано|Сурет таңдалмаған|No image selected
Черновик|Жоба|Draft
Опубликована|Жарияланған|Published
Архивировать|Мұрағаттау|Archive
Готово|Дайын|Done
Аватар пользователя|Пайдаланушы аватары|User avatar
Выберите или найдите страну|Елді таңдаңыз немесе іздеңіз|Select or search for a country
Страна|Ел|Country
Изменить страну|Елді өзгерту|Change country
Выберите класс или курс; для другого срока введите «Другое: …»|Сыныпты немесе курсты таңдаңыз; басқа мерзім үшін «Басқа: …» деп енгізіңіз|Choose a grade or year; for another duration enter “Other: …”
Уточните образование (необязательно)|Білім туралы нақтылаңыз (міндетті емес)|Specify education (optional)
Сессия завершилась. Войдите снова.|Сессия аяқталды. Қайта кіріңіз.|Your session ended. Sign in again.
Нет данных о проверке|Тексеру деректері жоқ|No check data
Работа над ошибками|Қателермен жұмыс|Review mistakes
Это preview-развёртывание. Вопросы здесь могут находиться в другой базе; Desktop синхронизируется с Production.|Бұл алдын ала орта. Мұндағы сұрақтар басқа дерекқорда болуы мүмкін; Desktop Production ортасымен синхрондалады.|This is a preview deployment. Questions may be in another database; Desktop syncs with Production.
Импортировано вопросов:|Импортталған сұрақтар:|Questions imported:
Предпросмотр рассчитан · 121 точка|Алдын ала есептелді · 121 нүкте|Preview calculated · 121 points
Иллюстрация загружена|Иллюстрация жүктелді|Illustration uploaded
Показать лицевую сторону|Алдыңғы жағын көрсету|Show front
Показать обратную сторону|Артқы жағын көрсету|Show back
Редактирование карточки|Карточканы өңдеу|Edit card
Архивировать экзамен? Начатые попытки сохранятся.|Емтиханды мұрағаттау керек пе? Басталған әрекеттер сақталады.|Archive this exam? Started attempts will be preserved.
Не удалось загрузить кабинет. Проверь соединение.|Кабинет жүктелмеді. Байланысты тексеріңіз.|Could not load the dashboard. Check your connection.
LrnMath — главная|LrnMath — басты бет|LrnMath — Home
LrnMath — изучай математику с ИИ|LrnMath — математиканы ЖИ көмегімен үйреніңіз|LrnMath — Learn mathematics with AI
Личный кабинет · LrnMath|Жеке кабинет · LrnMath|Dashboard · LrnMath
Обучение · LrnMath|Оқу · LrnMath|Learning · LrnMath
Главная панель приложения LrnMath|LrnMath қолданбасының басты панелі|LrnMath app dashboard
Открыть меню|Мәзірді ашу|Open menu
✦ Учись в своём темпе|✦ Өз қарқыныңызбен оқыңыз|✦ Learn at your own pace
⌁ 2D и 3D лаборатория|⌁ 2D және 3D зертханасы|⌁ 2D and 3D lab
Ключевые возможности|Негізгі мүмкіндіктер|Key features
Возможности|Мүмкіндіктер|Features
О проекте|Жоба туралы|About
Пиксель — ИИ-питомец LrnMath|Пиксель — LrnMath ЖИ серігі|Pixel — LrnMath AI companion
Пиксель — ИИ-питомец|Пиксель — ЖИ серігі|Pixel — AI companion
Пиксель|Пиксель|Pixel
Луми|Луми|Lumi
Луна|Луна|Luna
Искра|Искра|Iskra
Предыдущий экран|Алдыңғы экран|Previous slide
Следующий экран|Келесі экран|Next slide
Смотреть ещё|Тағы қарау|See more
⌂　Обзор|⌂　Шолу|⌂　Overview
▥　Статистика|▥　Статистика|▥　Statistics
♕　Достижения|♕　Жетістіктер|♕　Achievements
♙　Профиль|♙　Профиль|♙　Profile
↓　Приложение|↓　Қолданба|↓　Application
ТВОЙ ИИ-ПИТОМЕЦ|СІЗДІҢ ЖИ СЕРІГІҢІЗ|YOUR AI COMPANION
НАГРАДЫ|МАРАПАТТАР|REWARDS
ИСТОРИЯ|ТАРИХ|HISTORY
ПОСЛЕДНИЕ РЕЗУЛЬТАТЫ|СОҢҒЫ НӘТИЖЕЛЕР|RECENT RESULTS
АКТИВНОСТЬ|БЕЛСЕНДІЛІК|ACTIVITY
по данным аккаунта|аккаунт деректері бойынша|based on account data
Верно, уникальные вопросы|Дұрыс, бірегей сұрақтар|Correct, unique questions
Неверно, уникальные вопросы|Қате, бірегей сұрақтар|Incorrect, unique questions
Точность|Дәлдік|Accuracy
последнее серверное состояние|сервердің соңғы күйі|latest server state
по проверенным ответам|тексерілген жауаптар бойынша|based on checked answers
по сохранённым результатам|сақталған нәтижелер бойынша|based on saved results
сохранённые результаты|сақталған нәтижелер|saved results
подтверждено сервером|сервер растаған|verified by server
дней за выбранный период|таңдалған кезеңдегі күндер|days in the selected period
Сданные экзамены|Тапсырылған емтихандар|Passed exams
О профиле|Профиль туралы|About the profile
Пароль обновляется через Supabase Auth, сайт не хранит пароль.|Құпиясөз Supabase Auth арқылы жаңартылады, сайт оны сақтамайды.|Passwords are updated through Supabase Auth and are not stored by the site.
Имя / никнейм|Аты / лақап аты|Name / nickname
Имя или Email|Аты немесе Email|Name or email
Активный вопрос|Белсенді сұрақ|Active question
Активное время в Website|Website-тағы белсенді уақыт|Active time on Website
Завершили настройку|Баптауды аяқтағандар|Completed setup
Питомцы|Серіктер|Companions
Посещаемость|Келушілер статистикасы|Traffic
Разделы панели|Панель бөлімдері|Panel sections
Все|Все|All
Назад|Артқа|Back
Далее|Келесі|Next
Закрыть|Жабу|Close
Загрузить ещё|Тағы жүктеу|Load more
Динамика|Динамика|Trends
Тип операции|Операция түрі|Operation type
Операции|Операциялар|Operations
Описание|Сипаттама|Description
Иконка|Белгіше|Icon
Один пользователь|Бір пайдаланушы|One user
Таблица|Кесте|Table
Успешные|Сәттілер|Successful
Необходимое значение|Қажетті мән|Required value
Определение, ответ или объяснение. Поддерживаются Markdown и LaTeX.|Анықтама, жауап немесе түсіндірме. Markdown және LaTeX қолданылады.|Definition, answer or explanation. Markdown and LaTeX are supported.
Каталог|Каталог|Catalog
Проверить локальные учебные материалы|Жергілікті оқу материалдарын тексеру|Check local learning materials
Создать достижение|Жетістік құру|Create achievement
ТВОЙ ИИ-ПОМОЩНИК|СІЗДІҢ ЖИ КӨМЕКШІҢІЗ|YOUR AI ASSISTANT
XP за получение|Алу үшін XP|XP on earning
XP и рейтинг|XP және рейтинг|XP and ranking
дней подряд|қатарынан күн|consecutive days
↓　Приложение|↓　Қолданба|↓　Application
⌁　2D и 3D лаборатория|⌁　2D және 3D зертханасы|⌁　2D and 3D lab
График|График|Graph
Диапазон x: −3…3|x аралығы: −3…3|x range: −3…3
Коэффициент функции|Функция коэффициенті|Function coefficient
Цели обучения|Оқу мақсаттары|Learning objectives
Что нужно знать|Алдын ала білу қажет|Prerequisites
Определение|Анықтама|Definition
Формулы и обозначения|Формулалар мен белгілер|Formulas and notation
Пошаговый вывод|Қадамдық шығару|Step-by-step derivation
Разобранные примеры|Талданған мысалдар|Worked examples
Ответ|Жауап|Answer
Геометрический смысл|Геометриялық мағынасы|Geometric meaning
Типичные ошибки|Жиі кездесетін қателер|Common mistakes
Практика|Тәжірибе|Practice
Применение|Қолданылуы|Applications
Самопроверка|Өзін-өзі тексеру|Self-check
Краткий вывод|Қысқаша қорытынды|Summary
Предыдущее видео|Алдыңғы бейне|Previous video
Следующее видео|Келесі бейне|Next video
Координатные точки|Координаталық нүктелер|Coordinate points
Задание|Тапсырма|Task
Недавняя активность|Соңғы белсенділік|Recent activity
Загрузка каталога…|Каталог жүктелуде…|Loading catalog…
Начать экзамен|Емтиханды бастау|Start exam
Обучение|Оқу|Learning
Выполненных заданий пока нет.|Әзірге орындалған тапсырмалар жоқ.|No completed tasks yet.
Результатов экзаменов пока нет.|Әзірге емтихан нәтижелері жоқ.|No exam results yet.
Статистика появится после прохождения темы или проверки ответов.|Статистика тақырыпты аяқтағаннан немесе жауаптарды тексергеннен кейін пайда болады.|Statistics appear after completing a topic or checking answers.
Не удалось загрузить список стран.|Елдер тізімін жүктеу мүмкін болмады.|Could not load the country list.
Не удалось прочитать выбранное изображение.|Таңдалған суретті оқу мүмкін болмады.|Could not read the selected image.
Не удалось сохранить профиль.|Профильді сақтау мүмкін болмады.|Could not save the profile.
Не удалось отправить уведомление.|Хабарландыруды жіберу мүмкін болмады.|Could not send the notification.
Нет сохранённых данных.|Сақталған деректер жоқ.|No saved data.
Начислений XP пока нет.|Әзірге XP есептелмеген.|No XP awards yet.
Отправленных уведомлений пока нет.|Әзірге жіберілген хабарландырулар жоқ.|No sent notifications yet.
Экзаменов пока нет.|Әзірге емтихан жоқ.|No exams yet.
Регистраций пока нет.|Әзірге тіркелулер жоқ.|No registrations yet.
Событий сайта пока нет.|Әзірге сайт оқиғалары жоқ.|No site events yet.
Загрузок установщика пока нет.|Әзірге орнатқыш жүктелмеген.|No installer downloads yet.
Данные о просмотрах страниц ещё не накоплены.|Беттерді көру деректері әлі жиналмаған.|Page view data has not accumulated yet.
Диагностические события ещё не синхронизированы.|Диагностикалық оқиғалар әлі синхрондалмаған.|Diagnostic events have not synced yet.
Дисциплин пока нет.|Әзірге пәндер жоқ.|No subjects yet.
Для периода «Всё время» равный предыдущий интервал не определён.|«Барлық уақыт» кезеңі үшін алдыңғы тең аралық анықталмайды.|There is no equivalent previous interval for All time.
За выбранный период нет данных по активным вопросам.|Таңдалған кезеңде белсенді сұрақтар туралы дерек жоқ.|No active question data for the selected period.
За выбранный период регистраций нет.|Таңдалған кезеңде тіркелулер жоқ.|No registrations in the selected period.
Изменений нет.|Өзгерістер жоқ.|No changes.
История XP|XP тарихы|XP history
История аналитики пока не накоплена.|Талдау тарихы әлі жиналмаған.|No analytics history yet.
Карточки по выбранным фильтрам не найдены.|Таңдалған сүзгілер бойынша карточкалар табылмады.|No cards match the selected filters.
Вопросы по этим фильтрам не найдены.|Бұл сүзгілер бойынша сұрақтар табылмады.|No questions match these filters.
Выберите JPG, PNG или WebP|JPG, PNG немесе WebP таңдаңыз|Choose JPG, PNG or WebP
Выберите JSON-файл до 3 МБ.|3 МБ дейінгі JSON файлын таңдаңыз.|Choose a JSON file up to 3 MB.
Выберите изображение JPEG, PNG или WebP.|JPEG, PNG немесе WebP суретін таңдаңыз.|Choose a JPEG, PNG or WebP image.
Для загрузки выберите файл до 4 МБ.|Көлемі 4 МБ дейінгі файлды таңдаңыз.|Choose a file up to 4 MB.
Максимальный размер изображения — 4 МБ|Суреттің ең үлкен өлшемі — 4 МБ|Maximum image size is 4 MB
Размер изображения превышает 12 МБ|Сурет өлшемі 12 МБ-тан асады|Image exceeds 12 MB
Файл импорта больше 15 МБ|Импорт файлы 15 МБ-тан үлкен|Import file exceeds 15 MB
Сначала выберите темы.|Алдымен тақырыптарды таңдаңыз.|Select topics first.
Подходящих активных вопросов нет.|Сәйкес белсенді сұрақтар жоқ.|No matching active questions.
Материалы не найдены.|Материалдар табылмады.|No materials found.
На выбранном языке видео пока нет. Доступны ролики на других языках.|Таңдалған тілде бейне жоқ. Басқа тілдердегі бейнелер қолжетімді.|No video in the selected language yet. Videos in other languages are available.
Выражение не определено в выбранном диапазоне.|Өрнек таңдалған аралықта анықталмаған.|The expression is undefined in the selected range.
Выражение содержит неподдерживаемый символ.|Өрнекте қолдау көрсетілмейтін таңба бар.|The expression contains an unsupported character.
Исправьте выражение или диапазон графика.|Өрнекті немесе график аралығын түзетіңіз.|Correct the expression or graph range.
Исправьте ошибки, затем проверьте файл снова.|Қателерді түзетіп, файлды қайта тексеріңіз.|Fix the errors, then check the file again.
Левые элементы не должны повторяться.|Сол жақ элементтер қайталанбауы керек.|Left-side items must be unique.
Не закрыта скобка функции.|Функция жақшасы жабылмаған.|A function bracket is not closed.
Не закрыта скобка.|Жақша жабылмаған.|A bracket is not closed.
Степень ограничена значением 12.|Дәреже 12-мен шектелген.|Exponent is limited to 12.
Код Python (не исполняется)|Python коды (орындалмайды)|Python code (not executed)
Показывается как исходный код.|Бастапқы код ретінде көрсетіледі.|Displayed as source code.
Используйте x, числа, pi, e и функции sin/cos/tan/sqrt/abs/log/exp.|x, сандар, pi, e және sin/cos/tan/sqrt/abs/log/exp функцияларын қолданыңыз.|Use x, numbers, pi, e and sin/cos/tan/sqrt/abs/log/exp.
Количество открытий страниц за выбранный период. Повторные открытия учитываются.|Таңдалған кезеңде беттердің ашылу саны. Қайта ашулар есептеледі.|Page opens in the selected period, including repeat opens.
Число новых профилей, созданных за выбранный период.|Таңдалған кезеңде жасалған жаңа профильдер саны.|New profiles created during the selected period.
Число разных анонимных идентификаторов посетителей за выбранный период.|Таңдалған кезеңдегі бірегей анонимді келуші идентификаторларының саны.|Distinct anonymous visitor identifiers during the selected period.
Видеоуроки: выберите «YouTube-видео» в списке блоков и нажмите «Добавить блок». Для каждого ролика укажите название, безопасную ссылку YouTube, язык и порядок. Можно добавить несколько роликов к одной теме.|Бейнесабақтар: блоктар тізімінен «YouTube-бейне» таңдап, «Блок қосу» түймесін басыңыз. Әр бейненің атауын, қауіпсіз YouTube сілтемесін, тілін және ретін көрсетіңіз. Бір тақырыпқа бірнеше бейне қосуға болады.|Video lessons: select YouTube video in the block list and click Add block. Enter a title, safe YouTube link, language and order for each video. A topic can have multiple videos.
Публикация|Жариялау|Publish
Предыдущая публикация|Алдыңғы жарияланым|Previous publication
Восстановление в черновик|Жобаға қалпына келтіру|Restore to draft
Снято с публикации|Жарияланымнан алынды|Unpublished
Сложность: easy, medium или hard|Қиындық: easy, medium немесе hard|Difficulty: easy, medium or hard
✦　Учись в своём темпе|✦　Өз қарқыныңызбен оқыңыз|✦　Learn at your own pace`.split("\n").map(row=>{const [ru,kk,en]=row.split("|");return [ru,[kk,en]];}));
  // Catalog labels only; identifiers remain unchanged.
  Object.assign(siteCopy,{
  "Аналитическая геометрия": [
    "Аналитикалық геометрия",
    "Analytic geometry"
  ],
  "Векторная алгебра": [
    "Векторлық алгебра",
    "Vector algebra"
  ],
  "Выборочный метод и проверка гипотез": [
    "Таңдамалы әдіс және гипотезаларды тексеру",
    "Sampling and hypothesis testing"
  ],
  "Вычеты и их применение": [
    "Лишкілер және олардың қолданылуы",
    "Residues and applications"
  ],
  "Вычисление площадей и объёмов": [
    "Аудандар мен көлемдерді есептеу",
    "Areas and volumes"
  ],
  "Гипербола": [
    "Гипербола",
    "Hyperbola"
  ],
  "Группы, кольца и поля": [
    "Топтар, сақиналар және өрістер",
    "Groups, rings and fields"
  ],
  "Двойные и тройные интегралы": [
    "Қос және үш еселі интегралдар",
    "Double and triple integrals"
  ],
  "Дискретные случайные величины": [
    "Дискретті кездейсоқ шамалар",
    "Discrete random variables"
  ],
  "Дифференциал": [
    "Дифференциал",
    "Differential"
  ],
  "Дифференциальные уравнения": [
    "Дифференциалдық теңдеулер",
    "Differential equations"
  ],
  "Дифференцирование и условия Коши — Римана": [
    "Дифференциалдау және Коши — Риман шарттары",
    "Differentiation and Cauchy–Riemann equations"
  ],
  "Знакопеременные ряды и признак Лейбница": [
    "Таңбасы ауыспалы қатарлар және Лейбниц белгісі",
    "Alternating series and Leibniz's test"
  ],
  "Интеграл по комплексному контуру": [
    "Комплекс контур бойынша интеграл",
    "Integral over a complex contour"
  ],
  "Исследование функций": [
    "Функцияларды зерттеу",
    "Analysis of functions"
  ],
  "Классическое и геометрическое определение вероятности": [
    "Ықтималдықтың классикалық және геометриялық анықтамасы",
    "Classical and geometric probability"
  ],
  "Комплексные числа": [
    "Комплекс сандар",
    "Complex numbers"
  ],
  "Комплексные числа и формы записи": [
    "Комплекс сандар және олардың жазылуы",
    "Complex numbers and their representations"
  ],
  "Координаты в пространстве": [
    "Кеңістіктегі координаталар",
    "Coordinates in space"
  ],
  "Координаты на плоскости": [
    "Жазықтықтағы координаталар",
    "Coordinates in the plane"
  ],
  "Криволинейные и поверхностные интегралы": [
    "Қисықсызықты және беттік интегралдар",
    "Line and surface integrals"
  ],
  "ЛДУ с постоянными коэффициентами": [
    "Тұрақты коэффициентті СДТ",
    "Linear ODEs with constant coefficients"
  ],
  "Линейная и высшая алгебра": [
    "Сызықтық және жоғары алгебра",
    "Linear and higher algebra"
  ],
  "Линейные пространства": [
    "Сызықтық кеңістіктер",
    "Linear spaces"
  ],
  "Линейные уравнения первого порядка": [
    "Бірінші ретті сызықтық теңдеулер",
    "First-order linear equations"
  ],
  "Математический анализ": [
    "Математикалық талдау",
    "Mathematical analysis"
  ],
  "Математическое ожидание и дисперсия": [
    "Математикалық күтім және дисперсия",
    "Expected value and variance"
  ],
  "Матрицы и определители": [
    "Матрицалар мен анықтауыштар",
    "Matrices and determinants"
  ],
  "Метод Гаусса": [
    "Гаусс әдісі",
    "Gaussian elimination"
  ],
  "Метод Крамера": [
    "Крамер әдісі",
    "Cramer's rule"
  ],
  "Методы интегрирования": [
    "Интегралдау әдістері",
    "Integration methods"
  ],
  "Множества и вещественные числа": [
    "Жиындар және нақты сандар",
    "Sets and real numbers"
  ],
  "Неопределённые интегралы": [
    "Анықталмаған интегралдар",
    "Indefinite integrals"
  ],
  "Непрерывность функций": [
    "Функциялардың үздіксіздігі",
    "Continuity of functions"
  ],
  "Непрерывные случайные величины": [
    "Үздіксіз кездейсоқ шамалар",
    "Continuous random variables"
  ],
  "Несобственные интегралы": [
    "Меншіксіз интегралдар",
    "Improper integrals"
  ],
  "Нормальное распределение": [
    "Қалыпты үлестірім",
    "Normal distribution"
  ],
  "Обратное преобразование Лапласа": [
    "Кері Лаплас түрлендіруі",
    "Inverse Laplace transform"
  ],
  "Обратные матрицы": [
    "Кері матрицалар",
    "Inverse matrices"
  ],
  "Окружность": [
    "Шеңбер",
    "Circle"
  ],
  "Операционное исчисление": [
    "Операциялық есептеу",
    "Operational calculus"
  ],
  "Определённые интегралы": [
    "Анықталған интегралдар",
    "Definite integrals"
  ],
  "Основные понятия ОДУ": [
    "ОДТ негізгі ұғымдары",
    "Introduction to ODEs"
  ],
  "Основные свойства преобразования": [
    "Түрлендірудің негізгі қасиеттері",
    "Main transform properties"
  ],
  "Парабола": [
    "Парабола",
    "Parabola"
  ],
  "Плоскости и прямые в пространстве": [
    "Кеңістіктегі жазықтықтар мен түзулер",
    "Planes and lines in space"
  ],
  "Поверхности второго порядка": [
    "Екінші ретті беттер",
    "Quadratic surfaces"
  ],
  "Полный дифференциал": [
    "Толық дифференциал",
    "Total differential"
  ],
  "Правила дифференцирования": [
    "Дифференциалдау ережелері",
    "Differentiation rules"
  ],
  "Правило Лопиталя": [
    "Лопиталь ережесі",
    "L'Hôpital's rule"
  ],
  "Предел и непрерывность в C": [
    "C жиынындағы шек пен үздіксіздік",
    "Limits and continuity in C"
  ],
  "Пределы последовательностей": [
    "Тізбектердің шектері",
    "Limits of sequences"
  ],
  "Пределы функций": [
    "Функциялардың шектері",
    "Limits of functions"
  ],
  "Преобразование Лапласа": [
    "Лаплас түрлендіруі",
    "Laplace transform"
  ],
  "Признак Даламбера": [
    "Даламбер белгісі",
    "Ratio test"
  ],
  "Производные": [
    "Туындылар",
    "Derivatives"
  ],
  "Прямые на плоскости": [
    "Жазықтықтағы түзулер",
    "Lines in the plane"
  ],
  "Ранг матрицы": [
    "Матрицаның рангі",
    "Matrix rank"
  ],
  "Решение дифференциальных уравнений методом Лапласа": [
    "Дифференциалдық теңдеулерді Лаплас әдісімен шешу",
    "Solving differential equations by the Laplace method"
  ],
  "Ряды Тейлора и Маклорена": [
    "Тейлор және Маклорен қатарлары",
    "Taylor and Maclaurin series"
  ],
  "Ряды Фурье и гармонический анализ": [
    "Фурье қатарлары және гармониялық талдау",
    "Fourier series and harmonic analysis"
  ],
  "Системы дифференциальных уравнений": [
    "Дифференциалдық теңдеулер жүйелері",
    "Systems of differential equations"
  ],
  "Системы линейных уравнений": [
    "Сызықтық теңдеулер жүйелері",
    "Systems of linear equations"
  ],
  "Скалярное, векторное и смешанное произведения": [
    "Скалярлық, векторлық және аралас көбейтінділер",
    "Dot, cross and scalar triple products"
  ],
  "Степенные ряды": [
    "Дәрежелік қатарлар",
    "Power series"
  ],
  "Сходимость рядов": [
    "Қатарлардың жинақтылығы",
    "Convergence of series"
  ],
  "ТФКП (Комплексный анализ)": [
    "Кешенді айнымалы функциялар теориясы",
    "Complex analysis"
  ],
  "Таблица оригиналов и изображений": [
    "Түпнұсқалар мен бейнелер кестесі",
    "Table of originals and transforms"
  ],
  "Теоремы сложения и умножения": [
    "Қосу және көбейту теоремалары",
    "Addition and multiplication theorems"
  ],
  "Теория вероятностей и статистика": [
    "Ықтималдықтар теориясы және статистика",
    "Probability and statistics"
  ],
  "Уравнения высших порядков": [
    "Жоғары ретті теңдеулер",
    "Higher-order equations"
  ],
  "Уравнения первого порядка": [
    "Бірінші ретті теңдеулер",
    "First-order equations"
  ],
  "Уравнения с разделяющимися переменными": [
    "Айнымалылары ажыратылатын теңдеулер",
    "Separable equations"
  ],
  "Формула Тейлора": [
    "Тейлор формуласы",
    "Taylor's formula"
  ],
  "Формула полной вероятности и Байеса": [
    "Толық ықтималдық және Байес формуласы",
    "Total probability and Bayes' theorem"
  ],
  "Функции и графики": [
    "Функциялар мен графиктер",
    "Functions and graphs"
  ],
  "Функции комплексного переменного": [
    "Комплекс айнымалы функциялар",
    "Functions of a complex variable"
  ],
  "Цилиндры и сфера": [
    "Цилиндрлер мен сфера",
    "Cylinders and sphere"
  ],
  "Частные производные": [
    "Дербес туындылар",
    "Partial derivatives"
  ],
  "Числовые и функциональные ряды": [
    "Сандық және функционалдық қатарлар",
    "Number and function series"
  ],
  "Числовые ряды": [
    "Сандық қатарлар",
    "Number series"
  ],
  "Экстремумы нескольких переменных": [
    "Бірнеше айнымалының экстремумдары",
    "Multivariable extrema"
  ],
  "Эллипс": [
    "Эллипс",
    "Ellipse"
  ]
});
  siteCopy["Искра"]=["Ұшқын","Spark"];
  const achievementCopy={
    "first-correct":["Первое решение","Алғашқы шешім","First solution","Верно решить проверенное задание","Тексерілген тапсырманы дұрыс шешу","Solve a verified task correctly"],
    "first-topic":["Первые шаги","Алғашқы қадамдар","First steps","Завершить первую тему","Алғашқы тақырыпты аяқтау","Complete the first topic"],
    "ten-answers":["Начинающий математик","Жас математик","Beginning mathematician","Решить 10 проверенных заданий","10 тексерілген тапсырманы шешу","Solve 10 verified tasks"],
    "fifty-answers":["Практик","Тәжірибеші","Practitioner","Решить 50 проверенных заданий","50 тексерілген тапсырманы шешу","Solve 50 verified tasks"],
    "excellent-topic":["Отличник","Үздік","Top student","Набрать не менее 90% в теме после 5 проверенных ответов","5 тексерілген жауаптан кейін тақырып бойынша кемінде 90% жинау","Reach at least 90% in a topic after 5 verified answers"],
    "perfect-ten":["Без ошибок","Қатесіз","Error-free","Правильно ответить на 10 последних задания подряд","Соңғы 10 тапсырмаға қатарынан дұрыс жауап беру","Answer the last 10 tasks correctly in a row"],
    "five-topics":["Исследователь","Зерттеуші","Explorer","Завершить 5 тем","5 тақырыпты аяқтау","Complete 5 topics"],
    "three-day-streak":["Марафонец","Марафоншы","Marathoner","Заниматься 3 дня подряд","3 күн қатарынан оқу","Study for 3 consecutive days"],
    "exam-pass":["Экзаменатор","Емтихан алушы","Examiner","Сдать экзамен с результатом не ниже 60%","Емтиханды кемінде 60% нәтижемен тапсыру","Pass an exam with at least 60%"],
    "discipline-master":["Мастер дисциплины","Пән шебері","Subject master","Завершить все темы одной дисциплины","Бір пәннің барлық тақырыбын аяқтау","Complete every topic in one subject"],
    "veteran":["Ветеран","Ардагер","Veteran","Накопить 500 XP","500 XP жинау","Earn 500 XP"]
  };
  const legacyAchievementDescriptions={
    "Верно решите первое задание":["Алғашқы тапсырманы дұрыс шешіңіз","Solve the first task correctly"],
    "Завершите первую тему":["Алғашқы тақырыпты аяқтаңыз","Complete the first topic"],
    "Решите 10 заданий":["10 тапсырманы шешіңіз","Solve 10 tasks"],
    "Решите 50 заданий":["50 тапсырманы шешіңіз","Solve 50 tasks"],
    "Наберите не менее 90% в теме после 5 проверенных ответов":["5 тексерілген жауаптан кейін тақырып бойынша кемінде 90% жинаңыз","Reach at least 90% in a topic after 5 verified answers"],
    "Ответьте правильно на 10 последних заданий подряд":["Соңғы 10 тапсырмаға қатарынан дұрыс жауап беріңіз","Answer the last 10 tasks correctly in a row"],
    "Завершите 5 тем":["5 тақырыпты аяқтаңыз","Complete 5 topics"],
    "Занимайтесь 3 дня подряд":["3 күн қатарынан оқыңыз","Study for 3 consecutive days"],
    "Сдайте экзамен на оценку не ниже 3":["Емтиханды кемінде 3 бағасына тапсырыңыз","Pass an exam with a grade of at least 3"],
    "Завершите все темы одной дисциплины":["Бір пәннің барлық тақырыбын аяқтаңыз","Complete every topic in one subject"],
    "Накопите 500 XP":["500 XP жинаңыз","Earn 500 XP"]
  };
  function achievementText(item,language=current){
    const result={name:item.name,description:item.description};
    const row=achievementCopy[item.id], index=language==="kk"?0:1;
    if(!row||language==="ru")return result;
    if(item.name===row[0])result.name=row[index+1];
    if(item.description===row[3])result.description=row[index+4];
    else if(legacyAchievementDescriptions[item.description])result.description=legacyAchievementDescriptions[item.description][index];
    return result;
  }
  const achievementNodes=new Set();
  function bindAchievement(node,item,field,prefix=""){
    node.dataset.noLocalize="";
    node.textContent=prefix+(achievementText(item)[field]||"");
    achievementNodes.add({node,item,field,prefix});
  }
  const siteNodes=new WeakMap(), siteAttributes=new WeakMap();
  const protectedCopy='script,style,textarea,pre,code,.katex,.language-menu,[data-i18n],[data-no-localize],#learn-content,#top-username,#profile-name,#pet-name';
  const dynamicCopy=[
    [/^(\d+) класс$/, (m,l)=>l===0?`${m[1]}-сынып`:`Grade ${m[1]}`],
    [/^(\d+) курс$/, (m,l)=>l===0?`${m[1]}-курс`:`Year ${m[1]}`],
    [/^Уровень аккаунта (\d+) · (.+) XP(?: · Состояние питомца сохранено)?$/, (m,l)=>{
      const saved=m[0].endsWith(" · Состояние питомца сохранено");
      return l===0?`Аккаунт деңгейі ${m[1]} · ${m[2]} XP`+(saved?" · Серіктің күйі сақталды":""):
        `Account level ${m[1]} · ${m[2]} XP`+(saved?" · Companion state saved":"");
    }],
    [/^(.+) · (почта подтверждена|почта не подтверждена)$/, (m,l)=>m[1]+" · "+siteTranslate(m[2],l)],
    [/^Учтено время при открытой вкладке и активности · (.+)$/, (m,l)=>l===0?`Уақыт қойынды ашық әрі белсенді болғанда есептеледі · ${m[1]}`:`Time counted while the tab is open and active · ${m[1]}`],
    [/^(.+) — выбранный ИИ-питомец$/, (m,l)=>l===0?`Таңдалған ЖИ серігі — ${m[1]}`:`Selected AI companion — ${m[1]}`],
    [/^(\d+) ч (\d+) мин$/, (m,l)=>l===0?`${m[1]} сағ ${m[2]} мин`:`${m[1]} h ${m[2]} min`],
    [/^(\d+) мин$/, (m,l)=>l===0?`${m[1]} мин`:`${m[1]} min`],
    [/^(\d+) ч$/, (m,l)=>l===0?`${m[1]} сағ`:`${m[1]} h`],
    [/^Изучено тем: (\d+) · Верных: (\d+) из (\d+) проверенных$/, (m,l)=>l===0?`Оқылған тақырыптар: ${m[1]} · Дұрыс: ${m[2]} / ${m[3]}`:`Topics studied: ${m[1]} · Correct: ${m[2]} of ${m[3]} verified`],
    [/^Активность за период: (\d+) (?:день|дня|дней) · (\d+) событий$/, (m,l)=>l===0?`Кезеңдегі белсенділік: ${m[1]} күн · ${m[2]} оқиға`:`Activity: ${m[1]} days · ${m[2]} events`],
    [/^Не удалось загрузить фотографию \((\d+)\)$/, (m,l)=>l===0?`Фотосуретті жүктеу мүмкін болмады (${m[1]})`:`Could not upload the photo (${m[1]})`],
    [/^Запрос завершился ошибкой (\d+)$/, (m,l)=>l===0?`Сұрау қатемен аяқталды: ${m[1]}`:`Request failed (${m[1]})`],
    [/^Ошибка сервера \((\d+)\)$/, (m,l)=>l===0?`Сервер қатесі (${m[1]})`:`Server error (${m[1]})`],
    [/^(\d+) мин\.$/, (m,l)=>l===0?`${m[1]} мин.`:`${m[1]} min.`],
    [/^Повторите через (\d+) мин\.$/, (m,l)=>l===0?`${m[1]} минуттан кейін қайталаңыз.`:`Try again in ${m[1]} min.`],
    [/^Слишком много попыток\. Повторите через (\d+) мин\.$/, (m,l)=>l===0?`Әрекет тым көп. ${m[1]} минуттан кейін қайталаңыз.`:`Too many attempts. Try again in ${m[1]} min.`],
    [/^Слишком много попыток\. Попробуйте позже\.$/, (m,l)=>l===0?"Әрекет тым көп. Кейінірек қайталаңыз.":"Too many attempts. Try again later."],
    [/^Страница (\d+) из (\d+) · Всего (\d+)$/, (m,l)=>l===0?`${m[2]} беттің ${m[1]}-беті · Барлығы ${m[3]}`:`Page ${m[1]} of ${m[2]} · Total ${m[3]}`],
    [/^(Черновик|Публикация|Предыдущая публикация|Восстановление в черновик|Снято с публикации) материала «(.+)»\?$/, (m,l)=>l===0?`«${m[2]}» материалы: ${siteTranslate(m[1],l)}. Жалғастыру керек пе?`:`${siteTranslate(m[1],l)} for material “${m[2]}”? ` .trim()],
    [/^(\d+) XP до следующего уровня$/, (m,l)=>l===0?`Келесі деңгейге дейін ${m[1]} XP`:`${m[1]} XP to the next level`],
    [/^Уведомлений: (\d+) · непрочитанных: (\d+)$/, (m,l)=>l===0?`Хабарландырулар: ${m[1]} · оқылмаған: ${m[2]}`:`Notifications: ${m[1]} · unread: ${m[2]}`],
    [/^Уведомления, непрочитанных: (\d+)$/, (m,l)=>l===0?`Хабарландырулар, оқылмаған: ${m[1]}`:`Notifications, unread: ${m[1]}`],
    [/^Активность за период: (\d+) (?:день|дня|дней) · (\d+) событий$/, (m,l)=>l===0?`Кезеңдегі белсенділік: ${m[1]} күн · ${m[2]} оқиға`:`Activity: ${m[1]} days · ${m[2]} events`],
    [/^Верно подтверждено: (\d+) из (\d+)$/, (m,l)=>l===0?`Расталған дұрыс жауаптар: ${m[1]} / ${m[2]}`:`Verified correct: ${m[1]} of ${m[2]}`],
    [/^Найдено пользователей: (\d+)$/, (m,l)=>l===0?`Табылған пайдаланушылар: ${m[1]}`:`Users found: ${m[1]}`],
    [/^Загружено записей: (\d+)$/, (m,l)=>l===0?`Жүктелген жазбалар: ${m[1]}`:`Records loaded: ${m[1]}`],
    [/^Страница (\d+) из (\d+) · Всего (\d+)$/, (m,l)=>l===0?`${m[2]} беттің ${m[1]}-беті · Барлығы ${m[3]}`:`Page ${m[1]} of ${m[2]} · Total ${m[3]}`],
    [/^Подключена · (\d+) мс$/, (m,l)=>l===0?`Қосылды · ${m[1]} мс`:`Connected · ${m[1]} ms`],
    [/^Уведомление сохранено и отправлено (\d+) получателям\.$/, (m,l)=>l===0?`Хабарландыру сақталып, ${m[1]} алушыға жіберілді.`:`Notification saved and sent to ${m[1]} recipients.`],
    [/^Сохранить черновики для (\d+) вопросов\?$/, (m,l)=>l===0?`${m[1]} сұрақтың жобаларын сақтау керек пе?`:`Save drafts for ${m[1]} questions?`],
    [/^Сохранить изменение сложности для (\d+) вопросов в черновиках\?$/, (m,l)=>l===0?`${m[1]} сұрақ жобасының қиындығын өзгерту керек пе?`:`Save difficulty changes for ${m[1]} draft questions?`],
    [/^Одна формула на строку; например: (.+)$/, (m,l)=>l===0?`Әр жолға бір формула; мысалы: ${m[1]}`:`One formula per line; for example: ${m[1]}`],
    [/^Статус: (.+) · Последняя активность: (.+)$/, (m,l)=>l===0?`Күй: ${siteTranslate(m[1],l)} · Соңғы белсенділік: ${m[2]}`:`Status: ${siteTranslate(m[1],l)} · Last activity: ${m[2]}`],
    [/^Уникальных заданий: (\d+) из (\d+) · Верно: (\d+) · Неверно: (\d+)$/, (m,l)=>l===0?`Бірегей тапсырмалар: ${m[1]} / ${m[2]} · Дұрыс: ${m[3]} · Қате: ${m[4]}`:`Unique tasks: ${m[1]} of ${m[2]} · Correct: ${m[3]} · Incorrect: ${m[4]}`],
    [/^Завершено · (\d+%)$/, (m,l)=>l===0?`Аяқталды · ${m[1]}`:`Completed · ${m[1]}`],
    [/^Импортировано вопросов: (\d+)$/, (m,l)=>l===0?`Импортталған сұрақтар: ${m[1]}`:`Questions imported: ${m[1]}`],
    [/^Ошибка сервера \((\d+)\)$/, (m,l)=>l===0?`Сервер қатесі (${m[1]})`:`Server error (${m[1]})`],
    [/^Слишком много попыток\. Повторите через (\d+) мин\.$/, (m,l)=>l===0?`Әрекет тым көп. ${m[1]} минуттан кейін қайталаңыз.`:`Too many attempts. Try again in ${m[1]} min.`],
  ];
  function siteTranslate(source, index){
    if(Object.hasOwn(siteCopy,source))return siteCopy[source][index];
    if(Object.hasOwn(authText,source))return authText[source][index];
    if(Object.hasOwn(publicText,source))return publicText[source][index];
    for(const [pattern,format] of dynamicCopy){const match=source.match(pattern);if(match)return format(match,index);}
    const parts=source.split(" · ");
    if(parts.length===2&&parts.every(part=>Object.hasOwn(siteCopy,part)))
      return parts.map(part=>siteCopy[part][index]).join(" · ");
    if(parts.length===2&&Object.hasOwn(siteCopy,parts[0])&&/^\d+ (?:курс|класс)$/.test(parts[1]))
      return siteCopy[parts[0]][index]+" · "+siteTranslate(parts[1],index);
    return source;
  }
  function localizeSite(root=document.body){
    if(!root)return;
    const index=current==="kk"?0:1;
    function visitText(node){
      if(node.parentElement?.closest(protectedCopy))return;
      const observed=node.textContent.trim(), previous=siteNodes.get(node);
      const source=previous&&observed===previous.last?previous.source:observed;
      const translated=current==="ru"?source:siteTranslate(source,index);
      if(translated===source&&!previous)return;
      const whitespace=node.textContent.match(/^(\s*)[\s\S]*?(\s*)$/);
      const output=(whitespace?.[1]||"")+translated+(whitespace?.[2]||"");
      siteNodes.set(node,{source,last:translated});
      if(node.parentElement?.tagName==="OPTION"&&!node.parentElement.hasAttribute("value"))node.parentElement.value=source;
      if(node.textContent!==output)node.textContent=output;
    }
    function visitElement(element){
      if(element.closest(protectedCopy))return false;
      let saved=siteAttributes.get(element);if(!saved){saved={};siteAttributes.set(element,saved);}
      for(const attr of ["placeholder","aria-label","title","alt"]){
        const observed=element.getAttribute(attr);if(observed===null)continue;
        const previous=saved[attr], source=previous&&observed===previous.last?previous.source:observed;
        const translated=current==="ru"?source:siteTranslate(source,index);
        if(translated!==source||previous){saved[attr]={source,last:translated};if(observed!==translated)element.setAttribute(attr,translated);}
      }
      return true;
    }
    if(root.nodeType===Node.TEXT_NODE){visitText(root);return;}
    if(root.nodeType!==Node.ELEMENT_NODE||!visitElement(root))return;
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT);
    for(let node=walker.nextNode();node;node=walker.nextNode()){
      if(node.nodeType===Node.TEXT_NODE)visitText(node);else visitElement(node);
    }
  }
  const originalText=new WeakMap();
  function applyPublicText(){
    const dictionary=document.body.classList.contains("landing")?publicText:
      document.body.matches(".auth-body")||document.querySelector(".auth-main,.auth-shell")?authText:null;
    if(!dictionary)return;
    const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
    for(let node=walker.nextNode();node;node=walker.nextNode()){
      if(node.parentElement?.closest("script,style,.language-menu"))continue;
      const observed=node.textContent.trim();
      const previous=originalText.get(node);
      const source=previous && (observed===previous || dictionary[previous]?.includes(observed))?previous:observed;
      if(!dictionary[source])continue;
      originalText.set(node,source);
      const whitespace=node.textContent.match(/^(\s*)(?:[\s\S]*?)(\s*)$/);
      node.textContent=(whitespace?.[1]||"")+(current==="ru"?source:dictionary[source][current==="kk"?0:1])+(whitespace?.[2]||"");
    }
    if(dictionary===authText){
      const title=document.querySelector("title");
      if(title){const original=title.getAttribute("data-original-title")||title.textContent;
        if(authText[original]){title.setAttribute("data-original-title",original);title.textContent=current==="ru"?original:authText[original][current==="kk"?0:1];}}
      document.querySelectorAll("[placeholder],[aria-label],[alt]").forEach(node=>{
        for(const attribute of ["placeholder","aria-label","alt"]){
          const original=node.getAttribute(`data-original-${attribute}`)||node.getAttribute(attribute);
          if(!authText[original])continue;
          node.setAttribute(`data-original-${attribute}`,original);
          node.setAttribute(attribute,current==="ru"?original:authText[original][current==="kk"?0:1]);
        }
      });
    }
  }
  const originalPageTitle=document.title;
  let current=localStorage.getItem("lrnmath_language")||"ru";if(!names[current])current="ru";
  let host=document.querySelector("[data-language-host]")||document.querySelector(".header-actions,.site-top .user-menu,.site-top nav,header nav");
  if(!host){host=document.createElement("div");host.className="language-floating-host";document.body.prepend(host);}
  const menu=document.createElement("div");menu.className="language-menu";
  const toggle=document.createElement("button");toggle.type="button";toggle.className="button-ghost";toggle.setAttribute("aria-label","Выбрать язык");toggle.setAttribute("aria-expanded","false");
  const options=document.createElement("div");options.className="language-options";options.hidden=true;
  function apply(){
    for(const entry of achievementNodes){
      if(!entry.node.isConnected){achievementNodes.delete(entry);continue;}
      entry.node.textContent=entry.prefix+(achievementText(entry.item)[entry.field]||"");
    }
    document.documentElement.lang=current;toggle.textContent=`🌐 ${current.toUpperCase()}`;
    toggle.setAttribute("aria-label",current==="ru"?"Выбрать язык":authText["Выбрать язык"][current==="kk"?0:1]);
    for(const [selector,key] of [["#login-panel h2","login"],["#register-card h2","register"],["#login","signIn"],["#create-account","create"],["#settings h2","settings"]]){
      const node=document.querySelector(selector);if(node)node.textContent=copy[current][key];
    }
    document.querySelectorAll("[data-i18n]").forEach(node=>{const value=ui[current]?.[node.dataset.i18n];if(value)node.textContent=value;});
    applyPublicText();
    const titleCopy=siteCopy[originalPageTitle]||publicText[originalPageTitle]||authText[originalPageTitle];
    if(titleCopy)document.title=current==="ru"?originalPageTitle:titleCopy[current==="kk"?0:1];
    localizeSite();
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
  menu.append(toggle,options);host.prepend(menu);
  window.LrnLanguage={choose,achievement:achievementText,bindAchievement,attachSave:callback=>{window.LrnLanguage.save=callback;},get:()=>current,t:key=>ui[current]?.[key]||ui.ru[key]||key,
    translate:source=>current==="ru"?source:siteTranslate(source,current==="kk"?0:1),
    refresh:()=>{applyPublicText();localizeSite();}};
  apply();
  // Only known interface strings are translated. Never rewrite input values or HTML.
  const observer=new MutationObserver(records=>{
    for(const record of records){
      if(record.type==="characterData")localizeSite(record.target);
      else if(record.type==="attributes")localizeSite(record.target);
      else for(const node of record.addedNodes)localizeSite(node);
    }
  });
  observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,
    attributeFilter:["placeholder","aria-label","title","alt"]});
})();
