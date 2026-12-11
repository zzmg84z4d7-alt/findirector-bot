"""Форматирование чисел по-русски."""


def nf(n, d=0):
    s = f"{abs(n):,.{d}f}".replace(",", " ").replace(".", ",")
    return ("−" if n < 0 and float(f"{abs(n):.{d}f}") > 0 else "") + s


def sg(n, d=0):
    r = round(abs(n), d)
    sign = "+" if n > 0 and r > 0 else "−" if n < 0 and r > 0 else ""
    return sign + nf(r, d)


def lev_txt(lev):
    return "∞" if lev >= 99 else nf(max(lev, 0), 1) + "×"
