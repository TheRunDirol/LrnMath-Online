import {renderQuestion} from "./content-ui.js";
import {$, element, types, difficulties, selectOptions, topicsFor, button, feedback, handle, boot} from "./assessment-admin.js";

boot(async (api, catalog, subjects) => {
  const filters = $("filters");
  const f = filters.elements;
  const form = $("question-form");
  const fields = form.elements;
  let current = null;
  let result = {page:1, pages:1, items:[]};
  let page = 1;
  let draft = null;
  let requestId = 0;
  const selected = new Set();
  const topicNames = new Map(catalog.map(topic => [topic.id, topic.name]));
  const subjectNames = new Map(subjects);

  selectOptions(f.subject_id, subjects, "Все");
  selectOptions(f.difficulty, Object.entries(difficulties), "Все");
  selectOptions(f.type, Object.entries(types), "Все");
  selectOptions(fields.subject_id, subjects, "Выберите дисциплину");
  selectOptions(fields.difficulty, Object.entries(difficulties));
  selectOptions(fields.question_type, Object.entries(types));
  topicsFor(f.topic_id, catalog, "", "Все");
  const params = () => {
    const query = new URLSearchParams(new FormData(filters));
    const [sort, direction] = query.get("order").split(":");
    query.delete("order");
    query.set("sort", sort);
    query.set("direction", direction);
    return query;
  };
  function updateSelection() {
    $("archive").disabled = !selected.size;
    $("select-page").checked = Boolean(result.items.length) && selected.size === result.items.length;
    $("select-page").indeterminate = selected.size > 0 && selected.size !== result.items.length;
  }
  async function load() {
    const run = ++requestId;
    const query = params();
    query.set("page", page);
    const response = await api("/admin/questions?" + query);
    if (run !== requestId) return;
    result = response;
    page = result.page;
    selected.clear();
    $("rows").replaceChildren();
    for (const item of result.items) {
      const row = element("tr");
      const checkbox = Object.assign(element("input"), {type:"checkbox"});
      checkbox.setAttribute("aria-label", "Выбрать " + item.id);
      checkbox.onchange = () => {
        if (checkbox.checked) selected.add(item.id); else selected.delete(item.id);
        updateSelection();
      };
      const pick = element("td");
      pick.append(checkbox);
      const question = element("td", item.title || item.question_text.slice(0, 90));
      question.append(element("small", item.question_text.slice(0, 180)), element("small", item.id));
      const topic = element("td", topicNames.get(item.topic_id) || item.topic_id);
      topic.append(element("small", subjectNames.get(item.subject_id) || item.subject_id));
      const actions = element("td");
      const path = "/admin/questions/" + encodeURIComponent(item.id);
      actions.append(button("Редактировать", () => open(item)),
        button("Дублировать", handle(async () => { await api(path + "/duplicate", {method:"POST"}); await load(); })),
        button("Удалить из активных", handle(async () => {
          if (!confirm("Архивировать вопрос? Его ID и история ответов сохранятся.")) return;
          await api(path, {method:"DELETE"});
          await load();
        })));
      row.append(pick, question, topic, element("td", (types[item.question_type] || item.question_type) + " · " + difficulties[item.difficulty]),
        element("td", item.is_active ? "Активен" : "Неактивен"), actions);
      $("rows").append(row);
    }
    if (!result.total) {
      const empty = element("td", "Вопросы по этим фильтрам не найдены.");
      empty.colSpan = 6;
      const row = element("tr"); row.append(empty); $("rows").append(row);
    }
    feedback("page", "Страница " + page + " из " + result.pages + " · Всего " + result.total);
    $("prev").disabled = page <= 1;
    $("next").disabled = page >= result.pages;
    updateSelection();
  }

  let readAnswer = () => ({});
  function field(parent, label, props) {
    const node = Object.assign(element("input"), props);
    const wrapper = element("label", label);
    wrapper.append(node);
    parent.append(wrapper);
    return node;
  }
  function answerEditor(item = {}) {
    const area = $("answer-editor");
    area.replaceChildren();
    const kind = fields.question_type.value;
    const expected = item.answer_key;
    if (["choice", "multi_choice", "matching"].includes(kind)) {
      const list = element("div"); list.className = "bank-form";
      function add(left = "", right = "", correct = false) {
        const row = element("div");
        row.className = "bank-pair";
        const option = field(row, kind === "matching" ? "Элемент" : "Вариант", {value:left, required:true, maxLength:1000});
        const key = kind === "matching" ? field(row, "Соответствие", {value:right, required:true, maxLength:1000})
          : field(row, "Верный ответ", {type:kind === "choice" ? "radio" : "checkbox", name:"correct-answer", checked:correct});
        row.append(button("Убрать", () => row.remove()));
        list.append(row);
        row.read = () => [option.value.trim(), kind === "matching" ? key.value.trim() : key.checked];
      }
      if (kind === "matching") Object.entries(expected || {}).forEach(([left,right]) => add(left,right));
      else (item.options || []).forEach(value => add(value, "", Array.isArray(expected) ? expected.includes(value) : expected === value));
      if (!list.children.length) { add(); add(); }
      area.append(list, button(kind === "matching" ? "Добавить пару" : "Добавить вариант", () => add()));
      readAnswer = () => {
        const pairs = [...list.children].map(row => row.read());
        const options = pairs.map(([value]) => value);
        if (kind === "matching") {
          if (new Set(options).size !== options.length) throw Error("Левые элементы не должны повторяться.");
          return {options:[], answer_key:Object.fromEntries(pairs)};
        }
        const correct = pairs.filter(([,yes]) => yes).map(([value]) => value);
        return {options, answer_key:kind === "choice" ? (correct[0] ?? null) : correct};
      };
    } else if (kind === "fill_blank") {
      area.append(element("p", "Вставьте {{blank}} в текст задания для каждого пропуска."));
      const list = element("div"); list.className = "bank-form"; area.append(list);
      const refresh = () => {
        const values = [...list.querySelectorAll("input")].map(node => node.value);
        const count = Math.min(50, [...fields.question_text.value.matchAll(/\{\{blank\}\}/g)].length);
        if (list.children.length === count && values.length) return;
        list.replaceChildren();
        for (let i = 0; i < count; i++) field(list, "Ответ для пропуска " + (i + 1),
          {value:values[i] ?? expected?.[i] ?? "", required:true, maxLength:1000});
      };
      fields.question_text.oninput = refresh;
      refresh();
      readAnswer = () => ({options:[], answer_key:[...list.querySelectorAll("input")].map(node => node.value.trim())});
    } else {
      const answer = field(area, "Правильный ответ", {value:expected ?? "", required:true, maxLength:1000});
      const tolerance = kind === "numeric" ? field(area, "Допустимая погрешность", {type:"number", min:0, max:1000000, step:"any", value:item.tolerance ?? 0.000001, required:true}) : null;
      readAnswer = () => ({options:[], answer_key:answer.value.trim(), ...(tolerance ? {tolerance:tolerance.valueAsNumber} : {})});
    }
  }
  function open(item) {
    current = item || null;
    form.reset();
    for (const name of ["title", "question_text", "explanation", "subject_id", "difficulty", "question_type"]) {
      fields[name].value = item?.[name] ?? ({difficulty:"medium", question_type:"choice"}[name] || "");
    }
    topicsFor(fields.topic_id, catalog, fields.subject_id.value, "Выберите тему");
    fields.topic_id.value = item?.topic_id || "";
    fields.points.value = item?.points ?? 1;
    fields.is_active.checked = item?.is_active ?? false;
    fields.question_text.oninput = null;
    answerEditor(item);
    $("preview-panel").hidden = true;
    feedback("editor-title", item ? "Редактирование вопроса" : "Новый вопрос");
    feedback("editor-error", "");
    $("editor").showModal();
  }
  function payload() {
    const data = Object.fromEntries(["title", "question_text", "subject_id", "topic_id",
      "difficulty", "question_type", "explanation"].map(name => [name, fields[name].value]));
    return {...data, ...readAnswer(), points:fields.points.valueAsNumber, is_active:fields.is_active.checked};
  }
  fields.subject_id.onchange = () => topicsFor(fields.topic_id, catalog, fields.subject_id.value, "Выберите тему");
  fields.question_type.onchange = () => {
    fields.question_text.oninput = null;
    answerEditor();
  };
  form.onsubmit = event => {
    event.preventDefault();
    const submit = event.submitter;
    if (submit?.disabled) return;
    if (submit) submit.disabled = true;
    handle(async () => {
      if (current) await api("/admin/questions/" + encodeURIComponent(current.id), {method:"PATCH", body:payload()});
      else await api("/admin/questions", {method:"POST", body:payload()});
      $("editor").close();
      await load();
    }, "editor-error")().finally(() => { if (submit) submit.disabled = false; });
  };
  $("preview").onclick = handle(() => {
    const data = payload();
    const panel = $("preview-panel"); panel.replaceChildren(); panel.hidden = false;
    renderQuestion(panel, {...current, ...data,
      match_prompts:data.question_type === "matching" ? Object.keys(data.answer_key).sort() : [],
      match_choices:data.question_type === "matching" ? [...new Set(Object.values(data.answer_key))].sort() : []});
  }, "editor-error");
  $("create").onclick = () => open();
  filters.onsubmit = handle(event => { event.preventDefault(); page = 1; return load(); });
  f.subject_id.onchange = () => topicsFor(f.topic_id, catalog, f.subject_id.value, "Все");
  for (const control of filters.querySelectorAll("select")) control.addEventListener("change", handle(() => { page = 1; return load(); }));
  $("prev").onclick = handle(() => { page--; return load(); });
  $("next").onclick = handle(() => { page++; return load(); });
  $("select-page").onchange = () => {
    selected.clear();
    const checked = $("select-page").checked;
    $("rows").querySelectorAll("input").forEach(input => { input.checked = checked; });
    if (checked) result.items.forEach(item => selected.add(item.id));
    updateSelection();
  };
  $("archive").onclick = handle(async () => {
    if (confirm("Архивировать выбранные вопросы?")) await api("/admin/questions/bulk-archive", {method:"POST", body:{ids:[...selected]}});
    await load();
  });
  $("export").onclick = handle(async () => {
    const data = await api("/admin/questions/export?" + params());
    const url = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)], {type:"application/json"}));
    const link = Object.assign(element("a"), {href:url, download:"lrnmath-questions.json"});
    link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  function clearImport() {
    draft = null; $("import-confirm").disabled = true; feedback("import-report", "");
  }
  $("import").onclick = () => { clearImport(); $("import-file").value = ""; $("import-dialog").showModal(); };
  $("import-file").onchange = clearImport;
  function reportImport(response) {
    const report = $("import-report");
    report.replaceChildren(element("p", response.valid ? "Готово к импорту · " + response.items.length : "Исправьте ошибки, затем проверьте файл снова."));
    const list = element("ul");
    const lines = response.valid ? response.items.map(item => item.id + " · " + (item.title || item.question_text.slice(0,120)))
      : response.errors.map(error => "Вопрос " + error.index + (error.id ? " (" + error.id + ")" : "") + " · " + error.field + " · " + error.error);
    list.append(...lines.map(line => element("li",line)));
    report.append(list);
  }
  $("import-check").onclick = handle(async () => {
    clearImport();
    const file = $("import-file").files[0];
    if (!file || file.size > 3000000) throw Error("Выберите JSON-файл до 3 МБ.");
    const parsed = JSON.parse((await file.text()).replace(/^\uFEFF/, ""));
    const items = Array.isArray(parsed) ? parsed : parsed?.items;
    const response = await api("/admin/questions/import",{method:"POST",body:{items}});
    if ($("import-file").files[0] !== file || !$("import-dialog").open) return;
    reportImport(response);
    if (response.valid) { draft = items; $("import-confirm").disabled = false; }
  }, "import-report");
  $("import-confirm").onclick = handle(async () => {
    if (!draft || !confirm("Сохранить проверенный пакет вопросов?")) return;
    const response = await api("/admin/questions/import", {method:"POST",body:{items:draft,confirm:true}});
    if (response.errors) { reportImport(response); return; }
    $("import-dialog").close();
    await load();
    feedback("status", "Импортировано вопросов: " + response.created);
  }, "import-report");
  await load();
});
