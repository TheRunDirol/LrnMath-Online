(() => {
  const labels={ru:["Показать пароль","Скрыть пароль"],kk:["Құпиясөзді көрсету","Құпиясөзді жасыру"],en:["Show password","Hide password"]};
  const labelFor=visible=>(labels[window.LrnLanguage?.get()||localStorage.getItem("lrnmath_language")]||labels.ru)[visible?1:0];
  const attach = input => {
    if (!(input instanceof HTMLInputElement) || input.type !== "password" || input.dataset.visibilityReady) return;
    input.dataset.visibilityReady = "1";
    const priorButton = input.id && document.querySelector(`.password-toggle[data-toggle="${CSS.escape(input.id)}"]`);
    const wrapper = priorButton ? input.closest(".password-wrap") : document.createElement("span");
    if (!priorButton) {
      wrapper.className = "password-input-wrap";
      input.parentNode.insertBefore(wrapper, input);
      wrapper.append(input);
    }
    const button = priorButton || document.createElement("button");
    button.type = "button";
    button.classList.add("password-visibility-toggle");
    if (!button.querySelector("svg")) {
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("viewBox", "0 0 24 24");
      svg.setAttribute("aria-hidden", "true");
      const eye = document.createElementNS("http://www.w3.org/2000/svg", "path");
      eye.setAttribute("d", "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z");
      const pupil = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      pupil.setAttribute("cx", "12");
      pupil.setAttribute("cy", "12");
      pupil.setAttribute("r", "3");
      const slash = document.createElementNS("http://www.w3.org/2000/svg", "path");
      slash.setAttribute("class", "password-visibility-slash");
      slash.setAttribute("d", "m3 3 18 18");
      svg.append(eye, pupil, slash);
      button.replaceChildren(svg);
    }
    button.setAttribute("aria-label", labelFor(false));
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => {
      const visible = input.type === "password";
      input.type = visible ? "text" : "password";
      button.setAttribute("aria-label", labelFor(visible));
      button.setAttribute("aria-pressed", String(visible));
      input.focus();
    });
    if (!priorButton) wrapper.append(button);
  };
  const scan = root => root.querySelectorAll?.('input[type="password"]').forEach(attach);
  scan(document);
  window.addEventListener("lrn-language-changed",()=>document.querySelectorAll(".password-visibility-toggle").forEach(button=>{
    button.setAttribute("aria-label",labelFor(button.getAttribute("aria-pressed")==="true"));
  }));
  new MutationObserver(records => records.forEach(record => record.addedNodes.forEach(node => {
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    if (node.matches?.('input[type="password"]')) attach(node);
    scan(node);
  }))).observe(document.documentElement, {childList:true,subtree:true});
})();
