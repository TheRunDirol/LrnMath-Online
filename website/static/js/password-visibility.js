(() => {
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
    button.textContent = "Показать";
    button.setAttribute("aria-label", "Показать пароль");
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => {
      const visible = input.type === "password";
      input.type = visible ? "text" : "password";
      button.textContent = visible ? "Скрыть" : "Показать";
      button.setAttribute("aria-label", visible ? "Скрыть пароль" : "Показать пароль");
      button.setAttribute("aria-pressed", String(visible));
      input.focus();
    });
    if (!priorButton) wrapper.append(button);
  };
  const scan = root => root.querySelectorAll?.('input[type="password"]').forEach(attach);
  scan(document);
  new MutationObserver(records => records.forEach(record => record.addedNodes.forEach(node => {
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    if (node.matches?.('input[type="password"]')) attach(node);
    scan(node);
  }))).observe(document.documentElement, {childList:true,subtree:true});
})();
