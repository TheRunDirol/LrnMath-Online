(() => {
  const form=document.querySelector("#support-form");
  if(!form)return;
  const status=document.querySelector("#support-status");
  form.addEventListener("submit",async event=>{
    event.preventDefault();
    const button=form.querySelector("button[type=submit]");
    if(button.disabled)return;
    const files=form.querySelector("[name=images]").files;
    if(files.length>3||[...files].some(file=>file.size>1048576)){
      status.textContent="До 3 изображений, каждое до 1 МБ.";return;
    }
    button.disabled=true;status.textContent="Отправляем заявку…";
    try{
      const response=await fetch("/api/v1/support/tickets",{method:"POST",body:new FormData(form)});
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||"Не удалось отправить заявку.");
      form.reset();
      status.textContent="Заявка отправлена. После рассмотрения администратор ответит на указанную почту.";
    }catch(error){status.textContent=error.message||"Ошибка отправки. Попробуйте позже.";}
    finally{button.disabled=false;}
  });
})();
