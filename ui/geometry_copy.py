"""Localized descriptions of built-in geometry figures. Formulas stay unchanged."""

GEOMETRY_TEXT = {
    "Квадрат — четырёхугольник с равными сторонами и прямыми углами; в пространстве он лежит в выбранной плоскости.": (
        "Шаршы — қабырғалары тең, бұрыштары тік төртбұрыш. Кеңістікте ол таңдалған жазықтықта жатады.",
        "A square is a quadrilateral with equal sides and right angles. In space it lies in the selected plane."),
    "Прямоугольник — четырёхугольник с прямыми углами и попарно равными противоположными сторонами.": (
        "Тіктөртбұрыш — бұрыштары тік, қарама-қарсы қабырғалары жұп-жұбымен тең төртбұрыш.",
        "A rectangle is a quadrilateral with right angles and equal opposite sides."),
    "Треугольник — многоугольник с тремя сторонами; модель показывает равнобедренный треугольник по основанию и высоте.": (
        "Үшбұрыш — үш қабырғалы көпбұрыш. Модельде табаны мен биіктігі бойынша теңбүйірлі үшбұрыш көрсетілген.",
        "A triangle is a polygon with three sides. This model shows an isosceles triangle defined by its base and height."),
    "Окружность — множество точек плоскости, равноудалённых от центра; отображаемая ломаная лишь приближает её границу.": (
        "Шеңбер — центрден бірдей қашықтықтағы жазықтық нүктелерінің жиыны. Көрсетілген сынық сызық оның шекарасын жуықтайды.",
        "A circle is the set of points in a plane equidistant from its center. The displayed polygonal line approximates its boundary."),
    "Куб — прямоугольный параллелепипед, у которого все рёбра равны.": (
        "Куб — барлық қырлары тең тікбұрышты параллелепипед.",
        "A cube is a rectangular cuboid with all edges equal."),
    "Прямоугольный параллелепипед — тело с шестью прямоугольными гранями.": (
        "Тікбұрышты параллелепипед — алты тікбұрышты жағы бар дене.",
        "A cuboid is a solid with six rectangular faces."),
    "Треугольная призма имеет два равных параллельных треугольных основания и три боковые грани.": (
        "Үшбұрышты призманың екі тең параллель үшбұрышты табаны және үш бүйір жағы бар.",
        "A triangular prism has two congruent parallel triangular bases and three lateral faces."),
    "Четырёхугольная пирамида имеет квадратное основание и вершину вне его плоскости.": (
        "Төртбұрышты пирамиданың табаны шаршы, ал төбесі оның жазықтығынан тыс жатыр.",
        "This quadrilateral pyramid has a square base and an apex outside its plane."),
    "Сфера — множество точек пространства, находящихся на расстоянии r от центра; её поверхность является границей шара.": (
        "Сфера — центрден r қашықтықтағы кеңістік нүктелерінің жиыны. Ол шардың шекарасы.",
        "A sphere is the set of points in space at distance r from its center. It is the boundary of a ball."),
    "S = a²: площадь равна произведению стороны на себя.": ("S = a²: аудан қабырғаның өзіне көбейтіндісіне тең.", "S = a²: the area is the side squared."),
    "P = 4a: у квадрата четыре одинаковые стороны.": ("P = 4a: шаршының төрт қабырғасы тең.", "P = 4a: a square has four equal sides."),
    "S = ab: перемножаем длину и ширину.": ("S = ab: ұзындық пен енді көбейтеміз.", "S = ab: multiply length by width."),
    "P = 2(a+b): складываем по паре равных сторон.": ("P = 2(a+b): тең қабырғалардың екі жұбын қосамыз.", "P = 2(a+b): add the two pairs of equal sides."),
    "S = bh/2: прямоугольник с тем же основанием и высотой вдвое больше треугольника.": ("S = bh/2: табаны мен биіктігі бірдей тіктөртбұрыштың ауданы үшбұрыштан екі есе үлкен.", "S = bh/2: a rectangle with the same base and height has twice the triangle’s area."),
    "L = 2πr — длина границы круга.": ("L = 2πr — дөңгелек шекарасының ұзындығы.", "L = 2πr is the circumference."),
    "S = πr² — площадь круга радиуса r.": ("S = πr² — радиусы r дөңгелектің ауданы.", "S = πr² is the area of a disk of radius r."),
    "S = 6a²: у куба шесть квадратных граней площадью a².": ("S = 6a²: кубтың әрқайсысының ауданы a² болатын алты шаршы жағы бар.", "S = 6a²: a cube has six square faces of area a²."),
    "V = a³: объём — произведение трёх равных измерений.": ("V = a³: көлем үш тең өлшемнің көбейтіндісі.", "V = a³: the volume is the product of three equal dimensions."),
    "Диагональ грани следует из теоремы Пифагора: √(a²+a²)=a√2.": ("Жақ диагоналі Пифагор теоремасы бойынша: √(a²+a²)=a√2.", "The face diagonal follows from Pythagoras’ theorem: √(a²+a²)=a√2."),
    "Пространственная диагональ: √((a√2)²+a²)=a√3.": ("Кеңістік диагоналі: √((a√2)²+a²)=a√3.", "The space diagonal is √((a√2)²+a²)=a√3."),
    "Две грани каждого из трёх типов дают S = 2(ab+ac+bc).": ("Үш түрлі жақтың әрқайсысы екеуден, сондықтан S = 2(ab+ac+bc).", "Two faces of each of the three types give S = 2(ab+ac+bc)."),
    "Объём равен произведению длины, ширины и высоты.": ("Көлем ұзындық, ен және биіктіктің көбейтіндісіне тең.", "Volume is length times width times height."),
    "Площадь основания Sₒ = bh/2; периметр равнобедренного основания Pₒ = b + 2√((b/2)²+h²).": ("Табан ауданы Sₒ = bh/2; теңбүйірлі табан периметрі Pₒ = b + 2√((b/2)²+h²).", "Base area Sₒ = bh/2; the isosceles base perimeter is Pₒ = b + 2√((b/2)²+h²)."),
    "Объём призмы — площадь основания, умноженная на длину.": ("Призма көлемі — табан ауданының ұзындыққа көбейтіндісі.", "Prism volume is the base area multiplied by its length."),
    "Апофема — высота боковой треугольной грани.": ("Апофема — бүйір үшбұрышты жақтың биіктігі.", "The slant height is the altitude of a lateral triangular face."),
    "Объём пирамиды равен трети произведения площади основания на высоту.": ("Пирамида көлемі табан ауданы мен биіктіктің көбейтіндісінің үштен біріне тең.", "A pyramid’s volume is one third of its base area times its height."),
    "Боковая поверхность равна длине окружности основания, умноженной на высоту.": ("Бүйір бетінің ауданы табан шеңберінің ұзындығын биіктікке көбейткенге тең.", "The lateral surface area is the base circumference times the height."),
    "Объём цилиндра — площадь круга основания πr², умноженная на h.": ("Цилиндр көлемі — табан ауданы πr² мен h көбейтіндісі.", "Cylinder volume is the base area πr² multiplied by h."),
    "Образующая конуса образует прямоугольный треугольник с радиусом и высотой.": ("Конустың жасаушысы радиус пен биіктікпен тікбұрышты үшбұрыш құрайды.", "The cone’s slant height forms a right triangle with its radius and height."),
    "Объём конуса равен трети объёма цилиндра с теми же основанием и высотой.": ("Конус көлемі табаны мен биіктігі бірдей цилиндр көлемінің үштен біріне тең.", "A cone has one third the volume of a cylinder with the same base and height."),
    "Площадь сферы равна четырём площадям большого круга.": ("Сфера ауданы үлкен дөңгелек ауданының төрт есесіне тең.", "The sphere’s surface area is four times the area of a great circle."),
    "Объём шара зависит от куба радиуса и равен 4πr³/3.": ("Шар көлемі радиустың кубына тәуелді және 4πr³/3 тең.", "The ball’s volume depends on the cube of the radius and equals 4πr³/3."),
}


def geometry_text(source, language):
    if language not in ("kk", "en"):
        return source
    for name, variants in {
        "Цилиндр": ("Цилиндр", "A cylinder"),
        "Конус": ("Конус", "A cone"),
    }.items():
        if source == f"{name} — тело вращения с круглым основанием и осью симметрии.":
            return (f"{variants[0]} — дөңгелек табаны мен симметрия осі бар айналу денесі."
                    if language == "kk" else f"{variants[1]} is a solid of revolution with a circular base and an axis of symmetry.")
    pair = GEOMETRY_TEXT.get(source)
    return pair[0 if language == "kk" else 1] if pair else source
