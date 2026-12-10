export const byId = id => document.getElementById(id);
export const element = (tag, text) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  return node;
};

export async function authenticatedApi() {
  const cfg = window.LRNMATH_CONFIG || {};
  if (!cfg.supabaseUrl || !cfg.supabasePublishableKey || !window.supabase) throw Error("Авторизация недоступна");
  const storage = {
    getItem: key => sessionStorage.getItem(key) || localStorage.getItem(key),
    setItem: (key, value) => (sessionStorage.getItem(key) ? sessionStorage : localStorage).setItem(key, value),
    removeItem: key => { sessionStorage.removeItem(key); localStorage.removeItem(key); },
  };
  const client = window.supabase.createClient(cfg.supabaseUrl, cfg.supabasePublishableKey, {auth:{storage}});
  const versions = new Map();
  return async (path, {method = "GET", body, formData, key} = {}) => {
    const {data, error} = await client.auth.getSession();
    if (error || !data?.session) throw Error("Войдите в аккаунт LrnMath");
    const headers = {Authorization: "Bearer " + data.session.access_token};
    const cached = method === "GET" && path.startsWith("/topics/") ? versions.get(path) : null;
    if (cached) headers["If-None-Match"] = cached.etag;
    if (body != null) headers["Content-Type"] = "application/json";
    if (key) headers["Idempotency-Key"] = key;
    const response = await fetch("/api/v1" + path, {
      method, headers, body: formData ?? (body == null ? undefined : JSON.stringify(body)), signal: AbortSignal.timeout(25000),
    });
    if (response.status === 304 && cached) return cached.result;
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw Error(result.error ? (result.field ? result.field + " · " : "") + result.error : `Запрос завершился ошибкой ${response.status}`);
    const etag = response.headers.get("ETag");
    if (etag && method === "GET" && path.startsWith("/topics/")) versions.set(path,{etag,result});
    return result;
  };
}

export const functions = {linear: "x", quadratic: "x²", sin: "sin(x)", cos: "cos(x)"};
const evaluators = {linear: x => x, quadratic: x => x*x, sin: Math.sin, cos: Math.cos};

function graph(name, interactive) {
  const figure = element("figure");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 420 210");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "График " + functions[name]);
  const line = document.createElementNS(svg.namespaceURI, "polyline");
  line.setAttribute("fill", "none"); line.setAttribute("stroke", "#24d9ed"); line.setAttribute("stroke-width", "2");
  const axes = document.createElementNS(svg.namespaceURI, "path");
  axes.setAttribute("d", "M10 105H410 M210 10V200"); axes.setAttribute("stroke", "#64889a");
  svg.append(axes, line);
  const caption = element("figcaption", `y = ${functions[name]}`);
  figure.append(svg, caption);
  const render = coefficient => {
    const evaluate = evaluators[name] || evaluators.linear;
    const samples = Array.from({length: 121}, (_, i) => coefficient * evaluate(-3 + i / 20));
    const maximum = Math.max(1, ...samples.map(Math.abs));
    line.setAttribute("points", samples.map((y, i) => `${10 + i * 400 / 120},${105 - y * 89 / maximum}`).join(" "));
    caption.textContent = `y = ${coefficient} × ${functions[name]} · x от −3 до 3 · y от ${(-maximum).toFixed(1)} до ${maximum.toFixed(1)}`;
  };
  render(1);
  if (interactive) {
    const slider = element("input");
    Object.assign(slider, {type:"range", min:"-3", max:"3", step:"0.25", value:"1"});
    const label = element("label", "Коэффициент функции");
    label.append(slider);
    slider.addEventListener("input", () => render(Number(slider.value)));
    figure.append(label);
  }
  return figure;
}

export function formula(source) {
  const latex = typeof source === "string" ? source : source?.latex || "";
  const node = element("div", latex);
  if (window.katex) window.katex.render(latex, node, {throwOnError:false, trust:false, maxExpand:100, maxSize:8});
  return node;
}

export function image(source) {
  if (typeof source !== "string" || !/^(https:\/\/|data:image\/(jpeg|png|webp);base64,)/.test(source)) return null;
  const img = element("img");
  img.src = source;
  img.alt = "Иллюстрация к материалу";
  img.loading = "lazy";
  img.referrerPolicy = "no-referrer";
  return img;
}

