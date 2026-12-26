import {authenticatedApi, byId as $, element, functions, renderLesson, renderQuestion} from "./content-ui.js";
import {mountLanguageTabs} from "./manual-translations.js";

const blockTypes = {
  heading:["Заголовок", {text:"Текст"}], text:["Текст", {text:"Текст"}],
  definition:["Термин и определение", {term:"Термин", text:"Определение"}],
  formula:["Формула LaTeX", {latex:"LaTeX"}], image:["Изображение", {url:"Адрес изображения"}],
  video:["YouTube-видео", {title:"Название видео", url:"YouTube URL", language:"Язык видео", position:"Порядок"}], table:["Таблица", {rows:"Строки таблицы через |"}],
  graph:["График", {function:"Функция"}], module:["Математический модуль", {function:"Функция"}],
  python:["Python-код", {code:"Исходный код"}], example:["Пример решения", {text:"Задача", solution:"Решение"}],
  checkpoint:["Проверочный вопрос", {text:"Вопрос", answer:"Ответ для самопроверки"}],
};
const questionTypes = {choice:"Один ответ", multi_choice:"Несколько ответов", numeric:"Число", matching:"Сопоставление", short_text:"Текст"};
const labels = {draft:"Черновик", publish:"Публикация", baseline:"Предыдущая публикация", restore:"Восстановление в черновик", unpublish:"Снято с публикации"};
let api, topics = [], subjects = [], materials = [], current = null, auditCursor = null, dragIndex = null, materialLanguages = null;
const root = $("editor-fields");
const catalogLanguages=mountLanguageTabs($("catalog-form"),["name","description"],{name:"Название",description:"Описание"});

function notice(text) { $("editor-status").textContent = text || ""; }
function action(text, fn) {
  const button = element("button", text);
  button.type = "button"; button.className = "button-ghost";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try { await fn(); } catch (error) { notice(error.message); }
    finally { button.disabled = false; }
  });
  return button;
}
function select(values, value) {
  const field = element("select");
  for (const [id, caption] of Object.entries(values)) field.add(new Option(caption, id));
  field.value = value || Object.keys(values)[0] || "";
  return field;
}
function field(label, control) {
  const wrapper = element("label", label);
  wrapper.append(control); return wrapper;
}
function input(value = "", multiline = false) {
  const node = element(multiline ? "textarea" : "input");
  node.value = value ?? ""; return node;
}

