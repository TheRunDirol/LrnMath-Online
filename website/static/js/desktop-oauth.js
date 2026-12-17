(() => {
  const params=new URLSearchParams(location.search);
  const title=document.querySelector("#oauth-title"), message=document.querySelector("#oauth-message");
  if(location.pathname==="/auth/desktop-complete"){
    const failed=params.get("status")==="failed";
    title.textContent=failed?"Не удалось завершить вход":"Вход завершён";
    message.textContent=failed?"Вернитесь в Desktop и повторите вход.":"Вернитесь в приложение LrnMath. Эту вкладку можно закрыть.";
    return;
  }
  const attempt=params.get("attempt"), code=params.get("code");
  if(!attempt||!(/^[A-Za-z0-9_-]{32}$/).test(attempt)||(!code&&!params.has("error"))){
    title.textContent="Не удалось завершить вход";
    message.textContent="Начните вход через Google в приложении LrnMath.";
    return;
  }
  const target=new URL("http://127.0.0.1:8765/auth/callback");
  target.searchParams.set("attempt",attempt);
  if(code)target.searchParams.set("code",code);
  else target.searchParams.set("error","cancelled");
  location.replace(target.href);
})();
