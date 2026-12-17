"""Small, reversible translations for Desktop interface chrome.

Learning content is translated by its stable content ID in the catalog; this
module only changes interface labels and never changes IDs or answer values.
"""

import re
import json
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QDate, QEvent, QLibraryInfo, QLocale, QObject, QSignalBlocker, QTranslator, Signal, Slot
from PySide6.QtWidgets import (
    QAbstractButton, QComboBox, QLabel, QLineEdit, QTabWidget, QWidget,
)
from ui.desktop_catalog import CATALOG


LABELS = {
    "ПЕРСОНАЛЬНОЕ ОБУЧЕНИЕ": ("ЖЕКЕ ОҚУ", "PERSONAL LEARNING"),
    "Избранное": ("Таңдаулылар", "Favorites"),
    "{name} · {count}/{total} · +{xp} XP": ("{name} · {count}/{total} · +{xp} XP", "{name} · {count}/{total} · +{xp} XP"),
    "Добро пожаловать, {name}!": ("Қош келдіңіз, {name}!", "Welcome, {name}!"),
    "Начать обучение": ("Оқуды бастау", "Start learning"),
    "Мой учебный план": ("Менің оқу жоспарым", "My learning plan"),
    "Следующий урок: {topic}": ("Келесі сабақ: {topic}", "Next lesson: {topic}"),
    "Продолжить обучение": ("Оқуды жалғастыру", "Continue learning"),
    "Продолжить": ("Жалғастыру", "Continue"),
    "УРОВЕНЬ": ("ДЕҢГЕЙ", "LEVEL"),
    "Уровень аккаунта": ("Аккаунт деңгейі", "Account level"),
    "Калькулятор": ("Калькулятор", "Calculator"),
    "Справочник формул": ("Формулалар анықтамалығы", "Formula reference"),
    "Поиск формулы, темы или обозначения…": ("Формула, тақырып немесе белгілеуді іздеу…", "Search formulas, topics or symbols…"),
    "Все дисциплины": ("Барлық пәндер", "All subjects"),
    "Все темы": ("Барлық тақырыптар", "All topics"),
    "Копировать LaTeX": ("LaTeX көшіру", "Copy LaTeX"),
    "В избранное": ("Таңдаулыларға", "Add to favorites"),
    "Убрать из избранного": ("Таңдаулылардан алып тастау", "Remove from favorites"),
    "Формулы не найдены.": ("Формулалар табылмады.", "No formulas found."),
    "Показать ещё": ("Тағы көрсету", "Show more"),
    "Пример использования": ("Қолдану мысалы", "Example"),
    "АКТИВНОСТЬ ОБУЧЕНИЯ": ("ОҚУ БЕЛСЕНДІЛІГІ", "LEARNING ACTIVITY"),
    "{date}: {tasks} задач, {lessons} уроков, {xp} XP из локальных наград": ("{date}: {tasks} есеп, {lessons} сабақ, жергілікті марапаттардан {xp} XP", "{date}: {tasks} tasks, {lessons} lessons, {xp} XP from local rewards"),
    "{date}: {tasks} задач, {lessons} уроков, {xp} XP": ("{date}: {tasks} есеп, {lessons} сабақ, {xp} XP", "{date}: {tasks} tasks, {lessons} lessons, {xp} XP"),
    "{active} активных дней · {tasks} решённых задач · {lessons} изученных уроков": ("{active} белсенді күн · {tasks} шешілген есеп · {lessons} оқылған сабақ", "{active} active days · {tasks} solved tasks · {lessons} completed lessons"),
    "{active} активных дней · серия {current} · максимум {longest} · {tasks} задач · {lessons} уроков": ("{active} белсенді күн · қатарынан {current} · ең ұзағы {longest} · {tasks} есеп · {lessons} сабақ", "{active} active days · streak {current} · longest {longest} · {tasks} tasks · {lessons} lessons"),
    "{tasks} задач · {lessons} уроков · {xp} XP из локальных наград": ("{tasks} есеп · {lessons} сабақ · жергілікті марапаттардан {xp} XP", "{tasks} tasks · {lessons} lessons · {xp} XP from local rewards"),
    "{tasks} задач · {lessons} уроков · {xp} XP": ("{tasks} есеп · {lessons} сабақ · {xp} XP", "{tasks} tasks · {lessons} lessons · {xp} XP"),
    "Урок изучен": ("Сабақ оқылды", "Lesson completed"),
    "Верно": ("Дұрыс", "Correct"),
    "Ошибка": ("Қате", "Incorrect"),
    "ЕЖЕДНЕВНЫЕ ЗАДАНИЯ": ("КҮНДЕЛІКТІ ТАПСЫРМАЛАР", "DAILY QUESTS"),
    "Изучить один урок": ("Бір сабақ оқу", "Complete one lesson"),
    "Решить 5 задач": ("5 есеп шығару", "Solve 5 problems"),
    "Получить 50 XP": ("50 XP жинау", "Earn 50 XP"),
    "Награда получена": ("Марапат алынды", "Reward claimed"),
    "Ожидает проверки сервером": ("Сервер растауын күтуде", "Awaiting server verification"),
    "В процессе": ("Орындалуда", "In progress"),
    "{name} · {count}/{total} · +{xp} XP · {status}": ("{name} · {count}/{total} · +{xp} XP · {status}", "{name} · {count}/{total} · +{xp} XP · {status}"),
    "Бонус за все задания: +25 XP · {status}": ("Барлық тапсырмаға бонус: +25 XP · {status}", "Bonus for all quests: +25 XP · {status}"),
    "Вход в LrnMath Online": ("LrnMath Online жүйесіне кіру", "Sign in to LrnMath Online"),
    "LrnMath · Вход в аккаунт": ("LrnMath · Аккаунтқа кіру", "LrnMath · Sign in"),
    "Используйте один аккаунт на сайте и в приложении Windows.": ("Сайт пен Windows қолданбасында бір аккаунтты пайдаланыңыз.", "Use the same account on the website and in the Windows app."),
    "Электронная почта": ("Электрондық пошта", "Email"),
    "Пароль": ("Құпиясөз", "Password"),
    "Показать": ("Көрсету", "Show"),
    "Скрыть": ("Жасыру", "Hide"),
    "Войти": ("Кіру", "Sign in"),
    "Создать аккаунт": ("Аккаунт ашу", "Create account"),
    "Забыли пароль?": ("Құпиясөзді ұмыттыңыз ба?", "Forgot password?"),
    "или": ("немесе", "or"),
    "Продолжить с Google": ("Google арқылы жалғастыру", "Continue with Google"),
    "Введите email и пароль.": ("Email мен құпиясөзді енгізіңіз.", "Enter your email and password."),
    "Входим…": ("Кіру орындалуда…", "Signing in…"),
    "Выполняется вход…": ("Кіру орындалуда…", "Signing in…"),
    "Пароль изменён. Войдите с новым паролем.": ("Құпиясөз өзгертілді. Жаңа құпиясөзбен кіріңіз.", "Password changed. Sign in with your new password."),
    "Завершите настройку аккаунта на сайте и войдите снова.": ("Аккаунтты сайтта баптап, қайта кіріңіз.", "Complete your account setup on the website, then sign in again."),
    "Будим питомца…": ("Серігіңіз оянуда…", "Waking up your companion…"),
    "Дождитесь завершения запроса входа.": ("Кіру сұрауының аяқталуын күтіңіз.", "Wait for the sign-in request to finish."),
    "Главная панель": ("Басты панель", "Home"),
    "ИИ-аналитика и ошибки": ("ЖИ талдауы және қателер", "AI analytics and mistakes"),
    "Экспертная оценка": ("Сараптамалық бағалау", "Expert evaluation"),
    "Фибоначчи и Игра 2584": ("Фибоначчи және 2584 ойыны", "Fibonacci and 2584 game"),
    "Конспекты": ("Конспектілер", "Notes"),
    "Работа над ошибками": ("Қателермен жұмыс", "Review mistakes"),
    "РАЗДЕЛЫ ВЫСШЕЙ МАТЕМАТИКИ": ("ЖОҒАРЫ МАТЕМАТИКА БӨЛІМДЕРІ", "HIGHER MATHEMATICS"),
    "ОБУЧЕНИЕ": ("ОҚУ", "LEARNING"),
    "Профиль": ("Профиль", "Profile"),
    "Настройки": ("Баптаулар", "Settings"),
    "ИИ чат": ("ЖИ чат", "AI chat"),
    "Чат с ИИ": ("ЖИ-мен чат", "AI chat"),
    "Теория": ("Теория", "Theory"),
    "Практика": ("Тәжірибе", "Practice"),
    "Запоминание": ("Есте сақтау", "Memory cards"),
    "AI-практика": ("ЖИ жаттығуы", "AI practice"),
    "Экзамен": ("Емтихан", "Exam"),
    "Завершите экзамен": ("Емтиханды аяқтаңыз", "Finish the exam"),
    "Чтобы перейти в другой раздел, завершите текущий экзамен. Ваши ответы сохраняются.":
        ("Басқа бөлімге өту үшін ағымдағы емтиханды аяқтаңыз. Жауаптарыңыз сақталады.",
         "Finish the current exam before opening another section. Your answers are saved."),
    "Проверить ответ": ("Жауапты тексеру", "Check answer"),
    "Подсказка": ("Көмек", "Hint"),
    "Повторить ошибки": ("Қателерді қайталау", "Retry mistakes"),
    "Следующее задание →": ("Келесі тапсырма →", "Next question →"),
    "Тема изучена": ("Тақырып меңгерілді", "Topic completed"),
    "Отметить тему изученной": ("Тақырыпты оқылды деп белгілеу", "Mark topic studied"),
    "Открыть тему": ("Тақырыпты ашу", "Open topic"),
    "В конспект": ("Конспектіге", "Add to notes"),
    "Сбросить прогресс": ("Үлгерімді қалпына келтіру", "Reset progress"),
    "Показать ответ": ("Жауапты көрсету", "Show answer"),
    "Скрыть ответ": ("Жауапты жасыру", "Hide answer"),
    "Материал темы": ("Тақырып материалы", "Topic material"),
    "Математическая лаборатория": ("Математика зертханасы", "Math lab"),
    "∿  2D График": ("∿  2D график", "∿  2D graph"),
    "⬡  3D Поверхность": ("⬡  3D бет", "⬡  3D surface"),
    "▦  Вычисления": ("▦  Есептеулер", "▦  Calculations"),
    "⬡  3D Геометрия": ("⬡  3D геометрия", "⬡  3D geometry"),
    "Настройки и безопасность": ("Баптаулар және қауіпсіздік", "Settings and security"),
    "Внешний вид и интерфейс": ("Көрініс және интерфейс", "Appearance and interface"),
    "Язык приложения": ("Қолданба тілі", "Application language"),
    "Язык интерфейса": ("Интерфейс тілі", "Interface language"),
    "Тема оформления": ("Түс тақырыбы", "Theme"),
    "Масштаб интерфейса": ("Интерфейс масштабы", "Interface scale"),
    "Размер основного текста": ("Негізгі мәтін өлшемі", "Main text size"),
    "Фоновый режим": ("Фондық режим", "Background mode"),
    "Подключение ИИ": ("ЖИ қосылымы", "AI connection"),
    "Звуки": ("Дыбыстар", "Sounds"),
    "Громкость": ("Дыбыс деңгейі", "Volume"),
    "Включить звуковые эффекты": ("Дыбыс әсерлерін қосу", "Enable sound effects"),
    "Проверить подключение": ("Қосылымды тексеру", "Check connection"),
    "Сохранить подключение": ("Қосылымды сақтау", "Save connection"),
    "Уведомления об учебных результатах": ("Оқу нәтижелері туралы хабарламалар", "Learning result notifications"),
    "Включить уведомления": ("Хабарламаларды қосу", "Enable notifications"),
    "Уведомление": ("Хабарлама", "Notification"),
    "Получено достижение!": ("Жетістік алынды!", "Achievement unlocked!"),
    "Сворачивать в системный трей при закрытии": ("Жабылғанда жүйелік трейге жинау", "Minimize to system tray on close"),
    "Показывать фоновые уведомления Windows": ("Windows фондық хабарламаларын көрсету", "Show Windows background notifications"),
    "Запускать LrnMath при входе в Windows": ("Windows кіргенде LrnMath іске қосу", "Start LrnMath with Windows"),
}