function filteredMaterials() {
  const topic = $("filter-topic").value, subject = $("filter-subject").value, kind = $("filter-kind").value;
  const term = $("search-material").value.trim().toLocaleLowerCase();
  const topicIds = new Set(topics.filter(item => !subject || item.subject_id === subject).map(item => item.id));
  return materials.filter(item => (!kind || item.kind === kind) && (!topic || item.topic_id === topic)
    && (!subject || topicIds.has(item.topic_id)) && `${item.title} ${item.id}`.toLocaleLowerCase().includes(term));
}
function drawList() {
  const shown = filteredMaterials();
  $("material-list").replaceChildren(...shown.map(item => {
    const button = action(`${item.title} · ${item.published ? "Опубликован" : labels[item.action] || "Черновик"}`, () => open(item.kind, item.id));
    button.setAttribute("aria-current", String(current?.id === item.id && current?.kind === item.kind));
    return button;
  }));
  if (!shown.length) $("material-list").append(element("p", "Материалы не найдены."));
}
async function runBatch(entries, transform) {
  const batch = $("batch-status"), failures = [];
  let success = 0;
  for (const entry of entries) {
    batch.textContent = `Сохранено ${success} из ${entries.length}…`;
    try {
      const saved = materials.some(item => item.id === entry.id && item.kind === "question");
      const url = path("question", entry.id);
      const existing = saved ? await api(url) : {version:null, snapshot:{}};
      const snapshot = transform(entry,existing.snapshot);
      await api(url,{method:"POST",body:{action:"draft",snapshot,base_version:existing.version}});
      success++;
    } catch (error) { failures.push(`${entry.id}: ${error.message}`); }
  }
  batch.textContent = `Сохранено ${success} из ${entries.length}.` + (failures.length ? " " + failures.join(" · ") : "");
  await refreshList();
}
function refreshTopics() {
  const subject = $("filter-subject").value;
  $("filter-topic").replaceChildren(new Option("Все темы",""), ...topics.filter(item => !subject || item.subject_id === subject)
    .map(item => new Option(item.name,item.id)));
  drawList();
}
function drawCatalog() {
  const tree = $("catalog-tree");
  tree.replaceChildren();
  for (const subject of subjects) {
    const card = element("article"); card.className = "catalog-group";
    const heading = element("h3", `${subject.name}${subject.is_active ? "" : " · скрыта"}`);
    const controls = element("div"); controls.className = "catalog-row";
    controls.append(action("Изменить", () => catalogForm("subject", subject)),
      action("Добавить тему", () => catalogForm("topic", null, subject.id)));
    card.append(heading, controls);
    for (const topic of topics.filter(row => row.subject_id === subject.id).sort((a,b) => a.position - b.position)) {
      const row = element("div"); row.className = "catalog-row";
      row.append(element("span", `${topic.position + 1}. ${topic.name}${topic.is_active ? "" : " · скрыта"}`),
        action("Изменить", () => catalogForm("topic", topic)));
      card.append(row);
    }
    tree.append(card);
  }
  if (!subjects.length) tree.append(element("p", "Дисциплин пока нет."));
}
function catalogForm(kind, item = null, subjectId = "") {
  $("catalog-form-status").textContent = "";
  $("catalog-form-title").textContent = `${item ? "Изменить" : "Создать"} ${kind === "subject" ? "дисциплину" : "тему"}`;
  $("catalog-kind").value = kind;
  $("catalog-id").value = item?.id || "";
  $("catalog-name").value = item?.name || "";
  $("catalog-description").value = item?.description || "";
  catalogLanguages.load(item?.translations||{});
  $("catalog-position").value = item?.position ?? (kind === "subject" ? subjects.length : topics.filter(row => row.subject_id === subjectId).length);
  $("catalog-active").checked = item?.is_active ?? true;
  $("catalog-subject-field").hidden = kind === "subject";
  $("catalog-subject").replaceChildren(...subjects.map(row => new Option(row.name,row.id)));
  $("catalog-subject").value = item?.subject_id || subjectId || subjects[0]?.id || "";
  $("catalog-dialog").showModal();
}
$("catalog-add-subject").onclick = () => catalogForm("subject");
$("catalog-cancel").onclick = () => $("catalog-dialog").close();
$("catalog-form").onsubmit = async event => {
  event.preventDefault();
  const kind = $("catalog-kind").value, id = $("catalog-id").value;
  const target = kind === "subject" ? "subjects" : "topics";
  const payload = {name:$("catalog-name").value.trim(), description:$("catalog-description").value.trim(),
    translations:catalogLanguages.read(),position:Number($("catalog-position").value), is_active:$("catalog-active").checked};
  if (kind === "topic") payload.subject_id = $("catalog-subject").value;
  const save = $("catalog-form").querySelector('button[type="submit"]');
  save.disabled = true;
  try {
    if (!payload.name || !Number.isInteger(payload.position) || !payload.subject_id && kind === "topic")
      throw Error("Заполните название, дисциплину и целый номер порядка");
    if (id) await api(`/admin/${target}/${encodeURIComponent(id)}`, {method:"PATCH", body:payload});
    else {
      payload.id = `custom-${crypto.randomUUID()}`;
      await api(`/admin/${target}`, {method:"POST", body:payload});
      if (kind === "subject" && !payload.is_active)
        await api(`/admin/subjects/${encodeURIComponent(payload.id)}`, {method:"PATCH", body:{is_active:false}});
    }
    const [subjectList, topicList] = await Promise.all([api("/admin/subjects"), api("/admin/topics")]);
    subjects = subjectList.items; topics = topicList.items;
    drawCatalog();
    $("filter-subject").replaceChildren(new Option("Все дисциплины",""),...subjects.map(row => new Option(row.name,row.id)));
    refreshTopics();
    $("catalog-dialog").close();
    $("catalog-status").textContent = "Структура сохранена.";
  } catch (error) { $("catalog-form-status").textContent = error.message; }
  finally { save.disabled = false; }
};
async function refreshList() { materials = (await api("/admin/content")).items; drawList(); }
function path(kind, id) { return `/admin/content/${kind}/${encodeURIComponent(id)}`; }

