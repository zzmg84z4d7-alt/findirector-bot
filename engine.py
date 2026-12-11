"""Игровой движок «Финдиректор». Порт логики из HTML-версии один в один."""
import random

NQ = 12            # кварталов в игре
START_YEAR = 2027
EQ0 = 320          # стартовый капитал, млн ₽
OPT = {"capex": [0, 10, 30, 60], "debt": [-50, 0, 50, 100], "div": [0, 10, 25]}
GR = [1.62, 1.54, 1.44]  # пороги оценок

EVENTS = [
    {"id": "rate_up", "tone": "neg", "title": "ЦБ поднял ключевую ставку",
     "text": "Ставка выросла на 2 п.п. Кредиты дорожают, процент на остатки на счёте тоже растёт.", "rate": 2},
    {"id": "rate_down", "tone": "pos", "title": "ЦБ снизил ключевую ставку",
     "text": "Ставка снижена на 1,5 п.п. Долг обходится дешевле, вложения в мощности окупаются быстрее.", "rate": -1.5},
    {"id": "fx_down", "tone": "neg", "title": "Рубль заметно ослаб",
     "text": "Импортные комплектующие подорожали, маржа проседает на два квартала.", "margin": [-4, 2],
     "choices": [{"t": "Захеджировать валютный риск", "cost": 3, "mult": 0.4, "note": "Разовые расходы 3 млн, удар по марже слабее в 2,5 раза"},
                 {"t": "Оставить как есть", "cost": 0, "mult": 1, "note": "Полный удар по марже"}]},
    {"id": "fx_up", "tone": "pos", "title": "Рубль укрепился",
     "text": "Импорт подешевел, маржа выросла на два квартала.", "margin": [2, 2]},
    {"id": "season", "tone": "pos", "title": "Сезонный всплеск спроса",
     "text": "Покупатели несут больше денег, чем обычно. Окно возможностей короткое.", "demand": [8, 1],
     "choices": [{"t": "Нарастить закупки и смены", "cost": 5, "mult": 1.8, "note": "Разовые расходы 5 млн, рост спроса почти вдвое сильнее"},
                 {"t": "Работать в обычном режиме", "cost": 0, "mult": 1, "note": "Спрос вырастет на 8%"}]},
    {"id": "slump", "tone": "neg", "title": "Спад на рынке",
     "text": "Клиенты откладывают покупки. Спрос падает на два квартала.", "demand": [-10, 2],
     "choices": [{"t": "Запустить программу лояльности", "cost": 4, "mult": 0.5, "note": "Разовые расходы 4 млн, спад вдвое мягче"},
                 {"t": "Переждать", "cost": 0, "mult": 1, "note": "Спрос просядет на 10%"}]},
    {"id": "rival", "tone": "neg", "title": "Новый конкурент вышел на рынок",
     "text": "Часть клиентов уходит к новичку. Потеря спроса остаётся надолго.", "demand": [-5, 99],
     "choices": [{"t": "Ответить промокампанией", "cost": 6, "mult": 0.5, "note": "Разовые расходы 6 млн, потеря спроса вдвое меньше"},
                 {"t": "Не реагировать", "cost": 0, "mult": 1, "note": "Спрос ниже на 5% навсегда"}]},
    {"id": "audit", "tone": "neg", "title": "Налоговая проверка",
     "text": "Инспекция доначислила налоги и пени.", "hit": 12,
     "choices": [{"t": "Оспорить в суде", "cost": 3, "mult": 0.5, "note": "Расходы на юристов 3 млн, доначисление вдвое меньше"},
                 {"t": "Заплатить сразу", "cost": 0, "mult": 1, "note": "Доначисление 12 млн"}]},
    {"id": "supplier", "tone": "neg", "title": "Поставщик поднял цены",
     "text": "Сырьё дорожает, маржа снижается на три квартала.", "margin": [-3, 3],
     "choices": [{"t": "Найти второго поставщика", "cost": 3, "mult": 0.5, "note": "Разовые расходы 3 млн, удар по марже вдвое слабее"},
                 {"t": "Принять новые цены", "cost": 0, "mult": 1, "note": "Маржа ниже на 3 п.п."}]},
    {"id": "contract", "tone": "pos", "title": "Крупный контракт",
     "text": "Федеральная сеть предлагает долгосрочные закупки. Спрос растёт на два квартала.", "demand": [10, 2],
     "choices": [{"t": "Выделить мощности под контракт", "cost": 6, "mult": 1.6, "note": "Разовые расходы 6 млн, эффект на 60% сильнее"},
                 {"t": "Взять стандартный объём", "cost": 0, "mult": 1, "note": "Спрос вырастет на 10%"}]},
    {"id": "accident", "tone": "neg", "title": "Авария на производстве",
     "text": "Остановлена линия, нужен срочный ремонт.", "hit": 18,
     "choices": [{"t": "Оформить страховой случай", "cost": 2, "mult": 0.4, "note": "Расходы на оформление 2 млн, страховка покроет большую часть"},
                 {"t": "Чинить за свой счёт", "cost": 0, "mult": 1, "note": "Расходы 18 млн"}]},
    {"id": "subsidy", "tone": "pos", "title": "Льготная программа кредитования",
     "text": "Государство субсидирует часть процентов для вашей отрасли на четыре квартала.", "spread": [-2, 4]},
    {"id": "wages", "tone": "neg", "title": "Зарплаты на рынке выросли",
     "text": "Чтобы удержать людей, приходится поднимать оклады. Маржа ниже надолго.", "margin": [-2, 99],
     "choices": [{"t": "Автоматизировать процессы", "cost": 8, "mult": 0.4, "note": "Разовые расходы 8 млн, рост издержек в 2,5 раза меньше"},
                 {"t": "Поднять оклады", "cost": 0, "mult": 1, "note": "Маржа ниже на 2 п.п. навсегда"}]},
    {"id": "sanctions", "tone": "neg", "title": "Новые ограничения для отрасли",
     "text": "Логистика усложнилась: спрос и маржа проседают на три квартала.", "demand": [-6, 3], "margin": [-2, 3],
     "choices": [{"t": "Перестроить логистику", "cost": 7, "mult": 0.5, "note": "Разовые расходы 7 млн, потери вдвое меньше"},
                 {"t": "Адаптироваться по ходу", "cost": 0, "mult": 1, "note": "Спрос −6%, маржа −2 п.п. на три квартала"}]},
    {"id": "launch", "tone": "pos", "title": "Удачный запуск нового продукта",
     "text": "Покупатели хвалят новинку. Спрос растёт четыре квартала.", "demand": [6, 4],
     "choices": [{"t": "Вложиться в продвижение", "cost": 6, "mult": 1.7, "note": "Разовые расходы 6 млн, рост спроса на 70% сильнее"},
                 {"t": "Не тратиться на рекламу", "cost": 0, "mult": 1, "note": "Спрос вырастет на 6%"}]},
    {"id": "limits", "tone": "neg", "title": "Банк пересмотрел лимиты",
     "text": "Риск-менеджеры банка подняли спред по кредитам на три квартала.", "spread": [1.5, 3],
     "choices": [{"t": "Договориться о реструктуризации", "cost": 2, "mult": 0.4, "note": "Комиссия 2 млн, спред вырастет лишь на 0,6 п.п."},
                 {"t": "Принять условия", "cost": 0, "mult": 1, "note": "Спред +1,5 п.п."}]},
]


