(() => {
  const names = new Intl.DisplayNames(["ru"], { type: "region" });
  const countryName = code => { try { return names.of(code) || code; } catch { return code; } };
  function insertAfter(selector, id) {
    const anchor = document.querySelector(selector)?.closest("label");
    if (!anchor) return null;
    const label = document.createElement("label");label.textContent = "Страна";
    const search = document.createElement("input");search.type = "search";search.placeholder = "Поиск страны";search.autocomplete = "off";
    const select = document.createElement("select");select.id = id;
    label.append(search, select);anchor.after(label);
    if (id === "country-code") {
      select.disabled = true;
      const edit = document.createElement("button");edit.type = "button";edit.className = "profile-field-edit";
      edit.dataset.profileEdit = "country_code";edit.setAttribute("aria-label", "Изменить страну");edit.textContent = "✎";
      label.append(edit);
    }
    return { search, select };
  }
  const controls = [insertAfter("#on-birth", "on-country"), insertAfter("#birth-date", "country-code"),
    insertAfter("#reg-email", "reg-country")].filter(Boolean);
  const ready = fetch("/api/v1/countries").then(response => {
    if (!response.ok) throw new Error("Не удалось загрузить список стран");
    return response.json();
  }).then(data => {
    const countries = (data.items || []).map(item => ({ code: item.code, name: countryName(item.code) }))
      .sort((a, b) => a.name.localeCompare(b.name, "ru"));
    for (const { search, select } of controls) {
      const render = () => {
        const chosen = select.value, term = search.value.trim().toLocaleLowerCase("ru");
        select.replaceChildren(new Option("Не указано", ""), ...countries.filter(item =>
          !term || item.code === chosen || item.name.toLocaleLowerCase("ru").includes(term)
        ).map(item => new Option(item.name, item.code)));
        select.value = chosen;
      };
      search.addEventListener("input", render);render();
    }
    return countries;
  }).catch(error => {
    for (const { select } of controls) select.replaceChildren(new Option("Список стран недоступен", ""));
    throw error;
  });
  window.LrnCountries = { ready, name: countryName };
})();