async function open(kind, id) {
  const data = await api(path(kind, id));
  current = {kind, id, version:data.version, snapshot:data.snapshot, history:data.history};
  drawEditor(); drawList();
}
function start(kind, snapshot = {}) {
  current = {kind, id:"", version:null, snapshot, history:[]};
  drawEditor(); drawList();
}
function move(items, index, target) {
  if (index === target || target < 0 || target >= items.length) return;
  items.splice(target, 0, ...items.splice(index, 1));
  drawBlocks();
}
function drawBlocks() {
  const content = current.snapshot.content;
  const list = $("blocks");
  list.replaceChildren(...content.blocks.map((block, index) => {
    const schema = blockTypes[block.type];
    const card = element("section"); card.className = "content-block";
    const toolbar = element("div"); toolbar.className = "block-toolbar";
    const grip = element("strong", `${index + 1}. ${schema[0]}`);
    grip.draggable = true;
    grip.addEventListener("dragstart", event => { dragIndex = index; event.dataTransfer.setData("text/plain", String(index)); });
    grip.addEventListener("dragend", () => { dragIndex = null; });
    card.addEventListener("dragover", event => { if (dragIndex != null) event.preventDefault(); });
    card.addEventListener("drop", event => { if (dragIndex != null) { event.preventDefault(); move(content.blocks, dragIndex, index); } });
    toolbar.append(grip, action("Вверх", () => move(content.blocks, index, index-1)),
      action("Вниз", () => move(content.blocks, index, index+1)),
      action("Убрать блок", () => { content.blocks.splice(index, 1); drawBlocks(); }));
    card.append(toolbar);
    for (const [name, caption] of Object.entries(schema[1])) {
      const value = block[name];
      const control = name === "function" ? select(functions,value) :
        block.type === "video" && name === "language" ? select({ru:"Русский",kk:"Қазақша",en:"English"},value||"ru") :
        input(name === "rows" ? (value || []).map(row => row.join(" | ")).join("\n") : value,
          block.type === "video" ? false : name !== "url");
      if(block.type === "video" && name === "position")control.type="number";
      control.addEventListener("input", () => {
        block[name] = name === "rows" ? control.value.split("\n").filter(Boolean).map(row => row.split("|").map(cell => cell.trim())) :
          name === "position" ? Number(control.value) : control.value;
      });
      card.append(field(caption, control));
      if (block.type === "image") card.append(photoInput(source => { block.url = source; control.value = source; }));
    }
    if (block.type === "python") card.append(element("small", "Показывается как исходный код."));
    return card;
  }));
}

function photoInput(onPhoto) {
  const file = element("input");
  file.type = "file"; file.accept = "image/jpeg,image/png,image/webp";
  file.onchange = async () => {
    if (!file.files.length) return;
    try {
      if (file.files[0].size > 12000000) throw Error("Размер изображения превышает 12 МБ");
      const bitmap = await createImageBitmap(file.files[0]);
      const canvas = element("canvas"), scale = Math.min(1, 1200 / Math.max(bitmap.width, bitmap.height));
      canvas.width = Math.max(1, Math.round(bitmap.width * scale)); canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "white"; ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height); bitmap.close();
      const source = canvas.toDataURL("image/jpeg", .82);
      if (source.length > 600000) throw Error("Изображение слишком большое после сжатия");
      onPhoto(source);
    } catch (error) { notice(error.message); }
  };
  return field("Загрузить изображение", file);
}