LABELS.update(CATALOG)


class LanguageState(QObject):
    """One application-wide notification for presentation language changes."""

    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.language = "ru"
        self.qt_translator = None

    def install_qt_translation(self):
        app = QCoreApplication.instance()
        if not app:
            return
        QLocale.setDefault(ui_locale(self.language))
        if self.qt_translator is not None:
            app.removeTranslator(self.qt_translator)
            self.qt_translator.deleteLater()
            self.qt_translator = None
        translator = QTranslator(self)
        path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if translator.load("qtbase_" + self.language, path):
            app.installTranslator(translator)
            self.qt_translator = translator
        else:
            translator.deleteLater()

    def set_language(self, language):
        language = language if language in {"ru", "kk", "en"} else "ru"
        if language != self.language:
            self.language = language
            self.install_qt_translation()
            self.changed.emit(language)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Show and isinstance(watched, QWidget) and watched.isWindow():
            retranslate_widgets(watched, self.language)
        return super().eventFilter(watched, event)


language_state = LanguageState()


def tr(source, language=None):
    """Translate a registered UI key. Unknown strings remain unchanged."""
    language = language or language_state.language
    choices = LABELS.get(source)
    if choices and language in {"kk", "en"}:
        return choices[0 if language == "kk" else 1]
    # Section numbers are presentation only, never content identifiers.
    match = re.fullmatch(r"(\d+\. )(.+)", source) if isinstance(source, str) else None
    if match and match[2] in LABELS and language in {"kk", "en"}:
        return match[1] + tr(match[2], language)
    return source


