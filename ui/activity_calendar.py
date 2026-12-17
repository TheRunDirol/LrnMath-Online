"""Yearly calendar of actual activity stored in the account's local database."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QFrame, QGridLayout, QProgressBar,
                               QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from ui.i18n import format_date, language_state, message, on_language_changed, tr


def _local_day(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone().date()
    except (TypeError, ValueError, OverflowError):
        return None


def activity_by_day(db, year):
    """Prefer verified cloud history; use local records before first sync."""
    result = defaultdict(lambda: {"tasks": 0, "lessons": 0, "xp": 0, "events": []})
    if db.get_json_setting("online:active_user_id"):
        cloud = db.get_json_setting(f"online:activity_calendar:{year}", {}) or {}
        if cloud.get("year") == year and isinstance(cloud.get("days"), dict):
            for text_day, values in cloud["days"].items():
                try:
                    day = date.fromisoformat(text_day)
                except (TypeError, ValueError):
                    continue
                if day.year != year or not isinstance(values, dict):
                    continue
                events = [(event.get("kind"), event.get("subject"), event.get("topic"),
                           bool(event.get("correct"))) for event in values.get("events", [])
                          if isinstance(event, dict)]
                result[day] = {"tasks": max(0, int(values.get("tasks") or 0)),
                               "lessons": max(0, int(values.get("lessons") or 0)),
                               "xp": max(0, int(values.get("xp") or 0)), "events": events}
            return result
    start = f"{year - 1}-12-31"
    end = f"{year + 1}-01-02"
    for row in db.conn.execute(
        "SELECT subject,topic,correct,created_at FROM attempts WHERE created_at>=? AND created_at<? ORDER BY created_at",
        (start, end),
    ):
        day = _local_day(row["created_at"])
        if day and day.year == year:
            result[day]["tasks"] += 1
            result[day]["events"].append(("task", row["subject"], row["topic"], bool(row["correct"])))
    for row in db.conn.execute(
        "SELECT subject,topic,completed_at FROM progress WHERE completed=1 AND completed_at>=? AND completed_at<?",
        (start, end),
    ):
        day = _local_day(row["completed_at"])
        if day and day.year == year:
            result[day]["lessons"] += 1
            result[day]["events"].append(("lesson", row["subject"], row["topic"], True))
    # Achievement rewards are recorded with their exact earned date. Online
    # practice XP has no local dated ledger and is deliberately left out.
    for row in db.conn.execute("SELECT earned_at,xp_reward FROM local_achievements WHERE earned_at>=? AND earned_at<?", (start, end)):
        day = _local_day(row["earned_at"])
        if day and day.year == year:
            result[day]["xp"] += int(row["xp_reward"] or 0)
    return result


class ActivityCalendar(QFrame):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setObjectName("Card")
        self.days = {}
        self.cells = []
        self._render_key = None
        root = QVBoxLayout(self)
        heading = QHBoxLayout()
        self.title = QLabel()
        self.title.setObjectName("KpiCaption")
        self.year = QComboBox()
        self._update_years()
        self.year.currentIndexChanged.connect(self.refresh)
        heading.addWidget(self.title)
        heading.addStretch()
        heading.addWidget(self.year)
        root.addLayout(heading)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(3)
        self.grid.setVerticalSpacing(3)
        root.addLayout(self.grid)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)
        on_language_changed(self, lambda _: self.refresh())
        self._midnight_timer = QTimer(self)
        self._midnight_timer.setInterval(60000)
        self._midnight_timer.timeout.connect(self.refresh)
        self._midnight_timer.start()
        self.refresh()

    def refresh(self):
        self._update_years()
        year = self.year.currentData() or date.today().year
        days = activity_by_day(self.db, year)
        language = language_state.language
        render_key = (year, language, date.today(),
                      tuple(sorted((day, value["tasks"], value["lessons"], value["xp"])
                                   for day, value in days.items())))
        if render_key == self._render_key:
            return
        self._render_key = render_key
        self.days = days
        self.cells = []
        cloud = self.db.get_json_setting(f"online:activity_calendar:{year}", {}) or {}
        self._verified_cloud = bool(self.db.get_json_setting("online:active_user_id") and cloud.get("year") == year)
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.title.setText(tr("АКТИВНОСТЬ ОБУЧЕНИЯ"))
        months = {"ru": ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"],
                  "kk": ["Қаң", "Ақп", "Нау", "Сәу", "Мам", "Мау", "Шіл", "Там", "Қыр", "Қаз", "Қар", "Жел"],
                  "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]}[language]
        first = date(year, 1, 1)
        last = date(year, 12, 31)
        start = first - timedelta(days=first.weekday())
        for index, name in enumerate(months):
            label = QLabel(name)
            label.setObjectName("Muted")
            week = (date(year, index + 1, 1) - start).days // 7
            self.grid.addWidget(label, 0, 1 + week, 1, 4)
        cursor = start
        while cursor <= last:
            if cursor.year == year:
                data = self.days.get(cursor, {})
                count = data.get("tasks", 0) + data.get("lessons", 0)
                cell = QPushButton()
                cell.setFixedSize(12, 12)
                cell.setCursor(Qt.CursorShape.PointingHandCursor)
                template = ("{date}: {tasks} задач, {lessons} уроков, {xp} XP" if self._verified_cloud else
                            "{date}: {tasks} задач, {lessons} уроков, {xp} XP из локальных наград")
                cell.setToolTip(message(template, date=format_date(cursor.isoformat()),
                                        tasks=data.get("tasks", 0), lessons=data.get("lessons", 0),
                                        xp=data.get("xp", 0)))
                color = "#14b8c8" if count >= 5 else "#2c899b" if count >= 3 else "#356471" if count else "#718b9a"
                border = "2px solid #f4bb55" if cursor == date.today() else "0px"
                cell.setStyleSheet(f"QPushButton{{background:{color};border:{border};border-radius:3px;}}")
                cell.clicked.connect(lambda _=False, day=cursor: self.show_day(day))
                self.grid.addWidget(cell, cursor.weekday() + 1, 1 + (cursor - start).days // 7)
                self.cells.append(cell)
            cursor += timedelta(days=1)
        self._resize_cells()
        active = sum(bool(item["tasks"] or item["lessons"]) for item in self.days.values())
        tasks = sum(item["tasks"] for item in self.days.values())
        lessons = sum(item["lessons"] for item in self.days.values())
        active_dates = sorted(day for day, item in self.days.items() if item["tasks"] or item["lessons"])
        longest = run = 0
        previous = None
        for day in active_dates:
            run = run + 1 if previous and day - previous == timedelta(days=1) else 1
            longest = max(longest, run)
            previous = day
        cursor = date.today()
        current = 0
        active_set = set(active_dates)
        if cursor not in active_set:
            cursor -= timedelta(days=1)
        while cursor in active_set:
            current += 1
            cursor -= timedelta(days=1)
        self.summary.setText(message("{active} активных дней · серия {current} · максимум {longest} · {tasks} задач · {lessons} уроков",
                                     active=active, current=current, longest=longest,
                                     tasks=tasks, lessons=lessons))

    def _update_years(self):
        current = date.today().year
        earliest = self.db.conn.execute("SELECT MIN(stamp) FROM (SELECT MIN(created_at) AS stamp FROM attempts UNION ALL SELECT MIN(completed_at) FROM progress WHERE completed=1)").fetchone()[0]
        first_day = _local_day(earliest)
        first_year = min(current, first_day.year) if first_day else current
        for row in self.db.conn.execute("SELECT key FROM settings WHERE key LIKE 'online:activity_calendar:%'"):
            try:
                first_year = min(first_year, int(row["key"].rsplit(":", 1)[1]))
            except (TypeError, ValueError):
                continue
        first_year = max(2020, first_year)
        selected = self.year.currentData() or current
        if self.year.count() == current - first_year + 1:
            return
        self.year.blockSignals(True)
        self.year.clear()
        for value in range(current, first_year - 1, -1):
            self.year.addItem(str(value), value)
        found = self.year.findData(selected)
        if found >= 0:
            self.year.setCurrentIndex(found)
        self.year.blockSignals(False)

    def _resize_cells(self):
        size = max(4, min(12, (self.width() - 80 - 53 * 2) // 53))
        for cell in self.cells:
            cell.setFixedSize(size, size)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resize_cells()

    def show_day(self, day):
        detail = self.days.get(day, {})
        dialog = QDialog(self)
        dialog.setWindowTitle(format_date(day.isoformat()))
        layout = QVBoxLayout(dialog)
        template = ("{tasks} задач · {lessons} уроков · {xp} XP" if self._verified_cloud else
                    "{tasks} задач · {lessons} уроков · {xp} XP из локальных наград")
        layout.addWidget(QLabel(message(template, tasks=detail.get("tasks", 0),
                                  lessons=detail.get("lessons", 0), xp=detail.get("xp", 0))))
        for kind, subject, topic, correct in detail.get("events", []):
            parts = [tr(value) for value in (subject, topic) if value]
            parts.append(tr("Урок изучен" if kind == "lesson" else "Верно" if correct else "Ошибка"))
            label = QLabel(" · ".join(parts))
            label.setWordWrap(True)
            layout.addWidget(label)
        close = QPushButton(tr("Закрыть"))
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()


class DailyQuests(QFrame):
    """Show local progress and separately mark server-confirmed rewards."""
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setObjectName("KpiCaption")
        layout.addWidget(self.title)
        self.rows = {}
        for key in ("lesson", "tasks", "xp"):
            row = QWidget()
            body = QVBoxLayout(row)
            body.setContentsMargins(0, 0, 0, 0)
            heading = QLabel()
            progress = QProgressBar()
            progress.setTextVisible(False)
            body.addWidget(heading)
            body.addWidget(progress)
            layout.addWidget(row)
            self.rows[key] = (heading, progress)
        self.bonus = QLabel()
        layout.addWidget(self.bonus)
        on_language_changed(self, lambda _: self.refresh())
        self._midnight_timer = QTimer(self)
        self._midnight_timer.setInterval(60000)
        self._midnight_timer.timeout.connect(self.refresh)
        self._midnight_timer.start()
        self.refresh()

    def refresh(self):
        self.title.setText(tr("ЕЖЕДНЕВНЫЕ ЗАДАНИЯ"))
        cloud = self.db.get_json_setting("online:daily_quests", {}) or {}
        today = date.today()
        try:
            server_today = datetime.now(ZoneInfo(cloud.get("timezone", "UTC"))).date()
        except (ZoneInfoNotFoundError, KeyError, TypeError, ValueError):
            server_today = today
        confirmed = cloud.get("day") == server_today.isoformat()
        local = activity_by_day(self.db, today.year).get(today, {})
        progress = cloud.get("progress", {}) if confirmed else {
            "lesson": local.get("lessons", 0), "tasks": local.get("tasks", 0), "xp": 0}
        targets = {"lesson": 1, "tasks": 5, "xp": 50}
        rewards = {"lesson": 10, "tasks": 20, "xp": 15}
        names = {"lesson": tr("Изучить один урок"), "tasks": tr("Решить 5 задач"),
                 "xp": tr("Получить 50 XP")}
        claimed = set(cloud.get("claimed", []) if confirmed else [])
        for key, (heading, bar) in self.rows.items():
            value = min(targets[key], max(0, int(progress.get(key, 0) or 0)))
            suffix = tr("Награда получена") if key in claimed else ""
            heading.setText(message("{name} · {count}/{total} · +{xp} XP",
                                    name=names[key], count=value, total=targets[key],
                                    xp=rewards[key]) + (f" · {suffix}" if suffix else ""))
            bar.setRange(0, targets[key])
            bar.setValue(value)
        self.bonus.setText(message("Бонус за все задания: +25 XP · {status}",
                                   status=tr("Награда получена") if "all" in claimed else tr("В процессе")))
