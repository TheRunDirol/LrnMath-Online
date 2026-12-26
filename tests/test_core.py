import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from pathlib import Path
from math import pi
import numpy as np
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QLineEdit, QPushButton, QScrollArea, QRadioButton, QCheckBox, QTabWidget, QWidget, QFrame, QSplitter, QMessageBox, QVBoxLayout
from database.db import Database
from core.math_engine import calculate,derivative,integrate,equivalent,parse_expression,parse_real_number
from core.lesson_loader import LessonLoader
from core.lesson_validator import validate_lesson, validate_unique_lesson_ids
from core.questions import Question, tasks_for_topic, load_questions_for_topic, questions_for_topic, questions_for_subject, check_question_answer
from core.xp import level_progress
from graph.plotting import sample_2d,sample_3d
from graph.matrix_transform import transform_points, determinant, transform_summary
from ui.fibonacci_game import FibonacciGame
from ui.main_window import MainWindow, SUBJECTS, LESSONS
from ui.formula_widget import FormulaWidget
from ui.math_text import MathTextWidget
from core.exam_rules import seconds_until_retake,grade_for
from ui.matrix_transform import MatrixTransformWidget
from ui.exam_page import ExamPage, MIN_EXAM_QUESTIONS, select_exam_questions
from ui.assessment import AssessmentSessionWidget, AssessmentResultWidget, AssessmentHistoryWidget, MistakesWidget, _add_question_visual
from core.assessment_store import AssessmentStore
from core.solver import solve
from core.geometry3d import SHAPES, build_geometry
from ui.math_lab import MathLabWidget
from ui.geometry_3d import Geometry3DWidget
from core.fibonacci_geometry import fibonacci_values, fibonacci_squares, fibonacci_rectangle, golden_ratio
from ui.fibonacci_spiral import FibonacciGoldenWidget
from ui.icons import icon
from PySide6.QtCore import QPoint, QTimer
from core.preferences import load_preferences, resolve_theme
from ui.style import build_stylesheet
from core.ai_models import GeneratedQuestionSet, GeneratedExplanation, GeneratedLessonContent
from core.ai_validator import validate_generated_set, verify_question
from core.ai_prompts import question_generation_prompt
from core.gemini_gateway import GeminiGateway
from ui.ai_practice import AiPracticeWidget, CACHE_KEY, GeminiGenerationWorker
from unittest.mock import patch
from datetime import datetime,timedelta,timezone

class MathEngineTests(unittest.TestCase):
    def test_symbolic_operations(self):
        self.assertEqual(calculate("(x^2-1)/(x-1)"),"x + 1")
        self.assertEqual(derivative("x^3-2*x"),"3*x**2 - 2")
        self.assertEqual(integrate("2*x"),"x**2")
        self.assertTrue(equivalent("cos(x)^2+sin(x)^2","1"))
    def test_equivalence_preserves_source_domain_restrictions(self):
        self.assertFalse(equivalent("x/x", "1"))
        self.assertTrue(equivalent("x/x", "x^2/x^2"))
        self.assertTrue(equivalent("(x-1)/(x-1)", "(x-1)^2/(x-1)^2"))
        self.assertTrue(equivalent("(x^2+1)/(x^2+1)", "1"))
    def test_parser_rejects_python(self):
        with self.assertRaises(ValueError): calculate("__import__('os').system('whoami')")

    def test_shared_renderer_handles_markdown_tables_quotes_code_and_long_math(self):
        from ui.math_text import _markdown_html, _MATH
        markup=_markdown_html("# Заголовок\n\n- **первый**\n\n- второй\n\n| x | y |\n|---|---|\n| 1 | 2 |\n\n> цитата\n\n---")
        for token in ("<h2", "<ul", "<strong>первый", "<table", "<blockquote", "<hr"):
            self.assertIn(token,markup)
        tokens=list(_MATH.finditer("Коротко $x_1$ и $$\\int_0^\\infty \\frac{x^2}{1+x^4}\\,dx$$."))
        self.assertEqual(len(tokens),2)
        self.assertTrue(tokens[1].group().startswith("$$"))
        widget=MathTextWidget("```python\nprint(1)\n```\n\n"+"длинный ответ "*600)
        self.assertGreater(len(widget._source),7000)
        self.assertTrue(any("print(1)" in child.toPlainText() for child in widget.findChildren(__import__('PySide6.QtWidgets',fromlist=['QTextBrowser']).QTextBrowser)))


