(() => {
  const form = document.querySelector("#support-form");
  if (!form) return;
  const status = document.querySelector("#support-status");
  const input = form.querySelector("[name=images]");
  const previews = form.querySelector(".support-previews");
  let attachments = [];
  const translate = source => window.LrnLanguage?.translate(source) || source;
  let statusSource = "";
  function showStatus(source) {
    statusSource = source;
    status.textContent = translate(source);
  }
  function refreshLanguage() {
    if (statusSource) status.textContent = translate(statusSource);
    previews.querySelectorAll(".support-remove").forEach(button =>
      button.setAttribute("aria-label", translate("Удалить вложение")));
  }
  window.addEventListener("lrn-language-changed", refreshLanguage);

  function render() {
    previews.replaceChildren();
    for (const item of attachments) {
      const card = document.createElement("div");
      card.className = "support-preview";
      const image = document.createElement("img");
      image.src = item.url;
      image.alt = "";
      const name = document.createElement("span");
      name.textContent = item.file.name;
      name.title = item.file.name;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "support-remove";
      remove.textContent = "×";
      remove.setAttribute("aria-label", translate("Удалить вложение"));
      remove.addEventListener("click", () => {
        URL.revokeObjectURL(item.url);
        attachments = attachments.filter(entry => entry !== item);
        render();
      });
      card.append(image, name, remove);
      previews.append(card);
    }
  }

  input.addEventListener("change", () => {
    let invalid = false;
    for (const file of input.files) {
      if (attachments.length >= 3 || file.size > 1048576 ||
          !["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
        invalid = true;
        continue;
      }
      if (attachments.some(item => item.file.name === file.name &&
          item.file.size === file.size && item.file.lastModified === file.lastModified)) continue;
      attachments.push({file, url: URL.createObjectURL(file)});
    }
    input.value = "";
    showStatus(invalid ? "До 3 изображений, каждое до 1 МБ (PNG, JPEG, WebP)." : "");
    render();
  });

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button[type=submit]");
    if (button.disabled) return;
    const body = new FormData(form);
    body.delete("images");
    for (const item of attachments) body.append("images", item.file, item.file.name);
    button.disabled = true;
    showStatus("Отправляем заявку…");
    try {
      const response = await fetch("/api/v1/support/tickets", {method: "POST", body});
      const data = await response.json();
      if (!response.ok) {
        console.warn("Support request failed", {status: response.status, code: data.code || null, reason: data.reason || null});
        throw new Error(data.error || "Не удалось отправить заявку.");
      }
      form.reset();
      attachments.forEach(item => URL.revokeObjectURL(item.url));
      attachments = [];
      render();
      showStatus("Заявка отправлена. После рассмотрения администратор ответит на указанную почту.");
    } catch (error) {
      showStatus(error.message || "Ошибка отправки. Попробуйте позже.");
    } finally {
      button.disabled = false;
    }
  });
})();
