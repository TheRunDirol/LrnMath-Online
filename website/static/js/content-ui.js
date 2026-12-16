export const byId = id => document.getElementById(id);
const t=(key,fallback)=>window.LrnLanguage?.t?.(key)||fallback;
const tr=text=>window.LrnLanguage?.translate?.(text)||text;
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
    const url = new URL("/api/v1" + path, location.origin);
    if (method === "GET" && (path === "/subjects" || path.startsWith("/subjects/") || path.startsWith("/topics/")))
      url.searchParams.set("lang", window.LrnLanguage?.get?.() || localStorage.getItem("lrnmath_language") || "ru");
    const response = await fetch(url, {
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
  svg.setAttribute("aria-label", tr("График") + " " + functions[name]);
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
    caption.textContent = `y = ${coefficient} × ${functions[name]} · ${tr("Диапазон x: −3…3")} · y: ${(-maximum).toFixed(1)}…${maximum.toFixed(1)}`;
  };
  render(1);
  if (interactive) {
    const slider = element("input");
    Object.assign(slider, {type:"range", min:"-3", max:"3", step:"0.25", value:"1"});
    const label = element("label", tr("Коэффициент функции"));
    label.append(slider);
    slider.addEventListener("input", () => render(Number(slider.value)));
    figure.append(label);
  }
  return figure;
}

function normalizeLatex(source) {
  return String(source??"")
    .replace(/\x08(?=egin\b)/g,"\\").replace(/\r(?=ight\b)/g,"\\")
    .replace(/\f(?=rac\b)/g,"\\").replace(/\t(?=ext\b)/g,"\\")
    .replace(/\\(begin|end)(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|gathered|gather|align|equation|multline)\b/g,"\\$1{$2}")
    .replace(/\\\\(?=(?:begin|end|frac|sqrt|int|sum|det|left|right|text|mathrm|mathbf|alpha|beta|gamma|theta|pi)\b)/g,"\\");
}

export function formula(source, display = true) {
  const latex = normalizeLatex(typeof source === "string" ? source : source?.latex || "");
  const node = element(display ? "div" : "span", latex);
  node.className = display ? "math-display" : "math-inline";
  if (window.katex) window.katex.render(latex, node, {displayMode:display, throwOnError:false, trust:false, maxExpand:100, maxSize:8});
  return node;
}

function appendInline(parent, source) {
  const text=normalizeLatex(source);
  const token=/\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([^\n]+?\\\)|\\begin\{(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|aligned\*|gathered|gather|gather\*|align|align\*|equation|equation\*|multline)\}(?:\{[^{}]*\})?[\s\S]*?\\end\{\1\}|\$[^$\n]+\$|`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*|!?\[[^\]]*\]\([^\s)]+\)/g;
  let cursor=0, match;
  while ((match=token.exec(text))) {
    if (match.index>cursor) parent.append(document.createTextNode(text.slice(cursor,match.index)));
    const value=match[0];
    if (value.startsWith("$$") || value.startsWith("\\[") || value.startsWith("\\begin{")) {
      const latex=value.startsWith("\\begin{")?value:value.slice(2,-2);
      parent.append(formula(latex,true));
    } else if (value.startsWith("$") || value.startsWith("\\(")) {
      parent.append(formula(value.startsWith("$")?value.slice(1,-1):value.slice(2,-2),false));
    } else if (value.startsWith("`")) parent.append(element("code",value.slice(1,-1)));
    else if (value.startsWith("**")) { const strong=element("strong"); appendInline(strong,value.slice(2,-2)); parent.append(strong); }
    else if (value.startsWith("*")) { const emphasis=element("em"); appendInline(emphasis,value.slice(1,-1)); parent.append(emphasis); }
    else {
      const parsed=value.match(/^(!?)\[([^\]]*)\]\(([^\s)]+)\)$/);
      if (parsed?.[1]) { const photo=image(parsed[3]); if (photo) { photo.alt=parsed[2]||"Иллюстрация"; parent.append(photo); } else parent.append(document.createTextNode(parsed[2])); }
      else if (parsed) { const link=element("a",parsed[2]); if (/^https:\/\//i.test(parsed[3])) Object.assign(link,{href:parsed[3],target:"_blank",rel:"noopener noreferrer"}); parent.append(link); }
    }
    cursor=token.lastIndex;
  }
  if (cursor<text.length) parent.append(document.createTextNode(text.slice(cursor)));
}

