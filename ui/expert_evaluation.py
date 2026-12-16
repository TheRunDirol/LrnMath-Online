"""PySide6 front end for transparent expert assessment and learning advice."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr
from ui.i18n import bind_combo, message, on_language_changed, topic_title

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QDoubleValidator
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSizePolicy, QTabWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,
)

from core.expert_system import (
    ALTERNATIVES, CRITERIA, apply_expert_rules, calculate_weighted_ranking,
    learning_analytics, timestamp_label,
)


class ExpertEvaluationWidget(QWidget):
    def __init__(self, db, subjects, parent=None):
        super().__init__(parent)
        self.db = db
        self.subjects = subjects
        self._last_result = None
        on_language_changed(self, self._refresh_language_result)
        self.experts = []
        self.criteria = self._load_criteria()
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 12); root.setSpacing(12)
        title = QLabel("Экспертная оценка и рекомендации"); title.setObjectName("Title"); root.addWidget(title)
        intro = QLabel("Сравните три учебных шага по взвешенной оценке трёх экспертов. Рекомендации ЕСЛИ–ТО анализируют сохранённую успеваемость и историю занятий выбранной темы.")
        intro.setObjectName("Muted"); intro.setWordWrap(True); root.addWidget(intro)

        context_frame, context = self._card("Учебная ситуация")
        context_row = QHBoxLayout(); context.addLayout(context_row)
        context_row.addWidget(QLabel("Дисциплина"))
        self.subject = QComboBox()
        for item in subjects:self.subject.addItem(item["name"],item["name"])
        bind_combo(self.subject,lambda name,_:_ui_tr(name))
        context_row.addWidget(self.subject, 2)
        context_row.addWidget(QLabel("Тема"))
        self.topic = QComboBox(); context_row.addWidget(self.topic, 3)
        problem = QLabel("Проблема принятия решения: выбрать следующий учебный шаг по теме. Альтернативы: изучить следующую тему, повторить текущую тему или выполнить дополнительные упражнения.")
        problem.setObjectName("Muted"); problem.setWordWrap(True); context.addWidget(problem)
        self.subject.currentIndexChanged.connect(lambda _:self._populate_topics(self.subject.currentData()))
        if subjects: self._populate_topics(self.subject.currentData())
        root.addWidget(context_frame)

        criteria_frame, criteria_card = self._card("Критерии и веса")
        method = QLabel("Метод: взвешенная балльная оценка. Каждый эксперт ставит 0–10 для каждой альтернативы по каждому критерию. Итог = 10 × Σ(вес критерия × средняя оценка экспертов); диапазон результата — 0–100.")
        method.setObjectName("Muted"); method.setWordWrap(True); criteria_card.addWidget(method)
        self.criteria_table = QTableWidget(len(self.criteria), 3); self.criteria_table.setHorizontalHeaderLabels(["Критерий", "Вес", "Смысл критерия"])
        self.criteria_table.verticalHeader().setVisible(False); self.criteria_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.criteria_table.setMinimumHeight(174); self.criteria_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.weight_inputs = []
        for row, criterion in enumerate(self.criteria):
            self.criteria_table.setItem(row, 0, QTableWidgetItem(criterion["label"]))
            weight = QDoubleSpinBox(); weight.setRange(0, 1); weight.setDecimals(2); weight.setSingleStep(.05); weight.setValue(float(criterion["weight"])); weight.setAlignment(Qt.AlignmentFlag.AlignCenter)
            weight.valueChanged.connect(self._update_weight_total); self.weight_inputs.append(weight); self.criteria_table.setCellWidget(row, 1, weight)
            desc = QTableWidgetItem(criterion.get("description", "")); self.criteria_table.setItem(row, 2, desc)
        self.criteria_table.setColumnWidth(0, 190); self.criteria_table.setColumnWidth(1, 85); self.criteria_table.horizontalHeader().setStretchLastSection(True)
        criteria_card.addWidget(self.criteria_table)
        weight_line = QHBoxLayout(); weight_line.addStretch(1); weight_line.addWidget(QLabel("Сумма весов:")); self.weight_total = QLabel(); self.weight_total.setStyleSheet("font-weight:800"); weight_line.addWidget(self.weight_total); criteria_card.addLayout(weight_line); self._update_weight_total()
        root.addWidget(criteria_frame)

        expert_frame, expert_card = self._card("Оценки экспертов")
        expert_card.addWidget(QLabel("Заполните баллы от 0 до 10. Расчёт доступен после заполнения всех оценок трёх экспертов."))
        self.expert_tabs = QTabWidget(); self.expert_tabs.setDocumentMode(True); self.expert_tabs.setMinimumHeight(260)
        for index in range(3):
            page = QWidget(); box = QVBoxLayout(page); box.setContentsMargins(8, 8, 8, 8)
            name_line = QHBoxLayout(); name_line.addWidget(QLabel("Имя эксперта")); name = QLineEdit(message("Эксперт {index}",index=index+1)); name.setProperty("defaultExpertIndex",index+1); name.textEdited.connect(lambda _text,edit=name:edit.setProperty("defaultExpertIndex",None)); name.setMaximumWidth(260); name_line.addWidget(name); name_line.addStretch(1); box.addLayout(name_line)
            table = QTableWidget(len(ALTERNATIVES), len(self.criteria)); table.setVerticalHeaderLabels([a["label"] for a in ALTERNATIVES]); table.setHorizontalHeaderLabels([c["label"] for c in self.criteria])
            table.verticalHeader().setMinimumWidth(176)
            table.horizontalHeader().setMinimumSectionSize(90)
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            table.setMinimumHeight(165)
            entries = {}
            for r, alternative in enumerate(ALTERNATIVES):
                for c, criterion in enumerate(self.criteria):
                    edit = QLineEdit(); edit.setPlaceholderText("0–10"); edit.setAlignment(Qt.AlignmentFlag.AlignCenter); edit.setValidator(QDoubleValidator(0, 10, 2, edit))
                    table.setCellWidget(r, c, edit); entries[(alternative["alternative_id"], criterion["criterion_id"])] = edit
            box.addWidget(table); self.experts.append({"name": name, "table": table, "entries": entries})
            self.expert_tabs.addTab(page, message("Эксперт {index}",index=index+1))
        expert_card.addWidget(self.expert_tabs); root.addWidget(expert_frame)

        actions = QHBoxLayout(); self.calculate_button = QPushButton("Рассчитать"); self.calculate_button.setObjectName("Accent"); self.calculate_button.clicked.connect(self.calculate); actions.addWidget(self.calculate_button); actions.addStretch(1)
        self.status = QLabel("Оценки ещё не рассчитаны."); self.status.setObjectName("Muted"); actions.addWidget(self.status); root.addLayout(actions)

        result_frame, result_card = self._card("Итоговые результаты и рейтинг")
        self.result_table = QTableWidget(0, 7); self.result_table.setHorizontalHeaderLabels(["Место", "Альтернатива", "Успеваемость", "Сложность", "Время", "Прогресс", "Итог / 100"])
        self.result_table.verticalHeader().setVisible(False); self.result_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.result_table.setMinimumHeight(145)
        self.result_table.setColumnWidth(0, 58); self.result_table.setColumnWidth(1, 205)
        for col in range(2, 7): self.result_table.setColumnWidth(col, 110)
        result_card.addWidget(self.result_table)
        self.preferred = QLabel("Предпочтительный вариант появится после расчёта."); self.preferred.setWordWrap(True); self.preferred.setStyleSheet("font-size:15px;font-weight:800;color:#00dce9"); result_card.addWidget(self.preferred)
        self.conclusion = QLabel(""); self.conclusion.setObjectName("Muted"); self.conclusion.setWordWrap(True); result_card.addWidget(self.conclusion)
        root.addWidget(result_frame)

        recommendation_frame, recommendation_card = self._card("Экспертные рекомендации · правила ЕСЛИ–ТО")
        self.analytics_summary = QLabel("Будут использованы реальные ответы и завершённые занятия по выбранной теме."); self.analytics_summary.setObjectName("Muted"); self.analytics_summary.setWordWrap(True); recommendation_card.addWidget(self.analytics_summary)
        self.recommendation_grid = QVBoxLayout(); self.recommendation_grid.setSpacing(6); recommendation_card.addLayout(self.recommendation_grid)
        root.addWidget(recommendation_frame)

        history_frame, history_card = self._card("История предыдущих оценок")
        self.history_table = QTableWidget(0, 4); self.history_table.setHorizontalHeaderLabels(["Дата", "Дисциплина", "Тема", "Предпочтительный вариант"])
        self.history_table.verticalHeader().setVisible(False); self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows); self.history_table.setMinimumHeight(150); self.history_table.setColumnWidth(0, 135); self.history_table.setColumnWidth(1, 220); self.history_table.horizontalHeader().setStretchLastSection(True)
        self.history_table.cellDoubleClicked.connect(self._load_history_row); history_card.addWidget(self.history_table)
        hint = QLabel("Дважды щёлкните запись, чтобы восстановить оценки экспертов, веса, рейтинг и объяснение рекомендаций."); hint.setObjectName("Muted"); history_card.addWidget(hint); root.addWidget(history_frame)
        root.addStretch(1); self._refresh_history(); self._translate_tables()

    @staticmethod
    def _card(title):
        frame = QFrame(); frame.setObjectName("Card"); layout = QVBoxLayout(frame); layout.setContentsMargins(15, 13, 15, 13); layout.setSpacing(9)
        label = QLabel(title); label.setStyleSheet("font-size:16px;font-weight:750"); layout.addWidget(label)
        return frame, layout

    def _load_criteria(self):
        saved = self.db.expert_criteria()
        return saved if len(saved) == len(CRITERIA) else [dict(item) for item in CRITERIA]

    def _populate_topics(self, subject):
        self.topic.clear()
        item = next((row for row in self.subjects if row["name"] == subject), None)
        if item:
            for topic in item.get("topics",[]):self.topic.addItem(topic,topic)
        bind_combo(self.topic,lambda topic,_:topic_title(self.subject.currentData(),topic))

    def _current_criteria(self):
        return [{**criterion, "weight": self.weight_inputs[index].value()} for index, criterion in enumerate(self.criteria)]

    def _update_weight_total(self, *_):
        total = sum(widget.value() for widget in self.weight_inputs)
        self.weight_total.setText(f"{total:.2f}")
        self.weight_total.setStyleSheet("font-weight:800;color:#39df93" if abs(total - 1) <= .001 else "font-weight:800;color:#ff7066")

    def _read_expert_scores(self):
        experts = []; ratings = []
        for index, expert in enumerate(self.experts, 1):
            name = expert["name"].text().strip() or f"Эксперт {index}"
            scores = {}
            for alternative in ALTERNATIVES:
                alternative_id = alternative["alternative_id"]; scores[alternative_id] = {}
                for criterion in self.criteria:
                    criterion_id = criterion["criterion_id"]; edit = expert["entries"][(alternative_id, criterion_id)]
                    raw = edit.text().strip().replace(",", ".")
                    if not raw: raise ValueError(f"Заполните оценку эксперта «{name}»: {alternative['label']} · {criterion['label']}.")
                    value = float(raw)
                    if not 0 <= value <= 10: raise ValueError("Оценка должна находиться в диапазоне от 0 до 10.")
                    scores[alternative_id][criterion_id] = value
                    ratings.append({"expert_no": index, "expert_name": name, "alternative_id": alternative_id, "criterion_id": criterion_id, "score": value})
            experts.append({"name": name, "scores": scores})
        return experts, ratings

    def calculate(self):
        try:
            criteria = self._current_criteria()
            if abs(sum(row["weight"] for row in criteria) - 1) > .001:
                raise ValueError("Сумма весов должна быть равна 1.00. Исправьте веса критериев.")
            expert_scores, ratings = self._read_expert_scores()
            ranking = calculate_weighted_ranking(criteria, expert_scores)
            analytics = learning_analytics(self.db, self.subject.currentData(), self.topic.currentData())
            decision = apply_expert_rules(analytics, ranking)
            self.db.save_expert_evaluation(self.subject.currentData(), self.topic.currentData(), criteria, analytics,
                                           ratings, ranking, decision)
            self._render_result(criteria, ranking, analytics, decision)
            _bind_ui_message(self.status, "Расчёт выполнен и сохранён в SQLite.", setter='setText')
            self._refresh_history()
        except (ValueError, TypeError) as exc:
            QMessageBox.warning(self, _ui_tr("Не удалось рассчитать оценку"), _ui_tr(str(exc)))
        except Exception as exc:
            QMessageBox.critical(self, _ui_tr("Ошибка экспертной оценки"), _ui_tr("Не удалось сохранить результат. Попробуйте ещё раз."))

    def _render_result(self, criteria, ranking, analytics, decision):
        self._last_result = (criteria, ranking, analytics, decision)
        criterion_order = [item["criterion_id"] for item in criteria]
        self.result_table.setRowCount(len(ranking))
        for row, result in enumerate(ranking):
            values = [str(result["rank"]), _ui_tr(result["label"])]
            values.extend(f"{result['criterion_scores'].get(key, 0):.2f}" for key in criterion_order)
            values.append(f"{result['score']:.2f}")
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value); cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter if col != 1 else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                if row == 0: cell.setForeground(QColor("#00dce9"))
                self.result_table.setItem(row, col, cell)
        self.preferred.setText(message("Предпочтительный вариант: {option}",option=_ui_tr(decision['preferred_alternative'])))
        rules = decision.get("fired_rules", [])
        if rules:
            self.conclusion.setText(message("Основной вариант выбран по правилу «{rule}»; экспертный рейтинг при этом сохранён отдельно.",rule=_ui_tr(rules[0]["title"])))
        elif ranking:
            self.conclusion.setText(message("Правила не сработали; выбран первый вариант экспертного рейтинга ({score} балла из 100).",score=f"{ranking[0]['score']:.2f}"))
        else:
            self.conclusion.setText(_ui_tr("Нет экспертного рейтинга."))
        rate = analytics.get("success_rate"); time_value = analytics.get("average_seconds_per_question")
        rate_text = f"{rate:.1f}%" if rate is not None else _ui_tr("нет данных")
        time_text = message("{seconds} с/вопрос",seconds=f"{time_value:.0f}") if time_value is not None else _ui_tr("нет завершённых замеров")
        self.analytics_summary.setText(
            message("Тема: {topic} · верных ответов: {correct}/{attempts} · успеваемость: {rate} · ошибок: {errors} · время: {time} · завершённых занятий: {sessions} · динамика: {trend}.",
                    topic=topic_title(self.subject.currentData(),analytics['topic']),correct=analytics['correct'],attempts=analytics['attempts'],
                    rate=rate_text,errors=analytics['errors'],time=time_text,sessions=analytics['completed_sessions'],trend=_ui_tr(analytics['progress_trend']))
        )
        self._clear_layout(self.recommendation_grid)
        rules = decision.get("fired_rules", [])
        if not rules:
            label = QLabel("Сработавших правил нет: имеющиеся данные не достигли порогов. Основной выбор сделан по рейтингу экспертов.")
            label.setObjectName("Muted"); label.setWordWrap(True); self.recommendation_grid.addWidget(label)
        for rule in rules:
            reason = self._rule_reason(rule, analytics)
            label = QLabel(message("ЕСЛИ {title} → ТО {reason}",title=_ui_tr(rule['title']),reason=reason)); label.setWordWrap(True); label.setObjectName("Inset"); label.setMargin(9); self.recommendation_grid.addWidget(label)

    @staticmethod
    def _rule_reason(rule, analytics):
        kind = rule.get("rule_id")
        if kind in {"low_success", "high_success"}:
            source = ("Правильных ответов: {rate}%. Сначала повторите теорию и примеры темы." if kind == "low_success"
                      else "Правильных ответов: {rate}%. Можно закрепить результат заданиями повышенной сложности.")
            return message(source,rate=f"{analytics['success_rate']:.1f}")
        if kind == "long_time":
            return message("Среднее время — {seconds} с на вопрос (порог правила: 120 с). Рекомендуется дополнительная практика.",seconds=f"{analytics['average_seconds_per_question']:.0f}")
        if kind == "many_errors":
            return message("В истории темы {count} неправильных ответов. Повторите формулы и разбор ошибок.",count=analytics['errors'])
        if kind == "growing_progress":
            return _ui_tr("Процент правильных ответов последовательно увеличивался в трёх последних завершённых занятиях.")
        return _ui_tr(rule.get("reason", ""))

    def _refresh_language_result(self, _language):
        self._translate_tables()
        if self._last_result:
            self._render_result(*self._last_result)
        self._refresh_history()

    def _translate_tables(self):
        self.criteria_table.setHorizontalHeaderLabels([_ui_tr(x) for x in ("Критерий","Вес","Смысл критерия")])
        for row,criterion in enumerate(self.criteria):
            self.criteria_table.item(row,0).setText(_ui_tr(criterion["label"]))
            self.criteria_table.item(row,2).setText(_ui_tr(criterion.get("description","")))
        for index,expert in enumerate(self.experts):
            self.expert_tabs.setTabText(index,message("Эксперт {index}",index=index+1))
            name=expert["name"]; default_index=name.property("defaultExpertIndex")
            if default_index:
                name.setText(message("Эксперт {index}",index=default_index))
            expert["table"].setVerticalHeaderLabels([_ui_tr(a["label"]) for a in ALTERNATIVES])
            expert["table"].setHorizontalHeaderLabels([_ui_tr(c["label"]) for c in self.criteria])
        self.result_table.setHorizontalHeaderLabels([_ui_tr(x) for x in ("Место","Альтернатива","Успеваемость","Сложность","Время","Прогресс","Итог / 100")])
        self.history_table.setHorizontalHeaderLabels([_ui_tr(x) for x in ("Дата","Дисциплина","Тема","Предпочтительный вариант")])

    @staticmethod
    def _clear_layout(layout):
        while layout.count():
            item = layout.takeAt(0); widget = item.widget()
            if widget: widget.deleteLater()

    def _refresh_history(self):
        rows = self.db.expert_evaluation_history(100); self.history_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            preferred = row.get("recommendations", {}).get("preferred_alternative", "—")
            values = [timestamp_label(row.get("created_at")), _ui_tr(row.get("subject", "")), topic_title(row.get("subject", ""),row.get("topic", "")), _ui_tr(preferred)]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(str(value)); cell.setData(Qt.ItemDataRole.UserRole, row["id"]); self.history_table.setItem(index, col, cell)

    def _load_history_row(self, row_index, _column):
        item = self.history_table.item(row_index, 0)
        if not item: return
        evaluation_id = item.data(Qt.ItemDataRole.UserRole)
        record = next((row for row in self.db.expert_evaluation_history(100) if row["id"] == evaluation_id), None)
        if not record: return
        self.subject.setCurrentIndex(max(0,self.subject.findData(record["subject"])))
        self.topic.setCurrentIndex(max(0,self.topic.findData(record["topic"])))
        saved_criteria = {row["criterion_id"]: row for row in record.get("criteria_snapshot", [])}
        for index, criterion in enumerate(self.criteria):
            if criterion["criterion_id"] in saved_criteria:
                self.weight_inputs[index].setValue(float(saved_criteria[criterion["criterion_id"]]["weight"]))
        self._update_weight_total()
        ratings = {(row["expert_no"], row["alternative_id"], row["criterion_id"]): row for row in record.get("ratings", [])}
        for expert_no, expert in enumerate(self.experts, 1):
            names = [row["expert_name"] for row in record.get("ratings", []) if row["expert_no"] == expert_no]
            if names:
                expert["name"].setProperty("defaultExpertIndex",None)
                expert["name"].setText(names[0])
            for (alternative_id, criterion_id), edit in expert["entries"].items():
                rating = ratings.get((expert_no, alternative_id, criterion_id))
                edit.setText(str(rating["score"]) if rating else "")
        criteria = record.get("criteria_snapshot", self.criteria)
        self._render_result(criteria, record.get("ranking", []), record.get("analytics", {}), record.get("recommendations", {}))
        _bind_ui_message(self.status,"Загружена оценка от {date}; запись в истории сохранена.",date=lambda:timestamp_label(record.get('created_at')))
