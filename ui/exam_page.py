"""Discipline-wide, untimed 15-question exam with persistent per-subject cooldown."""

import json
import random
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QStackedWidget, QScrollArea,
)

from core.assessment_store import AssessmentStore
from core.exam_rules import seconds_until_retake, grade_for, RETAKE_DELAY
from core.questions import questions_for_subject
from ui.assessment import AssessmentResultWidget, AssessmentSessionWidget, _question_from_dict

ROOT = Path(__file__).resolve().parents[1]
SCALE = json.loads((ROOT / "data" / "exam_grading.json").read_text(encoding="utf-8"))
EXAM_QUESTION_COUNT = 15
MIN_EXAM_QUESTIONS = EXAM_QUESTION_COUNT
MIN_EXAM_TOPICS = 2


def select_exam_questions(pool, *, count=EXAM_QUESTION_COUNT, minimum_topics=MIN_EXAM_TOPICS, rng=None):
    """Sample uniquely, spreading the set across topics whenever the bank allows."""
    rng = rng or random
    unique = []
    seen = set()
    for question in pool:
        if question.id not in seen:
            seen.add(question.id); unique.append(question)
    topics=defaultdict(list)
    for question in unique: topics[question.topic].append(question)
    if len(unique)<count or len(topics)<minimum_topics:
        return []
    topic_names=list(topics); rng.shuffle(topic_names)
    selected=[]
    for topic in topic_names:
        if len(selected)>=count: break
        selected.append(rng.choice(topics[topic]))
    selected_ids={item.id for item in selected}
    remaining=[item for item in unique if item.id not in selected_ids]
    selected.extend(rng.sample(remaining,count-len(selected)))
    rng.shuffle(selected)
    return selected


def _question_count_message(pool, required=EXAM_QUESTION_COUNT, minimum_topics=MIN_EXAM_TOPICS):
    topics={item.topic for item in pool}
    details=f"Доступно {len(pool)} вопросов; требуется {required}."
    if len(pool)>=required and len(topics)<minimum_topics:
        details+=f" Они охватывают {len(topics)} тему; для экзамена минимум из {minimum_topics} тем."
    elif len(pool)>=required:
        details+=f" Банк охватывает {len(topics)} тем."
    return details


