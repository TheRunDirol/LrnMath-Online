(() => {
  // Values stay stable for the API; only option labels change with the UI language.
  const courses = {
    "Начальная и средняя школа": Array.from({ length: 9 }, (_, i) => `${i + 1} класс`),
    "Старшая школа": ["10 класс", "11 класс", "12 класс"],
    "Колледж / профессиональное образование": Array.from({ length: 4 }, (_, i) => `${i + 1} курс`),
    "Бакалавриат": Array.from({ length: 5 }, (_, i) => `${i + 1} курс`),
    "Магистратура": Array.from({ length: 3 }, (_, i) => `${i + 1} курс`),
    "Докторантура": Array.from({ length: 4 }, (_, i) => `${i + 1} курс`),
    "Закончил обучение": [], "Другое": null,
  };
  const labels = {
    ru: ["Начальная и средняя школа", "Старшая школа", "Колледж / профессиональное образование", "Бакалавриат", "Магистратура", "Докторантура", "Закончил обучение", "Другое"],
    kk: ["Бастауыш және орта мектеп", "Жоғары сынып", "Колледж / кәсіптік білім", "Бакалавриат", "Магистратура", "Докторантура", "Оқуды аяқтады", "Басқа"],
    en: ["Primary and middle school", "High school", "College / vocational education", "Bachelor's degree", "Master's degree", "Doctoral degree", "Finished education", "Other"],
  };
  const legacy = { "Бакалавр": "Бакалавриат", "Средняя школа": "Начальная и средняя школа", "Высшая школа": "Старшая школа" };
  const keys = Object.keys(courses);
  const otherValue = "__other__";
  let lang = (localStorage.getItem("lrnmath_language") || "ru").toLowerCase();
  const widgets = new Map();
  const translate = (ru, kk, en) => ({ ru, kk, en })[lang] || ru;
  function canonical(value) { return legacy[value] || value || ""; }
  function courseLabel(value) {
    const number = value.split(" ")[0];
    return value.endsWith("класс") ? translate(`${number} класс`, `${number}-сынып`, `Grade ${number}`)
      : translate(`${number} курс`, `${number}-курс`, `Year ${number}`);
  }
  function bind(educationId, courseId) {
    let education = document.getElementById(educationId);
    let course = document.getElementById(courseId);
    if (!education || !course) return;
    if (education.tagName !== "SELECT") {
      const select = document.createElement("select");
      select.id = education.id;
      select.required = education.required;
      select.disabled = education.disabled;
      education.replaceWith(select);
      education = select;
    }
    if (course.tagName !== "SELECT") {
      const select = document.createElement("select");
      select.id = course.id;
      select.required = course.required;
      select.disabled = course.disabled;
      course.replaceWith(select);
      course = select;
    }
    const custom = document.createElement("input");
    custom.id = `${courseId}-custom`;
    custom.className = "education-custom-input";
    custom.maxLength = 72;
    custom.hidden = true;
    custom.disabled = true;
    custom.placeholder = translate("Укажите свой курс или класс", "Өз курсыңызды немесе сыныбыңызды көрсетіңіз", "Enter your year or grade");
    const row = course.closest(".profile-input-row");
    if (row) row.after(custom); else course.after(custom);
    const label = course.closest("label");
    function options() {
      const selected = education.value;
      education.replaceChildren(new Option(translate("Выберите образование", "Білім деңгейін таңдаңыз", "Select education"), ""),
        ...keys.map((key, i) => new Option((labels[lang] || labels.ru)[i], key)));
      education.value = selected;
    }
    function update(changed = false) {
      const allowed = courses[canonical(education.value)];
      const visible = allowed === null || Array.isArray(allowed) && allowed.length > 0;
      const oldValue = changed ? "" : getValue(courseId);
      if (label) label.hidden = !visible;
      course.replaceChildren(new Option(translate("Выберите класс или курс", "Сыныпты немесе курсты таңдаңыз", "Select grade or year"), ""),
        ...(allowed || []).map(value => new Option(courseLabel(value), value)),
        new Option(translate("Другое…", "Басқа…", "Other…"), otherValue));
      course.required = Boolean(allowed?.length);
      setValue(courseId, oldValue);
      if (!visible) { course.value = ""; custom.value = ""; }
    }
    function syncCustom() {
      custom.hidden = course.value !== otherValue;
      custom.disabled = custom.hidden || course.disabled;
      custom.required = !custom.hidden && Boolean(courses[canonical(education.value)]?.length);
    }
    widgets.set(courseId, { course, custom, education, update, syncCustom });
    education.addEventListener("change", () => update(true));
    course.addEventListener("change", syncCustom);
    options();
    update();
    return { localize: () => { options(); update(); custom.placeholder = translate("Укажите свой курс или класс", "Өз курсыңызды немесе сыныбыңызды көрсетіңіз", "Enter your year or grade"); } };
  }
  function getValue(id) {
    const widget = widgets.get(id);
    if (!widget) return "";
    if (widget.course.value !== otherValue) return widget.course.value;
    const value = widget.custom.value.trim();
    return value ? `Другое: ${value}` : "";
  }
  function setValue(id, value) {
    const widget = widgets.get(id);
    if (!widget) return;
    const { course, custom } = widget;
    const selected = String(value || "").trim();
    if ([...course.options].some(option => option.value === selected)) {
      course.value = selected;
      custom.value = "";
    } else if (selected) {
      course.value = otherValue;
      custom.value = selected.startsWith("Другое: ") ? selected.slice(8) : selected;
    } else {
      course.value = "";
      custom.value = "";
    }
    widget.syncCustom();
  }
  function setDisabled(id, disabled) {
    const widget = widgets.get(id);
    if (!widget) return;
    widget.course.disabled = disabled;
    widget.syncCustom();
  }
  const on = bind("on-education", "on-course");
  const dashboard = bind("education", "study-course");
  window.LrnEducation = { canonical, courses, getValue, setValue, setDisabled,
    refresh: () => { widgets.get("on-course")?.update(); widgets.get("study-course")?.update(); } };
  window.addEventListener("lrn-language-changed", event => {
    lang = ["ru", "kk", "en"].includes(event.detail.language) ? event.detail.language : "ru";
    on?.localize(); dashboard?.localize();
  });
})();
