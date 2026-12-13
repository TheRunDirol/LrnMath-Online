import {authenticatedApi, byId as $, element, renderLesson, renderQuestion, renderMarkdown} from "./content-ui.js";

let api, items = [], selection = 0, userId, pendingExam, refreshId = 0, topicProgress=[];
const status = $("learn-status");
const result = error => { status.textContent = error ? window.LrnMathErrors.message(error) : ""; };
const segment = value => encodeURIComponent(value);
const storageKey = () => "lrnmath.catalog-exam." + userId;
function saveExam() {
  try { localStorage.setItem(storageKey(), JSON.stringify(pendingExam)); } catch {}
}

async function loadTopics() {
  const id = $("learn-subject").value;
  if (!id) return;
  const payload = await api(`/subjects/${segment(id)}/topics`);
  if ($("learn-subject").value !== id || pendingExam) return;
  $("learn-topic").replaceChildren(...payload.items.map(topic => new Option(topic.name, topic.id)));
  const requestedTopic=new URL(location.href).searchParams.get("topic");
  if(requestedTopic&&payload.items.some(topic=>topic.id===requestedTopic))$("learn-topic").value=requestedTopic;
  selection = 0;
  await loadMaterials();
}
async function loadMaterials(background = false) {
  const id = $("learn-topic").value, requestId = ++refreshId;
  if (!id) { items = []; showItem(); return; }
  const [topic, questions, progress] = await Promise.all([api(`/topics/${segment(id)}`),api(`/topics/${segment(id)}/questions`),api("/me/progress")]);
  if (requestId !== refreshId || pendingExam) return;
  topicProgress=progress.items||[];
  const updated = [...topic.lessons.map(lesson => ({...lesson, kind:"lesson"})),
                   ...questions.items.map(question => ({...question, kind:"question"}))];
  if (background && JSON.stringify(items) === JSON.stringify(updated)) return;
  const old = items[selection];
  items = updated;
  selection = Math.max(0, updated.findIndex(item => item.id === old?.id && item.kind === old?.kind));
  $("learn-item").replaceChildren(...items.map((item,i) => new Option(
    item.kind === "lesson" ? item.title : `Задание: ${item.question_text.slice(0,100)}`, i)));
  $("learn-item").value = String(selection);
  showItem();
}
function showItem() {
  const root = $("learn-material");
  root.replaceChildren();
  const item = items[selection];
  $("learn-item").disabled = !item;
  if (!item) { root.append(element("p", "В этой теме пока нет опубликованных материалов.")); return; }
  const currentTopic=topicProgress.find(value=>String(value.topic_id)===String(item.topic_id));
  const summary=currentTopic?element("section"):null;
  if(summary){summary.className="content-block topic-progress-detail";summary.append(element("strong",`Прогресс темы: ${Math.round(Number(currentTopic.progress)||0)}%`),element("p",`${currentTopic.answered||0} из ${currentTopic.total||0} уникальных заданий · верно ${currentTopic.correct||0} · неверно ${currentTopic.incorrect||0} · ${currentTopic.completed?"тема завершена":currentTopic.answered?"тема изучается":"не начата"}`));if(!currentTopic.completed){const complete=element("button","Завершить тему при результате от 70%");const note=element("small");complete.onclick=async()=>{complete.disabled=true;try{await api(`/me/topics/${segment(currentTopic.topic_id)}/complete`,{method:"POST"});await loadMaterials();}catch(error){note.textContent=window.LrnMathErrors.message(error);complete.disabled=false;}};summary.append(complete,note);}}
  if (item.kind === "lesson") {
    renderLesson(root, item.content);
    root.prepend(element("h2", item.title));
    if(summary)root.insertBefore(summary,root.children[1]||null);
    const complete = element("button", "Отметить урок изученным");
    complete.onclick = async () => {
      complete.disabled = true;
      try {
        await api(`/me/lessons/${segment(item.id)}/complete`,{method:"POST",body:{}});
        complete.textContent = "Урок изучен";
      } catch (error) { complete.disabled = false; result(error); }
    };
    root.append(complete);
    return;
  }
  if(summary)root.append(summary);
  const read = renderQuestion(root, item);
  const submit = element("button", "Проверить ответ"), message = element("p");
  message.setAttribute("role","status");
  const attemptKey = `lrnmath.practice.${userId}.${item.id}`;
  let pending;
  try { pending = JSON.parse(localStorage.getItem(attemptKey)); } catch {}
  if (pending) message.textContent = "Предыдущий ответ ожидает отправки.";
  submit.onclick = async () => {
    const answer = read();
    if (answer === null && !pending) { message.textContent = "Укажите ответ"; return; }
    pending ||= {key:crypto.randomUUID(), answer};
    try { localStorage.setItem(attemptKey, JSON.stringify(pending)); } catch {}
    submit.disabled = true;
    try {
      const reply = await api("/attempts", {method:"POST", key:pending.key, body:{question_id:item.id, answer:pending.answer}});
      localStorage.removeItem(attemptKey);
      message.replaceChildren(element("strong",`${reply.is_correct ? "Верно" : "Ответ неверный"} · ${reply.xp_awarded} XP.`));
      if(reply.explanation){const explanation=element("div");explanation.className="rich-content";renderMarkdown(explanation,reply.explanation);message.append(explanation);}
    } catch (error) { submit.disabled = false; message.textContent = window.LrnMathErrors.message(error); }
  };
  root.append(submit, message);
}
function openExam() {
  $("learn-item").parentElement.hidden = true;
  $("learn-controls").hidden = true;
  const root = $("learn-material");
  root.replaceChildren(element("h2","Экзамен"));
  const answers = pendingExam.questions.map((question,index) => {
    const entry = element("section");
    entry.className = "content-block";
    entry.append(element("strong", `Вопрос ${index+1} из ${pendingExam.questions.length}`));
    const saved = pendingExam.answers && Object.hasOwn(pendingExam.answers, question.id) ? pendingExam.answers[question.id] : null;
    const read = renderQuestion(entry,question,saved);
    entry.addEventListener("input", () => {
      pendingExam.answers ||= Object.create(null);
      Object.defineProperty(pendingExam.answers, question.id, {value:read(), enumerable:true, writable:true, configurable:true});
      saveExam();
    });
    root.append(entry);
    return () => ({question_id:question.id, answer:read()});
  });
  const send = element("button","Завершить экзамен");
  send.onclick = async () => {
    const responses = answers.map(read => read());
    if (responses.some(row => row.answer === null)) { result(Error("Ответьте на все вопросы")); return; }
    send.disabled = true;
    try {
      const score = await api("/exams/submit",{method:"POST",key:pendingExam.id,body:{exam_id:pendingExam.id,answers:responses}});
      localStorage.removeItem(storageKey());
      pendingExam = null;
      root.replaceChildren(element("h2","Результат экзамена"),
        element("p",`${score.correct_answers} из ${score.total_questions} · ${score.score}% · ${score.xp_awarded} XP`));
      const back = element("button","Вернуться в каталог");
      back.onclick = async () => {
        $("learn-item").parentElement.hidden = false;
        $("learn-controls").hidden = false;
        await loadMaterials();
      };
      root.append(back);
    } catch (error) { send.disabled = false; result(error); }
  };
  const leave = element("button","Прервать");
  leave.className = "button-ghost";
  leave.onclick = async () => {
    if (!confirm("Прервать экзамен и вернуться в каталог?")) return;
    localStorage.removeItem(storageKey());
    pendingExam = null;
    $("learn-item").parentElement.hidden = false;
    $("learn-controls").hidden = false;
    await loadMaterials();
  };
  root.append(send, leave);
}
async function startExam() {
  result();
  $("start-exam").disabled = true;
  try {
    pendingExam = await api("/exams/start",{method:"POST",body:{subject_id:$("learn-subject").value}});
    saveExam();
    openExam();
  } catch (error) { result(error); }
  finally { $("start-exam").disabled = false; }
}
async function init() {
  api = await authenticatedApi();
  const profile = await api("/me");
  if (!profile.onboarding_completed) { location.replace("/login"); return; }
  userId = profile.id;
  const subjects = (await api("/subjects")).items;
  $("learn-subject").replaceChildren(...subjects.map(value => new Option(value.name,value.id)));
  const requested=new URL(location.href).searchParams.get("subject");
  if(requested&&subjects.some(value=>value.id===requested))$("learn-subject").value=requested;
  $("learn-controls").hidden = false;
  $("learn-content").hidden = false;
  result();
  try { pendingExam = JSON.parse(localStorage.getItem(storageKey())); } catch {}
  if (pendingExam?.id && Array.isArray(pendingExam.questions)) {
    const first = pendingExam.questions[0];
    if (first?.topic_id) {
      const topic = await api(`/topics/${segment(first.topic_id)}`).catch(() => null);
      if (topic) $("learn-subject").value = topic.subject_id;
    }
    openExam();
  } else { pendingExam = null; await loadTopics(); }
  setInterval(() => {
    if (!document.hidden && !pendingExam && !document.activeElement?.matches("input, select, textarea")) {
      loadMaterials(true).catch(() => {});
    }
  }, 60000);
}
$("learn-subject").onchange = () => loadTopics().catch(result);
$("learn-topic").onchange = () => loadMaterials().catch(result);
$("learn-item").onchange = event => { selection = Number(event.target.value); showItem(); };
$("start-exam").onclick = startExam;
init().catch(result);