class ExamPage(QWidget):
    def __init__(self, db, subject, on_xp_changed=None, question_provider=None,
                 question_count=EXAM_QUESTION_COUNT, minimum_topics=MIN_EXAM_TOPICS,
                 on_mistakes=None, on_topics=None, sound_manager=None):
        super().__init__()
        self.db=db; self.subject=subject; self.on_xp_changed=on_xp_changed
        self.sound_manager=sound_manager
        self.question_provider=question_provider or questions_for_subject
        self.question_count=int(question_count); self.minimum_topics=int(minimum_topics)
        self.on_mistakes=on_mistakes; self.on_topics=on_topics
        self.store=AssessmentStore(db); self.questions=[]; self.mode="idle"
        self.setObjectName("ExamWorkspace")
        self.layout=QVBoxLayout(self); self.layout.setContentsMargins(0,0,0,0)
        self.stack=QStackedWidget(); self.layout.addWidget(self.stack)
        self.timer=QTimer(self); self.timer.setInterval(1000); self.timer.timeout.connect(self._refresh_countdown)
        self.session_widget=None; self.gate_page=None; self.countdown=None; self.start_button=None
        self.refresh_gate()

    def _pool(self):
        try:
            return [question for question in self.question_provider(self.subject) if question.subject==self.subject]
        except (OSError, ValueError, json.JSONDecodeError):
            return []

    def _clear_stack(self):
        while self.stack.count():
            widget=self.stack.widget(0); self.stack.removeWidget(widget)
            widget.deleteLater()

    def refresh_gate(self):
        saved=self.store.load_session("exam",self.subject)
        if saved and saved.get("status")=="in_progress" and not self.session_widget:
            questions=[_question_from_dict(item) for item in saved.get("questions",[])]
            if questions:
                self._open_session(questions); return
        # A saved in-progress attempt is resumed rather than replaced by a new one.
        if self.session_widget and self.session_widget.session.get("status")=="in_progress":
            self.stack.setCurrentWidget(self.session_widget); return
        self.timer.stop(); self._clear_stack(); self.session_widget=None
        pool=self._pool(); history=self.db.exam_history(self.subject); last=history[0] if history else None
        wait=seconds_until_retake(last["finished_at"]) if last else 0
        ready_questions=select_exam_questions(pool,count=self.question_count,minimum_topics=self.minimum_topics)
        ready=bool(ready_questions)
        self.mode="lock" if wait else "idle"
        page=QWidget(); outer=QVBoxLayout(page); outer.setContentsMargins(0,8,0,0); outer.setSpacing(12)
        header=QFrame(); header.setObjectName("Hero"); h=QVBoxLayout(header); h.setContentsMargins(18,16,18,16)
        title=QLabel(f"Экзамен · {self.subject}"); title.setObjectName("Title"); title.setWordWrap(True); h.addWidget(title)
        intro=QLabel("15 случайных заданий из разных тем дисциплины · без лимита времени · ответы и пояснения открываются после завершения.")
        intro.setWordWrap(True); intro.setObjectName("Muted"); h.addWidget(intro); outer.addWidget(header)
        bank,bank_layout=self._card("Готовность банка вопросов"); outer.addWidget(bank)
        coverage=_question_count_message(pool,self.question_count,self.minimum_topics)
        self.availability=QLabel(coverage); self.availability.setWordWrap(True); bank_layout.addWidget(self.availability)
        if ready:
            available_topics=len({question.topic for question in pool})
            status=QLabel(f"Экзамен сформируется из {self.question_count} вопросов по {available_topics} темам. Внутри попытки вопросы не повторяются.")
            status.setStyleSheet("color:#65dfb1"); status.setWordWrap(True); bank_layout.addWidget(status)
        else:
            status=QLabel("Экзамен пока недоступен. Пополняйте банки тем этой дисциплины; задания из других дисциплин не используются.")
            status.setObjectName("Muted"); status.setWordWrap(True); bank_layout.addWidget(status)
        controls=QHBoxLayout(); self.start_button=QPushButton("Начать экзамен"); self.start_button.setObjectName("Accent")
        self.start_button.setEnabled(ready and wait==0); self.start_button.clicked.connect(self.start_exam); controls.addWidget(self.start_button)
        if self.on_topics:
            topics=QPushButton("Перейти к темам"); topics.clicked.connect(self.on_topics); controls.addWidget(topics)
        outer.addLayout(controls)
        self.countdown=QLabel(); self.countdown.setObjectName("Muted"); self.countdown.setWordWrap(True); outer.addWidget(self.countdown)
        if history:
            history_title=QLabel("История экзаменов"); history_title.setStyleSheet("font-size:17px;font-weight:750"); outer.addWidget(history_title)
            history_scroll=QScrollArea(); history_scroll.setWidgetResizable(True); history_scroll.setFrameShape(QFrame.Shape.NoFrame)
            host=QWidget(); history_layout=QVBoxLayout(host); history_layout.setContentsMargins(0,0,0,0); history_layout.setSpacing(8)
            for record in history:
                row=QFrame(); row.setObjectName("Card"); row_layout=QHBoxLayout(row)
                percent=round(record["correct"]*100/record["total"]) if record["total"] else 0
                label=QLabel(f"{record['finished_at'].replace('T',' ')} · {record['correct']}/{record['total']} · {percent}% · оценка {record['grade']}")
                label.setWordWrap(True); row_layout.addWidget(label,1)
                view=QPushButton("Разбор"); view.clicked.connect(lambda _=False,exam_id=record["id"]:self.review_exam(exam_id)); row_layout.addWidget(view)
                history_layout.addWidget(row)
            history_layout.addStretch(1); history_scroll.setWidget(host); outer.addWidget(history_scroll,1)
        else: outer.addStretch(1)
        self.gate_page=page; self.stack.addWidget(page); self.stack.setCurrentWidget(page)
        self._refresh_countdown()
        if self.mode=="lock": self.timer.start()

    @staticmethod
    def _card(title=None):
        frame=QFrame(); frame.setObjectName("Card"); layout=QVBoxLayout(frame); layout.setContentsMargins(14,12,14,14); layout.setSpacing(9)
        if title:
            label=QLabel(title); label.setStyleSheet("font-size:14px;font-weight:750"); layout.addWidget(label)
        return frame,layout

    def _refresh_countdown(self):
        if not self.countdown or self.mode!="lock": return
        last=self.db.last_exam(self.subject)
        remaining=seconds_until_retake(last["finished_at"]) if last else 0
        if remaining:
            finished=datetime.fromisoformat(last["finished_at"])
            available=finished+RETAKE_DELAY
            self.countdown.setText(f"Повторная сдача доступна {available.astimezone().strftime('%d.%m.%Y в %H:%M')} · осталось {remaining//3600:02d}:{remaining%3600//60:02d}:{remaining%60:02d}. Просмотр результатов и истории доступен.")
            if self.start_button: self.start_button.setEnabled(False)
        else:
            self.countdown.setText("12-часовой интервал завершён. Можно начать новую попытку.")
            if self.start_button: self.start_button.setEnabled(bool(select_exam_questions(self._pool(),count=self.question_count,minimum_topics=self.minimum_topics)))
            self.mode="idle"; self.timer.stop()

    def showEvent(self,event):
        super().showEvent(event)
        if self.mode=="lock": self.timer.start()

    def hideEvent(self,event):
        super().hideEvent(event)

    def start_exam(self):
        # Check the durable exam record on every start; navigating or reopening cannot bypass it.
        last=self.db.last_exam(self.subject)
        if last and seconds_until_retake(last["finished_at"]):
            self.refresh_gate(); return
        if self.store.load_session("exam",self.subject):
            self.refresh_gate(); return
        pool=self._pool()
        selected=select_exam_questions(pool,count=self.question_count,minimum_topics=self.minimum_topics)
        if not selected:
            self.refresh_gate(); return
        self._open_session(selected)

    def _open_session(self,questions):
        self.mode="exam"; self.timer.stop(); self.questions=list(questions)
        self.session_widget=AssessmentSessionWidget(
            self.db,questions,mode="exam",subject=self.subject,on_complete=self._save_exam,
            on_mistakes=self._open_mistakes,on_history=self.show_history,
            on_topics=self.on_topics,on_xp_changed=self.on_xp_changed,
            question_count=self.question_count,
            sound_manager=self.sound_manager,
        )
        self.questions=self.session_widget.questions
        self.session_widget.setObjectName("ExamAttempt")
        self.stack.addWidget(self.session_widget); self.stack.setCurrentWidget(self.session_widget)
        self.timer=self.session_widget.timer

    def _save_exam(self,result):
        rows=[]
        for item in result["items"]:
            rows.append({**item,"session_id":result["session_id"],"elapsed_seconds":result["elapsed_seconds"]})
        grade=grade_for(result["correct"],result["total"],SCALE)
        exam_id=self.db.save_exam(self.subject,result["correct"],result["total"],grade,rows,result["finished_at"])
        result["grade"]=grade; result["exam_id"]=exam_id
        result["retake_available_at"]=(datetime.fromisoformat(result["finished_at"])+RETAKE_DELAY).isoformat(timespec="seconds")
        if grade>=3:
            self.db.award_xp(50)
            if self.on_xp_changed: self.on_xp_changed()
        self.mode="results"
        return result

    def finish_exam(self):
        if self.session_widget: return self.session_widget.finish_session()
        return None

    def show_history(self):
        history=self.db.exam_history(self.subject)
        page=QWidget(); outer=QVBoxLayout(page); outer.setContentsMargins(0,8,0,0)
        frame,layout=self._card("История экзаменов"); outer.addWidget(frame)
        back=QPushButton("← Назад"); back.clicked.connect(lambda:self.stack.setCurrentWidget(self.session_widget or self.gate_page)); layout.addWidget(back,0,Qt.AlignmentFlag.AlignLeft)
        for row in history:
            line=QHBoxLayout(); percent=round(row["correct"]*100/row["total"]) if row["total"] else 0
            label=QLabel(f"{row['finished_at'].replace('T',' ')} · {row['correct']}/{row['total']} · {percent}% · оценка {row['grade']}"); label.setWordWrap(True); line.addWidget(label,1)
            button=QPushButton("Открыть результат"); button.clicked.connect(lambda _=False,exam_id=row["id"]:self.review_exam(exam_id)); line.addWidget(button); layout.addLayout(line)
        if not history: layout.addWidget(QLabel("Завершённых попыток пока нет."))
        self.stack.addWidget(page); self.stack.setCurrentWidget(page)
        return page

    def review_exam(self,exam_id):
        record=self.db.exam_by_id(exam_id)
        if not record: return
        saved=record["results"] if isinstance(record["results"],list) else json.loads(record["results"])
        items=[]
        for row in saved:
            answer=row.get("answer",""); skipped=answer in ("",None,[])
            items.append({
                **row,
                "question_id":row.get("question_id",str(len(items))),
                "subject":row.get("subject",record["subject"]),
                "topic":row.get("topic",""),
                "prompt":row.get("prompt",row.get("question","Задание из сохранённого экзамена")),
                "answer_type":row.get("answer_type","short_text"),
                "expected":row.get("expected",row.get("expected_answer",row.get("correct_answer",""))),
                "explanation":row.get("explanation","Подробное объяснение отсутствует в старой записи."),
                "options":row.get("options",[]),
                "skipped":row.get("skipped",skipped),
            })
        session_id=items[0].get("session_id") if items else None
        elapsed=items[0].get("elapsed_seconds",0) if items else 0
        skipped=sum(bool(item.get("skipped")) for item in items)
        review={"session_id":session_id,"mode":"exam","subject":record["subject"],"topic":None,
            "correct":record["correct"],"total":record["total"],"skipped":skipped,
            "incorrect":record["total"]-record["correct"]-skipped,
            "percent":round(record["correct"]*100/record["total"]) if record["total"] else 0,
            "grade":record["grade"],"elapsed_seconds":elapsed,"finished_at":record["finished_at"],"items":items}
        page=AssessmentResultWidget(review,on_mistakes=lambda:self._open_mistakes(session_id) if self.on_mistakes and session_id else None,
            on_history=self.show_history,on_topics=self.on_topics)
        self.stack.addWidget(page); self.stack.setCurrentWidget(page)
        return page

    def _open_mistakes(self,session_id):
        if self.on_mistakes: self.on_mistakes(session_id)