export function renderLesson(root, content = {}) {
  root.replaceChildren();
  if (!Array.isArray(content.blocks)) {
    for (const value of [content.definition, content.explanation, content.body]) if (value) root.append(element("p", value));
    for (const value of content.formulas || []) root.append(formula(value));
    for (const value of content.images || []) { const node = image(value); if (node) root.append(node); }
    return;
  }
  for (const block of content.blocks) {
    if (block.type === "heading") root.append(element("h3", block.text));
    if (block.type === "text") root.append(element("p", block.text));
    if (block.type === "definition") root.append(element("h4", block.term), element("p", block.text));
    if (block.type === "formula") root.append(formula(block.latex));
    if (block.type === "image") { const node = image(block.url); if (node) root.append(node); }
    if (block.type === "video" && /^https:\/\//i.test(block.url || "")) {
      const link = element("a", "Открыть видео");
      Object.assign(link, {href:block.url, target:"_blank", rel:"noopener noreferrer"});
      root.append(link);
    }
    if (block.type === "table" && Array.isArray(block.rows)) {
      const wrapper = element("div"); wrapper.className = "table-scroll";
      const table = element("table");
      for (const [index, row] of block.rows.entries()) {
        const tr = element("tr");
        for (const cell of row) tr.append(element(index === 0 ? "th" : "td", cell));
        table.append(tr);
      }
      wrapper.append(table); root.append(wrapper);
    }
    if (block.type === "graph" || block.type === "module") root.append(graph(block.function, block.type === "module"));
    if (block.type === "python") root.append(element("pre", block.code));
    if (block.type === "example" || block.type === "checkpoint") {
      const details = element("details");
      details.append(element("summary", block.text),
                     element("p", block.type === "example" ? block.solution : block.answer));
      root.append(details);
    }
  }
}

export function questionControls(question, initialAnswer = null) {
  const root = element("div");
  root.className = "student-answer";
  const options = (question.options || []).map(option => typeof option === "string" ? option : option.text);
  if (question.question_type === "matching") {
    const fields = (question.match_prompts || options).map(left => {
      const label = element("label", left);
      label.className = "match-row";
      const select = element("select");
      select.append(new Option("Выберите пару", ""), ...(question.match_choices || []).map(value => new Option(value, value)));
      if (initialAnswer && typeof initialAnswer === "object" && Object.hasOwn(initialAnswer, left)) select.value = initialAnswer[left];
      label.append(select); root.append(label);
      return [left, select];
    });
    return {root, read: () => fields.every(([, select]) => select.value) ? Object.fromEntries(fields.map(([left, select]) => [left, select.value])) : null};
  }
  if (["choice","multi_choice"].includes(question.question_type)) {
    const multiple = question.question_type === "multi_choice";
    const group = crypto.randomUUID();
    const fields = options.map(value => {
      const label = element("label");
      const field = element("input");
      Object.assign(field, {type:multiple ? "checkbox" : "radio", name:group, value});
      field.checked = multiple ? Array.isArray(initialAnswer) && initialAnswer.includes(value) : initialAnswer === value;
      label.append(field, document.createTextNode(value)); root.append(label);
      return field;
    });
    return {root, read: () => {
      const selected = fields.filter(field => field.checked).map(field => field.value);
      return selected.length ? (multiple ? selected : selected[0]) : null;
    }};
  }
  if (question.question_type === "fill_blank") {
    const inputs = [];
    question.question_text.split("{{blank}}").forEach((segment, index) => {
      if (index) {
        const input = element("input");
        input.type = "text";
        input.placeholder = "Пропуск " + index;
        input.setAttribute("aria-label", input.placeholder);
        if (Array.isArray(initialAnswer)) input.value = initialAnswer[index - 1] ?? "";
        inputs.push(input);
        root.append(input);
      }
      root.append(document.createTextNode(segment));
    });
    return {root, read: () => inputs.length && inputs.every(input => input.value.trim())
      ? inputs.map(input => input.value.trim()) : null};
  }
  const input = element("input");
  input.setAttribute("aria-label", "Ответ");
  input.placeholder = "Введите ответ";
  if (typeof initialAnswer === "string") input.value = initialAnswer;
  if (question.question_type === "numeric") input.inputMode = "decimal";
  root.append(input);
  return {root, read: () => input.value.trim() || null};
}

