(() => {
  const locales=["ru","kk","en"];let language=(localStorage.getItem("lrnmath_language")||"ru").toLowerCase();
  const display=Object.fromEntries(locales.map(locale=>[locale,new Intl.DisplayNames([locale],{type:"region"})]));
  const countryName=(code,locale=language)=>{try{return display[locale]?.of(code)||code;}catch{return code;}};
  const widgets=new Map();let countries=[];
  function create(selector,id){
    const anchor=document.querySelector(selector)?.closest("label");if(!anchor)return;
    const label=document.createElement("label");label.className="country-combobox-label";label.textContent="Страна";
    const box=document.createElement("span");box.className="country-combobox";
    const search=document.createElement("input");search.type="search";search.placeholder="Выберите или найдите страну";
    search.autocomplete="off";search.setAttribute("role","combobox");search.setAttribute("aria-autocomplete","list");
    search.setAttribute("aria-expanded","false");search.setAttribute("aria-label","Страна");
    const selected=document.createElement("input");selected.type="hidden";selected.id=id;
    const list=document.createElement("span");list.className="country-combobox-list";list.setAttribute("role","listbox");list.hidden=true;
    list.id=`${id}-list`;search.setAttribute("aria-controls",list.id);
    box.append(search,selected,list);label.append(box);anchor.after(label);
    if(id==="country-code"){
      selected.disabled=true;search.disabled=true;
      const edit=document.createElement("button");edit.type="button";edit.className="profile-field-edit";
      edit.dataset.profileEdit="country_code";edit.setAttribute("aria-label","Изменить страну");edit.textContent="✎";label.append(edit);
    }
    let active=0,visible=[];
    const close=()=>{list.hidden=true;search.setAttribute("aria-expanded","false");search.value=selected.value?countryName(selected.value):"";};
    const render=()=>{
      const term=search.value.trim().toLocaleLowerCase();
      visible=countries.filter(item=>!term||item.code.toLowerCase()===term||locales.some(locale=>item.names[locale].toLocaleLowerCase().includes(term)));
      active=0;list.replaceChildren();
      for(const item of visible){const option=document.createElement("button");option.type="button";option.className="country-combobox-option";
        option.setAttribute("role","option");option.textContent=item.names[language]||item.names.ru;
        option.onclick=()=>setValue(id,item.code,true);list.append(option);}
      list.hidden=false;search.setAttribute("aria-expanded","true");
    };
    search.addEventListener("focus",()=>{search.value="";render();});
    search.addEventListener("input",render);
    search.addEventListener("keydown",event=>{
      if(event.key==="Escape"){close();search.value=countryName(selected.value);return;}
      if(event.key==="ArrowDown"||event.key==="ArrowUp"){
        event.preventDefault();if(list.hidden)render();if(!visible.length)return;
        active=(active+(event.key==="ArrowDown"?1:-1)+visible.length)%visible.length;
        list.children[active]?.scrollIntoView({block:"nearest"});return;
      }
      if(event.key==="Enter"&&!list.hidden&&visible[active]){event.preventDefault();setValue(id,visible[active].code,true);}
    });
    document.addEventListener("pointerdown",event=>{if(!label.contains(event.target))close();});
    widgets.set(id,{search,selected,close});
  }
  function setValue(id,code,notify=false){
    const widget=widgets.get(id);if(!widget)return;
    widget.selected.value=code||"";widget.search.value=code?countryName(code):"";widget.close();
    if(notify)widget.selected.dispatchEvent(new Event("change",{bubbles:true}));
  }
  create("#on-birth","on-country");create("#birth-date","country-code");create("#reg-email","reg-country");
  const ready=fetch("/api/v1/countries").then(response=>{if(!response.ok)throw new Error("Не удалось загрузить список стран");return response.json();}).then(data=>{
    countries=(data.items||[]).map(item=>({code:item.code,names:Object.fromEntries(locales.map(locale=>[locale,countryName(item.code,locale)]))}));
    countries.sort((a,b)=>a.names[language].localeCompare(b.names[language],language));return countries;
  });
  window.LrnCountries={ready,name:countryName,setValue,focus:id=>{const widget=widgets.get(id);if(widget){widget.selected.disabled=false;widget.search.disabled=false;widget.search.focus();}},disable:id=>{const widget=widgets.get(id);if(widget){widget.selected.disabled=true;widget.search.disabled=true;}}};
  window.addEventListener("lrn-language-changed",event=>{
    language=locales.includes(event.detail.language)?event.detail.language:"ru";
    countries.sort((a,b)=>a.names[language].localeCompare(b.names[language],language));
    for(const widget of widgets.values())widget.close();
  });
})();
