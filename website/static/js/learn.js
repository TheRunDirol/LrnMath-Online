import {authenticatedApi, byId as $, element, renderLesson, renderQuestion, renderMarkdown} from "./content-ui.js";

let api, items = [], selection = 0, userId, pendingExam, refreshId = 0, topicProgress=[];
let lastReportedPosition = "";
const answerDrafts=new Map();let activeRead=null,activeQuestionId=null,showItemController=null;
const status = $("learn-status");
const result = error => { status.textContent = error?.message || ""; };
const segment = value => encodeURIComponent(value);
const t = key => window.LrnLanguage?.t?.(key) || key;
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
  if(activeRead&&activeQuestionId)answerDrafts.set(activeQuestionId,activeRead());
  const id = $("learn-topic").value, requestId = ++refreshId;
  if (!id) { items = []; showItem(); return; }
  const [topic, questions, progress] = await Promise.all([api(`/topics/${segment(id)}`),api(`/topics/${segment(id)}/questions`),api("/me/progress")]);
  if (requestId !== refreshId || pendingExam) return;
  const positionKey = `${$("learn-subject").value}:${id}`;
  if (!background && positionKey !== lastReportedPosition) {
    lastReportedPosition = positionKey;
    api("/me/learning-position", {method:"PUT", body:JSON.stringify({
      subject_id:$("learn-subject").value, topic_id:id, tab:"Теория"})})
      .catch(() => { if (lastReportedPosition === positionKey) lastReportedPosition = ""; });
  }
  topicProgress=progress.items||[];
  const updated = [...topic.lessons.map(lesson => ({...lesson, kind:"lesson"})),
                   ...questions.items.map(question => ({...question, kind:"question"}))];
  if (background && JSON.stringify(items) === JSON.stringify(updated)) return;
  const old = items[selection];
  items = updated;
  selection = Math.max(0, updated.findIndex(item => item.id === old?.id && item.kind === old?.kind));
  $("learn-item").replaceChildren(...items.map((item,i) => new Option(
    item.kind === "lesson" ? item.title : `${window.LrnLanguage?.translate("Задание")||"Задание"}: ${item.question_text.slice(0,100)}`, i)));
  $("learn-item").value = String(selection);
  showItem();
}
function showItem() {
  showItemController?.abort();showItemController=new AbortController();
  if(activeRead&&activeQuestionId)answerDrafts.set(activeQuestionId,activeRead());
  activeRead=null;activeQuestionId=null;
  const root = $("learn-material");
  root.replaceChildren();
  const item = items[selection];
  $("learn-item").disabled = !item;
  if (!item) { root.append(element("p", t("noMaterials"))); return; }
  const currentTopic=topicProgress.find(value=>String(value.topic_id)===String(item.topic_id));
  const summary=currentTopic?element("section"):null;
  if(summary){summary.className="content-block topic-progress-detail";summary.append(element("strong",`${t("progress")}: ${Math.round(Number(currentTopic.progress)||0)}%`),element("p",`${currentTopic.answered||0} ${t("ofTasks")} ${currentTopic.total||0} · ${t("correct")} ${currentTopic.correct||0} · ${t("incorrect")} ${currentTopic.incorrect||0} · ${currentTopic.completed?t("topicDone"):currentTopic.answered?t("topicActive"):t("topicNew")}`));if(!currentTopic.completed){const complete=element("button",t("completeTopic"));const note=element("small");complete.onclick=async()=>{complete.disabled=true;try{await api(`/me/topics/${segment(currentTopic.topic_id)}/complete`,{method:"POST"});await loadMaterials();}catch(error){note.textContent=error.message;complete.disabled=false;}};summary.append(complete,note);}}
  if (item.kind === "lesson") {
    renderLesson(root, item.content);
    root.prepend(element("h2", item.title));
    if(summary)root.insertBefore(summary,root.children[1]||null);
    const complete = element("button", t("completeLesson"));
    complete.onclick = async () => {
      complete.disabled = true;
      try {
        await api(`/me/lessons/${segment(item.id)}/complete`,{method:"POST",body:{}});
        complete.textContent = t("lessonDone");
      } catch (error) { complete.disabled = false; result(error); }
    };
    root.append(complete);
    return;
  }
  if(summary)root.append(summary);
  const read = renderQuestion(root, item,answerDrafts.get(item.id)??null);
  activeRead=read;activeQuestionId=item.id;
  root.addEventListener("input",()=>answerDrafts.set(item.id,read()),{signal:showItemController.signal});
  const submit = element("button", t("checkAnswer")), message = element("p");
  message.setAttribute("role","status");
  const attemptKey = `lrnmath.practice.${userId}.${item.id}`;
  let pending;
  try { pending = JSON.parse(localStorage.getItem(attemptKey)); } catch {}
  if (pending) message.textContent = t("pendingAnswer");
  submit.onclick = async () => {
    const answer = read();
    if (answer === null && !pending) { message.textContent = t("enterAnswer"); return; }
    pending ||= {key:crypto.randomUUID(), answer};
    try { localStorage.setItem(attemptKey, JSON.stringify(pending)); } catch {}
    submit.disabled = true;
    try {
      const reply = await api(`/attempts?lang=${window.LrnLanguage?.get?.()||"ru"}`, {method:"POST", key:pending.key, body:{question_id:item.id, answer:pending.answer}});
      localStorage.removeItem(attemptKey);
      message.replaceChildren(element("strong",`${reply.is_correct ? t("right") : t("wrong")} · ${reply.xp_awarded} XP.`));
      if(reply.explanation){const explanation=element("div");explanation.className="rich-content";renderMarkdown(explanation,reply.explanation);message.append(explanation);}
    } catch (error) { submit.disabled = false; message.textContent = error.message; }
  };
  root.append(submit, message);
}
function examDisplayQuestion(question) {
  const language=window.LrnLanguage?.get?.()||"ru";
  const variants=question.display_translations;
  if(!variants)return question;
  const selected=variants[language]||{}, original=variants.ru||{};
  const hasText=value=>typeof value==="string"&&value.trim().length>0;
  let fallback=!hasText(selected.prompt);
  const options=(question.options||[]).map(option=>{
    if(typeof option==="string")return option;
    const key=String(option.id), label=selected.options?.[key], base=original.options?.[key];
    if(!hasText(label))fallback=true;
    return {...option,text:hasText(label)?label:hasText(base)?base:option.text};
  });
  return {...question,question_text:hasText(selected.prompt)?selected.prompt:hasText(original.prompt)?original.prompt:question.question_text,
    options,translation_fallback:fallback};
}
function openExam() {
  $("learn-item").parentElement.hidden = true;
  $("learn-controls").hidden = true;
  const root = $("learn-material");
  root.replaceChildren(element("h2",t("exam")));
  const answers = pendingExam.questions.map((question,index) => {
    const entry = element("section");
    entry.className = "content-block";
    entry.append(element("strong", `${t("question")} ${index+1} ${t("ofTasks")} ${pendingExam.questions.length}`));
    const saved = pendingExam.answers && Object.hasOwn(pendingExam.answers, question.id) ? pendingExam.answers[question.id] : null;
    const read = renderQuestion(entry,examDisplayQuestion(question),saved);
    const recordAnswer = () => {
      pendingExam.answers ||= Object.create(null);
      Object.defineProperty(pendingExam.answers, question.id, {value:read(), enumerable:true, writable:true, configurable:true});
      saveExam();
    };
    entry.addEventListener("input",recordAnswer);
    entry.addEventListener("change",recordAnswer);
    root.append(entry);
    return () => ({question_id:question.id, answer:read()});
  });
  const send = element("button",t("finishExam"));
  send.onclick = async () => {
    const responses = answers.map(read => read());
    if (responses.some(row => row.answer === null)) { result(Error(t("answerAll"))); return; }
    send.disabled = true;
    try {
      const score = await api("/exams/submit",{method:"POST",key:pendingExam.id,body:{exam_id:pendingExam.id,answers:responses}});
      localStorage.removeItem(storageKey());
      pendingExam = null;
      root.replaceChildren(element("h2",t("result")),
        element("p",`${score.correct_answers} ${t("ofTasks")} ${score.total_questions} · ${score.score}% · ${score.xp_awarded} XP`));
      const back = element("button",t("backCatalog"));
      back.onclick = async () => {
        $("learn-item").parentElement.hidden = false;
        $("learn-controls").hidden = false;
        await loadMaterials();
      };
      root.append(back);
    } catch (error) { send.disabled = false; result(error); }
  };
  const leave = element("button",t("abort"));
  leave.className = "button-ghost";
  leave.onclick = async () => {
    if (!confirm(t("abortConfirm"))) return;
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
    pendingExam = await api(`/exams/start?lang=${window.LrnLanguage?.get?.()||"ru"}`,{method:"POST",body:{subject_id:$("learn-subject").value}});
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
window.addEventListener("lrn-language-changed",()=>{
  if(!api)return;
  if(pendingExam){
    // Preserve incomplete answers too: read() returns null until all fields are filled.
    const root=$("learn-material");
    const fields=()=>[...root.querySelectorAll(".student-answer input,.student-answer select")];
    const values=fields().map(field=>({value:field.value,checked:field.checked}));
    openExam();
    fields().forEach((field,index)=>{
      if(!values[index])return;
      if(field.type==="checkbox"||field.type==="radio")field.checked=values[index].checked;
      else field.value=values[index].value;
    });
    return;
  }
  const subjectId=$("learn-subject").value,topicId=$("learn-topic").value;
  api("/subjects").then(async payload=>{
    $("learn-subject").replaceChildren(...payload.items.map(item=>new Option(item.name,item.id)));
    $("learn-subject").value=subjectId;
    const topics=await api(`/subjects/${segment(subjectId)}/topics`);
    $("learn-topic").replaceChildren(...topics.items.map(item=>new Option(item.name,item.id)));
    $("learn-topic").value=topicId;
    await loadMaterials();
  }).catch(result);
});
init().catch(result);