export function renderQuestion(root, question, initialAnswer) {
  if (question.question_type !== "fill_blank") root.append(element("h3", question.question_text));
  for (const item of question.formulas || []) {
    if (item?.type === "graph" && Array.isArray(item.points)) root.append(sampledGraph(item));
    else if (item?.type === "points") root.append(scatter(item.points));
    else if (item?.type === "table") root.append(contentTable(item.rows));
    else if (item?.type === "python") root.append(codeBlock(item.code));
    else if (item?.type === "graph") root.append(graph(item.function, false));
    else root.append(formula(item));
  }
  const photo = image(question.image_url);
  if (photo) root.append(photo);
  if (question.hint) {
    const hint = element("details");
    hint.append(element("summary", "Подсказка"), element("p", question.hint));
    root.append(hint);
  }
  const controls = questionControls(question, initialAnswer);
  root.append(controls.root);
  return controls.read;
}

function contentTable(rows) {
  const wrap = element("div"); wrap.className = "table-scroll";
  const table = element("table");
  for (const [index, row] of (rows || []).entries()) {
    const tr = element("tr");
    for (const cell of row) tr.append(element(index === 0 ? "th" : "td", cell));
    table.append(tr);
  }
  wrap.append(table); return wrap;
}

function codeBlock(code) {
  const pre = element("pre"); pre.className = "question-code";
  const node = element("code", code); node.className = "language-python";
  pre.append(node);
  if (window.Prism) window.Prism.highlightElement(node);
  return pre;
}

function sampledGraph(block) {
  const figure = element("figure"); figure.className = "question-graph";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 560 300"); svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "График y=" + block.expression);
  const xs = block.points.map(point => point[0]), ys = block.points.map(point => point[1]);
  const lowX = Math.min(...xs), highX = Math.max(...xs), lowY = Math.min(...ys), highY = Math.max(...ys);
  const padY = Math.max((highY - lowY) * .08, 1e-6);
  const mapX = x => 36 + (x - lowX) / ((highX - lowX) || 1) * 500;
  const mapY = y => 270 - (y - lowY + padY) / ((highY - lowY + 2 * padY) || 1) * 240;
  const axisX = lowX <= 0 && highX >= 0 ? mapX(0) : 36;
  const axisY = lowY <= 0 && highY >= 0 ? mapY(0) : 270;
  const axes = document.createElementNS(svg.namespaceURI, "path");
  axes.setAttribute("d", `M36 ${axisY}H536 M${axisX} 20V270`); axes.setAttribute("stroke", "#7392a8");
  const line = document.createElementNS(svg.namespaceURI, "polyline");
  line.setAttribute("fill", "none"); line.setAttribute("stroke", "#24d9ed"); line.setAttribute("stroke-width", "3");
  line.setAttribute("points", block.points.map(([x,y]) => `${mapX(x)},${mapY(y)}`).join(" "));
  svg.append(axes, line); figure.append(svg, element("figcaption", `y = ${block.expression} · x ∈ [${lowX}, ${highX}]`));
  return figure;
}

function scatter(points) {
  const figure = element("figure"); figure.className = "question-graph";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"); svg.setAttribute("viewBox", "0 0 560 300");
  const xs = points.map(point => point.x), ys = points.map(point => point.y);
  const minX = Math.min(...xs, -1), maxX = Math.max(...xs, 1), minY = Math.min(...ys, -1), maxY = Math.max(...ys, 1);
  const mx = x => 35 + (x-minX)/((maxX-minX)||1)*500, my = y => 270-(y-minY)/((maxY-minY)||1)*240;
  const axes = document.createElementNS(svg.namespaceURI,"path"); axes.setAttribute("d",`M35 150H535 M285 20V270`); axes.setAttribute("stroke","#7392a8"); svg.append(axes);
  for (const point of points) {
    const dot=document.createElementNS(svg.namespaceURI,"circle"); dot.setAttribute("cx",mx(point.x)); dot.setAttribute("cy",my(point.y)); dot.setAttribute("r","5"); dot.setAttribute("fill","#24d9ed"); svg.append(dot);
    if (point.label) { const label=document.createElementNS(svg.namespaceURI,"text"); label.setAttribute("x",mx(point.x)+7); label.setAttribute("y",my(point.y)-7); label.setAttribute("fill","#e8f5ff"); label.textContent=point.label; svg.append(label); }
  }
  figure.append(svg,element("figcaption","Координатные точки")); return figure;
}
