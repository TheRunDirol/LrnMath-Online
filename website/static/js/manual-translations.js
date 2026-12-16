// Manual language tabs for the existing content constructors. No translation API.
export function mountLanguageTabs(form, sourceNames, translatedFields, {optionRows,onShow}={}) {
  const tabs=document.createElement("div");tabs.className="language-editor-tabs";tabs.setAttribute("role","tablist");
  const panels={};
  const optionPanels={}, optionValues={kk:new Map(),en:new Map()};
  for(const [code,label] of [["ru","RU — Русский"],["kk","KZ — Қазақша"],["en","ENG — English"]]){
    const button=document.createElement("button");button.type="button";button.textContent=label;button.dataset.lang=code;
    button.setAttribute("role","tab");tabs.append(button);
    if(code!=="ru"){
      const panel=document.createElement("div");panel.className="language-editor-panel bank-form";panel.dataset.lang=code;
      for(const [name,caption] of Object.entries(translatedFields)){
        if(name==="options"&&optionRows){
          const container=document.createElement("div");container.className="bank-form";
          optionPanels[code]=container;panel.append(container);continue;
        }
        const wrapper=document.createElement("label");wrapper.textContent=caption;
        const control=document.createElement(name==="options"?"textarea":"textarea");
        control.dataset.translationField=name;control.rows=name==="options"?4:3;
        control.maxLength=name==="content"?1600000:name==="explanation"||name==="back"?20000:12000;
        wrapper.append(control);panel.append(wrapper);
      }
      panels[code]=panel;
    }
    button.onclick=()=>show(code);
  }
  form.prepend(tabs,...Object.values(panels));
  const sourceLabels=sourceNames.map(name=>form.elements.namedItem(name)?.closest("label")).filter(Boolean);
  function refreshOptions(){
    if(!optionRows)return;
    const rows=optionRows();
    for(const [code,container] of Object.entries(optionPanels)){
      container.replaceChildren();
      for(const [index,row] of rows.entries()){
        const label=document.createElement("label");
        const source=document.createElement("span");source.dataset.noLocalize="";
        source.textContent=(index+1)+". "+(row.read()[0]||"—");
        const input=document.createElement("input");input.type="text";input.maxLength=1000;
        input.value=optionValues[code].get(row)||"";
        input.addEventListener("input",()=>{optionValues[code].set(row,input.value);updateIndicators();});
        label.append(source,input);container.append(label);
      }
    }
    updateIndicators();
  }
  function updateIndicators(){
    for(const button of tabs.children){
      const code=button.dataset.lang;
      if(code==="ru")continue;
      const controls=[...panels[code].querySelectorAll("[data-translation-field]")];
      const filled=controls.filter(control=>control.value.trim()).length;
      const options=optionRows?optionRows().map(row=>optionValues[code].get(row)?.trim()||""):[];
      const total=controls.length+options.length, count=filled+options.filter(Boolean).length;
      button.textContent=({kk:"KZ — Қазақша",en:"ENG — English"})[code]+(count===0?" —":count===total?" ✓":" ◐");
    }
  }
  for(const panel of Object.values(panels))panel.addEventListener("input",updateIndicators);
  function show(code){
    for(const button of tabs.children){button.setAttribute("aria-selected",String(button.dataset.lang===code));button.classList.toggle("active",button.dataset.lang===code);}
    for(const [locale,panel] of Object.entries(panels))panel.hidden=locale!==code;
    for(const label of sourceLabels)label.hidden=code!=="ru";
    onShow?.(code);
  }
  function read(){
    const result={};
    for(const [code,panel] of Object.entries(panels)){
      const fields={};
      for(const control of panel.querySelectorAll("[data-translation-field]")){
        const value=control.value.trim();if(!value)continue;
        fields[control.dataset.translationField]=control.dataset.translationField==="options"?value.split(/\r?\n/).map(line=>line.trim()):
          control.dataset.translationField==="content"?JSON.parse(value):value;
      }
      if(optionRows){
        const options=optionRows().map(row=>(optionValues[code].get(row)||"").trim());
        if(options.some(Boolean))fields.options=options;
      }
      if(Object.keys(fields).length)result[code]=fields;
    }
    return result;
  }
  function load(value={}){
    if(optionRows){
      const rows=optionRows();
      for(const code of ["kk","en"]){
        optionValues[code].clear();
        rows.forEach((row,index)=>optionValues[code].set(row,value?.[code]?.options?.[index]||""));
      }
      refreshOptions();
    }
    for(const [code,panel] of Object.entries(panels))for(const control of panel.querySelectorAll("[data-translation-field]")){
      const field=value?.[code]?.[control.dataset.translationField];
      control.value=Array.isArray(field)?field.join("\n"):field&&typeof field==="object"?JSON.stringify(field,null,2):field||"";
    }
    show("ru");
    updateIndicators();
  }
  show("ru");
  updateIndicators();
  return {read,load,show,refreshOptions,destroy:()=>{tabs.remove();Object.values(panels).forEach(panel=>panel.remove());sourceLabels.forEach(label=>label.hidden=false);}};
}

export function translationBadge(translations,code,required){
  const version=translations?.[code];
  if(!version||typeof version!=="object")return "—";
  const filled=required.filter(field=>Array.isArray(version[field])?version[field].some(Boolean):
    typeof version[field]==="string"&&version[field].trim()).length;
  return filled===0?"—":filled===required.length?"✓":"◐";
}