function drawEditor() {
  materialLanguages?.destroy();
  $("material-editor").hidden = false;
  $("preview-content").hidden = true;
  $("editor-title").textContent = current.kind === "lesson" ? "Конструктор теории" : "Редактор вопроса";
  $("material-id").value = current.id;
  $("material-id").readOnly = Boolean(current.id);
  $("material-topic").replaceChildren(...topics.map(topic => new Option(
    `${subjects.find(subject => subject.id === topic.subject_id)?.name || ""} / ${topic.name}`, topic.id)));
  $("material-topic").value = current.snapshot.topic_id || topics[0]?.id || "";
  $("editor-fields").replaceChildren();
  notice("");
  if (current.kind === "lesson") {
    materialLanguages=mountLanguageTabs($("material-editor"),[],{title:"Название урока",content:"Содержимое блоков (JSON; порядок и формулы должны совпадать с исходником)"});
    materialLanguages.load(current.snapshot.translations||{});
    const content = current.snapshot.content ||= {};
    content.blocks ||= [
      ...(content.learning_objectives || []).map(text => ({type:"text", text})),
      ...[content.definition, content.explanation, content.body].filter(Boolean).map(text => ({type:"text", text})),
      ...(content.formulas || []).map(value => ({type:"formula", latex:typeof value === "string" ? value : value.latex})),
      ...(content.images || []).map(url => ({type:"image", url})),
      ...(content.examples || []).filter(item => item.problem && Array.isArray(item.solution_steps))
        .map(item => ({type:"example",text:item.problem,solution:[...item.solution_steps,item.answer].filter(Boolean).join("\n")})),
      ...(content.self_check || []).filter(item => item.question && item.answer)
        .map(item => ({type:"checkpoint",text:item.question,answer:item.answer})),
    ];
    const title = input(current.snapshot.title);
    title.id = "lesson-title";
    const position = input(current.snapshot.position ?? 0);
    position.id = "lesson-position"; position.type = "number";
    const blocks = element("div"); blocks.id = "blocks"; blocks.className = "content-list"; blocks.style.maxHeight = "none";
    const picker = select(Object.fromEntries(Object.entries(blockTypes).map(([key, value]) => [key, value[0]])));
    const toolbar = element("div"); toolbar.className = "block-toolbar";
    toolbar.append(picker, action("Добавить блок", () => {
      const type = picker.value;
      content.blocks.push({type, ...(type === "graph" || type === "module" ? {function:"quadratic"} : {})});
      drawBlocks();
    }));
    const videoHelp=element("p","Видеоуроки: выберите «YouTube-видео» в списке блоков и нажмите «Добавить блок». Для каждого ролика укажите название, безопасную ссылку YouTube, язык и порядок. Можно добавить несколько роликов к одной теме.");
    videoHelp.className="muted";
    root.append(field("Название", title), field("Порядок", position), toolbar, videoHelp, blocks);
    drawBlocks();
  } else {
    materialLanguages=mountLanguageTabs($("material-editor"),[],{title:"Название вопроса",question_text:"Текст задания",options:"Варианты по одному на строку",explanation:"Объяснение",hint:"Подсказка"});
    materialLanguages.load(current.snapshot.translations||{});
    drawQuestion(current.snapshot);
  }
  $("revision-history").hidden = !current.history.length;
  $("version-diff").hidden = true;
  $("versions").replaceChildren(...current.history.map(row => {
    const item = element("p", `#${row.id} · ${labels[row.action] || row.action} · ${LrnDates.formatDateTime(row.created_at)} · ${row.actor_id} `);
    item.append(action("Посмотреть", async () => {
      const version = await api(path(current.kind,current.id) + `?version=${row.id}`);
      showPreview(version.snapshot);
    }));
    item.append(action("Сравнить", async () => {
      const version = await api(path(current.kind,current.id) + `?version=${row.id}`);
      const currentSnapshot = collect();
      const changed = [...new Set([...Object.keys(version.snapshot), ...Object.keys(currentSnapshot)])]
        .filter(key => JSON.stringify(version.snapshot[key]) !== JSON.stringify(currentSnapshot[key]));
      const diff = $("version-diff");
      diff.hidden = false;
      diff.textContent = changed.length ? changed.map(key => {
        const oldValue = JSON.stringify(version.snapshot[key], null, 2) ?? "отсутствует";
        const newValue = JSON.stringify(currentSnapshot[key], null, 2) ?? "отсутствует";
        return `${key}\nВерсия #${row.id}: ${oldValue.slice(0, 4000)}\nТекущий редактор: ${newValue.slice(0, 4000)}`;
      }).join("\n\n") : "Изменений нет.";
    }));
    item.append(action("В черновик", () => write("restore", row.id))); return item;
  }));
}