function splitTableRow(line) {
  let cells=[], cell="", math="", escaped=false;
  for (let index=0;index<line.length;index++) {
    const char=line[index];
    if (escaped) { cell+=char; escaped=false; continue; }
    if (char==="\\" && line[index+1]==="|") { cell+="|"; index++; continue; }
    if (char==="$" && !math) { math=line[index+1]==="$"?"$$":"$"; cell+=math; if(math==="$$")index++; continue; }
    if (math && line.startsWith(math,index)) { cell+=math; index+=math.length-1; math=""; continue; }
    if (char==="|" && !math) { cells.push(cell.trim()); cell=""; continue; }
    cell+=char;
  }
  cells.push(cell.trim());
  if (cells[0]==="") cells.shift();
  if (cells.at(-1)==="") cells.pop();
  return cells;
}

function parseMarkdownList(lines, start) {
  const first=lines[start].match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
  const indent=first[1].replaceAll("\t","    ").length, ordered=/^\d/.test(first[2]);
  const list=element(ordered?"ol":"ul"); let index=start, lastItem=null;
  while(index<lines.length) {
    const item=lines[index].match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
    if(!item)break;
    const itemIndent=item[1].replaceAll("\t","    ").length;
    if(itemIndent<indent)break;
    if(itemIndent>indent) {
      if(!lastItem)break;
      const [nested,next]=parseMarkdownList(lines,index);lastItem.append(nested);index=next;continue;
    }
    if(/^\d/.test(item[2])!==ordered)break;
    lastItem=element("li");appendInline(lastItem,item[3]);list.append(lastItem);index++;
  }
  return [list,index];
}

