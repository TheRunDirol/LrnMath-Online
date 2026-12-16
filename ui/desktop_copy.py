"""Localized instructional copy for built-in Desktop screens."""

COPY = {
    "fibonacci.sequence": (
        r"Үшінші мүшеден бастап әр сан алдыңғы екі санның қосындысынан шығады. Бастапқы екі мәнді **1 және 1** деп аламыз. Одан кейін 2, 3, 5, 8, 13, 21 және т.б. шығады. Кейде тізбек нөлінші мүшеден басталады: $F_0=0$, $F_1=1$; қосу ережесі өзгермейді.",
        r"Starting with the third term, each number is the sum of the preceding two. Begin with **1 and 1**. The next terms are 2, 3, 5, 8, 13, 21, and so on. Sometimes the sequence starts at index zero: $F_0=0$, $F_1=1$; the addition rule stays the same.",
    ),
    "fibonacci.ratio": (
        r"Әр санды алдыңғысына бөлгенде қатынас бір санға, $\varphi$-ге, жақындайды. Бұл әрбір қадамдағы теңдік емес, көршілес сандар қатынасының шегі. Оң $\varphi$ саны $\varphi^2=\varphi+1$ теңдеуін қанағаттандырады, сондықтан $\varphi=(1+\sqrt5)/2\approx{phi_value}$.",
        r"Dividing each number by its predecessor gives ratios approaching $\varphi$. This is the limit of ratios of consecutive terms, not an equality at every finite step. The positive number $\varphi$ satisfies $\varphi^2=\varphi+1$, so $\varphi=(1+\sqrt5)/2\approx{phi_value}$.",
    ),
    "fibonacci.geometry": (
        r"Алтын тіктөртбұрыштың ұзын және қысқа қабырғаларының қатынасы $\varphi$-ге тең. Одан шаршыны қиып алсақ, қалған бөлік те алтын тіктөртбұрыш болады. Қабырғалары $1,1,2,3,5,8,\ldots$ болатын шаршыларды ретімен орналастыруға болады. Олардың ішіндегі шеңбер ширектері **Фибоначчи спиралін** береді. Ол алтын логарифмдік спиральға жуықтайды.\n\nӨсімдіктерде филлотаксис жиі кездеседі. Бұл — жапырақтардың немесе тұқымдардың $137.5^\circ$-қа жуық бұрышпен орналасуы. Көрінетін спираль қатарларының саны көбіне көршілес Фибоначчи сандары болады. Бұл байқалатын биологиялық заңдылық, әр өсімдік үшін міндетті қатынас емес.",
        r"A golden rectangle has a long-to-short side ratio of $\varphi$. Removing a square leaves another golden rectangle. Squares with sides $1,1,2,3,5,8,\ldots$ can be arranged in sequence. Quarter circles inside them form the **Fibonacci spiral**, an approximation to the golden logarithmic spiral.\n\nPlants often show phyllotaxis: leaves or seeds arranged at an angle close to $137.5^\circ$. The number of visible spiral rows is often a pair of consecutive Fibonacci numbers. This is an observed biological pattern, with exceptions.",
    ),
    "fibonacci.worked": (
        r"**Мысал.** $F_7/F_6$ қатынасын табайық. Қажетті мүшелер: $1,1,2,3,5,8,13$. Сонда $F_7/F_6=\frac{13}{8}=1.625$ — бұл $\varphi\approx1.618$ санына жақын, бірақ оған тең емес.\n\n**Өзін-өзі тексеру:** 1) $F_8$ табыңыз. 2) $F_6/F_5$ есептеңіз. 3) Неліктен көршілес мүшелердің қатынасы әрдайым $\varphi$-ге дәл тең емес?",
        r"**Example.** Find $F_7/F_6$. The terms needed are $1,1,2,3,5,8,13$. Thus $F_7/F_6=\frac{13}{8}=1.625$, close to $\varphi\approx1.618$ but not equal to it.\n\n**Self-check:** 1) Find $F_8$. 2) Calculate $F_6/F_5$. 3) Explain why the ratio of consecutive terms is not always exactly $\varphi$.",
    ),
    "fibonacci.answers": (
        r"1) $F_8=21$. 2) $F_6/F_5=8/5=1.6$. 3) $\varphi$ — $n$ өскендегі қатынастардың шегі, әр қатынастың мәні емес.",
        r"1) $F_8=21$. 2) $F_6/F_5=8/5=1.6$. 3) $\varphi$ is the limit of the ratios as $n$ grows, rather than the value of each ratio.",
    ),
}


def localized_copy(key, original, language, **values):
    if language not in {"kk", "en"} or key not in COPY:
        return original
    result = COPY[key][0 if language == "kk" else 1]
    for name, value in values.items():
        result = result.replace("{" + name + "}", str(value))
    return result
