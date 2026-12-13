(() => {
  const $ = (s) => document.querySelector(s), cfg=window.LRNMATH_CONFIG||{}, emailField=document.createElement("input");
  emailField.type="email";emailField.id="confirm-email";emailField.autocomplete="email";emailField.required=true;emailField.placeholder="name@example.com";
  const label=document.createElement("label");label.textContent="Email";label.append(emailField);$("#confirm-email-label").after(label);
  emailField.value=sessionStorage.getItem("lrnmath_pending_email")||"";
  const fields=[...document.querySelectorAll("#otp-fields input")],form=$("#confirm-form"),submit=$("#confirm-submit"),resend=$("#resend-code");
  let countdown=0;
  const show=(text,error=false)=>{const n=$("#confirm-status");n.textContent=text||"";n.classList.toggle("error",error);};
  function log(stage,error){const message=String(error?.message||error||"Error").replace(/\b(?:sb_secret_[A-Za-z0-9_-]+|eyJ[A-Za-z0-9_.-]+)\b/g,"[REDACTED]").slice(0,220);console.error("[LrnMath email confirmation]",{stage,status:error?.status||null,code:error?.code||null,message});}
  if(!cfg.authConfigured||!window.supabase){show("Подтверждение временно недоступно. Попробуйте позже.",true);submit.disabled=true;resend.disabled=true;return;}
  const client=window.supabase.createClient(cfg.supabaseUrl,cfg.supabasePublishableKey,{auth:{persistSession:true,autoRefreshToken:true,detectSessionInUrl:true}});
  function timer(seconds=60){countdown=seconds;resend.disabled=true;const tick=()=>{if(countdown<=0){$("#resend-timer").textContent="";resend.disabled=false;return;}$("#resend-timer").textContent=`Повторный код можно запросить через ${countdown} сек.`;countdown-=1;setTimeout(tick,1000);};tick();}
  fields.forEach((field,index)=>{
    field.addEventListener("input",()=>{const value=field.value.replace(/\D/g,"");field.value=value.slice(-1);if(field.value&&fields[index+1])fields[index+1].focus();});
    field.addEventListener("keydown",event=>{if(event.key==="Backspace"&&!field.value&&fields[index-1])fields[index-1].focus();if(event.key==="ArrowLeft"&&fields[index-1])fields[index-1].focus();if(event.key==="ArrowRight"&&fields[index+1])fields[index+1].focus();});
    field.addEventListener("paste",event=>{const value=event.clipboardData?.getData("text")||"";const digits=value.replace(/\D/g,"").slice(0,6);if(digits.length){event.preventDefault();digits.split("").forEach((digit,i)=>fields[i].value=digit);fields[Math.min(digits.length,5)].focus();}});
  });
  form.addEventListener("submit",async event=>{
    event.preventDefault();const email=emailField.value.trim(),token=fields.map(field=>field.value).join("");
    if(!emailField.reportValidity())return;if(!/^\d{6}$/.test(token)){show("Введи все шесть цифр из письма.",true);return;}
    submit.disabled=true;show("Проверяем код…");
    try{
      const {data,error}=await client.auth.verifyOtp({email,token,type:"signup"});if(error)throw error;
      if(!data?.user?.id)throw new Error("Supabase не подтвердил пользователя.");
      if(!data.session){show("Email подтверждён. Теперь войди, чтобы продолжить настройку профиля.");setTimeout(()=>location.replace("/login"),1500);return;}
      sessionStorage.removeItem("lrnmath_pending_email");show("Email подтверждён. Переходим к настройке профиля…");location.replace("/login#account");
    }catch(error){log("verify_otp",error);const raw=String(error.message||"").toLowerCase();show(/expired|token has expired/.test(raw)?"Срок действия кода истёк. Запроси новый.":/invalid|otp|token/.test(raw)?"Код неверный или уже использован. Проверь письмо или запроси новый.":window.LrnMathErrors.message(error,"Не удалось подтвердить код. Проверьте его и попробуйте снова."),true);submit.disabled=false;}
  });
  resend.addEventListener("click",async()=>{const email=emailField.value.trim();if(!emailField.reportValidity())return;resend.disabled=true;show("Отправляем новый код…");try{const {error}=await client.auth.resend({type:"signup",email});if(error)throw error;show("Новый код отправлен. Проверь входящие и папку «Спам».");timer(60);}catch(error){log("resend_otp",error);const raw=String(error.message||"").toLowerCase();show(/rate|too many|429/.test(raw)?"Слишком много запросов. Подожди немного и попробуй снова.":window.LrnMathErrors.message(error,"Не удалось отправить код. Проверьте Email и попробуйте позже."),true);resend.disabled=false;}});
  timer(0);
})();
