let supportPage=1;
document.querySelector("#support-prev").onclick=()=>{if(supportPage>1){supportPage--;loadSupport().catch(fail);}};
document.querySelector("#support-next").onclick=()=>{supportPage++;loadSupport().catch(fail);};
async function loadSupport(){
  const root=document.querySelector("#support-tickets");
  const data=await api("/admin/support/tickets?page="+supportPage);
  root.replaceChildren();
  for(const ticket of data.items){
    const row=el("article");row.className="exam-row";
    row.append(el("b",ticket.email),el("p",ticket.category+" · "+ticket.status+" · "+LrnDates.formatDateTime(ticket.created_at)));
    row.append(button("Открыть заявку",()=>openSupport(ticket.id)));
    root.append(row);
  }
  if(!data.items.length)root.append(el("p","Заявок пока нет."));
  document.querySelector("#support-prev").disabled=supportPage<=1;
  document.querySelector("#support-next").disabled=supportPage>=data.pages;
}
async function openSupport(id){
  const data=await api("/admin/support/tickets/"+encodeURIComponent(id));
  const root=document.querySelector("#support-detail");
  for(const url of root._urls||[])URL.revokeObjectURL(url);
  root._urls=[];root.replaceChildren(el("h3",data.email),el("p",data.message));
  for(const attachment of data.attachments){
    const response=await fetch("/api/v1/admin/support/attachments/"+encodeURIComponent(attachment),{headers:{Authorization:"Bearer "+session.access_token}});
    if(!response.ok)continue;
    const url=URL.createObjectURL(await response.blob());root._urls.push(url);
    const image=document.createElement("img");image.src=url;image.alt="Вложение";image.style.maxWidth="240px";root.append(image);
  }
  if(data.status!=="open"){root.append(el("p","Статус: "+data.status),el("p",data.reply||""));return;}
  const input=document.createElement("textarea");input.className="support-reply";input.placeholder="Ответ пользователю";input.maxLength=5000;
  const send=button("Отправить на почту",async()=>{
    if(!input.value.trim())return;
    send.disabled=true;
    try{await api("/admin/support/tickets/"+encodeURIComponent(id)+"/reply",{method:"POST",body:JSON.stringify({reply:input.value})});await loadSupport();await openSupport(id);}
    finally{send.disabled=false;}
  });
  root.append(input,send);
}
