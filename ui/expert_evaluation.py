"""PySide6 front end for transparent expert assessment and learning advice."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QDoubleValidator
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSizePolicy, QTabWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from core.expert_system import (
    ALTERNATIVES, CRITERIA, apply_expert_rules, calculate_weighted_ranking,
    learning_analytics, timestamp_label,
)
from core.user_messages import user_error_message


class ExpertEvaluationWidget(QWidget):
    def __init__(self, db, subjects, parent=None):
        super().__init__(parent)
        self.db = db
        self.subjects = subjects
        self.experts = []
        self.criteria = self._load_criteria()
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 12); root.setSpacing(12)
        title = QLabel("Экспертная оценка и рекомендации"); title.setObjectName("Title"); root.addWidget(title)
        intro = QLabel("Сравните три учебных шага по взвешенной оценке трёх экспертов. Рекомендации ЕСЛИ–ТО анализируют сохранённую успеваемость и историю занятий выбранной темы.")
        intro.setObjectName("Muted"); intro.setWordWrap(True); root.addWidget(intro)

        context_frame, context = self._card("Учебная ситуация")
        context_row = QHBoxLayout(); context.addLayout(context_row)
        context_row.addWidget(QLabel("Дисциплина"))
        self.subject = QComboBox(); self.subject.addItems([item["name"] for item in subjects]); context_row.addWidget(self.subject, 2)
        context_row.addWidget(QLabel("Тема"))
        self.topic = QComboBox(); context_row.addWidget(self.topic, 3)
        problem = QLabel("Проблема принятия решения: выбрать следующий учебный шаг по теме. Альтернативы: изучить следующую тему, повторить текущую тему или выполнить дополнительные упражнения.")
        problem.setObjectName("Muted"); problem.setWordWrap(True); context.addWidget(problem)
        self.subject.currentTextChanged.connect(self._populate_topics)
        if subjects: self._populate_topics(self.subject.currentText())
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
            name_line = QHBoxLayout(); name_line.addWidget(QLabel("Имя эксперта")); name = QLineEdit(f"Эксперт {index + 1}"); name.setMaximumWidth(260); name_line.addWidget(name); name_line.addStretch(1); box.addLayout(name_line)
            table = QTableWidget(len(ALTERNATIVES), len(self.criteria)); table.setVerticalHeaderLabels([a["label"] for a in ALTERNATIVES]); table.setHorizontalHeaderLabels([c["label"] for c in self.criteria]); table.verticalHeader().setMinimumWidth(176); table.horizontalHeader().setStretchLastSection(True)
            table.setMinimumHeight(165)
            entries = {}
            for r, alternative in enumerate(ALTERNATIVES):
                for c, criterion in enumerate(self.criteria):
                    edit = QLineEdit(); edit.setPlaceholderText("0–10"); edit.setAlignment(Qt.AlignmentFlag.AlignCenter); edit.setValidator(QDoubleValidator(0, 10, 2, edit)); edit.setMaximumWidth(100)
                    table.setCellWidget(r, c, edit); entries[(alternative["alternative_id"], criterion["criterion_id"])] = edit
            box.addWidget(table); self.experts.append({"name": name, "table": table, "entries": entries})
            self.expert_tabs.addTab(page, f"Эксперт {index + 1}")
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
        root.addStretch(1); self._refresh_history()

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
        if item: self.topic.addItems(item.get("topics", []))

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
            analytics = learning_analytics(self.db, self.subject.currentText(), self.topic.currentText())
            decision = apply_expert_rules(analytics, ranking)
            self.db.save_expert_evaluation(self.subject.currentText(), self.topic.currentText(), criteria, analytics,
                                           ratings, ranking, decision)
            self._render_result(criteria, ranking, analytics, decision)
            self.status.setText("Расчёт выполнен и сохранён.")
            self._refresh_history()
        except (ValueError, TypeError) as exc:
            QMessageBox.warning(self, "Не удалось рассчитать оценку", user_error_message(exc,"Проверьте введённые данные и попробуйте ещё раз."))
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка экспертной оценки", f"Не удалось сохранить результат. {user_error_message(exc,'Проверьте доступность базы и повторите попытку.')}")

    def _render_result(self, criteria, ranking, analytics, decision):
        criterion_order = [item["criterion_id"] for item in criteria]
        self.result_table.setRowCount(len(ranking))
        for row, result in enumerate(ranking):
            values = [str(result["rank"]), result["label"]]
            values.extend(f"{result['criterion_scores'].get(key, 0):.2f}" for key in criterion_order)
            values.append(f"{result['score']:.2f}")
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value); cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter if col != 1 else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                if row == 0: cell.setForeground(QColor("#00dce9"))
                self.result_table.setItem(row, col, cell)
        self.preferred.setText(f"Предпочтительный вариант: {decision['preferred_alternative']}")
        self.conclusion.setText(decision.get("conclusion_reason", ""))
        rate = analytics.get("success_rate"); time_value = analytics.get("average_seconds_per_question")
        rate_text = f"{rate:.1f}%" if rate is not None else "нет данных"
        time_text = f"{time_value:.0f} с/вопрос" if time_value is not None else "нет завершённых замеров"
        self.analytics_summary.setText(
            f"Тема: {analytics['topic']} · {analytics['correct']}/{analytics['attempts']} зарегистрированных правильных ответов · "
            f"успеваемость: {rate_text} · ошибок: {analytics['errors']} · время: {time_text} · "
            f"завершённых занятий: {analytics['completed_sessions']} · динамика: {analytics['progress_trend']}."
        )
        self._clear_layout(self.recommendation_grid)
        rules = decision.get("fired_rules", [])
        if not rules:
            label = QLabel("Сработавших правил нет: имеющиеся данные не достигли порогов. Основной выбор сделан по рейтингу экспертов.")
            label.setObjectName("Muted"); label.setWordWrap(True); self.recommendation_grid.addWidget(label)
        for rule in rules:
            label = QLabel(f"ЕСЛИ {rule['title']} → ТО {rule['reason']}"); label.setWordWrap(True); label.setObjectName("Inset"); label.setMargin(9); self.recommendation_grid.addWidget(label)

    @staticmethod
    def _clear_layout(layout):
        while layout.count():
            item = layout.takeAt(0); widget = item.widget()
            if widget: widget.deleteLater()

    def _refresh_history(self):
        rows = self.db.expert_evaluation_history(100); self.history_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            preferred = row.get("recommendations", {}).get("preferred_alternative", "—")
            values = [timestamp_label(row.get("created_at")), row.get("subject", ""), row.get("topic", ""), preferred]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(str(value)); cell.setData(Qt.ItemDataRole.UserRole, row["id"]); self.history_table.setItem(index, col, cell)

    def _load_history_row(self, row_index, _column):
        item = self.history_table.item(row_index, 0)
        if not item: return
        evaluation_id = item.data(Qt.ItemDataRole.UserRole)
        record = next((row for row in self.db.expert_evaluation_history(100) if row["id"] == evaluation_id), None)
        if not record: return
        self.subject.setCurrentText(record["subject"]); self.topic.setCurrentText(record["topic"])
        saved_criteria = {row["criterion_id"]: row for row in record.get("criteria_snapshot", [])}
        for index, criterion in enumerate(self.criteria):
            if criterion["criterion_id"] in saved_criteria:
                self.weight_inputs[index].setValue(float(saved_criteria[criterion["criterion_id"]]["weight"]))
        self._update_weight_total()
        ratings = {(row["expert_no"], row["alternative_id"], row["criterion_id"]): row for row in record.get("ratings", [])}
        for expert_no, expert in enumerate(self.experts, 1):
            names = [row["expert_name"] for row in record.get("ratings", []) if row["expert_no"] == expert_no]
            if names: expert["name"].setText(names[0])
            for (alternative_id, criterion_id), edit in expert["entries"].items():
                rating = ratings.get((expert_no, alternative_id, criterion_id))
                edit.setText(str(rating["score"]) if rating else "")
        criteria = record.get("criteria_snapshot", self.criteria)
        self._render_result(criteria, record.get("ranking", []), record.get("analytics", {}), record.get("recommendations", {}))
        self.status.setText(f"Загружена оценка от {timestamp_label(record.get('created_at'))}; запись в истории сохранена.")