function drawQuestion(snapshot) {
  const values = {question_text:"Условие", hint:"Подсказка", explanation:"Пояснение", points:"XP", image_url:"Адрес изображения", formulas:"Формулы LaTeX, по одной на строку"};
  const type = select(questionTypes, snapshot.question_type);
  type.id = "question-type";
  const difficulty = select({easy:"Лёгкий", medium:"Средний", hard:"Сложный"}, snapshot.difficulty || "medium");
  difficulty.id = "question-difficulty";
  root.append(field("Тип ответа", type), field("Сложность", difficulty));
  for (const [key, label] of Object.entries(values)) {
    let value = snapshot[key];
    if (key === "formulas") value = (value || []).filter(item => item?.type !== "graph")
      .map(item => typeof item === "string" ? item : item.latex).join("\n");
    const control = input(value ?? (key === "points" ? 1 : ""), !["points","image_url"].includes(key));
    control.id = "q-" + key; root.append(field(label, control));
    if (key === "image_url") root.append(photoInput(source => { control.value = source; }));
  }
  const graph = select({"":"Без графика", ...functions});
  graph.value = (snapshot.formulas || []).find(item => item?.type === "graph")?.function || "";
  graph.id = "question-graph";
  root.append(field("График функции", graph));
  const options = input((snapshot.options || []).join("\n"), true);
  options.id = "question-options";
  const optionsLabel = field("Варианты или левая колонка, по одному на строку", options);
  const keys = element("div");
  const renderKeys = previous => {
    const lines = options.value.split("\n").map(x => x.trim()).filter(Boolean);
    const kind = type.value; keys.replaceChildren();
    optionsLabel.hidden = !["choice","multi_choice","matching"].includes(kind);
    if (kind === "choice" || kind === "multi_choice") {
      const selected = Array.isArray(previous) ? previous : [previous];
      for (const value of lines) {
        const check = element("input");
        Object.assign(check, {type:kind === "choice" ? "radio" : "checkbox", name:"correct-options", checked:selected.includes(value), value});
        keys.append(field(value, check));
      }
    } else if (kind === "matching") {
      for (const value of lines) {
        const right = input(previous && typeof previous === "object" ? previous[value] : "");
        right.dataset.left = value;
        keys.append(field(value, right));
      }
    } else {
      const control = input(typeof previous === "string" || typeof previous === "number" ? previous : "");
      control.id = "question-key"; keys.append(field("Ключ ответа", control));
    }
  };
  const readKey = () => type.value === "matching" ? Object.fromEntries([...keys.querySelectorAll("input")].map(node => [node.dataset.left,node.value.trim()])) :
    type.value === "multi_choice" ? [...keys.querySelectorAll(":checked")].map(node => node.value) :
    type.value === "choice" ? keys.querySelector(":checked")?.value || "" : $("question-key")?.value || "";
  type.onchange = () => renderKeys(null);
  options.oninput = () => renderKeys(readKey());
  current.readKey = readKey;
  root.append(optionsLabel, keys);
  renderKeys(snapshot.answer_key);
}
function collect() {
  const topic_id = $("material-topic").value;
  if (current.kind === "lesson") return {...current.snapshot, topic_id, title:$("lesson-title").value,
    translations:materialLanguages.read(),position:Number($("lesson-position").value)};
  const question = Object.fromEntries(["question_text","hint","explanation","points","image_url","formulas"].map(key => [key,$("q-"+key).value]));
  Object.assign(question, {topic_id, translations:materialLanguages.read(),question_type:$("question-type").value, difficulty:$("question-difficulty").value,
    answer_key:current.readKey(), options:$("question-options").value.split("\n").map(value => value.trim()).filter(Boolean)});
  question.points = Number(question.points);
  question.formulas = question.formulas.split("\n").map(value => value.trim()).filter(Boolean);
  if ($("question-graph").value) question.formulas.push({type:"graph", function:$("question-graph").value});
  return question;
}
async function write(actionName, version) {
  const id = $("material-id").value.trim();
  if (!/^[A-Za-z0-9_.-]{1,160}$/.test(id)) throw Error("Укажите ID из латинских букв, цифр, точек и дефисов");
  if (actionName !== "draft" && !confirm(window.LrnLanguage.translate(`${labels[actionName]} материала «${id}»?`))) return;
  if (!current.id && materials.some(item => item.kind === current.kind && item.id === id)) throw Error("Материал с таким ID уже есть");
  const snapshot = ["draft","publish"].includes(actionName) ? collect() : undefined;
  const kind = current.kind;
  await api(path(kind,id), {method:"POST", body:{action:actionName, version, snapshot, base_version:current.version}});
  await refreshList();
  await open(kind,id);
  notice(labels[actionName]);
}
async function audit(reset = false) {
  const result = await api("/admin/audit" + (!reset && auditCursor ? `?before=${auditCursor}` : ""));
  if (reset) $("audit-log").replaceChildren();
  $("audit-log").append(...result.items.map(row => element("p",
    `${LrnDates.formatDateTime(row.created_at)} · ${row.action} · ${row.target_type || ""} ${row.target_id || ""} · ${row.actor_id}`)));
  auditCursor = result.next;
  $("audit-more").hidden = !auditCursor;
}
async function init() {
  api = await authenticatedApi();
  const me = await api("/me");
  if (!["admin","manager"].includes(me.role)) throw Error("Этот раздел доступен только администратору");
  const [subjectList, topicList] = await Promise.all([api("/admin/subjects"),api("/admin/topics")]);
  subjects = subjectList.items; topics = topicList.items;
  if(me.role==="manager"){
    $("catalog-tree").closest("section").hidden=true;
    $("new-question").hidden=true;
    $("filter-kind").value="lesson";
    $("filter-kind").disabled=true;
    $("preview-local-import").closest("details").hidden=true;
    $("audit-log").closest("section").hidden=true;
  }
  drawCatalog();
  $("filter-subject").replaceChildren(new Option("Все дисциплины",""),...subjects.map(item => new Option(item.name,item.id)));
  refreshTopics();
  await Promise.all([refreshList(),me.role==="admin" && audit(true)]);
  $("content-status").textContent = "";
  $("cms").hidden = false;
}
$("filter-subject").onchange = refreshTopics;
for (const id of ["filter-topic","filter-kind","search-material"]) $(id).oninput = drawList;
$("new-lesson").onclick = () => start("lesson");
$("new-question").onclick = () => start("question");
$("material-editor").onsubmit = event => { event.preventDefault(); write("draft").catch(error => notice(error.message)); };
$("material-publish").onclick = () => write("publish").catch(error => notice(error.message));
$("material-unpublish").onclick = () => write("unpublish").catch(error => notice(error.message));
$("audit-more").onclick = () => audit().catch(error => { $("content-status").textContent = error.message; });
$("preview-local-import").onclick = async () => {
  const output = $("local-import-report");
  output.textContent = "Проверяются файлы и совпадения в базе…";
  $("apply-local-import").hidden = true;
  try {
    const report = await api("/admin/content/local-import");
    output.replaceChildren(
      element("p", `Найдено: ${report.subjects} дисциплин, ${report.topics} тем, ${report.lessons} уроков, ${report.questions} вопросов (${report.python_fallback_questions} из Python), ${report.images} изображений.`),
      element("p", `Уже существуют в базе: ${report.existing.subjects} дисциплин, ${report.existing.topics} тем, ${report.existing.lessons} уроков, ${report.existing.questions} вопросов и ${report.existing.drafts} черновиков. Импорт не меняет опубликованные версии.`),
      element("p", `Статусы уроков: полных ${report.statuses.complete}, частичных ${report.statuses.partial}, отсутствуют ${report.statuses.missing}.`),
      element("p", `Требуют проверки изображения или серверного валидатора до публикации: ${report.questions_requiring_media_or_validator_review.length} вопросов.`),
      ...report.errors.map(problem => element("p", problem)));
    $("apply-local-import").hidden = report.errors.length > 0;
  } catch (error) { output.textContent = error.message; }
};
$("apply-local-import").onclick = async () => {
  if (!confirm(window.LrnLanguage.translate("Импортировать новые материалы как закрытые черновики? Опубликованные версии не изменятся."))) return;
  const button = $("apply-local-import"), output = $("local-import-report");
  button.disabled = true;
  try {
    const result = await api("/admin/content/local-import", {method:"POST", body:{confirm:"IMPORT_LOCAL_AS_DRAFTS", update_existing:false}});
    output.textContent = `Новые черновики: дисциплин ${result.counts.subjects}, тем ${result.counts.topics}, уроков ${result.counts.lessons}, вопросов ${result.counts.questions}. Пропущено совпадений: ${result.counts.skipped}.`;
    await refreshList();
    await audit(true);
  } catch (error) { output.textContent = error.message; }
  finally { button.disabled = false; }
};
$("export-questions").onclick = async () => {
  try {
    const rows = filteredMaterials().filter(item => item.kind === "question");
    if (!rows.length) throw Error("Фильтр не нашёл вопросов");
    const questions = [];
    for (const row of rows) {
      const detail = await api(path("question",row.id));
      questions.push({id:row.id,snapshot:detail.snapshot});
    }
    const link = element("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify({questions},null,2)],{type:"application/json"}));
    link.download = "lrnmath-questions.json"; link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (error) { $("batch-status").textContent = error.message; }
};
$("import-questions").onchange = async event => {
  try {
    const file = event.currentTarget.files[0];
    if (!file) return;
    if (file.size > 15000000) throw Error("Файл импорта больше 15 МБ");
    const entries = JSON.parse(await file.text()).questions;
    if (!Array.isArray(entries) || !entries.length || entries.length > 100 || !entries.every(entry =>
      typeof entry?.id === "string" && /^[A-Za-z0-9_.-]{1,160}$/.test(entry.id) && entry.snapshot && typeof entry.snapshot === "object" &&
      !Array.isArray(entry.snapshot)) || new Set(entries.map(entry => entry.id)).size !== entries.length) {
      throw Error("Файл должен содержать до 100 вопросов с уникальными ID и содержимым");
    }
    if (confirm(window.LrnLanguage.translate(`Сохранить черновики для ${entries.length} вопросов?`))) await runBatch(entries, entry => entry.snapshot);
  } catch (error) { $("batch-status").textContent = error.message; }
};
$("batch-difficulty").onclick = async () => {
  try {
    const rows = filteredMaterials().filter(item => item.kind === "question");
    if (!rows.length) throw Error("Фильтр не нашёл вопросов");
    const difficulty = prompt(window.LrnLanguage.translate("Сложность: easy, medium или hard"), "medium");
    if (difficulty === null) return;
    if (!["easy","medium","hard"].includes(difficulty)) throw Error("Укажите допустимую сложность");
    if (confirm(window.LrnLanguage.translate(`Сохранить изменение сложности для ${rows.length} вопросов в черновиках?`))) {
      await runBatch(rows, (_, snapshot) => ({...snapshot, difficulty}));
    }
  } catch (error) { $("batch-status").textContent = error.message; }
};
function showPreview(snapshot) {
  const preview = $("preview-content");
  preview.hidden = false;
  if (current.kind === "lesson") {
    renderLesson(preview, snapshot.content);
    preview.prepend(element("h2", snapshot.title));
  } else {
    preview.replaceChildren();
    renderQuestion(preview,{...snapshot, match_choices:Object.values(snapshot.answer_key || {}).sort()});
  }
}
$("material-preview").onclick = () => showPreview(collect());
init().catch(error => { $("content-status").textContent = error.message; });
