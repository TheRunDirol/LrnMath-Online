"""Capture representative LrnMath screens with an isolated in-memory database.

Run with: python scripts/capture_gui_screenshots.py [output-directory]
No user database or network services are used.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

LIVE = "--live" in sys.argv
if not LIVE:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtWidgets import QApplication, QTabWidget, QWidget

from core.questions import questions_for_topic
from database.db import Database
from ui.main_window import MainWindow
from ui.style import STYLE


def main() -> int:
    output_args=[arg for arg in sys.argv[1:] if arg!="--live"]
    output = Path(output_args[0]) if output_args else PROJECT_ROOT / "artifacts/gui"
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(STYLE)
    db = Database(":memory:")
    window = MainWindow(db)
    window.resize(1440, 900)
    window.show()

    def settle():
        app.processEvents()
        time.sleep(.35)
        app.processEvents()
        app.processEvents()

    def capture(name):
        settle()
        path = output / f"{name}.png"
        if not window.grab().save(str(path)):
            raise RuntimeError(f"Could not capture {path}")
        return path

    try:
        subject, topic = "Линейная и высшая алгебра", "Матрицы и определители"
        window.show_topic(subject, topic)
        settle()
        topic_tabs = next(tabs for tabs in window.stack.currentWidget().findChildren(QTabWidget)
                          if any(tabs.tabText(i)=="Теория" for i in range(tabs.count()))
                          and any(tabs.tabText(i)=="Практика" for i in range(tabs.count())))
        def select_tab(label):
            index=next(i for i in range(topic_tabs.count()) if topic_tabs.tabText(i)==label)
            topic_tabs.setCurrentIndex(index); settle()
            return topic_tabs.currentWidget()

        practice_page=select_tab("Практика")
        practice=next((item for item in practice_page.findChildren(QWidget)
                       if hasattr(item,"practice_state") and hasattr(item,"practice_controls")),None)
        if practice is None:
            raise RuntimeError("Practice page did not finish loading")
        paths=[capture("practice-question")]

        select_tab("Самопроверка")
        paths.append(capture("theory-self-check"))

        select_tab("Практика")
        question=practice.practice_state["order"][practice.practice_state["index"]]
        from PySide6.QtWidgets import QLineEdit, QRadioButton
        control=practice.practice_controls["answer_host"]
        if question.answer_type in {"choice","visual_choice","image_choice"}:
            radios=control.findChildren(QRadioButton)
            wrong=next((button for button in radios
                        if str(button.property("answer_id"))!=question.expected_answer),None)
            if wrong is not None:wrong.setChecked(True)
        else:
            editor=control.findChild(QLineEdit)
            if editor is not None:editor.setText("__screenshot_wrong_answer__")
        practice.practice_controls["check"].click(); settle()
        paths.append(capture("practice-result"))

        window.show_mistakes(subject=subject,topic=topic)
        settle(); paths.append(capture("mistakes-review"))

        window._open_named_page("fib"); settle()
        fib_tabs=window.pages["fib"].findChild(QTabWidget)
        if fib_tabs:
            fib_tabs.setCurrentIndex(min(1,fib_tabs.count()-1)); settle()
            spiral=fib_tabs.currentWidget()
            if hasattr(spiral,"count_box"):
                spiral.count_box.setValue(8); spiral.visible_count=8; spiral.draw()
        paths.append(capture("golden-section"))

        window.show_topic(subject,topic); settle()
        paths.append(capture("sidebar-navigation"))
        if LIVE:
            window.show_topic(subject, topic)
            topic_tabs=next(tabs for tabs in window.stack.currentWidget().findChildren(QTabWidget)
                            if any(tabs.tabText(i)=="Теория" for i in range(tabs.count()))
                            and any(tabs.tabText(i)=="Практика" for i in range(tabs.count())))
            practice_index=next(i for i in range(topic_tabs.count()) if topic_tabs.tabText(i).endswith("Практика"))
            topic_tabs.setCurrentIndex(practice_index)
            practice_widget=topic_tabs.widget(practice_index)
            practice_tabs=practice_widget if isinstance(practice_widget,QTabWidget) else next(
                tabs for tabs in practice_widget.findChildren(QTabWidget)
                if any(tabs.tabText(i).startswith("Тест") for i in range(tabs.count()))
            )
            practice_tabs.setCurrentIndex(0)
            window.raise_(); window.activateWindow()
            from PySide6.QtCore import QTimer
            QTimer.singleShot(8000,app.quit)
            app.exec()
        print("\n".join(str(path.resolve()) for path in paths))
        return 0
    finally:
        window.close()
        app.processEvents()
        db.conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
