import {$, element, selectOptions, button, check, feedback, handle, boot} from "./assessment-admin.js";
import {mountLanguageTabs,translationBadge} from "./manual-translations.js";

boot(async (api, catalog, subjects) => {
  const form = $("exam-form");
  const f = form.elements;
  const languages=mountLanguageTabs(form,["title","description"],{title:"Название экзамена",description:"Описание экзамена"});
  const subjectNames = new Map(subjects);
  const numeric = ["question_count", "duration_minutes", "pass_points", "max_points"];
  const defaults = {question_count:10, duration_minutes:45, pass_points:60, max_points:100};
  let current = null;
  let topics = new Set();
  let picked = [];
  let page = 1;
  let requestId = 0;
  const titles = new Map();

  selectOptions(f.subject_id, subjects, "Выберите дисциплину");
  async function load() {
    const {items} = await api("/admin/exams");
    $("rows").replaceChildren();
    for (const item of items) {
      const row = element("tr");
      const description = element("td", item.title);
      description.append(element("small", subjectNames.get(item.subject_id) || item.subject_id), element("small", item.description));
      description.append(element("small",`RU · KZ ${translationBadge(item.translations,"kk",["title","description"])} · ENG ${translationBadge(item.translations,"en",["title","description"])}`));
      const settings = element("td", item.question_count + " вопросов · " + item.duration_minutes + " мин");
      settings.append(element("small", "Проходной балл " + item.pass_points + " / " + item.max_points));
      const actions = element("td");
      actions.append(button("Редактировать", handle(() => open(item), "editor-error")));
      if (!item.archived) actions.append(button("Архивировать", handle(async () => {
        if (!confirm(window.LrnLanguage.translate("Архивировать экзамен? Начатые попытки сохранятся."))) return;
        await api("/admin/exams/" + encodeURIComponent(item.id), {method:"DELETE"});
        await load();
      })));
      row.append(description, settings, element("td", item.archived ? "В архиве" : "Активен"), actions);
      $("rows").append(row);
    }
    if (!items.length) {
      const cell = element("td", "Экзаменов пока нет.");
      cell.colSpan = 4;
      const row = element("tr"); row.append(cell); $("rows").append(row);
    }
  }

  function drawTopics() {
    $("topics").replaceChildren(...catalog.filter(topic => topic.subject_id === f.subject_id.value)
      .map(topic => check(topic.name, topics.has(topic.id), checked => {
        if (checked) topics.add(topic.id); else topics.delete(topic.id);
        page = 1;
        handle(fetchCandidates, "editor-error")();
      })));
  }
  function drawPicked() {
    $("picked").replaceChildren(...picked.map((id, index) => {
      const row = element("li", titles.get(id) || id);
      const move = offset => {
        const next = index + offset;
        [picked[index], picked[next]] = [picked[next], picked[index]];
        drawPicked();
      };
      const up = button("↑", () => move(-1));
      const down = button("↓", () => move(1));
      up.disabled = index === 0; down.disabled = index === picked.length - 1;
      up.setAttribute("aria-label", "Переместить вверх");
      down.setAttribute("aria-label", "Переместить вниз");
      row.append(up, down, button("Убрать", () => {
        picked.splice(index, 1);
        drawPicked();
        handle(fetchCandidates, "editor-error")();
      }));
      return row;
    }));
  }
  async function fetchCandidates() {
    const run = ++requestId;
    $("prev").disabled = true; $("next").disabled = true;
    if (!topics.size) {
      feedback("candidates", "Сначала выберите темы.");
      feedback("candidate-page", "");
      return;
    }
    const query = new URLSearchParams({subject_id:f.subject_id.value, active:"true", page,
      search:$("find-question").value.trim(), sort:"title"});
    topics.forEach(id => query.append("topic_ids", id));
    const result = await api("/admin/exams/candidates?" + query);
    if (run !== requestId || !$("editor").open) return;
    page = result.page;
    $("prev").disabled = page <= 1; $("next").disabled = page >= result.pages;
    feedback("candidate-page", "Страница " + page + " из " + result.pages);
    $("candidates").replaceChildren();
    for (const item of result.items) {
      const label = item.title || item.question_text.slice(0,120);
      titles.set(item.id, label);
      $("candidates").append(check(label + " · " + item.id, picked.includes(item.id), checked => {
        if (checked) picked.push(item.id); else picked = picked.filter(id => id !== item.id);
        drawPicked();
      }));
    }
    if (!result.items.length) feedback("candidates", "Подходящих активных вопросов нет.");
    drawPicked();
  }

  async function open(item) {
    current = item || null;
    form.reset();
    f.title.value = item?.title ?? "";
    f.description.value = item?.description ?? "";
    languages.load(item?.translations||{});
    f.subject_id.value = item?.subject_id ?? "";
    f.shuffle.checked = item?.shuffle ?? false;
    numeric.forEach(name => { f[name].value = item?.[name] ?? defaults[name]; });
    topics = new Set(item?.topic_ids || []);
    picked = [...(item?.question_ids || [])];
    page = 1;
    $("find-question").value = "";
    feedback("editor-title", item ? "Редактирование экзамена" : "Новый экзамен");
    feedback("editor-error", "");
    drawTopics(); drawPicked();
    $("editor").showModal();
    await fetchCandidates();
  }
  $("create").onclick = handle(() => open(), "editor-error");
  f.subject_id.onchange = handle(() => {
    topics.clear(); picked = []; page = 1;
    drawTopics(); drawPicked();
    return fetchCandidates();
  }, "editor-error");
  $("find").onclick = handle(() => { page = 1; return fetchCandidates(); }, "editor-error");
  $("find-question").onkeydown = event => {
    if (event.key === "Enter") { event.preventDefault(); $("find").click(); }
  };
  $("prev").onclick = handle(() => { page--; return fetchCandidates(); }, "editor-error");
  $("next").onclick = handle(() => { page++; return fetchCandidates(); }, "editor-error");
  form.onsubmit = handle(async event => {
    event.preventDefault();
    const body = {title:f.title.value, description:f.description.value, translations:languages.read(), subject_id:f.subject_id.value,
      shuffle:f.shuffle.checked, topic_ids:[...topics], question_ids:picked,
      ...Object.fromEntries(numeric.map(name => [name, f[name].valueAsNumber]))};
    await api(current ? "/admin/exams/" + encodeURIComponent(current.id) : "/admin/exams",
      {method:current ? "PATCH" : "POST", body});
    $("editor").close();
    await load();
  }, "editor-error");
  await load();
});
