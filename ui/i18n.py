"""Small, reversible translations for Desktop interface chrome.

Learning content is translated by its stable content ID in the catalog; this
module only changes interface labels and never changes IDs or answer values.
"""

from PySide6.QtWidgets import QAbstractButton, QLabel, QTabWidget, QWidget


LABELS = {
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
    "Сворачивать в системный трей при закрытии": ("Жабылғанда жүйелік трейге жинау", "Minimize to system tray on close"),
    "Показывать фоновые уведомления Windows": ("Windows фондық хабарламаларын көрсету", "Show Windows background notifications"),
    "Запускать LrnMath при входе в Windows": ("Windows кіргенде LrnMath іске қосу", "Start LrnMath with Windows"),
}


def tr(source, language):
    choices = LABELS.get(source)
    return choices[0 if language == "kk" else 1] if choices and language in {"kk", "en"} else source


def retranslate_widgets(root, language):
    """Translate only known static labels; leave user and lesson text intact."""
    for widget in [root, *root.findChildren(QWidget)]:
        if isinstance(widget, (QLabel, QAbstractButton)):
            source = widget.property("_lrnmath_i18n_source")
            if source is None and widget.text() in LABELS:
                source = widget.text()
                widget.setProperty("_lrnmath_i18n_source", source)
            if source in LABELS:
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