class GeminiStudyIntegrationTests(unittest.TestCase):
    SUBJECT="Линейная и высшая алгебра"
    TOPIC="Матрицы и определители"

    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    @classmethod
    def matrix_payload(cls,count=5,*,wrong_answer=False,subject=None,topic=None):
        from core.lesson_ids import stable_id
        subject=subject or cls.SUBJECT; topic=topic or cls.TOPIC; questions=[]
        for i in range(count):
            matrix=[[i+2,1],[1,2]]; determinant=(i+2)*2-1
            expected=str(determinant+(1 if wrong_answer and i==0 else 0))
            questions.append({"id":f"gen-{i}","subject_id":stable_id(subject),"topic_id":stable_id(topic),
                "prompt":f"Вычислите определитель матрицы {matrix}.","answer_type":"numeric","options":[],
                "expected_answer":expected,"hint":"Используйте формулу ad − bc.",
                "solution_steps":[{"step":"Вычислите произведение диагонали.","explanation":"Перемножьте элементы главной диагонали."},
                    {"step":"Вычтите произведение побочной диагонали.","explanation":"Так определяется детерминант 2×2."}],
                "final_answer":str(determinant),"difficulty":"medium","verification":{"kind":"determinant","matrix":matrix}})
        return {"subject_id":stable_id(subject),"topic_id":stable_id(topic),"questions":questions}

    def test_five_generated_matrix_questions_are_independently_verified(self):
        payload=self.matrix_payload(5)
        result=validate_generated_set(payload,subject=self.SUBJECT,topic=self.TOPIC,minimum=5,maximum=5)
        self.assertEqual(len(result.questions),5)
        self.assertEqual([verify_question(q,subject=self.SUBJECT,topic=self.TOPIC) for q in result.questions], ["3","5","7","9","11"])
        self.assertIn("subject_id=",question_generation_prompt(self.SUBJECT,self.TOPIC,5,"medium","numeric"))

    def test_wrong_answers_wrong_topics_and_malformed_json_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_generated_set(self.matrix_payload(1,wrong_answer=True),subject=self.SUBJECT,topic=self.TOPIC)
        with self.assertRaises(ValueError):
            validate_generated_set(self.matrix_payload(1,topic="Обратные матрицы"),subject=self.SUBJECT,topic=self.TOPIC)
        broken=self.matrix_payload(1); broken["questions"][0]["solution_steps"]=[]
        with self.assertRaises(ValueError): validate_generated_set(broken,subject=self.SUBJECT,topic=self.TOPIC)

    def test_choice_answers_are_computed_and_equivalent_correct_options_rejected(self):
        payload=self.matrix_payload(1); q=payload["questions"][0]
        q["answer_type"]="choice"; q["options"]=[{"id":"a","text":"3"},{"id":"b","text":"4"}]; q["expected_answer"]="a"
        validate_generated_set(payload,subject=self.SUBJECT,topic=self.TOPIC)
        q["options"][1]["text"]="3.0"
        with self.assertRaisesRegex(ValueError,"Правильный вариант не совпадает с локально вычисленным ответом"):
            validate_generated_set(payload,subject=self.SUBJECT,topic=self.TOPIC)

    def test_linear_equation_and_multiple_choice_use_local_solutions(self):
        from core.lesson_ids import stable_id
        from core.questions import check_question_answer
        equation={"id":"eq-1","subject_id":stable_id(self.SUBJECT),"topic_id":stable_id(self.TOPIC),
            "prompt":"Решите уравнение 2*x+1=7.","answer_type":"numeric","options":[],
            "expected_answer":"3","hint":"Изолируйте x.",
            "solution_steps":[{"step":"Вычтите 1.","explanation":"Получаем 2x=6."},{"step":"Разделите на 2.","explanation":"Корень равен 3."}],
            "final_answer":"3","difficulty":"easy","verification":{"kind":"linear_equation","equation":"2*x+1=7"}}
        result=validate_generated_set({"subject_id":stable_id(self.SUBJECT),"topic_id":stable_id(self.TOPIC),"questions":[equation]},subject=self.SUBJECT,topic=self.TOPIC)
        self.assertEqual(verify_question(result.questions[0],subject=self.SUBJECT,topic=self.TOPIC),"3")
        multi={**equation,"id":"multi-1","prompt":"Выберите все выражения, равные 2: 1+1, 4/2, 3-1, 5.",
            "answer_type":"multi_choice","options":[{"id":"a","text":"1+1"},{"id":"b","text":"4/2"},{"id":"c","text":"3-1"},{"id":"d","text":"5"}],
            "expected_answer":"a|b|c","final_answer":"a|b|c","verification":{"kind":"expression_choice","target":"2"}}
        result=validate_generated_set({"subject_id":stable_id(self.SUBJECT),"topic_id":stable_id(self.TOPIC),"questions":[multi]},subject=self.SUBJECT,topic=self.TOPIC)
        question=__import__("ui.assessment",fromlist=["_question_from_dict"])._question_from_dict({**result.questions[0].as_dict(subject=self.SUBJECT,topic=self.TOPIC)})
        self.assertTrue(check_question_answer(question,["a","b","c"]))

    def test_ai_practice_cache_session_resume_isolated_from_standard_practice(self):
        db=Database(":memory:"); payload=self.matrix_payload(5)
        key="lineynaya_i_vysshaya_algebra|matritsy_i_opredeliteli|5|easy|numeric"
        db.set_json_setting(CACHE_KEY,{key:payload})
        widget=AiPracticeWidget(db,SUBJECTS,self.SUBJECT,self.TOPIC)
        widget.count_box.setCurrentText("5")
        widget.type_box.setCurrentIndex(widget.type_box.findData("numeric"))
        widget.generate()  # Complete verified cache opens without a provider request.
        session=widget.active_session
        self.assertEqual(session.source,"ai"); self.assertEqual(len(session.questions),5)
        session.answer_field.input_control.setText("3")
        session._save_session(); session.shutdown()
        resumed=AssessmentSessionWidget(db,session.source_questions,mode="practice",subject=self.SUBJECT,topic=self.TOPIC,source="ai")
        standard=AssessmentSessionWidget(db,session.source_questions,mode="practice",subject=self.SUBJECT,topic=self.TOPIC)
        self.assertEqual(resumed.session["session_id"],session.session["session_id"])
        self.assertNotEqual(standard.session["session_id"],session.session["session_id"])
        self.assertEqual(resumed.answers,session.answers)
        resumed.shutdown(); standard.shutdown(); db.conn.close()

    def test_ai_results_use_shared_history_and_mistake_store_but_exams_do_not_load_them(self):
        db=Database(":memory:"); payload=self.matrix_payload(2)
        questions=[__import__("ui.assessment",fromlist=["_question_from_dict"])._question_from_dict(
            {**item,"subject":self.SUBJECT,"topic":self.TOPIC,"explanation":"локально проверено"}) for item in payload["questions"]]
        attempt=AssessmentSessionWidget(db,questions,mode="practice",subject=self.SUBJECT,topic=self.TOPIC,source="ai")
        attempt.answer_field.input_control.setText("999"); result=attempt.finish_session()
        self.assertEqual(result["source"],"ai")
        self.assertEqual(len(AssessmentStore(db).history(mode="practice",subject=self.SUBJECT)),1)
        self.assertEqual(len(AssessmentStore(db).mistakes(subject=self.SUBJECT)),2)
        self.assertIsNone(AssessmentStore(db).load_session("exam",self.SUBJECT))
        attempt.shutdown(); db.conn.close()

    def test_missing_key_is_clear_and_does_not_discard_cached_set(self):
        import os
        db=Database(":memory:"); payload=self.matrix_payload(5)
        db.set_json_setting(CACHE_KEY,{"preserved":payload})
        with patch.dict(os.environ,{"GEMINI_API_KEY":""}):
            with self.assertRaisesRegex(RuntimeError,"не настроен"):
                GeminiGateway.from_environment()
        self.assertIn("preserved",db.get_json_setting(CACHE_KEY))
        db.conn.close()

    def test_network_error_retries_are_bounded_and_reported_without_secrets(self):
        calls=[]; errors=[]
        class OfflineGateway:
            def generate_json(self,*args,**kwargs):calls.append(1); raise OSError("offline test transport")
        worker=GeminiGenerationWorker("offline-test",self.SUBJECT,self.TOPIC,5,"easy","numeric",OfflineGateway)
        worker.failed.connect(lambda _request_id,message:errors.append(message)); worker.run()
        self.assertEqual(len(calls),2); self.assertEqual(len(errors),1); self.assertIn("offline test transport",errors[0])

        key="synthetic-test-key"
        class BrokenInteraction:
            def create(self,**kwargs):raise RuntimeError(f"request failed with {key}")
        class FakeClient: interactions=BrokenInteraction()
        gateway=GeminiGateway(FakeClient(),key,"test-model")
        with self.assertRaises(RuntimeError) as raised:gateway.chat("test",[],"system")
        self.assertNotIn(key,str(raised.exception))

    def test_completed_partial_ai_set_clears_only_its_own_cache(self):
        db=Database(":memory:")
        widget=AiPracticeWidget(db,SUBJECTS,self.SUBJECT,self.TOPIC)
        widget.count_box.setCurrentText("5")
        widget.pending_config=widget._config()
        key=widget._cache_id_for(widget.pending_config)
        payload=self.matrix_payload(3)
        db.set_json_setting(CACHE_KEY,{key:payload,"other":payload})
        widget.start_partial()
        self.assertEqual(len(widget.active_session.questions),3)
        widget.active_session.finish_session()
        self.assertEqual(db.get_json_setting(CACHE_KEY),{"other":payload})
        widget._return_to_config()
        self.assertFalse(widget.partial_button.isVisible())
        self.assertNotIn("3/5",widget.generate_button.text())
        db.conn.close()

    def test_matrix_choice_batch_preserves_distinct_operands(self):
        batch=self.matrix_payload(5)
        for i,item in enumerate(batch["questions"]):
            item["difficulty"]="easy"
            item["answer_type"]="choice"
            item["options"]=[{"id":key,"text":str(2*i+3+j)} for j,key in enumerate("ABCD")]
            item["expected_answer"]="A"
        calls=[]
        class Gateway:
            def generate_json(self,prompt,*args,**kwargs):
                calls.append(prompt)
                return batch
        results=[]
        worker=GeminiGenerationWorker("batch",self.SUBJECT,self.TOPIC,5,"easy","choice",Gateway)
        worker.generated.connect(lambda _,result:results.append(result))
        worker.run()
        self.assertEqual(len(calls),1)
        self.assertEqual(len(results[0]["questions"]),5)

    def test_explicit_mock_generation_runs_in_qthread_then_caches_verified_questions(self):
        db=Database(":memory:"); payload=self.matrix_payload(5); calls=[]
        outer=self
        class MockGateway:
            def generate_json(self,*args,**kwargs):
                count=int(args[0].split("Подготовь ",1)[1].split()[0])
                start=sum(item[0] for item in calls)
                calls.append((count,args,kwargs))
                batch=outer.matrix_payload(5)
                batch["questions"]=batch["questions"][start:start+count]
                prompt_templates=(
                    "Вычислите det(A), если A = {matrix}.",
                    "Определите детерминант заданной матрицы A = {matrix}.",
                    "Найдите значение выражения ad − bc для матрицы {matrix}.",
                    "Рассчитайте определитель матрицы A, записанной как {matrix}.",
                    "Какое число получится при вычислении det(A) для A = {matrix}?",
                )
                for offset,question in enumerate(batch["questions"]):
                    matrix=question["verification"]["matrix"]
                    question["prompt"]=prompt_templates[start+offset].format(matrix=matrix)
                return batch
        widget=AiPracticeWidget(db,SUBJECTS,self.SUBJECT,self.TOPIC,gateway_factory=MockGateway)
        widget.count_box.setCurrentText("5")
        widget.difficulty_box.setCurrentText("Средняя")
        widget.type_box.setCurrentIndex(widget.type_box.findData("numeric"))
        widget.generate()
        self.assertIsNotNone(widget.worker); self.assertTrue(widget.generate_button.isEnabled() is False)
        widget.worker.wait(5000); self.app.processEvents(); self.app.processEvents()
        self.assertEqual([item[0] for item in calls],[5]); self.assertIsNotNone(widget.active_session)
        self.assertEqual(len(widget.active_session.questions),5)
        self.assertTrue(db.get_json_setting(CACHE_KEY))
        widget.active_session.finish_session()
        self.assertEqual(db.get_json_setting(CACHE_KEY),{})
        widget._return_to_config()
        self.assertIsNone(widget.active_session)
        self.assertTrue(widget.partial_button.isHidden())
        calls.clear()
        widget.generate()
        self.assertIsNotNone(widget.worker)
        widget.worker.wait(5000); self.app.processEvents(); self.app.processEvents()
        self.assertEqual([item[0] for item in calls],[5])
        widget.active_session.shutdown(); db.conn.close()

    def test_generated_explanation_and_lesson_content_contracts(self):
        explanation=GeneratedExplanation.from_dict({"body":"Объяснение по шагам с необходимым математическим смыслом.","lesson_alignment":"Согласовано с формулой урока."})
        content=GeneratedLessonContent.from_dict({"title":"Дополнительный пример","content_type":"example","body":"Вычислите определитель матрицы два на два и проверьте результат.","solution_steps":["Посчитайте диагонали"]})
        self.assertTrue(explanation.body.startswith("Объяснение")); self.assertEqual(content.content_type,"example")
        with self.assertRaises(ValueError): GeneratedExplanation.from_dict({"body":"коротко","lesson_alignment":"не совпало"})

class Geometry3DModelTests(unittest.TestCase):
    def test_cube_topology_exact_coordinates_and_metrics(self):
        model=build_geometry("Куб",{"side":2,"x":0,"y":0,"z":0})
        expected={(0,0,0),(2,0,0),(2,2,0),(0,2,0),(0,0,2),(2,0,2),(2,2,2),(0,2,2)}
        self.assertEqual({tuple(point) for point in model.vertices},expected)
        self.assertEqual((len(model.vertices),len(model.edges),len(model.faces)),(8,12,6))
        self.assertEqual((model.vertex_count,model.edge_count,model.face_count),("8","12","6"))
        values=dict(model.properties)
        self.assertIn("S = 6a² = 24",values["Площадь поверхности"])
        self.assertIn("V = a³ = 8",values["Объём"])
        self.assertAlmostEqual(float(values["Диагональ грани"].split("= ")[-1]),2*2**.5,delta=1e-4)
        self.assertAlmostEqual(float(values["Пространственная диагональ"].split("= ")[-1]),2*3**.5,delta=1e-4)
        self.assertEqual(len(model.diagonals),4)

    def test_square_coordinates_in_each_coordinate_plane(self):
        expected={
            "XY":{(0,0,0),(2,0,0),(2,2,0),(0,2,0)},
            "XZ":{(0,0,0),(2,0,0),(2,0,2),(0,0,2)},
            "YZ":{(0,0,0),(0,2,0),(0,2,2),(0,0,2)},
        }
        for plane,points in expected.items():
            with self.subTest(plane=plane):
                model=build_geometry("Квадрат",{"side":2,"plane":plane})
                self.assertEqual({tuple(point) for point in model.vertices},points)
                self.assertEqual(len(model.edges),4)
                self.assertIn(f"Плоскость",dict(model.properties))
                self.assertEqual(dict(model.properties)["Плоскость"],plane)

    def test_rotation_preserves_cube_edges_and_square_side(self):
        cube=build_geometry("Куб",{"side":2,"rx":33,"ry":21,"rz":57,"x":3,"y":-2,"z":5})
        lengths=[float(np.linalg.norm(cube.vertices[a]-cube.vertices[b])) for a,b in cube.edges]
        self.assertTrue(all(abs(length-2)<1e-9 for length in lengths))
        square=build_geometry("Квадрат",{"side":4,"plane":"YZ","rz":90})
        edges=[float(np.linalg.norm(square.vertices[a]-square.vertices[b])) for a,b in square.edges]
        self.assertTrue(all(abs(length-4)<1e-9 for length in edges))
        moved=build_geometry("Куб",{"side":3})
        self.assertAlmostEqual(max(moved.vertices[:,0]),3)

    def test_all_catalog_shapes_have_finite_render_meshes_and_properties(self):
        self.assertEqual(len(SHAPES),11)
        for name in SHAPES:
            with self.subTest(shape=name):
                model=build_geometry(name)
                self.assertTrue(np.isfinite(model.vertices).all())
                self.assertTrue(model.properties)
                self.assertTrue(model.formula_explanations)
                self.assertGreater(len(model.faces),0)
        self.assertAlmostEqual(float(dict(build_geometry("Цилиндр").properties)["Объём"].split("= ")[-1]),pi*1.5**2*3,places=4)
        self.assertAlmostEqual(float(dict(build_geometry("Конус").properties)["Объём"].split("= ")[-1]),pi*1.5**2,places=4)

    def test_prism_pyramid_rectangular_prism_and_sphere_topology_and_formulas(self):
        prism=build_geometry("Треугольная призма")
        self.assertEqual((len(prism.vertices),len(prism.edges),len(prism.faces)),(6,9,5))
        self.assertIn("V = Sₒl = 7.5",dict(prism.properties)["Объём"])
        pyramid=build_geometry("Четырёхугольная пирамида")
        self.assertEqual((len(pyramid.vertices),len(pyramid.edges),len(pyramid.faces)),(5,8,5))
        self.assertIn("V = a²h/3 = 6.25",dict(pyramid.properties)["Объём"])
        box=build_geometry("Прямоугольный параллелепипед",{"length":2,"width":3,"height":4})
        self.assertEqual((len(box.vertices),len(box.edges),len(box.faces)),(8,12,6))
        self.assertEqual(dict(box.properties)["Объём"],"V = abc = 24")
        sphere=build_geometry("Сфера",{"radius":2})
        self.assertIn("S = 4πr² = 50.2655",dict(sphere.properties)["Площадь сферы"])
        self.assertIn("V = 4πr³/3 = 33.5103",dict(sphere.properties)["Объём шара"])

    def test_invalid_geometry_dimensions_are_rejected(self):
        for shape,params in (("Куб",{"side":0}),("Сфера",{"radius":-1}),("Квадрат",{"plane":"AB"})):
            with self.subTest(shape=shape),self.assertRaises(ValueError): build_geometry(shape,params)

