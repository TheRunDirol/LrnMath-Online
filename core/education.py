"""Shared education values; legacy profile text remains readable."""
EDUCATION_COURSES = {
    "Начальная и средняя школа": [f"{n} класс" for n in range(1, 10)],
    "Старшая школа": [f"{n} класс" for n in range(10, 13)],
    "Колледж / профессиональное образование": [f"{n} курс" for n in range(1, 5)],
    "Бакалавриат": [f"{n} курс" for n in range(1, 6)],
    "Магистратура": [f"{n} курс" for n in range(1, 4)],
    "Докторантура": [f"{n} курс" for n in range(1, 5)],
    "Закончил обучение": [],
    "Другое": None,
}
LEGACY_EDUCATION = {
    "бакалавр": "Бакалавриат", "бакалавриат": "Бакалавриат",
    "средняя школа": "Начальная и средняя школа", "школа": "Начальная и средняя школа",
    "высшая школа": "Старшая школа",
}


def canonical_education(value):
    if not isinstance(value, str):
        return ""
    cleaned=value.strip()
    return LEGACY_EDUCATION.get(cleaned.casefold(), cleaned)


def valid_education_course(education, course):
    canonical=canonical_education(education)
    if canonical not in EDUCATION_COURSES or not isinstance(course, str):
        return False
    allowed=EDUCATION_COURSES[canonical]
    if allowed is None:
        return len(course.strip()) <= 80
    other=course.strip()
    return (other in allowed or (other.startswith("Другое: ") and bool(other[8:].strip()) and len(other)<=80)) if allowed else not other
