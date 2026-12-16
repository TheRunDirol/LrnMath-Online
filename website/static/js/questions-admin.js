import {renderQuestion} from "./content-ui.js";
import {mountLanguageTabs,translationBadge} from "./manual-translations.js";
import {$, element, types, difficulties, selectOptions, topicsFor, button, feedback, handle, boot} from "./assessment-admin.js";

boot(async (api, catalog, subjects) => {
  const productionHost = "lrn-math-ai-online.vercel.app";
  if (location.hostname.endsWith(".vercel.app") && location.hostname !== productionHost) {
    const notice = document.createElement("p");
    notice.className = "auth-status";
    notice.textContent = "Это preview-развёртывание. Вопросы здесь могут находиться в другой базе; Desktop синхронизируется с Production. ";
    const link = document.createElement("a");
    link.href = `https://${productionHost}/admin/questions`;
    link.textContent = "Открыть Production-конструктор";
    notice.append(link);
    $("workspace").prepend(notice);
  }
  const filters = $("filters");
  const f = filters.elements;
  const form = $("question-form");
  const fields = form.elements;
  const languages=mountLanguageTabs(form,["title","question_text","explanation","hint"],
    {title:"Название вопроса",question_text:"Текст задания",options:"Переводы вариантов ответа",explanation:"Объяснение решения",hint:"Подсказка"},
    {optionRows:()=>["choice","multi_choice"].includes(fields.question_type.value)
      ?[...$("answer-editor").querySelectorAll("[data-option-row]")]:[],
      onShow:code=>{$("answer-editor").hidden=code!=="ru";}});
  form.addEventListener("invalid",event=>{
    if(event.target.closest("#answer-editor"))languages.show("ru");
  },true);
  const optionObserver=new MutationObserver(()=>languages.refreshOptions());
  optionObserver.observe($("answer-editor"),{childList:true,subtree:true});
  $("answer-editor").addEventListener("input",()=>languages.refreshOptions());
  let current = null;
  let result = {page:1, pages:1, items:[]};
  let page = 1;
  let draft = null;
  let requestId = 0;
  const selected = new Set();
  let contentBlocks = [];
  let imageUrl = null;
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
      const required=item.question_type==="choice"||item.question_type==="multi_choice"?["question_text","options","explanation"]:["question_text","explanation"];
      question.append(element("small",`RU · KZ ${translationBadge(item.translations,"kk",required)} · ENG ${translationBadge(item.translations,"en",required)}`));
      const topic = element("td", topicNames.get(item.topic_id) || item.topic_id);
      topic.append(element("small", subjectNames.get(item.subject_id) || item.subject_id));
      const actions = element("td");
      const path = "/admin/questions/" + encodeURIComponent(item.id);
      actions.append(button("Редактировать", () => open(item)),
        button("Дублировать", handle(async () => { await api(path + "/duplicate", {method:"POST"}); await load(); })),
        button("Удалить из активных", handle(async () => {
          if (!confirm(window.LrnLanguage.translate("Архивировать вопрос? Его ID и история ответов сохранятся."))) return;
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
  function tokenizeMath(source) {
    const tokens = source.replace(/\^/g, "^").match(/\s*(?:(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|[A-Za-z_]+|\*\*|[()+\-*/^])/g) || [];
    const joined = tokens.join("").replace(/\s/g, "");
    if (joined !== source.replace(/\s/g, "")) throw Error("Выражение содержит неподдерживаемый символ.");
    return tokens.map(token => token.trim()).filter(Boolean);
  }
  function evaluateMath(source, x) {
    const tokens = tokenizeMath(source); let at = 0;
    const peek = () => tokens[at];
    const take = () => tokens[at++];
    const primary = () => {
      const token = take();
      if (token === "(") { const value = add(); if (take() !== ")") throw Error("Не закрыта скобка."); return value; }
      if (/^(?:\d|\.)/.test(token || "")) return Number(token);
      if (["x", "pi", "e"].includes(token)) return token === "x" ? x : token === "pi" ? Math.PI : Math.E;
      if (["sin", "cos", "tan", "sqrt", "abs", "log", "exp"].includes(token) && take() === "(") {
        const value = add(); if (take() !== ")") throw Error("Не закрыта скобка функции.");
        return Math[token](value);
      }
      throw Error("Используйте x, числа, pi, e и функции sin/cos/tan/sqrt/abs/log/exp.");
    };
    const power = () => { const value = primary(); if (["^", "**"].includes(peek())) { take(); const exponent = unary(); if (Math.abs(exponent) > 12) throw Error("Степень ограничена значением 12."); return value ** exponent; } return value; };
    const unary = () => peek() === "+" ? (take(), unary()) : peek() === "-" ? (take(), -unary()) : power();
    const multiply = () => { let value = unary(); while (["*", "/"].includes(peek())) { const op=take(), rhs=unary(); value=op === "*" ? value*rhs : value/rhs; } return value; };
    const add = () => { let value = multiply(); while (["+", "-"].includes(peek())) { const op=take(), rhs=multiply(); value=op === "+" ? value+rhs : value-rhs; } return value; };
    const value = add();
    if (at !== tokens.length || !Number.isFinite(value) || Math.abs(value) > 1e12) throw Error("Выражение не определено в выбранном диапазоне.");
    return value;
  }
  function graphPoints(expression, low, high) {
    const count = 121;
    return Array.from({length:count}, (_, index) => {
      const x = low + (high-low) * index / (count-1);
      return [x, evaluateMath(expression, x)];
    });
  }
  function richField(parent, labelText, value, multiline = false) {
    const label = element("label", labelText);
    const control = element(multiline ? "textarea" : "input");
    control.value = value ?? "";
    if (!multiline) control.type = "text";
    label.append(control); parent.append(label); return control;
  }
  function drawContentBlocks() {
    const root = $("content-blocks"); root.replaceChildren();
    contentBlocks.forEach((block, index) => {
      const card = element("section"); card.className = "content-block";
      const toolbar = element("div"); toolbar.className = "block-toolbar";
      toolbar.append(element("strong", ({latex:"Формула LaTeX",graph:"График функции",points:"Координатные точки",table:"Таблица",python:"Python-код"})[block.type]));
      const move = delta => { const next=index+delta; if (next<0 || next>=contentBlocks.length) return; [contentBlocks[index],contentBlocks[next]]=[contentBlocks[next],contentBlocks[index]]; drawContentBlocks(); };
      const up=button("↑",()=>move(-1)), down=button("↓",()=>move(1)); up.disabled=index===0; down.disabled=index===contentBlocks.length-1;
      toolbar.append(up,down,button("Убрать",()=>{contentBlocks.splice(index,1);drawContentBlocks();})); card.append(toolbar);
      if (block.type === "latex") richField(card,"Формула (LaTeX)",block.latex,true).oninput=e=>block.latex=e.target.value;
      if (block.type === "python") richField(card,"Код Python (не исполняется)",block.code,true).oninput=e=>block.code=e.target.value;
      if (block.type === "table") {
        const table=richField(card,"Ячейки: строка на строку, столбцы разделяйте табуляцией",(block.rows||[]).map(row=>row.join("\t")).join("\n"),true);
        table.oninput=()=>{block.rows=table.value.split(/\r?\n/).map(row=>row.split("\t"));};
      }
      if (block.type === "points") {
        const points=richField(card,"Точки: x, y, подпись (по одной на строку)",(block.points||[]).map(p=>[p.x,p.y,p.label||""].join(", ")).join("\n"),true);
        points.oninput=()=>{try{block.points=points.value.split(/\r?\n/).filter(Boolean).map(line=>{const [x,y,...label]=line.split(",").map(s=>s.trim());return {x:Number(x),y:Number(y),...(label.join(",")?{label:label.join(",")}: {})};});}catch{}};
      }
      if (block.type === "graph") {
        const expression=richField(card,"Выражение y=f(x)",block.expression||"x^2"); expression.maxLength=300;
        const range=element("div"); range.className="bank-pair";
        const low=richField(range,"X от",block.x_min??-5), high=richField(range,"X до",block.x_max??5);
        for (const input of [low, high]) { input.type="number"; input.step="any"; }
        const error=element("small");
        const recalc=()=>{try{const a=Number(low.value),b=Number(high.value);if(!Number.isFinite(a)||!Number.isFinite(b)||a>=b)throw Error("Проверьте диапазон X."); block.expression=expression.value;block.x_min=a;block.x_max=b;block.points=graphPoints(block.expression,a,b);error.textContent="Предпросмотр рассчитан · 121 точка";}catch(err){block.points=[];error.textContent=err.message;}};
        expression.oninput=recalc; low.oninput=recalc; high.oninput=recalc; range.append(low.parentElement,high.parentElement); card.append(range,error); recalc();
      }
      root.append(card);
    });
  }
  $("add-content-block").onclick = () => {
    const type=$("content-block-type").value;
    const seed={latex:{type,latex:""},python:{type,code:""},table:{type,rows:[["",""]]},points:{type,points:[{x:0,y:0}]},graph:{type,expression:"x^2",x_min:-5,x_max:5,points:graphPoints("x^2",-5,5)}};
    contentBlocks.push(seed[type]); drawContentBlocks();
  };
  function setImage(url, previewUrl = url) {
    imageUrl=url||null; const preview=$("question-image-preview"); preview.hidden=!imageUrl;
    if(imageUrl && previewUrl) preview.src=previewUrl; else preview.removeAttribute("src");
    feedback("question-image-status",imageUrl?"Изображение добавлено":"Изображение не выбрано");
  }
  $("remove-question-image").onclick=()=>setImage(null);
  $("upload-question-image").onclick=handle(async()=>{
    const file=$("question-image-file").files[0];
    if(!file) throw Error("Выберите изображение JPEG, PNG или WebP.");
    if(file.size>4*1024*1024) throw Error("Для загрузки выберите файл до 4 МБ.");
    const data=new FormData(); data.append("image",file);
    feedback("question-image-status","Загружаем и проверяем изображение…");
    const response=await api("/admin/questions/image",{method:"POST",formData:data});
    setImage(response.image_url, response.image_preview_url); $("question-image-file").value="";
  },"question-image-status");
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
        if(kind!=="matching")row.dataset.optionRow="";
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
    for (const name of ["title", "question_text", "explanation", "hint", "subject_id", "difficulty", "question_type"]) {
      fields[name].value = item?.[name] ?? ({difficulty:"medium", question_type:"choice"}[name] || "");
    }
    topicsFor(fields.topic_id, catalog, fields.subject_id.value, "Выберите тему");
    fields.topic_id.value = item?.topic_id || "";
    fields.points.value = item?.points ?? 1;
    fields.is_active.checked = item?.is_active ?? false;
    contentBlocks = structuredClone(item?.formulas || []);
    setImage(item?.image_url || null, item?.image_preview_url || null);
    $("question-image-file").value = "";
    drawContentBlocks();
    fields.question_text.oninput = null;
    answerEditor(item);
    languages.load(item?.translations || {});
    $("preview-panel").hidden = true;
    feedback("editor-title", item ? "Редактирование вопроса" : "Новый вопрос");
    feedback("editor-error", "");
    $("editor").showModal();
  }
  function payload() {
    const data = Object.fromEntries(["title", "question_text", "subject_id", "topic_id",
      "difficulty", "question_type", "explanation", "hint"].map(name => [name, fields[name].value]));
    if (contentBlocks.some(block => block.type === "graph" && (!block.points || block.points.length < 2))) throw Error("Исправьте выражение или диапазон графика.");
    return {...data, ...readAnswer(), translations:languages.read(), image_url:imageUrl, formulas:contentBlocks,
      points:fields.points.valueAsNumber, is_active:fields.is_active.checked};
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
      const prepared=payload();
      const saved=current
        ? await api("/admin/questions/" + encodeURIComponent(current.id), {method:"PATCH", body:prepared})
        : await api("/admin/questions", {method:"POST", body:prepared});
      $("editor").close();
      await load();
      if (prepared.is_active) {
        try {
          const published=await api("/topics/"+encodeURIComponent(prepared.topic_id)+"/questions");
          const visible=(published.items||[]).some(question=>question.id===saved.id);
          feedback("status",visible
            ? `Вопрос ${saved.id} сохранён и доступен через API темы ${prepared.topic_id}.`
            : `Вопрос ${saved.id} сохранён, но API темы ${prepared.topic_id} его не возвращает. Проверьте активность дисциплины и темы.`);
        } catch (error) {
          feedback("status",`Вопрос ${saved.id} сохранён; проверка публичного API не удалась: ${error.message}`);
        }
      }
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
    if (confirm(window.LrnLanguage.translate("Архивировать выбранные вопросы?"))) await api("/admin/questions/bulk-archive", {method:"POST", body:{ids:[...selected]}});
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
    if (!draft || !confirm(window.LrnLanguage.translate("Сохранить проверенный пакет вопросов?"))) return;
    const response = await api("/admin/questions/import", {method:"POST",body:{items:draft,confirm:true}});
    if (response.errors) { reportImport(response); return; }
    $("import-dialog").close();
    await load();
    feedback("status", "Импортировано вопросов: " + response.created);
  }, "import-report");
  await load();
});