class FibonacciGeometryTests(unittest.TestCase):
    def test_square_side_sequence_positions_and_consecutive_rectangles(self):
        self.assertEqual(fibonacci_values(10),[1,1,2,3,5,8,13,21,34,55])
        squares=fibonacci_squares(6)
        self.assertEqual([(s.x,s.y,s.side) for s in squares],[(0,0,1),(1,0,1),(0,1,2),(-3,0,3),(-3,-5,5),(2,-5,8)])
        rect=fibonacci_rectangle(7)
        self.assertEqual((rect["width"],rect["height"]),(13,21))
        self.assertAlmostEqual(rect["ratio"],21/13)

    def test_quarter_circle_arcs_join_and_ratios_converge_to_phi(self):
        for count in range(2,11):
            squares=fibonacci_squares(count)
            previous={(round(squares[0].arc_center_x+squares[0].side,6),round(squares[0].arc_center_y,6)),
                      (round(squares[0].arc_center_x,6),round(squares[0].arc_center_y+squares[0].side,6))}
            for square in squares[1:]:
                from math import cos,sin,radians
                points=[]
                for angle in (square.arc_start_deg,square.arc_end_deg):
                    a=radians(angle); points.append((round(square.arc_center_x+square.side*cos(a),6),round(square.arc_center_y+square.side*sin(a),6)))
                self.assertTrue(previous.intersection(points))
                previous=set(points)
        self.assertLess(abs(fibonacci_rectangle(13)["ratio"]-golden_ratio()),.001)