def _registered(source):
    if not isinstance(source, str):
        return False
    return source in LABELS or bool(re.fullmatch(r"\d+\. .+", source) and source.split(". ", 1)[-1] in LABELS)


def message(source, language=None, **values):
    """Format a registered message after translation."""
    translated = tr(source, language)
    return translated.format(**values) if values else translated


def completion_message(source):
    """Localize the two progress messages returned by the local database."""
    for pattern, template in (
        (r"Для завершения темы нужно освоить не менее 70% уникальных заданий\. Текущий результат: (\d+)%\.",
         "Для завершения темы нужно освоить не менее 70% уникальных заданий. Текущий результат: {percent}%."),
        (r"Для завершения темы нужно не менее 70% правильных ответов\. Текущий результат: (\d+)%\.",
         "Для завершения темы нужно не менее 70% правильных ответов. Текущий результат: {percent}%."),
    ):
        match = re.fullmatch(pattern, source)
        if match:
            return message(template, percent=match[1])
    return tr(source)


def solver_text(source):
    """Translate solver messages whose parameters are mathematical values."""
    patterns = (
        (r"Сократим общий множитель (.+)\.", "Сократим общий множитель {factor}.", ("factor",)),
        (r"Поменяем местами строки (\d+) и (\d+)\.", "Поменяем местами строки {first} и {second}.", ("first", "second")),
        (r"Разделим строку (\d+) на ведущий элемент (.+)\.", "Разделим строку {row} на ведущий элемент {pivot}.", ("row", "pivot")),
        (r"Обнулим коэффициент в строке (\d+) с помощью строки (\d+)\.", "Обнулим коэффициент в строке {row} с помощью строки {pivot}.", ("row", "pivot")),
    )
    if isinstance(source,str):
        for pattern, template, names in patterns:
            match = re.fullmatch(pattern,source)
            if match:
                return message(template,**dict(zip(names,match.groups())))
    return tr(source)