export function renderMarkdown(root, source) {
  const sourceLines=normalizeLatex(source).split(/\r?\n/);
  const isSeparator=line=>/^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
  for(let index=0;index<sourceLines.length;) {
    const line=sourceLines[index];
    if(!line.trim()){index++;continue;}
    if(line.trim().startsWith("$$")||line.trim().startsWith("\\[")) {
      const opener=line.trim().startsWith("$$")?"$$":"\\[", closer=opener==="$$"?"$$":"\\]";
      let latex=line.trim().slice(opener.length);
      if(latex.includes(closer)) latex=latex.slice(0,latex.indexOf(closer));
      else {index++;const parts=[latex];while(index<sourceLines.length&&!sourceLines[index].includes(closer))parts.push(sourceLines[index++]);if(index<sourceLines.length){parts.push(sourceLines[index].slice(0,sourceLines[index].indexOf(closer)));index++;}latex=parts.join("\n");root.append(formula(latex,true));continue;}
      root.append(formula(latex,true));index++;continue;
    }
    const matrixStart=line.trim().match(/^\\begin\{(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|aligned\*|gathered|gather|gather\*|align|align\*|equation|equation\*|multline)\}/);
    if(matrixStart) {
      const env=matrixStart[1], blockLines=[line.trim()];index++;
      while(index<sourceLines.length&&!sourceLines[index].includes(`\\end{${env}}`))blockLines.push(sourceLines[index++]);
      if(index<sourceLines.length)blockLines.push(sourceLines[index++]);
      root.append(formula(blockLines.join("\n"),true));continue;
    }
    if(line.trim().startsWith("```")) {
      const code=[]; index++;
      while(index<sourceLines.length&&!sourceLines[index].trim().startsWith("```")) code.push(sourceLines[index++]);
      if(index<sourceLines.length)index++;
      const pre=element("pre"); pre.append(element("code",code.join("\n"))); root.append(pre); continue;
    }
    if(index+1<sourceLines.length&&line.includes("|")&&isSeparator(sourceLines[index+1])) {
      const wrapper=element("div");wrapper.className="table-scroll";
      const table=element("table"), header=splitTableRow(line); index+=2;
      for(let rowIndex=0;rowIndex===0||index<sourceLines.length&&sourceLines[index].includes("|");rowIndex++) {
        const row=rowIndex===0?header:splitTableRow(sourceLines[index++]);
        const tr=element("tr"),tag=rowIndex===0?"th":"td";
        for(const value of row){const cell=element(tag);appendInline(cell,value);tr.append(cell);}
        table.append(tr);
      }
      wrapper.append(table);root.append(wrapper);continue;
    }
    const heading=line.match(/^\s{0,3}(#{1,6})\s+(.*)$/);
    if(heading){const node=element(`h${Math.min(6,heading[1].length+1)}`);appendInline(node,heading[2]);root.append(node);index++;continue;}
    if(/^\s*>/.test(line)) {
      const quote=element("blockquote");
      while(index<sourceLines.length&&/^\s*>/.test(sourceLines[index])){const p=element("p");appendInline(p,sourceLines[index++].replace(/^\s*>\s?/,""));quote.append(p);}
      root.append(quote);continue;
    }
    const list=line.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
    if(list) {
      const [listNode,next]=parseMarkdownList(sourceLines,index);root.append(listNode);index=next;continue;
    }
    const p=element("p");appendInline(p,line);index++;
    while(index<sourceLines.length&&sourceLines[index].trim()&&!/^\s*(?:#{1,6}\s|>|[-*+]\s|\d+[.)]\s)/.test(sourceLines[index])&&!(index+1<sourceLines.length&&sourceLines[index].includes("|")&&isSeparator(sourceLines[index+1]))) {p.append(document.createElement("br"));appendInline(p,sourceLines[index++]);}
    root.append(p);
  }
}

function richText(source, tag="div") {
  const node=element(tag); node.classList.add("rich-content"); renderMarkdown(node,source); return node;
}

function lessonMathMarkup(source) {
  const math=[],dates=[];
  let text=String(source??"").replace(/\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([^\n]*?\\\)|\$[^$\n]+\$|\\begin\{([A-Za-z*]+)\}[\s\S]*?\\end\{\1\}/g,value=>{
    math.push(value);return `LESSONMATH${math.length-1}TOKEN`;
  });
  text=text.replace(/(?<!\d)\d{1,4}[./-]\d{1,2}[./-]\d{1,4}(?!\d)/g,value=>{
    dates.push(value);return `LESSONDATE${dates.length-1}TOKEN`;
  });
  text=text.replace(/(?<![\w.])(\([^()\n]+\)|[+\-]?(?:\d+(?:[.,]\d+)?|[A-Za-z][\w]*))\s*\/\s*(\([^()\n]+\)|[+\-]?(?:\d+(?:[.,]\d+)?|[A-Za-z][\w]*))(?![\w.])/g,(_match,numerator,denominator)=>`$\\frac{${numerator.replace(/^\(|\)$/g,"")}}{${denominator.replace(/^\(|\)$/g,"")}}$`);
  dates.forEach((value,index)=>{text=text.replace(`LESSONDATE${index}TOKEN`,value);});
  math.forEach((value,index)=>{text=text.replace(`LESSONMATH${index}TOKEN`,value);});
  return text;
}

function lessonRichText(source,tag="div") { return richText(lessonMathMarkup(source),tag); }

export function image(source) {
  if (typeof source !== "string" || !/^(https:\/\/|data:image\/(jpeg|png|webp);base64,)/.test(source)) return null;
  const img = element("img");
  img.src = source;
  img.alt = "Иллюстрация к материалу";
  img.loading = "lazy";
  img.referrerPolicy = "no-referrer";
  return img;
}

function geometryDiagram(topicId) {
  const shapes = {
    koordinaty_na_ploskosti: [
      ["path", {d:"M25 110H235 M85 195V25", stroke:"#8db8c8"}],
      ["path", {d:"M85 110H185V30", stroke:"#46d7a3", "stroke-dasharray":"5 4"}],
      ["circle", {cx:185, cy:30, r:5, fill:"#ffcc71"}],
      ["text", {x:190, y:24, fill:"#e8f5ff"}, "(3, 4)"],
    ],
    okruzhnost: [
      ["path", {d:"M20 110H240 M130 20V200", stroke:"#8db8c8"}],
      ["circle", {cx:130, cy:110, r:65, stroke:"#46d7a3"}],
      ["path", {d:"M130 110L195 110", stroke:"#ffcc71"}],
      ["text", {x:159, y:103, fill:"#e8f5ff"}, "R"],
    ],
    ellips: [
      ["path", {d:"M20 110H240 M130 20V200", stroke:"#8db8c8"}],
      ["ellipse", {cx:130, cy:110, rx:85, ry:50, stroke:"#46d7a3"}],
      ["circle", {cx:61, cy:110, r:4, fill:"#ffcc71"}],
      ["circle", {cx:199, cy:110, r:4, fill:"#ffcc71"}],
      ["text", {x:148, y:103, fill:"#e8f5ff"}, "a"],
    ],
    giperbola: [
      ["path", {d:"M20 110H240 M130 20V200", stroke:"#8db8c8"}],
      ["path", {d:"M42 25L218 195 M42 195L218 25", stroke:"#7b9baa", "stroke-dasharray":"5 4"}],
      ["path", {d:"M45 22Q87 110 45 198 M215 22Q173 110 215 198", stroke:"#46d7a3"}],
    ],
    parabola: [
      ["path", {d:"M20 110H240 M80 20V200", stroke:"#8db8c8"}],
      ["path", {d:"M50 20V200", stroke:"#ffcc71", "stroke-dasharray":"5 4"}],
      ["path", {d:"M225 20Q80 110 225 200", stroke:"#46d7a3"}],
      ["circle", {cx:110, cy:110, r:4, fill:"#ffcc71"}],
      ["text", {x:114, y:102, fill:"#e8f5ff"}, "F"],
    ],
  }[topicId];
  if (!shapes) return null;
  const ns = "http://www.w3.org/2000/svg";
  const figure = element("figure");
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 260 220");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Схема: ${topicId.replaceAll("_", " ")}`);
  for (const [tag, attributes, label] of shapes) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (tag !== "text") {
      if (!attributes.fill) node.setAttribute("fill", "none");
      if (!attributes.stroke && tag !== "circle") node.setAttribute("stroke", "#46d7a3");
      node.setAttribute("stroke-width", "2");
    }
    if (label) node.textContent = label;
    svg.append(node);
  }
  figure.append(svg);
  return figure;
}

function youtubeEmbedUrl(value){
  try{
    const url=new URL(value);
    if(url.protocol!=="https:"||url.username||url.password||!["youtube.com","www.youtube.com","m.youtube.com","youtu.be","www.youtu.be","www.youtube-nocookie.com"].includes(url.hostname))return null;
    const id=["youtu.be","www.youtu.be"].includes(url.hostname)?url.pathname.slice(1):url.pathname==="/watch"?url.searchParams.get("v"):url.pathname.startsWith("/embed/")||url.pathname.startsWith("/shorts/")?url.pathname.split("/")[2]:null;
    return /^[A-Za-z0-9_-]{11}$/.test(id||"")?`https://www.youtube-nocookie.com/embed/${id}`:null;
  }catch{return null;}
}

export function renderLesson(root, content = {}) {
  root.replaceChildren();
  if (!Array.isArray(content.blocks)) {
    const section = (title, values) => {
      if (!values?.length) return;
      const block = element("section");
      block.className = "content-block";
      block.append(element("h3", tr(title)), ...values);
      root.append(block);
    };
    const paragraphs = values => (values || []).filter(Boolean).map(value => lessonRichText(value));
    section("Цели обучения", paragraphs(content.learning_objectives));
    section("Что нужно знать", paragraphs(content.prerequisite_knowledge));
    section("Определение", paragraphs([content.definition]));
    section("Объяснение", paragraphs([content.explanation || content.body]));
    section("Формулы и обозначения", [
      ...(content.formulas || []).flatMap(item => [lessonRichText(item.description,"p"), formula(item),
        ...paragraphs((item.variables || []).map(v => `${v.symbol} — ${v.meaning}`))]),
      ...paragraphs((content.notations || []).map(item => `${item.symbol} — ${item.meaning}`)),
    ]);
    section("Пошаговый вывод", (content.derivations || []).flatMap(item => [lessonRichText(item.title,"h4"),
      ...paragraphs((item.steps || []).map((step, index) => `${index + 1}. ${step}`))]));
    section("Разобранные примеры", (content.examples || []).flatMap(item => [lessonRichText(item.problem,"h4"),
      ...paragraphs((item.solution_steps || []).map((step, index) => `${index + 1}. ${step}`)),
      ...paragraphs(item.answer ? [`${tr("Ответ")}: ${item.answer}`] : [])]));
    section("Геометрический смысл", paragraphs([content.visual_interpretation?.description]));
    const diagram = content.subject_id === "analiticheskaya_geometriya" && geometryDiagram(content.topic_id);
    if (diagram) root.append(diagram);
    section("Типичные ошибки", paragraphs((content.common_mistakes || []).map(item => item.text)));
    section("Практика", paragraphs((content.practice_tasks || []).map(item => item.prompt)));
    section("Применение", paragraphs(content.practical_applications));
    section("Самопроверка", (content.self_check || []).map(item => {
      const details = element("details");
      details.append(lessonRichText(item.question,"summary"), lessonRichText(item.answer,"p"),
        ...paragraphs([item.explanation]));
      return details;
    }));
    section("Краткий вывод", paragraphs([content.summary]));
    for (const value of content.images || []) { const node = image(value); if (node) root.append(node); }
    return;
  }
  const videoLanguage=window.LrnLanguage?.get?.()||localStorage.getItem("lrnmath_language")||"ru";
  const videos=content.blocks.filter(block=>block?.type==="video"&&youtubeEmbedUrl(block.url))
    .sort((a,b)=>Number(b.language===videoLanguage)-Number(a.language===videoLanguage)||
      (Number(a.position)||0)-(Number(b.position)||0));
  const preferredVideos=videos.filter(block=>(block.language||"ru")===videoLanguage);
  const shownVideos=preferredVideos.length?preferredVideos:videos;
  const lessonBlocks=content.blocks.filter(block=>block?.type!=="video");
  const objectives=Array.isArray(content.learning_objectives)?content.learning_objectives:[];
  const prerequisites=Array.isArray(content.prerequisite_knowledge)?content.prerequisite_knowledge:[];
  let introCount=Math.min(lessonBlocks.length,objectives.length+prerequisites.length);
  if(!introCount){
    for(const block of lessonBlocks.slice(0,2)){
      if(!["heading","text"].includes(block.type)||/^(определение|объяснение|definition|explanation|анықтама)/i.test(block.text||""))break;
      introCount++;
    }
  }
  let introRoot=null;
  if(videos.length){
    const shell=element("div"),aside=element("aside"),cards=[];
    shell.className="lesson-video-layout";aside.className="lesson-video-sidebar";
    if(introCount){introRoot=element("div");introRoot.className="lesson-video-text";shell.append(introRoot);}
    if(!preferredVideos.length){
      aside.append(element("p",({ru:"На выбранном языке видео пока нет. Доступны ролики на других языках.",
        kk:"Таңдалған тілде видео жоқ. Басқа тілдегі бейнелер қолжетімді.",
        en:"No video is available in the selected language. Other languages are shown."})[videoLanguage]||""));
    }
    for(const block of shownVideos){
      const card=element("section"),title=element("h3",block.title||t("videoLesson","Видеоурок"));
      card.className="lesson-video-card";
      const embed=youtubeEmbedUrl(block.url),videoId=embed.split("/").pop();
      const preview=element("button","▶");preview.type="button";preview.className="lesson-video-preview";
      preview.setAttribute("aria-label",`${t("videoLesson","Видеоурок")}: ${block.title||"YouTube"}`);
      preview.style.backgroundImage=`url("https://i.ytimg.com/vi/${videoId}/hqdefault.jpg")`;
      preview.addEventListener("click",()=>{
        const frame=element("iframe");frame.src=embed;frame.title=block.title||"YouTube";
        frame.loading="lazy";frame.referrerPolicy="strict-origin-when-cross-origin";
        frame.allow="accelerometer; encrypted-media; gyroscope; picture-in-picture";frame.allowFullscreen=true;
        preview.replaceWith(frame);
      },{once:true});
      const link=element("a",t("watchYoutube","Открыть на YouTube"));link.href=block.url;link.target="_blank";link.rel="noopener noreferrer";
      card.append(title,element("small",({ru:"Русский",kk:"Қазақша",en:"English"})[block.language]||""),preview,link);cards.push(card);
    }
    if(cards.length>1){
      const controls=element("div"),previous=element("button","‹"),position=element("span"),next=element("button","›");
      controls.className="lesson-video-switcher";previous.type=next.type="button";
      previous.setAttribute("aria-label",tr("Предыдущее видео"));next.setAttribute("aria-label",tr("Следующее видео"));
      let selected=0;
      function select(index){selected=(index+cards.length)%cards.length;cards.forEach((card,i)=>{card.hidden=i!==selected;});position.textContent=`${selected+1}/${cards.length}`;}
      previous.addEventListener("click",()=>select(selected-1));next.addEventListener("click",()=>select(selected+1));
      controls.append(previous,position,next);aside.append(controls);select(0);
    }
    aside.append(...cards);
    if(introRoot){shell.append(aside);root.append(shell);}
    else{aside.classList.add("lesson-video-standalone");root.append(aside);}
  }
  let contentIndex=0;
  for (const block of content.blocks) {
    if(block.type==="video")continue;
    const target=introRoot&&contentIndex<introCount?introRoot:root;contentIndex++;
    if (block.type === "heading") target.append(lessonRichText(block.text,"h3"));
    if (block.type === "text") target.append(lessonRichText(block.text));
    if (block.type === "definition") target.append(lessonRichText(block.term,"h4"), lessonRichText(block.text));
    if (block.type === "formula") target.append(formula(block.latex));
    if (block.type === "image") { const node = image(block.url); if (node) target.append(node); }
    if (block.type === "table" && Array.isArray(block.rows)) {
      const wrapper = element("div"); wrapper.className = "table-scroll";
      const table = element("table");
      for (const [index, row] of block.rows.entries()) {
        const tr = element("tr");
        for (const cellText of row) {const cell=element(index === 0 ? "th" : "td");appendInline(cell,cellText);tr.append(cell);}
        table.append(tr);
      }
      wrapper.append(table); target.append(wrapper);
    }
    if (block.type === "graph" || block.type === "module") target.append(graph(block.function, block.type === "module"));
    if (block.type === "python") target.append(element("pre", block.code));
    if (block.type === "example" || block.type === "checkpoint") {
      const details = element("details");
      details.append(lessonRichText(block.text,"summary"),
                     lessonRichText(block.type === "example" ? block.solution : block.answer));
      target.append(details);
    }
  }
}

export function questionControls(question, initialAnswer = null) {
  const root = element("div");
  root.className = "student-answer";
  const options = (question.options || []).map(option => typeof option === "string"
    ? {text:option,value:option} : {text:option.text,value:option.value ?? option.text});
  if (question.question_type === "matching") {
    const fields = (question.match_prompts || options).map(left => {
      const label = element("label", left);
      label.className = "match-row";
      const select = element("select");
      select.append(new Option(t("selectPair","Выберите пару"), ""), ...(question.match_choices || []).map(value => new Option(value, value)));
      if (initialAnswer && typeof initialAnswer === "object" && Object.hasOwn(initialAnswer, left)) select.value = initialAnswer[left];
      label.append(richText(left),select); root.append(label);
      return [left, select];
    });
    return {root, read: () => fields.every(([, select]) => select.value) ? Object.fromEntries(fields.map(([left, select]) => [left, select.value])) : null};
  }
  if (["choice","multi_choice"].includes(question.question_type)) {
    const multiple = question.question_type === "multi_choice";
    const group = crypto.randomUUID();
    const fields = options.map(option => {
      const label = element("label");
      const field = element("input");
      Object.assign(field, {type:multiple ? "checkbox" : "radio", name:group, value:option.value});
      field.checked = multiple ? Array.isArray(initialAnswer) && initialAnswer.includes(option.value) : initialAnswer === option.value;
      label.append(field); appendInline(label,option.text); root.append(label);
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
        input.placeholder = t("blank","Пропуск") + " " + index;
        input.setAttribute("aria-label", input.placeholder);
        if (Array.isArray(initialAnswer)) input.value = initialAnswer[index - 1] ?? "";
        inputs.push(input);
        root.append(input);
      }
      appendInline(root,segment);
    });
    return {root, read: () => inputs.length && inputs.every(input => input.value.trim())
      ? inputs.map(input => input.value.trim()) : null};
  }
  const input = element("input");
  input.setAttribute("aria-label", tr("Ответ"));
  input.placeholder = t("answerPlaceholder","Введите ответ");
  if (typeof initialAnswer === "string") input.value = initialAnswer;
  if (question.question_type === "numeric") input.inputMode = "decimal";
  root.append(input);
  return {root, read: () => input.value.trim() || null};
}

export function renderQuestion(root, question, initialAnswer) {
  if (question.translation_fallback) { const note=element("small",t("translationFallback","Перевод этой версии неполный; показан исходный текст."));note.className="muted";root.append(note); }
  if (question.question_type !== "fill_blank") root.append(richText(question.question_text,"h3"));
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
    hint.append(element("summary", t("hint","Подсказка")), richText(question.hint));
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
    for (const cellText of row) {const cell=element(index === 0 ? "th" : "td");appendInline(cell,cellText);tr.append(cell);}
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
  svg.setAttribute("aria-label", tr("График") + " y=" + block.expression);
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
  figure.append(svg,element("figcaption",tr("Координатные точки"))); return figure;
}