def clamp(v, a, b):
    return max(a, min(b, v))


def new_game():
    return {"q": 0, "cash": 120.0, "debt": 200.0, "B": 400.0, "rate": 16.0, "spread": 3.0,
            "mods": [], "emerg": 0, "lev": 0.6, "div": 0.0,
            "events": random.sample(EVENTS, NQ), "hist": [], "over": None,
            "last_rev": 144.0, "last_ni": None, "log": []}


def equity(s):
    return s["cash"] + s["B"] - s["debt"]


def current_event(s):
    return s["events"][s["q"]]


def defaults(s):
    ev = current_event(s)
    return {"capex": 10, "debt": 0, "div": 0, "ev": len(ev["choices"]) - 1 if ev.get("choices") else 0}


def debt_rate(s):
    """Полная ставка по долгу, которую видит игрок."""
    return s["rate"] + s["spread"] + (2 if s["lev"] > 3.5 else 0)


def allowed(s, key, v):
    if key == "debt" and v < 0 and s["debt"] < -v:
        return False
    if key == "div" and v > 0 and s["lev"] > 3.5:
        return False
    return True


def step(s, d):
    ev = current_event(s)
    ch = ev["choices"][d["ev"]] if ev.get("choices") else None
    m = ch["mult"] if ch else 1
    ev_cost = ch["cost"] if ch else 0
    mods = [dict(x) for x in s["mods"]]
    if ev.get("demand"):
        mods.append({"t": "demand", "v": ev["demand"][0] * m, "left": ev["demand"][1]})
    if ev.get("margin"):
        mods.append({"t": "margin", "v": ev["margin"][0] * m, "left": ev["margin"][1]})
    if ev.get("spread"):
        mods.append({"t": "spread", "v": ev["spread"][0] * m, "left": ev["spread"][1]})
    rate = clamp(s["rate"] + ev.get("rate", 0), 6, 24)

    def ssum(t):
        return sum(x["v"] for x in mods if x["t"] == t)

    demand = 1 + ssum("demand") / 100
    mpp = ssum("margin")
    spread = max(0.5, s["spread"] + ssum("spread") + (2 if s["lev"] > 3.5 else 0))
    rev = 144 * (s["B"] / 400) ** 0.9 * demand
    ebitda = rev * (0.22 + mpp / 100)
    da = s["B"] * 0.015
    debt = s["debt"] + d["debt"]
    int_exp = debt * (rate + spread) / 400
    int_inc = max(s["cash"], 0) * (rate - 4) / 400
    oneoff = ev.get("hit", 0) * m + ev_cost
    ebt = ebitda - da - int_exp + int_inc - oneoff
    tax = max(0, ebt) * 0.2
    ni = ebt - tax
    cash = s["cash"] + ni + da - d["capex"] + d["debt"] - d["div"]
    emerg, forced = s["emerg"], 0.0
    if cash < 0:
        forced = -cash
        debt += forced
        cash = 0.0
        emerg += 1
        mods.append({"t": "spread", "v": 2, "left": 3})
    B = s["B"] - da + d["capex"]
    eq = cash + B - debt
    hist = s["hist"] + [{"ebitda": ebitda, "rev": rev, "ni": ni, "eq": eq}]
    l4 = hist[-4:]
    e4 = sum(x["ebitda"] for x in l4) / len(l4) * 4
    lev = (debt - cash) / e4 if e4 > 1 else 99
    over = None
    if eq < 0:
        over = "Капитал стал отрицательным: долги превысили активы."
    elif emerg >= 2:
        over = "Второй кассовый разрыв: банки отказали в финансировании."
    elif lev > 8 and debt > cash:
        over = "Долг выше 8 EBITDA: банки потребовали вернуть кредиты."
    ticked = [dict(x, left=x["left"] - 1) for x in mods]
    ticked = [x for x in ticked if x["left"] > 0]
    pl = {"rev": rev, "ebitda": ebitda, "da": da, "int_exp": int_exp, "int_inc": int_inc,
          "oneoff": oneoff, "ebt": ebt, "tax": tax, "ni": ni, "d_cash": cash - s["cash"],
          "forced": forced, "capex": d["capex"], "d_debt": d["debt"], "div": d["div"],
          "spread": spread, "rate": rate, "eq": eq, "lev": lev, "margin": ebitda / rev,
          "cash": cash, "debt": debt, "B": B}
    pre = {"cash": s["cash"], "debt": s["debt"], "lev": s["lev"], "rate": s["rate"],
           "rev": s["last_rev"], "B": s["B"], "debt_rate": debt_rate(s)}
    log = s["log"] + [{"q": s["q"], "ev": ev, "d": dict(d), "pre": pre, "pl": pl}]
    new_s = dict(s, q=s["q"] + 1, cash=cash, debt=debt, B=B, rate=rate, mods=ticked,
                 emerg=emerg, lev=lev, div=s["div"] + d["div"], hist=hist,
                 last_rev=rev, last_ni=ni, over=over, log=log)
    return new_s, pl


def grade_of(s):
    if s["over"]:
        return {"name": "Банкротство", "bad": True, "ratio": 0}
    ratio = (equity(s) + s["div"]) / EQ0
    if ratio >= GR[0]:
        name = "Финдиректор года"
    elif ratio >= GR[1]:
        name = "Сильный финдиректор"
    elif ratio >= GR[2]:
        name = "Надёжный управленец"
    else:
        name = "Выжили"
    return {"name": name, "bad": False, "ratio": ratio}


def q_label(q):
    return f"{q % 4 + 1} кв. {START_YEAR + q // 4}"
