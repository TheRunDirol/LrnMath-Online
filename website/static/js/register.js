const $=s=>document.querySelector(s),cfg=window.LRNMATH_CONFIG||{};
const form=$("#register-form"),status=$("#register-status"),userStatus=$("#username-status"),submit=$("#create-account");
let client,availabilityTimer,usernameAvailable=null;
const usernamePattern=/^[A-Za-z0-9_.-]{3,32}$/;
function message(node,text,error=false){node.textContent=text;node.classList.toggle("error",error);}
function passwordValid(value){return value.length>=8&&/[a-z]/.test(value)&&/[A-Z]/.test(value)&&/[0-9]/.test(value);}
if(!cfg.authConfigured||!cfg.supabaseUrl||!cfg.supabasePublishableKey||!window.supabase){
  message(status,"Регистрация временно недоступна. Попробуйте позже.",true);submit.disabled=true;
}else if(!cfg.backendConfigured){
  message(status,"Supabase настроен, но серверный профиль недоступен: добавьте DATABASE_URL в корневой .env и перезапустите Flask.",true);submit.disabled=true;
}else{
  client=window.supabase.createClient(cfg.supabaseUrl,cfg.supabasePublishableKey,{auth:{persistSession:true,autoRefreshToken:true,detectSessionInUrl:true}});
  $("#reg-username").addEventListener("input",()=>{
    clearTimeout(availabilityTimer);usernameAvailable=null;const value=$("#reg-username").value.trim();
    if(!value)return message(userStatus,"");if(!usernamePattern.test(value))return message(userStatus,"Никнейм должен содержать 3–32 латинские буквы, цифры или символы . _ -.",true);
    message(userStatus,"Проверяем доступность…");availabilityTimer=setTimeout(async()=>{try{const response=await fetch(`/api/v1/auth/username-availability?username=${encodeURIComponent(value)}`),data=await response.json();if(!response.ok)throw new Error(data.error);usernameAvailable=data.available;message(userStatus,data.available?"Никнейм свободен.":"Этот никнейм уже занят.",!data.available);}catch(error){usernameAvailable=null;message(userStatus,error.message,true);}},300);
  });
  form.addEventListener("submit",async event=>{
    event.preventDefault();message(status,"");const username=$("#reg-username").value.trim(),email=$("#reg-email").value.trim(),password=$("#reg-password").value,confirmPassword=$("#reg-confirm").value;
    if(!usernamePattern.test(username)){message(status,"Проверьте формат никнейма.",true);return;}
    if(!email||!$("#reg-email").checkValidity()){message(status,"Введите корректный email.",true);return;}
    if(!passwordValid(password)){message(status,"Пароль должен содержать не менее 8 символов, строчные и заглавные буквы и цифру.",true);return;}
    if(password!==confirmPassword){message(status,"Пароли не совпадают.",true);return;}
    submit.disabled=true;submit.textContent="Создаём аккаунт…";message(status,"Проверяем никнейм…");
    try{
      const check=await fetch(`/api/v1/auth/username-availability?username=${encodeURIComponent(username)}`),available=await check.json();
      if(!check.ok)throw new Error(available.error||"Регистрация временно недоступна. Попробуйте позже.");
      if(!available.available)throw new Error("Этот никнейм уже занят.");
      const {data,error}=await client.auth.signUp({email,password,options:{data:{username},emailRedirectTo:location.origin+"/login"}});if(error)throw error;
      if(data.session){
        const response=await fetch("/api/v1/me",{method:"PATCH",headers:{"Content-Type":"application/json",Authorization:`Bearer ${data.session.access_token}`},body:JSON.stringify({username})});
        if(!response.ok){const result=await response.json();throw new Error(result.error||"Аккаунт создан, но профиль пока не сохранился. Войдите позже.");}
        message(status,"Аккаунт создан. Открываем личный кабинет…");location.href="/login#account";
      }else{
        message(status,"Аккаунт создан. Проверьте почту и подтвердите адрес, затем войдите в LrnMath.");form.reset();usernameAvailable=null;message(userStatus,"");
      }
    }catch(error){
      const raw=String(error.message||"");
      message(status,/already|registered|exists/i.test(raw)?"Аккаунт с этим email уже существует.":raw,true);
    }finally{submit.disabled=false;submit.textContent="Создать аккаунт";}
  });
}
