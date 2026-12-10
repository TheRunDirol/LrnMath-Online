import {authenticatedApi, byId, element} from "./content-ui.js";

export const $ = byId;
export {element};
export const types = {choice:"Один ответ", multi_choice:"Несколько ответов", numeric:"Число",
  short_text:"Текст", matching:"Сопоставление", fill_blank:"Пропуски"};
export const difficulties = {easy:"Лёгкая", medium:"Средняя", hard:"Сложная"};

export function selectOptions(select, entries, empty) {
  select.replaceChildren(...(empty === undefined ? [] : [new Option(empty, "")]),
    ...entries.map(([value, title]) => new Option(title, value)));
}
export function topicsFor(select, catalog, subject, empty) {
  selectOptions(select, catalog.filter(topic => !subject || topic.subject_id === subject)
    .map(topic => [topic.id, topic.name]), empty);
}
export function button(text, action) {
  const node = element("button", text);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}
export function check(text, selected, action) {
  const label = element("label");
  label.className = "bank-check";
  const input = Object.assign(element("input"), {type:"checkbox", checked:selected});
  input.addEventListener("change", () => action(input.checked));
  label.append(input, document.createTextNode(text));
  return label;
}
export function feedback(id, text) { $(id).textContent = text; }
const pending = new WeakSet();
export function handle(action, target = "status") {
  return async event => {
    const control = event?.currentTarget;
    if (control && pending.has(control)) { event.preventDefault(); return; }
    if (control) pending.add(control);
    try { feedback(target, ""); await action(event); }
    catch (error) { feedback(target, error.message); }
    finally { if (control) pending.delete(control); }
  };
}
export async function boot(setup) {
  try {
    const api = await authenticatedApi();
    const kind = location.pathname.split("/").at(-1);
    const [{items}, {html}] = await Promise.all([api("/admin/editor-catalog"), api("/admin/assessment-page/" + kind)]);
    const template = element("template");
    template.innerHTML = html;
    $("workspace").replaceChildren(template.content);
    const subjects = [...new Map(items.map(topic => [topic.subject_id, topic.subject]))];
    document.querySelectorAll("[data-close]").forEach(node => {
      node.addEventListener("click", () => $(node.dataset.close).close());
    });
    await setup(api, items, subjects);
    $("workspace").hidden = false;
    feedback("status", "");
  } catch (error) { feedback("status", error.message); }
}
