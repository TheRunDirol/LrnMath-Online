"""Offline formula catalogue built from the translated course lessons."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget, QApplication)

from ui.formula_widget import FormulaWidget
from ui.i18n import language_state, on_language_changed, topic_title, tr


class FormulaReference(QWidget):
    def __init__(self, db, subjects, lesson_loader, parent=None):
        super().__init__(parent)
        self.db, self.subjects, self.loader = db, subjects, lesson_loader
        self.favorites = set(db.get_json_setting("formula_favorites", []) or [])
        self.visible_count = 15
        layout = QVBoxLayout(self)
        title = QLabel("LrnMath Formula")
        title.setObjectName("Title")
        layout.addWidget(title)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Поиск формулы, темы или обозначения…"))
        layout.addWidget(self.search)
        filters = QHBoxLayout()
        self.favorite_filter = QPushButton(tr("Избранное"))
        self.favorite_filter.setCheckable(True)
        self.favorite_filter.toggled.connect(self._reset_and_refresh)
        filters.addWidget(self.favorite_filter)
        self.subject = QComboBox()
        self.subject.addItem(tr("Все дисциплины"), "")
        for item in subjects:
            self.subject.addItem(tr(item["name"]), item["name"])
        self.topic = QComboBox()
        filters.addWidget(self.subject)
        filters.addWidget(self.topic)
        layout.addLayout(filters)
        self.list = QVBoxLayout()
        layout.addLayout(self.list)
        layout.addStretch()
        self.search.textChanged.connect(self._reset_and_refresh)
        self.subject.currentIndexChanged.connect(self._topics)
        self.topic.currentIndexChanged.connect(self._reset_and_refresh)
        on_language_changed(self, lambda _: self._translate())
        self._topics()

    def _translate(self):
        self.favorite_filter.setText(tr("Избранное"))
        self.search.setPlaceholderText(tr("Поиск формулы, темы или обозначения…"))
        self.subject.setItemText(0, tr("Все дисциплины"))
        for index, item in enumerate(self.subjects, 1):
            self.subject.setItemText(index, tr(item["name"]))
        self._topics()

    def _topics(self):
        self.visible_count = 15
        selected = self.topic.currentData()
        self.topic.blockSignals(True)
        self.topic.clear()
        self.topic.addItem(tr("Все темы"), "")
        for item in self.subjects:
            if self.subject.currentData() and item["name"] != self.subject.currentData():
                continue
            for topic in item["topics"]:
                self.topic.addItem(topic_title(item["name"], topic), (item["name"], topic))
        match = self.topic.findData(selected)
        if match >= 0: self.topic.setCurrentIndex(match)
        self.topic.blockSignals(False)
        self.refresh()

    def _reset_and_refresh(self):
        self.visible_count = 15
        self.refresh()

    def _show_more(self):
        self.visible_count += 15
        self.refresh()

    def refresh(self):
        while self.list.count():
            item = self.list.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        query = self.search.text().strip().casefold()
        selected = self.topic.currentData()
        language = language_state.language
        count = 0
        more = False
        for subject in self.subjects:
            name = subject["name"]
            if self.subject.currentData() and name != self.subject.currentData():
                continue
            for topic in subject["topics"]:
                if selected and (name, topic) != selected:
                    continue
                lesson = self.loader.load(name, topic, language) or {}
                for index, formula in enumerate(lesson.get("formulas", [])):
                    key = f"{name}:{topic}:{formula.get('id') or index}"
                    if self.favorite_filter.isChecked() and key not in self.favorites:
                        continue
                    latex = str(formula.get("latex") or "")
                    description = str(formula.get("description") or "")
                    variables = formula.get("variables") or []
                    searchable = " ".join((name, tr(name), topic, topic_title(name, topic),
                                           description, latex, str(formula.get("plain_text") or ""),
                                           *(str(value.get("symbol", "")) + " " + str(value.get("meaning", ""))
                                             for value in variables))).casefold()
                    if query and query not in searchable:
                        continue
                    if count >= self.visible_count:
                        more = True
                        continue
                    card = QFrame()
                    card.setObjectName("Card")
                    body = QVBoxLayout(card)
                    heading = QLabel(f"{topic_title(name, topic)} · {description}")
                    heading.setWordWrap(True)
                    body.addWidget(heading)
                    body.addWidget(FormulaWidget(latex, str(formula.get("plain_text") or latex)))
                    for variable in variables:
                        note = QLabel(f"{variable.get('symbol', '')} — {variable.get('meaning', '')}")
                        note.setWordWrap(True)
                        body.addWidget(note)
                    for condition in formula.get("conditions") or []:
                        note = QLabel(str(condition))
                        note.setWordWrap(True)
                        body.addWidget(note)
                    examples = lesson.get("examples") or []
                    if len(lesson.get("formulas") or []) == 1 and examples and isinstance(examples[0], dict):
                        example = examples[0]
                        caption = QLabel(tr("Пример использования"))
                        caption.setObjectName("KpiCaption")
                        body.addWidget(caption)
                        for line in [example.get("problem"), *(example.get("solution_steps") or [])]:
                            if line:
                                note = QLabel(str(line))
                                note.setWordWrap(True)
                                body.addWidget(note)
                    actions = QHBoxLayout()
                    copy = QPushButton(tr("Копировать LaTeX"))
                    copy.clicked.connect(lambda _=False, value=latex: QApplication.clipboard().setText(value))
                    favorite = QPushButton()
                    favorite.setText(tr("Убрать из избранного") if key in self.favorites else tr("В избранное"))
                    favorite.clicked.connect(lambda _=False, value=key, button=favorite: self._favorite(value, button))
                    actions.addWidget(copy)
                    actions.addWidget(favorite)
                    body.addLayout(actions)
                    self.list.addWidget(card)
                    count += 1
        if not count:
            self.list.addWidget(QLabel(tr("Формулы не найдены.")))
        elif more:
            button = QPushButton(tr("Показать ещё"))
            button.clicked.connect(self._show_more)
            self.list.addWidget(button)

    def _favorite(self, key, button):
        if key in self.favorites: self.favorites.remove(key)
        else: self.favorites.add(key)
        self.db.set_json_setting("formula_favorites", sorted(self.favorites))
        button.setText(tr("Убрать из избранного") if key in self.favorites else tr("В избранное"))
        if self.favorite_filter.isChecked():
            self.refresh()