@lru_cache(maxsize=256)
def _lesson_titles(subject, topic):
    from core.lesson_ids import stable_id
    try:
        path = Path(__file__).resolve().parents[1] / "data" / "lessons" / stable_id(subject) / (stable_id(topic) + ".json")
        data = json.loads(path.read_text(encoding="utf-8"))
        return {code: variant.get("title") for code, variant in (data.get("translations") or {}).items()
                if isinstance(variant, dict)}
    except (OSError, ValueError):
        return {}


def topic_title(subject, topic, language=None):
    language = language or language_state.language
    if language == "ru":
        return topic
    return _lesson_titles(subject, topic).get(language) or tr(topic, language)


def ui_locale(language=None):
    return QLocale({"ru": "ru_RU", "kk": "kk_KZ", "en": "en_US"}.get(language or language_state.language, "ru_RU"))


def format_datetime(value, fallback="—", *, date_only=False):
    """Format a stored timestamp for display without changing the stored value."""
    from core.date_format import _parse_local
    parsed, is_date = _parse_local(value)
    if not parsed:
        return tr(fallback)
    locale = ui_locale()
    from PySide6.QtCore import QTime
    result = locale.toString(QDate(parsed.year, parsed.month, parsed.day), QLocale.FormatType.LongFormat)
    time = locale.toString(QTime(parsed.hour, parsed.minute), QLocale.FormatType.ShortFormat)
    return result if date_only or is_date else f"{result}, {time}"


def format_date(value, fallback="—"):
    return format_datetime(value, fallback, date_only=True)


def plural_count(count, forms, language=None):
    """Format count with Russian, Kazakh or English grammatical forms."""
    language = language or language_state.language
    if language == "ru":
        n = abs(int(count))
        index = 0 if n % 10 == 1 and n % 100 != 11 else 1 if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else 2
    else:
        index = 0 if language == "kk" or abs(count) == 1 else 1
    return f"{ui_locale(language).toString(int(count))} {forms[language][index]}"


class _TextBinding(QObject):
    def __init__(self, widget, source, values, setter):
        super().__init__(widget)
        self.widget = widget
        self.source = source
        self.values = values
        self.setter = setter
        language_state.changed.connect(self.update)
        self.update(language_state.language)

    def update(self, language):
        values = {key: value() if callable(value) else value for key, value in self.values.items()}
        getattr(self.widget, self.setter)(message(self.source, language, **values))


