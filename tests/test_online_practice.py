"""The Desktop cloud path must preserve published IDs and use server grading."""
import os
import time
import unittest
import threading

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.lesson_ids import stable_id
from ui.online_practice import OnlinePracticeWidget, active_practice_requests


class FakeClient:
    def __init__(self, topic_id):
        self.topic_id = topic_id
        self.calls = []

    def api_request(self, method, path, payload=None, params=None, headers=None):
        self.calls.append((method, path, payload, headers))
        if method == "GET":
            return {"items": [
                {"id": "published-1", "topic_id": self.topic_id,
                 "question_text": "2 + 2 = ?", "question_type": "numeric"},
                {"id": "wrong-topic", "topic_id": "elsewhere",
                 "question_text": "Excluded", "question_type": "numeric"},
                {"id": "published-1", "topic_id": self.topic_id,
                 "question_text": "2 + 2 = ?", "question_type": "numeric"},
            ]}
        return {"question_id": payload["question_id"], "is_correct": True,
                "explanation": "Сервер проверил ответ."}


class OnlinePracticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, predicate):
        end = time.monotonic() + 3
        while not predicate() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(predicate())

    def test_published_question_is_shown_once_and_graded_by_api(self):
        subject, topic = "Математический анализ", "Производные"
        client = FakeClient(stable_id(topic))
        widget = OnlinePracticeWidget(client, subject, topic, lambda: None)
        try:
            self.wait_for(lambda: len(widget.questions) == 1)
            self.assertEqual(widget.questions[0]["id"], "published-1")
            self.assertIn("2 + 2", widget.prompt.text())
            widget.inputs[0].setText("4")
            widget._submit()
            self.wait_for(lambda: "Сервер проверил" in widget.feedback.text())
            self.assertEqual(client.calls[-1][1], "/attempts")
            self.assertEqual(client.calls[-1][2], {"question_id": "published-1", "answer": "4"})
            self.assertTrue(client.calls[-1][3]["Idempotency-Key"])
        finally:
            if widget.worker and widget.worker.isRunning(): widget.worker.wait(3000)
            widget.close()

    def test_repeated_loads_never_start_parallel_requests_and_clear_worker(self):
        class SlowClient(FakeClient):
            def __init__(self,topic_id):
                super().__init__(topic_id);self.started=threading.Event();self.release=threading.Event()
            def api_request(self,*args,**kwargs):
                self.started.set();self.release.wait(2)
                return super().api_request(*args,**kwargs)
        topic="Производные";client=SlowClient(stable_id(topic))
        widget=OnlinePracticeWidget(client,"Математический анализ",topic,lambda:None)
        try:
            self.assertTrue(client.started.wait(1))
            for _ in range(5):widget._load()
            self.assertTrue(widget._request_active)
            client.release.set()
            self.wait_for(lambda:widget.worker is None)
            self.assertEqual(len(client.calls),1)
            widget._load()
            self.wait_for(lambda:widget.worker is None and len(client.calls)==2)
        finally:
            client.release.set();widget.close()

    def test_topic_switch_and_close_during_request_leave_no_thread(self):
        class SlowClient(FakeClient):
            def __init__(self,topic_id):
                super().__init__(topic_id);self.started=threading.Event();self.release=threading.Event()
            def api_request(self,*args,**kwargs):
                self.started.set();self.release.wait(2)
                return super().api_request(*args,**kwargs)
        topic="Производные";slow=SlowClient(stable_id(topic))
        old=OnlinePracticeWidget(slow,"Математический анализ",topic,lambda:None)
        self.assertTrue(slow.started.wait(1))
        old.close();old.deleteLater();self.app.processEvents()
        new=OnlinePracticeWidget(FakeClient(stable_id(topic)),"Математический анализ",topic,lambda:None)
        self.wait_for(lambda:len(new.questions)==1)
        slow.release.set()
        self.wait_for(lambda:not active_practice_requests())
        new.close()

    def test_close_during_grading_does_not_deliver_stale_result(self):
        class SlowGrade(FakeClient):
            def __init__(self,topic_id):
                super().__init__(topic_id);self.started=threading.Event();self.release=threading.Event()
            def api_request(self,method,*args,**kwargs):
                if method=="POST":self.started.set();self.release.wait(2)
                return super().api_request(method,*args,**kwargs)
        topic="Производные";client=SlowGrade(stable_id(topic))
        widget=OnlinePracticeWidget(client,"Математический анализ",topic,lambda:None)
        self.wait_for(lambda:len(widget.questions)==1 and widget.worker is None)
        widget.inputs[0].setText("4");widget._submit()
        self.assertTrue(client.started.wait(1))
        widget.close();widget.deleteLater();self.app.processEvents()
        client.release.set()
        self.wait_for(lambda:not active_practice_requests())


if __name__ == "__main__":
    unittest.main()
