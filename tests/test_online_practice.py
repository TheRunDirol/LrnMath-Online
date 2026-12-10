"""The Desktop cloud path must preserve published IDs and use server grading."""
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.lesson_ids import stable_id
from ui.online_practice import OnlinePracticeWidget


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


if __name__ == "__main__":
    unittest.main()