def bind_message(widget, source, *, setter="setText", **values):
    """Bind a formatted UI message to a widget for its lifetime."""
    if not isinstance(widget, QObject):
        getattr(widget, setter)(message(source, **values))
        return widget
    existing = getattr(widget, "_lrnmath_text_bindings", {})
    if setter in existing:
        binding = existing[setter]
        binding.source, binding.values = source, values
        binding.update(language_state.language)
        return widget
    binding = _TextBinding(widget, source, values, setter)
    existing[setter] = binding
    widget._lrnmath_text_bindings = existing
    return widget


class _ComboBinding(QObject):
    def __init__(self, combo, labeler):
        super().__init__(combo)
        self.combo, self.labeler = combo, labeler
        language_state.changed.connect(self.update)

    def update(self, *_):
        with QSignalBlocker(self.combo):
            for index in range(self.combo.count()):
                self.combo.setItemText(index, self.labeler(self.combo.itemData(index), index))


def bind_combo(combo, labeler):
    """Translate a known selector while retaining its canonical item data."""
    binding = getattr(combo, "_lrnmath_combo_binding", None)
    if binding is None:
        binding = _ComboBinding(combo, labeler)
        combo._lrnmath_combo_binding = binding
    else:
        binding.labeler = labeler
    binding.update()
    return combo


class _LanguageCallback(QObject):
    def __init__(self, owner, callback):
        super().__init__(owner)
        self.callback = callback
        language_state.changed.connect(self.update)

    @Slot(str)
    def update(self, language):
        self.callback(language)


def on_language_changed(owner, callback):
    """Keep a component callback connected for the lifetime of its widget."""
    binding = _LanguageCallback(owner, callback)
    bindings = getattr(owner, "_lrnmath_language_callbacks", [])
    bindings.append(binding)
    owner._lrnmath_language_callbacks = bindings
    return binding


def bind_instruction(widget, key, **values):
    """Translate built-in instructional text without changing its mathematical markup."""
    from ui.desktop_copy import localized_copy
    original = widget._source
    def update(language):
        widget.set_text(localized_copy(key, original, language, **values))
    update(language_state.language)
    on_language_changed(widget, update)
    return widget


def install_language_support():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app:
        language_state.install_qt_translation()
        app.installEventFilter(language_state)


def retranslate_widgets(root, language):
    """Translate only known static labels; leave user and lesson text intact."""
    for widget in [root, *root.findChildren(QWidget)]:
        if widget.isWindow():
            source = widget.property("_lrnmath_title_source")
            if source is None and widget.windowTitle() in LABELS:
                source = widget.windowTitle()
                widget.setProperty("_lrnmath_title_source", source)
            if source in LABELS:
                widget.setWindowTitle(tr(source, language))
        for getter, setter, prop in (
            ("toolTip", "setToolTip", "_lrnmath_tooltip_source"),
            ("accessibleName", "setAccessibleName", "_lrnmath_accessible_source"),
        ):
            source = widget.property(prop)
            if source is None:
                candidate = getattr(widget, getter)()
                if candidate in LABELS:
                    source = candidate
                    widget.setProperty(prop, source)
            if source in LABELS:
                getattr(widget, setter)(tr(source, language))
        if isinstance(widget, QLineEdit):
            source = widget.property("_lrnmath_placeholder_source")
            if source is None and widget.placeholderText() in LABELS:
                source = widget.placeholderText()
                widget.setProperty("_lrnmath_placeholder_source", source)
            if source in LABELS:
                widget.setPlaceholderText(tr(source, language))
        if isinstance(widget, (QLabel, QAbstractButton)):
            source = widget.property("_lrnmath_i18n_source")
            if source is None and _registered(widget.text()):
                source = widget.text()
                widget.setProperty("_lrnmath_i18n_source", source)
            if _registered(source):
                old = widget.property("_lrnmath_i18n_display") or source
                if widget.text() in {source, old}:
                    value = tr(source, language)
                    widget.setText(value)
                    widget.setProperty("_lrnmath_i18n_display", value)
        if isinstance(widget, QTabWidget):
            for index in range(widget.count()):
                page = widget.widget(index)
                source = page.property("_lrnmath_tab_source")
                if source is None and widget.tabText(index) in LABELS:
                    source = widget.tabText(index)
                    page.setProperty("_lrnmath_tab_source", source)
                if source in LABELS:
                    widget.setTabText(index, tr(source, language))
