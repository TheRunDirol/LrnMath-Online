const statusEl=document.querySelector("#reset-status");
const form=document.querySelector("#password-form");
const config=window.LRNMATH_CONFIG||{};
let supabaseClient;
function status(message,error=false){statusEl.textContent=message;statusEl.classList.toggle("error",error);}
async function boot(){
  if(!config.authConfigured||!config.supabaseUrl||!config.supabasePublishableKey||!window.supabase){
    status("Восстановление временно недоступно. Попробуйте позже.",true);return;
  }
  supabaseClient=window.supabase.createClient(config.supabaseUrl,config.supabasePublishableKey,
    {auth:{persistSession:true,autoRefreshToken:true,detectSessionInUrl:true}});
  const {data,error}=await supabaseClient.auth.getSession();
  if(error||!data.session){status("Ссылка недействительна или устарела. Запросите письмо для восстановления ещё раз.",true);return;}
  form.hidden=false;status("Ссылка подтверждена. Введите новый пароль.");
}
form.addEventListener("submit",async event=>{
  event.preventDefault();
  const password=document.querySelector("#new-password").value;
  const confirmation=document.querySelector("#confirm-password").value;
  if(password.length<8){status("Пароль должен содержать не менее 8 символов.",true);return;}
  if(password!==confirmation){status("Пароли не совпадают.",true);return;}
  const button=form.querySelector("button");button.disabled=true;status("Сохраняем пароль…");
  try{
    const {error}=await supabaseClient.auth.updateUser({password});
    if(error)throw error;
    form.reset();form.hidden=true;status("Пароль изменён. Теперь можно войти с новым паролем.");
  }catch(error){status(window.LrnMathErrors.message(error,"Не удалось изменить пароль. Проверьте данные и попробуйте снова."),true);}
  finally{button.disabled=false;}
});
boot().catch(()=>status("Не удалось проверить ссылку. Запросите восстановление ещё раз.",true));
