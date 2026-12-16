import {renderMarkdown,authenticatedApi,byId,element} from "./content-ui.js";
import {mountLanguageTabs,translationBadge} from "./manual-translations.js";
import {boot,selectOptions,topicsFor,button,handle,feedback} from "./assessment-admin.js";
const $=byId;

boot(async(api,catalog,subjects)=>{
  const form=$("card-form"),fields=form.elements,filterSubjects=$("filter-subject"),filterTopics=$("filter-topic");
  const languages=mountLanguageTabs(form,["front","back","description"],
    {title:"Название карточки",front:"Лицевая сторона",back:"Обратная сторона",description:"Объяснение",notes:"Примечания"});
  const topicNames=new Map(catalog.map(item=>[item.id,item.name]));
  const subjectNames=new Map(subjects);
  selectOptions(filterSubjects,subjects,"Все");selectOptions(fields.subject_id,subjects,"Выберите предмет");
  topicsFor(filterTopics,catalog,"","Все");topicsFor(fields.topic_id,catalog,"","Выберите тему");
  fields.subject_id.addEventListener("change",()=>topicsFor(fields.topic_id,catalog,fields.subject_id.value,"Выберите тему"));
  filterSubjects.addEventListener("change",()=>topicsFor(filterTopics,catalog,filterSubjects.value,"Все"));
  const state={page:1,pages:1,item:null,imageUrl:null,imagePreview:null,previewBack:false};
  const formulaList=()=>fields.formulas.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  function renderPreview(){
    const text=state.previewBack?fields.back.value:fields.front.value;
    const parts=[text,fields.description.value,state.imageUrl?`![Иллюстрация](${state.imagePreview||state.imageUrl})`:"",...formulaList().map(x=>`$$\n${x}\n$$`)].filter(Boolean).join("\n\n");
    const target=$("preview-content");target.replaceChildren();renderMarkdown(target,parts);
    $("flip-preview").textContent=state.previewBack?"Показать лицевую сторону":"Показать обратную сторону";
  }
  function setImage(url,preview){state.imageUrl=url||null;state.imagePreview=preview||null;const img=$("image-preview");img.hidden=!state.imageUrl;if(state.imageUrl){img.src=state.imagePreview||state.imageUrl;$("image-status").textContent="Иллюстрация загружена";}else{img.removeAttribute("src");$("image-status").textContent="Изображение не выбрано";}}
  function values(publish){return {id:state.item?.id,subject_id:fields.subject_id.value,topic_id:fields.topic_id.value,front:fields.front.value,back:fields.back.value,description:fields.description.value,translations:languages.read(),image_url:state.imageUrl,formulas:formulaList(),is_published:publish,is_archived:false};}
  function reset(){state.item=null;form.reset();languages.load({});setImage(null);$("editor-title").textContent="Новая карточка";$("editor-error").textContent="";$("preview-panel").hidden=true;}
  async function save(publish){
    const item=values(publish);if(!item.topic_id)throw Error("Выберите тему");
    const response=state.item?await api("/admin/flashcards/"+encodeURIComponent(state.item.id),{method:"PATCH",body:item}):await api("/admin/flashcards",{method:"POST",body:item});
    state.item=response.item;feedback("editor-error",publish?"Карточка опубликована":"Черновик сохранён");await load();
  }
  async function open(item){
    state.item=item;$("editor-title").textContent="Редактирование карточки";
    fields.subject_id.value=item.subject_id;topicsFor(fields.topic_id,catalog,item.subject_id,"Выберите тему");fields.topic_id.value=item.topic_id;
    fields.front.value=item.front;fields.back.value=item.back;fields.description.value=item.description||"";fields.formulas.value=(item.formulas||[]).join("\n");fields.is_published.checked=item.is_published;
    languages.load(item.translations||{});
    setImage(item.image_url,item.image_preview_url);$("editor").scrollIntoView({behavior:"smooth",block:"start"});
  }
  async function load(){
    const query=new URLSearchParams({page:String(state.page),search:$("search").value,subject_id:filterSubjects.value,topic_id:filterTopics.value,status:$("filter-status").value});
    const response=await api("/admin/flashcards?"+query);state.page=response.page;state.pages=response.pages;
    const rows=$("rows");rows.replaceChildren();
    for(const item of response.items){
      const row=element("tr"),front=element("td",item.front.slice(0,150)),topic=element("td",(subjectNames.get(item.subject_id)||item.subject_id)+" · "+(topicNames.get(item.topic_id)||item.topic_id));
      const status=element("td",item.is_archived?"Архив":item.is_published?"Опубликована":"Черновик"),actions=element("td");
      status.append(element("small",`RU · KZ ${translationBadge(item.translations,"kk",["front","back"])} · ENG ${translationBadge(item.translations,"en",["front","back"])}`));
      actions.append(button("Редактировать",handle(()=>open(item))));
      actions.append(button(item.is_published?"Снять с публикации":"Опубликовать",handle(async()=>{await api("/admin/flashcards/"+encodeURIComponent(item.id),{method:"PATCH",body:{is_published:!item.is_published,is_archived:false}});await load();})));
      if(!item.is_archived)actions.append(button("Архивировать",handle(async()=>{if(!confirm(window.LrnLanguage.translate("Архивировать карточку? История изучения пользователей сохранится.")))return;await api("/admin/flashcards/"+encodeURIComponent(item.id),{method:"PATCH",body:{is_published:false,is_archived:true}});await load();})));
      actions.append(button("Удалить",handle(async()=>{if(!confirm(window.LrnLanguage.translate("Удалить карточку? При наличии истории изучения сервер не позволит удалить её.")))return;await api("/admin/flashcards/"+encodeURIComponent(item.id),{method:"DELETE"});await load();})));
      row.append(front,topic,status,actions);rows.append(row);
    }
    if(!response.total){const row=element("tr"),empty=element("td","Карточки по выбранным фильтрам не найдены.");empty.colSpan=4;row.append(empty);rows.append(row);}
    $("page").textContent=`Страница ${state.page} из ${state.pages} · Всего ${response.total}`;$("prev").disabled=state.page<=1;$("next").disabled=state.page>=state.pages;
  }
  $("create").addEventListener("click",()=>{reset();$("editor").scrollIntoView({behavior:"smooth",block:"start"});});
  $("search-button").addEventListener("click",handle(async()=>{state.page=1;await load();}));
  $("prev").addEventListener("click",handle(async()=>{state.page=Math.max(1,state.page-1);await load();}));$("next").addEventListener("click",handle(async()=>{state.page=Math.min(state.pages,state.page+1);await load();}));
  $("cancel-edit").addEventListener("click",reset);
  form.addEventListener("submit",handle(async event=>{event.preventDefault();await save(false);}));
  $("publish").addEventListener("click",handle(async()=>{await save(true);}));
  $("preview-button").addEventListener("click",()=>{$("preview-panel").hidden=false;state.previewBack=false;renderPreview();});
  $("flip-preview").addEventListener("click",()=>{state.previewBack=!state.previewBack;renderPreview();});
  $("upload-image").addEventListener("click",handle(async()=>{const file=$("image-file").files[0];if(!file)throw Error("Выберите JPG, PNG или WebP");if(file.size>4*1024*1024)throw Error("Максимальный размер изображения — 4 МБ");const body=new FormData();body.append("image",file);const response=await api("/admin/questions/image",{method:"POST",formData:body});setImage(response.image_url,response.image_preview_url);}));
  $("remove-image").addEventListener("click",()=>setImage(null));
  await load();
});