class MathEngineExtendedTests(unittest.TestCase):
    def test_multiple_choice_question_requires_exact_set(self):
        question=Question("multi","Алгебра","Матрицы","Выберите два свойства.","multi_choice","rank|square","Проверяются оба свойства.",options=({"id":"rank","text":"Ранг"},{"id":"square","text":"Квадратная"},{"id":"other","text":"Другое"}))
        self.assertTrue(check_question_answer(question,["rank","square"]))
        self.assertTrue(check_question_answer(question,["square","rank"]))
        self.assertFalse(check_question_answer(question,["rank"]))
        self.assertFalse(check_question_answer(question,["rank","square","other"]))

    def test_math_lab_real_number_parser(self):
        self.assertEqual(str(parse_real_number("sqrt(9)/2")), "3/2")
        self.assertEqual(str(parse_expression("pi/2")), "pi/2")
        for source in ("x", "unknown", "1 +", "open(1)", "__import__('os').getcwd()", "1/0"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                parse_real_number(source)

    def test_solver_covers_algebra_equations_calculus_substitution_and_matrices(self):
        cases = [
            ("expand", "2*(x+3)", "2*x + 6"),
            ("factor", "x^2-1", "(x - 1)*(x + 1)"),
            ("linear_equation", "2x+5=13", "x = 4"),
            ("quadratic_equation", "x^2-5*x+6=0", "x = 2; x = 3"),
            ("derivative", "x^3 + 2*x^2 - 5*x + 1", "3*x**2 + 4*x - 5"),
            ("integral", "3*x^2 + 4*x", "x**3 + 2*x**2 + C"),
            ("definite_integral", "3*x^2+4*x", "3"),
            ("limit", "sin(x)/x", "1"),
            ("substitution", "x^2 + 1", "10"),
            ("determinant", "[[1,2],[3,4]]", "-2"),
            ("rank", "[[1,2],[2,4]]", "1"),
        ]
        for operation, source, expected in cases:
            kwargs={"lower":"0","upper":"1","point":"0","value":"3"}
            with self.subTest(operation=operation):
                result=solve(operation,source,**kwargs)
                self.assertEqual(result.result,expected)
                self.assertTrue(result.steps)
                self.assertTrue(all(step.action and step.why and step.rule and step.formula for step in result.steps))

    def test_solver_demonstrates_domain_restriction_and_equation_check(self):
        simplified=solve("simplify","(x^2-1)/(x-1)")
        self.assertIn("x ≠ 1",simplified.result)
        self.assertIn("сократ", " ".join(step.action.lower() for step in simplified.steps))
        equation=solve("linear_equation","2*x+5=13")
        self.assertIn("Подстановка",equation.verification)
        self.assertIn("Обратная операция", " ".join(step.rule for step in equation.steps))

    def test_solver_reports_equations_with_all_or_no_solutions(self):
        identity=solve("linear_equation", "x=x")
        no_solution=solve("linear_equation", "x+1=x")
        self.assertIn("все", identity.result.lower())
        self.assertIn("не имеет решений", no_solution.result.lower())

    def test_solver_handles_linear_systems_inverse_and_errors_safely(self):
        system=solve("linear_system","2*x+y=5; x-y=1")
        self.assertIn("x = 2",system.result); self.assertIn("y = 1",system.result)
        inverse=solve("inverse","[[1,2],[3,4]]")
        self.assertIn("-2",inverse.result)
        for operation,source in (("linear_equation","__import__('os').system('whoami')=0"),
                                 ("determinant","[[1,2],[3]]"),
                                 ("inverse","[[1,2],[2,4]]"),
                                 ("substitution","1/(x-2)"),
                                 ("definite_integral","1/x")):
            with self.subTest(operation=operation),self.assertRaises(ValueError):
                solve(operation,source,value="2",lower="-1",upper="1")

    def test_solver_returns_an_honest_note_when_steps_are_not_supported(self):
        solution=solve("derivative","sin(x)")
        self.assertTrue(solution.result)
        self.assertIn("пошаговое объяснение",solution.limitations)

    def test_solver_history_round_trip_uses_existing_settings_table(self):
        solution=solve("linear_equation","2*x+5=13")
        encoded=solution.to_dict()
        self.assertEqual(type(solution).from_dict(encoded),solution)
    def test_tasks_are_filtered_by_exact_topic(self):
        exact = tasks_for_topic("Математический анализ", "Производные")
        self.assertTrue(exact)
        self.assertTrue(all(task[0] == "Математический анализ" and task[1] == "Производные" for task in exact))
        self.assertEqual(tasks_for_topic("Линейная и высшая алгебра", "Неизвестная тема"), [])
    def test_2d_and_3d_plot_samples(self):
        x,y=sample_2d("x^2",count=20); self.assertEqual(len(x),20); self.assertAlmostEqual(y[10],x[10]**2)
        x,y,z=sample_3d("sin(x)*cos(y)",count=12); self.assertEqual(x.shape,(12,12)); self.assertEqual(z.shape,(12,12))
    def test_2d_plot_does_not_connect_branches_across_a_pole(self):
        x,y=sample_2d("1/x", low=-1, high=1, count=20)
        adjacent=np.isfinite(y[:-1]) & np.isfinite(y[1:])
        assert not any(adjacent & (x[:-1] < 0) & (x[1:] > 0))
        self.assertTrue(np.isfinite(y[0]) and np.isfinite(y[-1]))
        x,y=sample_2d("tan(x)", low=1, high=2, count=20)
        adjacent=np.isfinite(y[:-1]) & np.isfinite(y[1:])
        self.assertFalse(any(adjacent & (x[:-1] < np.pi/2) & (x[1:] > np.pi/2)))
    def test_fibonacci_merge_rules(self):
        self.assertEqual(FibonacciGame.merge_pair(1,1),2)
        self.assertEqual(FibonacciGame.merge_pair(2,3),5)
        self.assertIsNone(FibonacciGame.merge_pair(2,2))
    def test_exam_retake_window_and_grading(self):
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        self.assertEqual(seconds_until_retake((now-timedelta(hours=11)).isoformat(),now),3600)
        self.assertEqual(seconds_until_retake((now-timedelta(hours=12)).isoformat(),now),0)
        self.assertEqual(grade_for(5,5),5); self.assertEqual(grade_for(2,5),2)

    def test_xp_level_progression_is_consistent_at_boundaries(self):
        self.assertEqual(level_progress(0), {"level":1,"xp_in_level":0,"xp_to_next":100,"level_xp":100,"progress_percent":0})
        self.assertEqual(level_progress(99)["level"],1)
        self.assertEqual(level_progress(100)["level"],2)
        self.assertEqual(level_progress(250)["level"],3)
        self.assertEqual(level_progress(250)["xp_to_next"],50)

    def test_matrix_transform_calculates_image_area_and_orientation(self):
        matrix=[[1.5,0],[0,1]]
        image=transform_points(matrix,[[0,0],[1,0],[1,1],[0,1]])
        self.assertEqual(image.tolist(),[[0.0,0.0],[1.5,0.0],[1.5,1.0],[0.0,1.0]])
        self.assertAlmostEqual(determinant(matrix),1.5)
        self.assertEqual(transform_summary(matrix)["area_scale"],1.5)
        self.assertIn("сохраняется",transform_summary(matrix)["orientation"])
        self.assertIn("противоположную",transform_summary([[-1,0],[0,1]])["orientation"])

    def test_matrix_question_bank_has_scoped_difficulty_types_and_real_visual(self):
        subject="Линейная и высшая алгебра"; topic="Матрицы и определители"
        pool=load_questions_for_topic(subject,topic)
        self.assertEqual(len(pool),15)
        self.assertEqual({q.difficulty for q in pool},{"easy","medium","hard"})
        self.assertEqual(len({q.id for q in pool}),15)
        self.assertTrue(all(q.subject==subject and q.topic==topic for q in pool))
        self.assertTrue(any(q.visualization and q.visualization["kind"]=="matrix_transform" for q in pool))
        self.assertTrue(check_question_answer(pool[0],pool[0].expected_answer))
        choice=next(q for q in pool if q.answer_type=="choice")
        self.assertTrue(check_question_answer(choice,choice.expected_answer))
        self.assertFalse(check_question_answer(choice,"not-an-option"))

    def test_inverse_matrix_question_bank_has_scoped_difficulty_types_and_real_visual(self):
        subject="Линейная и высшая алгебра"; topic="Обратные матрицы"
        pool=load_questions_for_topic(subject,topic)
        self.assertEqual(len(pool),15)
        self.assertEqual({q.difficulty for q in pool},{"easy","medium","hard"})
        self.assertEqual(len({q.id for q in pool}),15)
        self.assertTrue(all(q.subject==subject and q.topic==topic for q in pool))
        self.assertTrue(any(q.visualization and q.visualization["kind"]=="matrix_transform" for q in pool))
        for question in pool:
            self.assertTrue(check_question_answer(question,question.expected_answer))
        multi=[q for q in pool if q.answer_type=="multi_choice"]
        self.assertGreaterEqual(len(multi),1)
        for q in multi:
            expected_ids=q.expected_answer.split("|")
            self.assertTrue(check_question_answer(q,expected_ids))
            wrong_id=next(opt["id"] for opt in q.options if opt["id"] not in expected_ids)
            self.assertFalse(check_question_answer(q,[expected_ids[0],wrong_id]))
            self.assertFalse(check_question_answer(q,[expected_ids[0]]))

    def test_exam_pool_is_subject_scoped_and_ready_for_every_discipline(self):
        for subject in SUBJECTS:
            pool=questions_for_subject(subject["name"])
            with self.subTest(subject=subject["name"]):
                self.assertTrue(all(q.subject==subject["name"] for q in pool))
                selected=select_exam_questions(pool)
                self.assertEqual(len(selected),15)
                self.assertEqual(len({question.id for question in selected}),15)
                self.assertGreaterEqual(len({question.topic for question in selected}),2)

class PersistenceTests(unittest.TestCase):
    def setUp(self): self.db=Database(":memory:")
    def tearDown(self): self.db.conn.close()
    def test_attempt_progress_xp_and_error_history(self):
        self.db.record_attempt("Анализ","Производные","x^2","2x","2x",True)
        self.db.record_attempt("Анализ","Производные","x^3","2x","3x²",False)
        stats=self.db.summary(); self.assertEqual(stats["attempts"],2); self.assertEqual(stats["correct"],1); self.assertEqual(stats["errors"],1)
        self.assertEqual(self.db.profile()["xp"],15)  # Practice and first-correct achievement.

    def test_unique_question_progress_retries_skips_denominator_and_restart(self):
        import tempfile
        from database.db import Database
        path=tempfile.mktemp(suffix=".sqlite3")
        db=Database(path)
        ids=["local-1","cloud-1","local-2"]
        submit=lambda qid,answer,correct:db.record_attempt("A","T",qid,answer,"yes",correct,
            question_id=qid,topic_question_ids=ids)
        state_key="topic_question_progress:a:t"
        submit(ids[0],"yes",True);self.assertEqual(sum(db.get_json_setting(state_key).values()),1)
        submit(ids[0],"yes",True);self.assertEqual(sum(db.get_json_setting(state_key).values()),1)
        submit(ids[0],"no",False);self.assertEqual(sum(db.get_json_setting(state_key).values()),0)
        submit(ids[1],"no",False);self.assertEqual(sum(db.get_json_setting(state_key).values()),0)
        submit(ids[1],"yes",True);self.assertEqual(sum(db.get_json_setting(state_key).values()),1)
        submit(ids[2],"",False);self.assertEqual(sum(db.get_json_setting(state_key).values()),1)
        db.conn.close();db=Database(path)
        row=db.conn.execute("select correct,attempts from progress where subject='A'").fetchone()
        self.assertEqual((row["correct"],row["attempts"]),(0,0))
        self.assertEqual(db.get_json_setting("topic_question_total:"+__import__('core.lesson_ids',fromlist=['stable_id']).stable_id('A')+":"+__import__('core.lesson_ids',fromlist=['stable_id']).stable_id('T')),3)
        gate=db.topic_completion_status("A","T")
        self.assertEqual(gate["accuracy"],33)
        self.assertTrue(gate["missing"])
        db.conn.close()

    def test_legacy_progress_is_preserved_without_fabricated_question_ids(self):
        self.db.record_attempt("A","T","old prompt","answer","expected",True)
        before=self.db.conn.execute("SELECT correct,attempts FROM progress WHERE subject='A'").fetchone()
        self.db.record_attempt("A","T","new prompt","answer","expected",True,question_id="published-q",
                               topic_question_ids=["published-q","local-q"])
        row=self.db.conn.execute("SELECT correct,attempts FROM progress WHERE subject='A'").fetchone()
        state=self.db.get_json_setting("topic_question_progress:a:t")
        self.assertEqual(state,{"published-q":True})
        self.assertEqual(row["correct"],before["correct"])
        self.assertEqual(row["attempts"],before["attempts"])
        self.assertEqual(self.db.get_json_setting("topic_question_total:a:t"),2)
    def test_topic_xp_is_awarded_only_once(self):
        self.db.record_attempt("Анализ","Пределы","lim","1","1",True)
        first = self.db.complete_topic("Анализ","Пределы")
        balance = self.db.profile()["xp"]
        second = self.db.complete_topic("Анализ","Пределы")
        self.assertTrue(first["completed"] and first["xp_awarded"])
        self.assertFalse(second["completed"] or second["xp_awarded"])
        self.assertEqual(self.db.profile()["xp"],balance)
    def test_topic_reward_survives_reset_and_recompletion(self):
        self.db.record_attempt("Анализ", "Пределы", "lim", "1", "1", True)
        self.db.complete_topic("Анализ", "Пределы")
        self.db.reset_topic("Анализ", "Пределы")
        self.assertIsNone(self.db.conn.execute("SELECT 1 FROM progress WHERE subject=? AND topic=?", ("Анализ", "Пределы")).fetchone())
        self.assertEqual(self.db.summary()["attempts"], 0)
        self.assertFalse(self.db.complete_topic("Анализ", "Пределы")["completed"])
        self.db.record_attempt("Анализ", "Пределы", "lim", "1", "1", True)
        balance = self.db.profile()["xp"]
        result = self.db.complete_topic("Анализ", "Пределы")
        self.assertTrue(result["completed"])
        self.assertFalse(result["xp_awarded"])
        self.assertEqual(self.db.profile()["xp"], balance)
        self.assertFalse(self.db.complete_topic("Анализ", "Пределы")["xp_awarded"])
        self.assertEqual(self.db.profile()["xp"], balance)
    def test_legacy_completed_topic_is_not_rewarded_again_after_reset(self):
        with self.db.conn:
            self.db.conn.execute("INSERT INTO progress(subject,topic,completed) VALUES(?,?,1)", ("Анализ", "Старый раздел"))
            self.db.conn.execute("UPDATE profile SET xp=20 WHERE id=1")
        self.db.reset_topic("Анализ", "Старый раздел")
        result = self.db.complete_topic("Анализ", "Старый раздел")
        self.assertFalse(result["completed"])
        self.assertFalse(result["xp_awarded"])
        self.assertEqual(self.db.profile()["xp"], 20)
    def test_note_persists_and_searches(self):
        self.db.save_note(None,"Алгебра","Матрицы","Определитель","ad-bc")
        self.assertEqual(len(self.db.notes("Определитель")),1)
        note_id=self.db.notes()[0]["id"]; self.db.delete_note(note_id); self.assertEqual(len(self.db.notes()),0)
    def test_reset_only_selected_topic(self):
        self.db.record_attempt("Алгебра","Матрицы","det","0","1",False)
        self.db.record_attempt("Анализ","Пределы","lim","2","2",True)
        self.db.reset_topic("Алгебра","Матрицы")
        self.assertEqual(self.db.summary()["attempts"],1)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM progress WHERE subject='Анализ'").fetchone()[0],1)
    def test_exam_history_persists(self):
        exam_id=self.db.save_exam("Алгебра",4,5,4,[{"prompt":"det","correct":True}],"2026-01-01T12:00:00+00:00")
        self.assertEqual(self.db.last_exam("Алгебра")["grade"],4)
        self.db.save_exam("Анализ",2,5,2,[{"prompt":"lim","correct":False}],"2026-01-02T12:00:00+00:00")
        self.assertEqual(len(self.db.exam_history("Алгебра")),1)
        self.assertEqual(self.db.exam_by_id(exam_id)["subject"],"Алгебра")

    def test_xp_award_and_pet_update_use_existing_profile_schema(self):
        self.assertEqual(self.db.profile()["pet"],"Луми")
        self.db.award_xp(100); self.db.update_pet("Искра")
        self.assertEqual(self.db.profile()["xp"],100)
        self.assertEqual(self.db.profile()["pet"],"Искра")

class UiStabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.db = Database(":memory:")
        self.window = MainWindow(self.db)

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self.db.conn.close()

    def open_topic(self, subject, topic):
        self.window.show_topic(subject, topic)
        for _ in range(10):
            self.app.processEvents()
            if (subject, topic) in self.window.topic_pages:
                break
        self.assertIn((subject, topic), self.window.topic_pages)

    def open_page(self, key):
        self.window._open_named_page(key)
        for _ in range(10):
            self.app.processEvents()
            if key in self.window.pages:
                break
        self.assertIn(key, self.window.pages)

    def test_settings_save_apply_themes_scale_animations_sound_and_local_account_state(self):
        self.open_page("settings")
        settings=self.window.settings_workspace
        settings.theme.setCurrentIndex(settings.theme.findData("light"))
        self.assertEqual(load_preferences(self.db)["theme"],"light")
        self.assertIn("#f4f6fa",self.app.styleSheet())
        self.assertIn("#ffffff",self.app.styleSheet())
        self.open_page("fib")
        fib_tabs=self.window.pages["fib"].findChild(QTabWidget)
        fib_tabs.setCurrentIndex(next(i for i in range(fib_tabs.count()) if "Золотое сечение" in fib_tabs.tabText(i)))
        self.app.processEvents()
        self.assertTrue(all(axes.get_facecolor()[:3]==(0.9568627450980393,0.9647058823529412,0.9803921568627451) for axes in self.window.pages["fib"].findChild(FibonacciGoldenWidget).figure.axes))
        settings.scale.setCurrentIndex(settings.scale.findData(125)); settings.text_size.setValue(16)
        self.assertIn("scale",load_preferences(self.db)); self.assertIn("font-size:20px",self.app.styleSheet())
        settings.transition.setChecked(False); settings.rewards.setChecked(False)
        self.assertFalse(load_preferences(self.db)["transition_animations"])
        self.assertFalse(load_preferences(self.db)["reward_animations"])
        with patch.object(self.window.sound_manager,"play") as play:
            settings.preview_buttons["correct"].click(); play.assert_called_once_with("correct")
        self.assertFalse(self.window.online_client.has_session())
        self.assertTrue(self.window.profile_button.isEnabled())
        xp=self.db.profile()["xp"]
        second=MainWindow(self.db)
        second._open_named_page("settings"); self.app.processEvents()
        self.assertEqual(second.preferences["theme"],"light")
        self.assertEqual(second.settings_workspace.scale.currentData(),125)
        self.assertEqual(self.db.profile()["xp"],xp)
        second.close(); self.app.processEvents()

    def test_automatic_theme_resolves_system_scheme_and_preferences_are_bounded(self):
        self.assertEqual(resolve_theme("auto",system_dark=True),"dark")
        self.assertEqual(resolve_theme("auto",system_dark=False),"light")
        self.open_page("settings")
        settings=self.window.settings_workspace; settings.theme.setCurrentIndex(settings.theme.findData("system"))
        self.window.apply_ui_preferences()
        self.assertIn("#071019" if self.window._system_uses_dark_theme() else "#f4f6fa",self.app.styleSheet())
        css=build_stylesheet("dark",150,18)
        self.assertIn("font-size:27px",css)

    def test_topic_navigation_has_only_primary_tabs_and_embeds_matrix_map(self):
        self.open_topic("Линейная и высшая алгебра", "Матрицы и определители")
        tabs = self.window.stack.currentWidget().findChild(QTabWidget)
        labels = [tabs.tabText(index) for index in range(tabs.count())]
        self.assertEqual([label.split()[-1] for label in labels], ["Теория", "Практика", "Запоминание", "AI-практика", "Экзамен"])
        self.assertFalse(any("Визуализация" in label or "Самопроверка" in label for label in labels))
        theory = tabs.widget(0)
        self.assertTrue(theory.findChildren(MatrixTransformWidget))

    def test_practice_includes_self_check_feedback_and_explanations(self):
        self.open_topic("Линейная и высшая алгебра", "Матрицы и определители")
        tabs = self.window.stack.currentWidget().findChild(QTabWidget)
        index=next(i for i in range(tabs.count()) if tabs.tabText(i)=="Практика")
        tabs.setCurrentIndex(index); self.app.processEvents()
        practice=tabs.widget(index).findChild(AssessmentSessionWidget)
        self.assertIsNotNone(practice)
        self.assertIsNotNone(practice.hint_button)
        self.assertIn("Результат будет известен после завершения",practice.answer_status.text())
        practice.answers[practice.questions[0].id]="неверный ответ"
        practice.finish_session()
        practice.findChild(AssessmentResultWidget).show_detail(0)
        explanation=practice.result["items"][0]["explanation"].strip()
        self.assertTrue(explanation and any(explanation in widget._source for widget in practice.findChildren(MathTextWidget)))

    def test_wrong_and_skipped_practice_items_are_saved_for_targeted_review(self):
        subject, topic = "Линейная и высшая алгебра", "Матрицы и определители"
        questions = questions_for_topic(subject, topic)[:2]
        session = AssessmentSessionWidget(self.db, questions, mode="practice", subject=subject, topic=topic)
        first=session.questions[0]
        session.answers[first.id]="wrong"
        session.answers[session.questions[1].id]=""
        session.finish_session()
        saved=AssessmentStore(self.db).mistakes(session_id=session.result["session_id"])
        self.assertEqual(len(saved),2)
        self.assertEqual({row["status"] for row in saved},{"open"})
        self.assertEqual({row["topic"] for row in saved},{topic})
        session.timer.stop(); session.autosave_timer.stop(); session.deleteLater(); self.app.processEvents()

    def test_unregistered_topic_game_is_hidden_but_fibonacci_game_remains(self):
        self.open_topic("Линейная и высшая алгебра", "Обратные матрицы")
        topic_tabs = self.window.stack.currentWidget().findChild(QTabWidget)
        self.assertFalse(any("Игры" in topic_tabs.tabText(i) for i in range(topic_tabs.count())))
        fib = self.window.fibonacci_page()
        fib_tabs=fib.findChild(QTabWidget)
        fib_tabs.setCurrentIndex(next(i for i in range(fib_tabs.count()) if "Игра 2584" in fib_tabs.tabText(i)))
        self.app.processEvents()
        self.assertTrue(fib.findChildren(FibonacciGame))

    def test_matrix_viewport_is_bounded_and_zoom_changes_coordinate_limits(self):
        widget = MatrixTransformWidget()
        viewport = widget.viewport
        ax = viewport.axes[0]
        old_height = widget.height()
        old_width = ax.get_xlim()[1] - ax.get_xlim()[0]
        viewport.zoom(0.5)
        self.assertAlmostEqual((ax.get_xlim()[1] - ax.get_xlim()[0]), old_width * 0.5)
        self.assertEqual(widget.height(), old_height)
        self.assertLessEqual(viewport.maximumHeight(), 440)
        viewport.reset_view()
        self.assertIn("100%", viewport.scale_label.text())

    def test_math_lab_canvas_and_short_memory_card_are_compact(self):
        lab = self.window.lab_page()
        workspace = lab.findChild(MathLabWidget)
        self.assertEqual(workspace.tabs.count(),4)
        self.assertEqual([workspace.tabs.tabText(i).split()[-1] for i in range(3)], ["График","Поверхность","Вычисления"])
        self.assertIn("Геометрия",workspace.tabs.tabText(3))
        viewports = workspace.findChildren(type(workspace.viewports[0]))
        self.assertEqual(len(viewports),2)
        self.assertTrue(all(viewport.maximumHeight() <= 440 for viewport in viewports))
        workspace.tabs.setCurrentIndex(3); self.app.processEvents()
        geometry=workspace.geometry3d
        self.assertIsInstance(geometry,Geometry3DWidget)
        self.assertLessEqual(geometry.canvas.height(),386)
        lesson = self.window.lesson_loader.load("Линейная и высшая алгебра", "Матрицы и определители")
        memory = self.window._memory_widget("Матрицы и определители", lesson)
        card = next(child for child in memory.findChildren(QFrame) if child.objectName() == "Card")
        self.assertEqual(card.minimumHeight(), 0)

    def test_loading_facts_are_curated_by_subject_and_topic(self):
        self.window.show_topic("Линейная и высшая алгебра", "Матрицы и определители")
        self.assertIn("Матрицы и определители", self.window.page_loading.title.text())
        self.assertIn(self.window.page_loading.fact.text(), self.window.page_loading.FACTS)
        self.assertEqual(self.window.page_loading.progress.maximum(), 0)
        self.app.processEvents()
        self.window.show_topic("Аналитическая геометрия", "Эллипс")
        self.assertIn("Эллипс", self.window.page_loading.title.text())

    def test_minimum_window_sizes_are_supported(self):
        self.open_topic("Линейная и высшая алгебра", "Матрицы и определители")
        topic_page=self.window.stack.currentWidget()
        self.open_page("profile")
        self.window.stack.setCurrentWidget(topic_page); self.window.show()
        tabs = topic_page.findChild(QTabWidget)
        viewport = tabs.widget(0).findChild(MatrixTransformWidget).viewport
        for width, height in ((760, 560), (1024, 768), (1366, 768), (1440, 900), (1920, 1080)):
            self.window.resize(width, height)
            self.app.processEvents()
            self.assertGreaterEqual(self.window.width(), width)
            self.assertGreaterEqual(self.window.height(), height)
            self.assertGreater(self.window.stack.width(), 0)
            if width == 1920:
                self.assertGreater(self.window.stack.width(),1100)  # AI panel remains open.
            self.assertLessEqual(viewport.height(), 440)
            self.assertLessEqual(viewport.canvas.height(), 406)
            # The Fibonacci page contains controls and explanatory notes, so at
            # the smallest viewport it may scroll for real content. Short pages
            # must remain compact and fit without artificial height.
            for key in ("home", "profile"):
                self.window.stack.setCurrentWidget(self.window.pages[key])
                self.app.processEvents()
                scrollbar=self.window.pages[key].verticalScrollBar()
                if key=="home":
                    self.assertEqual(scrollbar.maximum(),0, f"Лишняя прокрутка на {key} при {width}×{height}")
                else:
                    if width==760:self.assertGreater(scrollbar.maximum(),0)
                    scrollbar.setValue(scrollbar.maximum())
                    self.assertEqual(scrollbar.value(),scrollbar.maximum())
            self.open_page("lab")
            self.window.stack.setCurrentWidget(self.window.pages["lab"]); self.app.processEvents()
            lab_scroll=self.window.pages["lab"].verticalScrollBar().maximum()
            lab=self.window.pages["lab"].findChild(MathLabWidget)
            lab.tabs.setCurrentIndex(3); self.app.processEvents()
            geometry=lab.geometry3d
            self.assertLessEqual(geometry.canvas.height(),386)
            if width==760: self.assertLessEqual(geometry.canvas.height(),256)
            self.assertLess(lab_scroll,1000)
            lab_bar=self.window.pages["lab"].verticalScrollBar()
            lab_bar.setValue(lab_scroll)
            self.assertEqual(lab_bar.value(),lab_scroll)

    def test_topic_practice_stays_in_viewport_at_windowed_and_maximized_sizes(self):
        self.open_topic("Линейная и высшая алгебра", "Матрицы и определители")
        topic_tabs=next(t for t in self.window.stack.currentWidget().findChildren(QTabWidget)
                        if any(t.tabText(i)=="Теория" for i in range(t.count())))
        practice_index=next(i for i in range(topic_tabs.count()) if topic_tabs.tabText(i)=="Практика")
        topic_tabs.setCurrentIndex(practice_index); self.app.processEvents()
        practice=topic_tabs.widget(practice_index)
        session=practice.findChild(AssessmentSessionWidget)
        self.assertIsNotNone(session)
        self.window.show()
        for width,height in ((760,560),(1024,768),(1366,768),(1440,900),(1920,1080)):
            self.window.resize(width,height); self.app.processEvents()
            self.assertTrue(session.isVisible())
            self.assertLess(session.title.geometry().top(),40)
            self.assertLess(session.splitter.geometry().top(),350)
            self.assertGreaterEqual(session.splitter.widget(1).width(),160)
            self.assertLess(session.question_title.geometry().top(),100)
        self.window.showMaximized(); self.app.processEvents()
        self.assertTrue(self.window.isMaximized())
        self.window.showNormal(); self.window.resize(1920,1080); self.app.processEvents()
        self.assertGreater(self.window.stack.width(),self.window.sidebar.width()*2)
        self.assertLess(session.splitter.geometry().top(),350)
        self.window.showNormal()

    def test_math_lab_splitters_use_wide_ratio_and_stack_on_narrow_windows(self):
        page=self.window.lab_page(); workspace=page.findChild(MathLabWidget)
        page.resize(1520,850); page.show()
        workspace.resize(1500,800); self.app.processEvents()
        self.assertEqual(workspace.splitter.orientation().name,"Horizontal")
        self.assertEqual(len(workspace.splitters),3)
        for index in range(4):
            workspace.tabs.setCurrentIndex(index); self.app.processEvents()
            splitter=workspace.splitters[index] if index<3 else workspace.geometry3d.splitter
            left_width,right_width=splitter.sizes()
            self.assertGreater(right_width,left_width)
            self.assertGreaterEqual(right_width/(left_width+right_width),.65)
            self.assertLessEqual(right_width/(left_width+right_width),.75)
        page.resize(660,800); self.app.processEvents()
        self.assertEqual(workspace.splitter.orientation().name,"Vertical")
        self.assertTrue(all(splitter.orientation().name=="Vertical" for splitter in workspace.findChildren(QSplitter)))

    def test_geometry_3d_tab_reacts_to_parameters_toggles_and_camera(self):
        page=self.window.lab_page(); workspace=page.findChild(MathLabWidget)
        workspace.tabs.setCurrentIndex(3); self.app.processEvents(); widget=workspace.geometry3d
        workspace.tabs.setCurrentWidget(widget); self.app.processEvents()
        self.assertEqual(widget.model.name,"Квадрат")
        widget.plane.setCurrentText("YZ"); self.app.processEvents()
        self.assertTrue(all(abs(point[0])<1e-8 for point in widget.model.vertices))
        widget.category.setCurrentIndex(1); self.app.processEvents()
        widget.shape.setCurrentText("Куб"); self.app.processEvents()
        self.assertEqual((len(widget.model.vertices),len(widget.model.edges),len(widget.model.faces)),(8,12,6))
        old_height=widget.canvas.height()
        widget.parameter_fields["side"].setValue(4); self.app.processEvents()
        self.assertIn("S = 6a² = 96",dict(widget.model.properties)["Площадь поверхности"])
        self.assertEqual(widget.canvas.height(),old_height)
        self.assertLessEqual(widget.model.vertices[:,0].max(),widget.axes.get_xlim3d()[1])
        old_range=widget.axes.get_xlim3d()[1]-widget.axes.get_xlim3d()[0]
        widget.zoom_in.click()
        self.assertLess(widget.axes.get_xlim3d()[1]-widget.axes.get_xlim3d()[0],old_range)
        widget.reset_view.click()
        self.assertAlmostEqual(widget.axes.get_xlim3d()[1]-widget.axes.get_xlim3d()[0],2*4*.68)
        widget.show_faces.setChecked(False); self.assertFalse(widget.show_faces.isChecked())
        widget.wireframe.setChecked(True); self.assertTrue(widget.wireframe.isChecked())
        widget.face.setCurrentIndex(2); self.assertEqual(widget.face.currentIndex(),2)
        widget.show_axes.setChecked(False)
        self.assertEqual(widget.axes.get_xlabel(),"")
        self.assertTrue(widget.show_grid.isChecked())

    def test_every_geometry_catalog_item_renders_in_the_3d_viewport(self):
        page=self.window.lab_page(); workspace=page.findChild(MathLabWidget)
        workspace.tabs.setCurrentIndex(3); self.app.processEvents(); widget=workspace.geometry3d
        for category,names in ((0,SHAPES[:4]),(1,SHAPES[4:])):
            widget.category.setCurrentIndex(category); self.app.processEvents()
            for name in names:
                widget.shape.setCurrentText(name); self.app.processEvents()
                self.assertEqual(widget.model.name,name)
                self.assertIn("Модель обновлена",widget.render_status.text())
                self.assertTrue(widget.axes.name=="3d")
                self.assertGreaterEqual(widget.canvas.maximumHeight(),widget.canvas.height())

    def test_step_solver_ui_reveals_steps_copies_answer_and_stores_history(self):
        page=self.window.lab_page(); workspace=page.findChild(MathLabWidget); workspace.tabs.setCurrentIndex(2)
        workspace.operation.setCurrentIndex(workspace.operation.findData("linear_equation"))
        workspace.input.setPlainText("2*x + 5 = 13"); workspace.solve_button.click(); self.app.processEvents()
        self.assertEqual(workspace.current_solution.result,"x = 4")
        self.assertEqual(len(workspace.step_cards),3)
        self.assertTrue(workspace.step_cards[1].isHidden())
        workspace.next_step.click(); self.assertFalse(workspace.step_cards[1].isHidden())
        workspace.show_all.click(); self.assertTrue(all(not card.isHidden() for card in workspace.step_cards))
        workspace.copy_button.click(); self.assertEqual(self.app.clipboard().text(),"x = 4")
        self.assertEqual(workspace.history.count(),1)
        self.assertIsNotNone(self.db.conn.execute("SELECT 1 FROM settings WHERE key=?",(workspace.HISTORY_KEY,)).fetchone())
        workspace.operation.setCurrentIndex(workspace.operation.findData("simplify"))
        workspace._load_history(workspace.history.item(0))
        self.assertEqual(workspace.operation.currentData(),"linear_equation")

    def test_work_area_uses_full_width_for_topics_exam_and_profile_at_1920(self):
        self.window.resize(1920,1080); self.window.show(); self.app.processEvents()
        self.window.preferences["transition_animations"]=False
        self.window.toggle_ai_panel(); self.app.processEvents()
        self.assertGreater(self.window.stack.width(),1500)
        self.open_topic("Линейная и высшая алгебра","Матрицы и определители"); self.app.processEvents()
        self.assertGreater(self.window.stack.currentWidget().width(),1500)
        tabs=self.window.stack.currentWidget().findChild(QTabWidget)
        practice=next(tabs.widget(i) for i in range(tabs.count()) if tabs.tabText(i).endswith("Практика"))
        tabs.setCurrentWidget(practice); self.app.processEvents()
        self.assertGreater(practice.width(),1400)
        self.window.show_exam("Линейная и высшая алгебра"); self.app.processEvents()
        self.assertGreater(self.window.stack.currentWidget().viewport().width(),1500)
        self.open_page("profile"); self.app.processEvents()
        self.assertGreater(self.window.pages["profile"].viewport().width(),1500)

    def test_stats_can_be_refreshed_repeatedly(self):
        self.open_page("stats")
        for _ in range(8):
            self.window.refresh_stats()
            self.app.processEvents()
        self.assertGreater(self.window.stats_content.count(), 0)

    def test_notes_can_be_searched_and_refreshed_repeatedly(self):
        for index in range(3):
            self.db.save_note(None, "Алгебра", "Матрицы", f"Запись {index}", "Определитель матрицы")
        page = self.window.notes_page()
        search = page.findChild(QLineEdit)
        self.assertIsNotNone(search)
        scroll = page.findChild(QScrollArea)
        grid = scroll.widget().layout()
        for query in ("", "Запись 1", "Определитель", "нет совпадений", ""):
            search.setText(query)
            self.app.processEvents()
            self.assertGreater(grid.count(), 0)

    def test_unprepared_topic_has_no_practice_or_test_fallback(self):
        subject = SUBJECTS[0]["name"]
        topic = "Тема без подготовленного банка"
        before = self.db.summary()["attempts"]
        practice = self.window.practice_widget(subject, topic)
        check = self.window.self_check_widget(subject, topic)
        self.assertTrue(any("Банк заданий" in label.text() for label in practice.findChildren(QLabel)))
        self.assertTrue(any("Банк вопросов" in label.text() for label in check.findChildren(QLabel)))
        self.assertFalse(any(button.isVisible() for button in practice.findChildren(QPushButton)))
        self.assertFalse(any(button.isVisible() for button in check.findChildren(QPushButton)))
        self.assertEqual(self.db.summary()["attempts"], before)

    def test_math_lab_rejects_untrusted_coordinate_input(self):
        page = self.window.lab_page()
        workspace = page.findChild(MathLabWidget); workspace.tabs.setCurrentIndex(2)
        operation = workspace.operation; operation.setCurrentIndex(operation.findData("substitution"))
        workspace.input.setPlainText("__import__('os').getcwd()")
        workspace.solve_button.click()
        self.app.processEvents()
        self.assertTrue(any("Допустимы" in label.text() or "разобрать" in label.text() for label in workspace.solution_body.findChildren(QLabel)))

    def test_practice_answers_are_deferred_persisted_and_navigation_covers_all_15(self):
        subject="Линейная и высшая алгебра"; topic="Матрицы и определители"
        questions=questions_for_topic(subject,topic)
        page=AssessmentSessionWidget(self.db,questions,mode="practice",subject=subject,topic=topic)
        ids={q.id for q in page.questions}
        self.assertEqual(len(ids),15)
        for index in range(15):
            page.go_to(index)
            question=page.questions[index]
            if isinstance(page.answer_field.input_control,QLineEdit):
                page.answer_field.input_control.setText(question.expected_answer)
            elif isinstance(page.answer_field.input_control,list):
                control=next(button for button in page.answer_field.input_control if str(button.property("answer_id"))==question.expected_answer)
                control.setChecked(True)
        self.assertEqual(page.index,14)
        self.assertEqual(len(page.answers),15)
        self.assertFalse(any(label.text().startswith(("✓", "✗", "Правильный ответ")) for label in page.findChildren(QLabel)))
        page.go_to(0)
        self.assertTrue(page.answer_field.answer())
        self.assertEqual(page.store.load_session("practice",subject,topic)["current_index"],0)
        page.deleteLater(); self.app.processEvents()

    def test_pet_profile_and_top_bar_share_xp_level_and_selected_pet(self):
        self.db.award_xp(99); self.window.refresh_chrome(); self.open_page("profile")
        self.assertIn("ещё 1 XP",self.window.profile_status.text())
        def select_pet():
            dialog=self.app.activeModalWidget()
            self.assertIsNotNone(dialog)
            next(button for button in dialog.findChildren(QPushButton) if button.text()=="Искра").click()
            next(button for button in dialog.findChildren(QPushButton) if button.text()=="Сохранить выбор").click()
        QTimer.singleShot(0,select_pet)
        self.window.show_pet_picker()
        self.assertEqual(self.db.profile()["pet"],"Искра")
        self.assertIn("Искра",self.window.profile_page_pet.text())
        self.assertEqual(self.window.ai_chat.pet_name,"Искра")
        self.db.award_xp(1); self.window.refresh_chrome(); self.window.refresh_profile_page()
        self.assertIn("100 XP",self.window.profile_status.text())
        self.assertIn("уровень 2",self.window.profile_label.text())
        self.assertEqual(self.window.profile_progress.value(),0)

    def test_matrix_visual_widget_uses_sliders_and_renders_expected_transform(self):
        widget=MatrixTransformWidget()
        self.assertEqual(widget.matrix.tolist(),[[1.5,0.0],[0.0,1.0]])
        self.assertIn("det(A) = 1.50",widget.description.text())
        widget.sliders[0].setValue(20)
        self.assertAlmostEqual(widget.matrix[0,0],2.0)
        self.assertIn("det(A) = 2.00",widget.description.text())

    def test_exam_visual_questions_results_and_subject_specific_lock(self):
        subject="Линейная и высшая алгебра"
        pool=load_questions_for_topic(subject,"Матрицы и определители")
        visual=next(question for question in pool if question.visualization)
        selected=[visual]+[question for question in pool if question.id!=visual.id][:4]
        exam=ExamPage(self.db,subject,on_xp_changed=self.window.refresh_chrome,question_provider=lambda _subject:selected,question_count=5,minimum_topics=1)
        exam.start_exam()
        exam.show(); self.app.processEvents()
        self.assertEqual(len(exam.questions),5)
        self.assertEqual(len({question.id for question in exam.questions}),5)
        self.assertTrue(exam.session_widget.timer.isActive())
        visual_index=next(index for index,question in enumerate(exam.questions) if question.visualization)
        exam.session_widget.go_to(visual_index)
        self.assertEqual(exam.session_widget.questions[visual_index].visualization["kind"],"matrix_transform")
        visual_host=QWidget(); visual_layout=QVBoxLayout(visual_host)
        _add_question_visual(visual_layout,exam.session_widget.questions[visual_index])
        rendered=visual_layout.itemAt(0).widget()
        self.assertIsInstance(rendered,MatrixTransformWidget)
        self.assertTrue(rendered.description.isHidden())
        live_text=" ".join(label.text() for label in exam.findChildren(QLabel))
        self.assertNotIn("Объяснение:",live_text)
        self.assertNotIn("Подсказка:",live_text)
        for index,question in enumerate(exam.questions):
            exam.session_widget.go_to(index)
            if question.answer_type in {"choice","visual_choice","image_choice"}:
                answer=question.expected_answer if index else next(option["id"] for option in question.options if option["id"]!=question.expected_answer)
                control=next(button for button in exam.session_widget.findChildren(QRadioButton) if button.property("answer_id")==answer)
                control.setChecked(True)
            else:
                field=exam.session_widget.findChild(QLineEdit)
                field.setText(question.expected_answer if index else "wrong")
            if index<len(exam.questions)-1: exam.session_widget.go_to(index+1)
        exam.finish_exam()
        row=self.db.last_exam(subject)
        self.assertEqual(row["total"],5)
        self.assertEqual(row["correct"],4)
        self.assertEqual(len(self.db.exam_history(subject)),1)
        self.assertEqual(self.db.profile()["xp"],90)  # Exam reward and two earned milestones.
        self.assertIn("90 XP",self.window.profile_status.text())
        result_text=" ".join(label.text() for label in exam.findChildren(QLabel))
        self.assertIn("Ошибки",result_text)
        exam.findChild(AssessmentResultWidget).show_detail(0)
        explanation=exam.session_widget.result["items"][0]["explanation"].strip()
        self.assertTrue(explanation and any(explanation in widget._source for widget in exam.findChildren(MathTextWidget)))
        self.assertIn("Следующая попытка",result_text)
        exam.session_widget.timer.stop(); exam.session_widget.autosave_timer.stop()
        exam.refresh_gate()
        self.assertFalse(exam.start_button.isEnabled())
        other_pool=[Question(f"other-{i}","Математический анализ",f"Тема {i%2}",f"Задание {i}","numeric",str(i),"Объяснение") for i in range(15)]
        other=ExamPage(self.db,"Математический анализ",question_provider=lambda _subject:other_pool)
        self.assertTrue(other.start_button.isEnabled())
        self.assertGreater(len(other.db.exam_history("Линейная и высшая алгебра")),0)
        other.deleteLater(); exam.deleteLater(); self.app.processEvents()

    def test_exam_for_prepared_subject_uses_authored_questions(self):
        page=ExamPage(self.db,"Теория вероятностей и статистика")
        text=" ".join(label.text() for label in page.findChildren(QLabel))
        self.assertTrue(any(label.text().startswith("Доступно ") for label in page.findChildren(QLabel)))
        self.assertTrue(any("15" in label.text() for label in page.findChildren(QLabel)))
        self.assertTrue(page.start_button.isEnabled())
        self.assertEqual(len(page._pool()), 24)
        self.assertEqual(len({item.id for item in page._pool()}), 24)
        self.assertGreaterEqual(len({item.topic for item in page._pool()}), 2)

    def test_legacy_exam_history_without_new_question_fields_remains_reviewable(self):
        exam_id=self.db.save_exam("Линейная и высшая алгебра",1,1,3,[{"prompt":"Старое задание","answer":"2","correct":True}],"2025-01-01T12:00:00+00:00")
        page=ExamPage(self.db,"Линейная и высшая алгебра")
        result=page.review_exam(exam_id)
        self.assertIsInstance(result,AssessmentResultWidget)
        self.assertTrue(any("Старое задание" in widget._source for widget in result.findChildren(MathTextWidget)))

    def test_exam_sampling_is_subject_scoped_unique_and_spans_available_topics(self):
        subject="Линейная и высшая алгебра"
        pool=[Question(f"q-{i}",subject,f"Тема {i%3}",f"Задание {i}","numeric",str(i),"Объяснение") for i in range(20)]
        pool += [pool[0]]
        selected=select_exam_questions(pool)
        self.assertEqual(len(selected),15)
        self.assertEqual(len({question.id for question in selected}),15)
        self.assertTrue(all(question.subject==subject for question in selected))
        self.assertGreaterEqual(len({question.topic for question in selected}),2)

    def test_confirmation_and_result_counts_include_wrong_and_skipped(self):
        subject,topic="Линейная и высшая алгебра","Матрицы и определители"
        session=AssessmentSessionWidget(self.db,questions_for_topic(subject,topic)[:3],mode="practice",subject=subject,topic=topic)
        first=session.questions[0]
        if first.answer_type in {"choice","visual_choice","image_choice"}:
            next(button for button in session.findChildren(QRadioButton) if button.property("answer_id")==first.expected_answer).setChecked(True)
        else: session.findChild(QLineEdit).setText(first.expected_answer)
        session.go_to(1)
        second=session.questions[1]
        if second.answer_type in {"choice","visual_choice","image_choice"}:
            wrong=next(option["id"] for option in second.options if option["id"]!=second.expected_answer)
            next(button for button in session.findChildren(QRadioButton) if button.property("answer_id")==wrong).setChecked(True)
        else: session.findChild(QLineEdit).setText("definitely wrong")
        prompt=[]
        def accept(dialog):
            prompt.append(dialog.text())
            next(button for button in dialog.buttons() if button.text()=="Завершить").click()
        from unittest.mock import patch
        with patch.object(QMessageBox,"exec",accept): session.confirm_finish()
        self.assertIn("Отвечено: 2 из 3",prompt[0]); self.assertIn("Пропущено: 1",prompt[0])
        result=session.result
        self.assertEqual((result["correct"],result["incorrect"],result["skipped"]),(1,1,1))
        self.assertEqual(result["percent"],33)
        self.assertEqual(result["grade"],2)
        self.assertEqual(len(session.pages.currentWidget().map_buttons),3)
        self.assertTrue(all(button.styleSheet() for button in session.pages.currentWidget().map_buttons))
        session.timer.stop(); session.autosave_timer.stop()

    def test_assessment_history_reopens_and_mistakes_can_be_retried_then_resolved(self):
        subject,topic="Линейная и высшая алгебра","Матрицы и определители"
        session=AssessmentSessionWidget(self.db,questions_for_topic(subject,topic)[:1],mode="practice",subject=subject,topic=topic)
        session.answers[session.questions[0].id]="wrong"; result=session.finish_session()
        store=AssessmentStore(self.db)
        history_record=store.history(mode="practice",subject=subject)[0]
        self.assertEqual(history_record["session_id"],result["session_id"])
        history=AssessmentResultWidget(history_record)
        history.show_detail(0)
        explanation=history_record["items"][0].get("explanation","").strip()
        self.assertTrue(explanation and any(explanation in widget._source for widget in history.findChildren(MathTextWidget)))
        mistakes=MistakesWidget(self.db,subject=subject,topic=topic,session_id=result["session_id"])
        item=next(widget for widget in mistakes.findChildren(QWidget) if widget.__class__.__name__=="MistakeReviewItem")
        question=item.question
        if question.answer_type in {"choice","visual_choice","image_choice"}:
            wrong=next(option["id"] for option in question.options if option["id"]!=question.expected_answer)
            next(button for button in item.findChildren(QRadioButton) if button.property("answer_id")==wrong).setChecked(True)
        else: item.findChild(QLineEdit).setText("still wrong")
        item.check_answer()
        self.assertTrue(item.check.isEnabled())
        self.assertTrue(item.resolve.isHidden())
        if question.answer_type in {"choice","visual_choice","image_choice"}:
            next(button for button in item.findChildren(QRadioButton) if button.property("answer_id")==question.expected_answer).setChecked(True)
        else: item.findChild(QLineEdit).setText(question.expected_answer)
        item.check_answer(); self.assertFalse(item.resolve.isHidden())
        item.resolve_mistake()
        self.assertEqual(store.mistakes(status="open",session_id=result["session_id"]),[])
        session.timer.stop(); session.autosave_timer.stop()

    def test_practice_recovery_and_repeat_make_new_attempt_without_losing_history(self):
        subject,topic="Линейная и высшая алгебра","Матрицы и определители"
        questions=questions_for_topic(subject,topic)[:3]
        first=AssessmentSessionWidget(self.db,questions,mode="practice",subject=subject,topic=topic)
        question=first.questions[0]
        if question.answer_type in {"choice","visual_choice","image_choice"}:
            selected=question.expected_answer
            next(button for button in first.findChildren(QRadioButton) if button.property("answer_id")==selected).setChecked(True)
        else: first.findChild(QLineEdit).setText(question.expected_answer)
        first.go_to(1); saved_id=first.session["session_id"]; first.timer.stop(); first.autosave_timer.stop()
        resumed=AssessmentSessionWidget(self.db,questions,mode="practice",subject=subject,topic=topic)
        self.assertEqual(resumed.session["session_id"],saved_id)
        self.assertEqual(resumed.index,1)
        self.assertTrue(resumed.answers.get(question.id))
        for index,item in enumerate(resumed.questions):
            resumed.go_to(index)
            if item.answer_type in {"choice","visual_choice","image_choice"}:
                next(button for button in resumed.findChildren(QRadioButton) if button.property("answer_id")==item.expected_answer).setChecked(True)
            elif item.answer_type=="multi_choice":
                for control in resumed.findChildren(QCheckBox): control.setChecked(str(control.property("answer_id")) in item.expected_answer.split("|"))
            else: resumed.findChild(QLineEdit).setText(item.expected_answer)
        record=resumed.finish_session(); self.assertEqual(record["correct"],3)
        previous_id=record["session_id"]
        resumed.start_new_session()
        self.assertNotEqual(resumed.session["session_id"],previous_id)
        self.assertEqual(resumed.answers,{})
        self.assertTrue(any(row["session_id"]==previous_id for row in AssessmentStore(self.db).history(mode="practice",subject=subject,topic=topic)))
        history=AssessmentHistoryWidget(AssessmentStore(self.db).history(mode="practice",subject=subject,topic=topic),lambda _row:None,lambda:None)
        self.assertTrue(history.findChildren(QPushButton))
        resumed.timer.stop(); resumed.autosave_timer.stop()

    def test_assessment_splitter_adapts_from_windowed_to_full_width(self):
        subject,topic="Линейная и высшая алгебра","Матрицы и определители"
        session=AssessmentSessionWidget(self.db,questions_for_topic(subject,topic),mode="practice",subject=subject,topic=topic)
        session.resize(760,560); session.show(); self.app.processEvents()
        self.assertEqual(session.splitter.orientation().name,"Vertical")
        session.resize(1920,1080); self.app.processEvents()
        self.assertEqual(session.splitter.orientation().name,"Horizontal")
        self.assertGreater(session.splitter.width(),1500)
        session.timer.stop(); session.autosave_timer.stop(); session.hide()

    def test_assessment_contents_are_top_aligned_and_icons_are_consistent(self):
        subject,topic="Линейная и высшая алгебра","Матрицы и определители"
        session=AssessmentSessionWidget(self.db,questions_for_topic(subject,topic),mode="practice",subject=subject,topic=topic)
        session.resize(1366,768); session.show(); self.app.processEvents()
        index=next(i for i,q in enumerate(session.questions) if not q.visualization)
        session.go_to(index); self.app.processEvents()
        card=session.splitter.widget(0)
        title_top=session.question_title.mapTo(card,QPoint(0,0)).y()
        answer_top=session.answer_host.mapTo(card,QPoint(0,0)).y()
        self.assertLess(title_top,100)
        self.assertGreater(answer_top,title_top)
        self.assertTrue(session.visual_host.isHidden())
        self.assertGreaterEqual(session.answer_host.height(),session.answer_field.sizeHint().height())
        self.assertLess(session.answer_host.height(),220)
        self.assertTrue(all(not self.window.nav.topLevelItem(i).icon(0).isNull() for i in range(6)))
        self.assertEqual(self.window.nav.iconSize().width(),19)
        self.assertFalse(icon("chart_spline").isNull())
        session.shutdown(); session.hide()

    def test_golden_widget_animation_toggles_and_viewport_controls(self):
        widget=FibonacciGoldenWidget(); widget.resize(1440,900); widget.show(); self.app.processEvents()
        for width,height in ((760,560),(1024,768),(1366,768),(1440,900),(1920,1080)):
            widget.resize(width,height); self.app.processEvents()
            self.assertEqual(widget.splitter.orientation().name,"Vertical" if width<1120 else "Horizontal")
            self.assertEqual(widget.viewport.height(),460)
            self.assertLessEqual(widget.canvas.height(),426)
        widget.count_box.setValue(5); widget.build(); widget.timer.stop()
        widget._add_next(); widget._add_next()
        self.assertEqual(widget.visible_count,2)
        self.assertIn("2 / 1",widget.ratio_value.text())
        widget.timer.start(widget._interval()); widget.pause(); self.assertTrue(widget.resume_button.isEnabled())
        widget.resume(); self.assertTrue(widget.timer.isActive())
        widget.timer.stop(); widget.show_numbers.setChecked(False); widget.show_arcs.setChecked(False); widget.show_rectangle.setChecked(False)
        limits=widget.viewport.axes[0].get_xlim(); widget.viewport.zoom(.5)
        self.assertAlmostEqual(widget.viewport.axes[0].get_xlim()[1]-widget.viewport.axes[0].get_xlim()[0],(limits[1]-limits[0])*.5)
        widget.reset(); self.assertEqual(widget.visible_count,0); widget.timer.stop()

    def test_exam_cooldown_persists_when_page_is_recreated_and_is_per_discipline(self):
        subject="Линейная и высшая алгебра"; other_subject="Математический анализ"
        pool=[Question(f"exam-{i}",subject,f"Тема {i%2}",f"Задание {i}","numeric",str(i),"Объяснение") for i in range(15)]
        other_pool=[Question(f"other-{i}",other_subject,f"Раздел {i%2}",f"Задание {i}","numeric",str(i),"Объяснение") for i in range(15)]
        finished=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat(timespec="seconds")
        self.db.save_exam(subject,8,15,3,[{"question_id":"old"}],finished)
        reopened=ExamPage(self.db,subject,question_provider=lambda _subject:pool)
        self.assertFalse(reopened.start_button.isEnabled())
        self.assertTrue(reopened.countdown.text())
        history=reopened.show_history()
        self.assertGreater(len(history.findChildren(QPushButton)),0)
        other=ExamPage(self.db,other_subject,question_provider=lambda _subject:other_pool)
        self.assertTrue(other.start_button.isEnabled())
        reopened.timer.stop(); other.timer.stop()

class LessonArchitectureTests(unittest.TestCase):
    def setUp(self):
        self.loader = LessonLoader()
        self.subjects = self.loader.subjects

    def test_loads_and_preserves_all_seven_legacy_lessons(self):
        self.assertEqual(len(LESSONS), 7)
        for topic, legacy in LESSONS.items():
            subject = next(item for item in self.subjects if topic in item["topics"])
            lesson = self.loader.load(subject["name"], topic)
            with self.subTest(topic=topic):
                self.assertIsNotNone(lesson)
                self.assertEqual(lesson["legacy_source"], {
                    "title": legacy[0], "explanation": legacy[1],
                    "formula": legacy[2], "example": legacy[3],
                })
                self.assertIn(legacy[2], [formula["plain_text"] for formula in lesson["formulas"]])

    def test_demo_matrix_lesson_is_complete_and_covers_requested_sections(self):
        subject = self.subjects[0]
        lesson = self.loader.load(subject["name"], "Матрицы и определители")
        self.assertEqual(lesson["status"], "complete")
        self.assertTrue(lesson["learning_objectives"])
        self.assertTrue(lesson["definition"])
        self.assertTrue(lesson["notations"])
        self.assertTrue(lesson["derivations"])
        self.assertTrue(lesson["examples"][0]["solution_steps"])
        self.assertTrue(lesson["common_mistakes"])
        self.assertTrue(lesson["practice_tasks"])
        self.assertTrue(lesson["self_check"])
        self.assertTrue(any("одной трети" in step for step in lesson["examples"][1]["solution_steps"]))
        self.assertTrue(any("Нулевая матрица" in item["meaning"] for item in lesson["notations"]))
        self.assertEqual(validate_lesson(lesson, self.subjects), [])

    def test_loader_reports_complete_catalog_coverage(self):
        audit = self.loader.audit_catalog()
        self.assertEqual(len(audit["rows"]), sum(len(subject["topics"]) for subject in self.subjects))
        self.assertTrue(all(row["status"] == "complete" for row in audit["rows"]))
        self.assertFalse([issue for issue in audit["issues"] if issue["severity"] == "error"])

    def test_validator_finds_missing_required_field(self):
        lesson = self.loader.load(self.subjects[0]["name"], "Матрицы и определители")
        lesson.pop("explanation")
        issues = validate_lesson(lesson, self.subjects)
        self.assertIn("required_field", {issue["code"] for issue in issues})

    def test_validator_finds_unknown_topic_reference(self):
        lesson = self.loader.load(self.subjects[0]["name"], "Матрицы и определители")
        lesson["topic_id"] = "unknown_topic"
        lesson["id"] = f"{lesson['subject_id']}.unknown_topic"
        issues = validate_lesson(lesson, self.subjects)
        self.assertIn("unknown_topic", {issue["code"] for issue in issues})

    def test_validator_finds_duplicate_lesson_ids(self):
        lesson = self.loader.load(self.subjects[0]["name"], "Матрицы и определители")
        issues = validate_unique_lesson_ids([(Path("first.json"), lesson), (Path("second.json"), dict(lesson))])
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["code"], "duplicate_lesson_id")

    def test_theory_renderer_displays_structured_content_and_formula_widget(self):
        app = QApplication.instance() or QApplication([])
        db = Database(":memory:")
        window = MainWindow(db)
        try:
            lesson = self.loader.load(self.subjects[0]["name"], "Матрицы и определители")
            page = window._theory_widget(self.subjects[0]["name"], lesson["title"], lesson)
            labels = [label.text() for label in page.findChildren(QLabel)]
            self.assertIn("4. Формулы и обозначения", labels)
            self.assertTrue(any("Нулевая матрица" in text for text in labels))
            self.assertTrue(page.findChildren(FormulaWidget))
            self.assertFalse(any(r"\det" in text for text in labels))
        finally:
            window.close(); app.processEvents(); db.conn.close()

    def test_first_discipline_has_eleven_complete_lessons_with_full_contract(self):
        algebra = next(item for item in self.subjects if item["name"] == "Линейная и высшая алгебра")
        self.assertEqual(len(algebra["topics"]), 11)
        for topic in algebra["topics"]:
            lesson = self.loader.load(algebra["name"], topic)
            with self.subTest(topic=topic):
                self.assertIsNotNone(lesson)
                self.assertEqual(lesson["title"], topic)
                self.assertEqual(lesson["status"], "complete")
                self.assertGreaterEqual(len(lesson["examples"]), 2)
                self.assertTrue(lesson["prerequisite_knowledge"])
                self.assertTrue(lesson["practical_applications"])
                self.assertTrue(all(formula["description"] and formula["latex"] for formula in lesson["formulas"]))
                self.assertTrue(all(check.get("explanation") for check in lesson["self_check"]))
                self.assertTrue(lesson.get("summary"))
                self.assertFalse([issue for issue in validate_lesson(lesson, self.subjects) if issue["severity"] == "error"])

    def test_all_first_discipline_lessons_render_in_theory_page(self):
        app = QApplication.instance() or QApplication([])
        db = Database(":memory:")
        window = MainWindow(db)
        algebra = next(item for item in self.subjects if item["name"] == "Линейная и высшая алгебра")
        try:
            for topic in algebra["topics"]:
                lesson = self.loader.load(algebra["name"], topic)
                with self.subTest(topic=topic):
                    page = window._theory_widget(algebra["name"], topic, lesson)
                    labels = [label.text() for label in page.findChildren(QLabel)]
                    self.assertIn("Материал готов", labels)
                    self.assertTrue(page.findChildren(FormulaWidget))
                    self.assertTrue(any("Практическое применение" == label for label in labels))
                    self.assertFalse(any("Формулы для этой темы ещё готовятся." == label for label in labels))
                    page.deleteLater()
            app.processEvents()
        finally:
            window.close(); app.processEvents(); db.conn.close()

if __name__=="__main__": unittest.main()
