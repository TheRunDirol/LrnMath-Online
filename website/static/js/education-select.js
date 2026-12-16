(() => {
  const courses = {
    "Начальная и средняя школа": Array.from({length:9},(_,i)=>`${i+1} класс`),
    "Старшая школа": ["10 класс","11 класс","12 класс"],
    "Колледж / профессиональное образование": Array.from({length:4},(_,i)=>`${i+1} курс`),
    "Бакалавриат": Array.from({length:5},(_,i)=>`${i+1} курс`),
    "Магистратура": Array.from({length:3},(_,i)=>`${i+1} курс`),
    "Докторантура": Array.from({length:4},(_,i)=>`${i+1} курс`),
    "Закончил обучение": [], "Другое": null,
  };
  const labels = {
    ru: ["Начальная и средняя школа","Старшая школа","Колледж / профессиональное образование","Бакалавриат","Магистратура","Докторантура","Закончил обучение","Другое"],
    kk: ["Бастауыш және орта мектеп","Жоғары сынып","Колледж / кәсіптік білім","Бакалавриат","Магистратура","Докторантура","Оқуды аяқтады","Басқа"],
    en: ["Primary and middle school","High school","College / vocational education","Bachelor's degree","Master's degree","Doctoral degree","Finished education","Other"],
  };
  const legacy = {"Бакалавр":"Бакалавриат","Средняя школа":"Начальная и средняя школа","Высшая школа":"Старшая школа"};
  const keys=Object.keys(courses);
  let lang=(localStorage.getItem("lrnmath_language")||"ru").toLowerCase();
  function canonical(value){return legacy[value]||value||"";}
  function bind(educationId,courseId){
    let education=document.getElementById(educationId),course=document.getElementById(courseId);
    if(!education||!course)return;
    if(education.tagName!=="SELECT"){
      const select=document.createElement("select");select.id=education.id;select.required=education.required;
      education.replaceWith(select);education=select;
    }
    education.replaceChildren(new Option("—",""),...keys.map((key,i)=>new Option((labels[lang]||labels.ru)[i],key)));
    const suggestions=document.createElement("datalist");suggestions.id=`${courseId}-options`;course.after(suggestions);course.setAttribute("list",suggestions.id);
    const update=(changed=false)=>{
      const allowed=courses[canonical(education.value)];
      const visible=allowed===null||Array.isArray(allowed)&&allowed.length>0;
      const label=course.closest("label");if(label)label.hidden=!visible;
      suggestions.replaceChildren(...(allowed||[]).map(value=>new Option(value)));
      if(changed&&(!visible||allowed&&course.value&&!allowed.includes(course.value)&&!course.value.startsWith("Другое:")))course.value="";
      if(!visible)course.value="";
      course.placeholder=allowed===null?"Уточните образование (необязательно)":"Выберите класс или курс; для другого срока введите «Другое: …»";
      course.required=Boolean(allowed?.length);
    };
    education.addEventListener("change",()=>update(true));update();
    return {education,course,update,localize:()=>{
      const selected=education.value;
      education.replaceChildren(new Option("—",""),...keys.map((key,i)=>new Option((labels[lang]||labels.ru)[i],key)));
      education.value=selected;update();
    }};
  }
  const on=bind("on-education","on-course");
  const dashboard=bind("education","study-course");
  window.LrnEducation={canonical,courses,refresh:()=>{on?.update();dashboard?.update();}};
  window.addEventListener("lrn-language-changed",event=>{
    lang=event.detail.language;on?.localize();dashboard?.localize();
  });
})();
