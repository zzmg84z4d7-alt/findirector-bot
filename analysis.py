"""Финальный разбор игры: что пошло не так и на каком этапе."""
from engine import NQ, EQ0, equity, grade_of, q_label
from fmt import nf, sg

TAX = 0.8          # оценки даём «чистыми», после налога 20%
CASH_BUFFER = 60   # разумная подушка денег, млн ₽


def stage(q):
    return f"Ход {q + 1} · {q_label(q)}"


def event_values(e):
    """Оценка чистого эффекта каждого варианта реакции на событие, млн ₽."""
    ev, pre, q = e["ev"], e["pre"], e["q"]
    rem = NQ - q
    base = 0.0
    if ev.get("hit"):
        base += ev["hit"]
    if ev.get("demand"):
        p, dur = ev["demand"]
        base += abs(pre["rev"] * 0.22 * p / 100 * min(dur, rem))
    if ev.get("margin"):
        p, dur = ev["margin"]
        base += abs(pre["rev"] * p / 100 * min(dur, rem))
    if ev.get("spread"):
        p, dur = ev["spread"]
        base += abs((pre["debt"] + e["d"]["debt"]) * p / 400 * min(dur, rem))
    pos = ev["tone"] == "pos"
    return [((base * c["mult"]) if pos else -(base * c["mult"])) * TAX - c["cost"] * TAX
            for c in ev["choices"]]


def analyze(s):
    log = s["log"]
    g = grade_of(s)
    mistakes, goods = [], []
    flags = {e["q"]: "ok" for e in log}

    def add(q, title, detail, cost, sev="warn"):
        mistakes.append({"q": q, "title": title, "detail": detail, "cost": cost})
        if sev == "bad" or flags.get(q) != "bad":
            flags[q] = sev

    good_choices = 0
    lev_crossed = False
    for e in log:
        q, d, pre, pl, ev = e["q"], e["d"], e["pre"], e["pl"], e["ev"]
        rem = NQ - q

        # 1. Реакция на событие
        if ev.get("choices"):
            vals = event_values(e)
            best = max(range(len(vals)), key=lambda i: vals[i])
            diff = vals[best] - vals[d["ev"]]
            chosen, better = ev["choices"][d["ev"]], ev["choices"][best]
            if diff >= 1.5:
                add(q, f"«{ev['title']}»: неудачная реакция",
                    f"Выбрали «{chosen['t']}», а «{better['t']}» дало бы примерно "
                    f"{nf(diff, 1)} млн чистыми. Сравнивайте разовую цену решения с ущербом "
                    f"за всё время действия события.", diff)
            elif best == d["ev"] and better["cost"] > 0:
                good_choices += 1

        # 2. Кассовый разрыв
        if pl["forced"] > 0:
            spent = []
            if d["capex"]:
                spent.append(f"инвестиции {nf(d['capex'])}")
            if d["div"]:
                spent.append(f"дивиденды {nf(d['div'])}")
            if d["debt"] < 0:
                spent.append(f"погашение долга {nf(-d['debt'])}")
            if pl["oneoff"]:
                spent.append(f"разовые расходы {nf(pl['oneoff'], 1)}")
            cost = pl["debt"] * 2 / 400 * min(3, rem) * TAX + pl["forced"] * 0.1
            add(q, "Кассовый разрыв",
                f"На счёте было {nf(pre['cash'])} млн, операционный поток {sg(pl['ni'] + pl['da'], 1)} млн, "
                f"а ушло: {', '.join(spent) or 'покрытие убытка'}. Банк дал экстренный кредит "
                f"{nf(pl['forced'], 1)} млн и поднял спред на 2 п.п. на три квартала. "
                f"Прогноз денег внизу экрана предупреждал о разрыве.", cost, "bad")

        # 3. Дивиденды в рискованный момент
        if d["div"] > 0 and (pl["lev"] > 2.5 or pl["cash"] < 20 or pl["forced"] > 0):
            why = ("долг/EBITDA вырос до " + nf(pl["lev"], 1) + "×") if pl["lev"] > 2.5 \
                else f"на счёте осталось {nf(pl['cash'])} млн"
            add(q, "Дивиденды не вовремя",
                f"Выплатили {nf(d['div'])} млн, хотя {why}. Сначала подушка и нагрузка, потом выплаты.",
                d["div"] * 0.25)

        # 4. Долговая нагрузка перешла порог банка
        if pl["lev"] > 3.5 and not lev_crossed:
            lev_crossed = True
            penalty_q = sum(1 for x in log if x["q"] > q and x["pre"]["lev"] > 3.5)
            cost = pl["debt"] * 2 / 400 * max(penalty_q, 1) * TAX
            reason = []
            if d["debt"] > 0:
                reason.append(f"взяли кредит {nf(d['debt'])} млн")
            if pl["ebitda"] < pre["rev"] * 0.2:
                reason.append("EBITDA просела")
            add(q, "Долг/EBITDA выше 3,5",
                f"Нагрузка дошла до {nf(pl['lev'], 1)}×" + (f" ({', '.join(reason)})" if reason else "") +
                f". Банк поднял спред на 2 п.п. и запретил дивиденды; под штрафом прошло "
                f"{penalty_q} кв.", cost, "bad")

        # 5. Дорогой кредит без дела
        if d["debt"] > 0 and pre["debt_rate"] >= 20 and d["capex"] < d["debt"] and pre["cash"] > 40:
            idle = d["debt"] - d["capex"]
            cost = idle * (pl["spread"] + 4) / 400 * rem * TAX
            add(q, "Дорогой кредит лёг на счёт",
                f"Заняли {nf(d['debt'])} млн под ~{nf(pre['debt_rate'], 1)}%, а вложили только {nf(d['capex'])}. "
                f"Деньги на счёте приносят на {nf(pl['spread'] + 4, 1)} п.п. меньше, чем стоит долг.", cost)

    # 6. Лишние деньги при долге (суммарно)
    carry, idle_qs = 0.0, []
    for e in log:
        pl = e["pl"]
        excess = max(0.0, min(pl["cash"] - CASH_BUFFER, pl["debt"]))
        if excess > 30:
            idle_qs.append(e["q"])
        carry += excess * (pl["spread"] + 4) / 400 * TAX
    if carry >= 4 and idle_qs:
        span = f"Ходы {idle_qs[0] + 1}–{idle_qs[-1] + 1}" if len(idle_qs) > 1 else f"Ход {idle_qs[0] + 1}"
        mistakes.append({"q": idle_qs[0], "span": span, "title": "Деньги лежали, а долг стоял",
                         "detail": f"В {len(idle_qs)} кв. на счёте было больше {CASH_BUFFER} млн при непогашенном долге. "
                                   f"Разница ставок съела около {nf(carry, 1)} млн. Лишнее лучше гасить или вкладывать.",
                         "cost": carry})
        for q in idle_qs:
            flags[q] = flags[q] if flags[q] == "bad" else "warn"

    # 7. Недоинвестирование
    under = [e["q"] for e in log if e["d"]["capex"] < e["pl"]["da"]]
    if len(under) >= max(5, len(log) // 2):
        rev0, rev1 = 144.0, s["last_rev"]
        cost = max(0.0, (400 - s["B"]) / 400 * 144 * 0.22 * 4 * TAX)
        mistakes.append({"q": under[0], "span": f"{len(under)} из {len(log)} ходов",
                         "title": "Мощности проедались",
                         "detail": f"Вложения были меньше износа (~6 млн в квартал). Основные средства "
                                   f"{nf(400)} → {nf(s['B'])} млн, выручка {nf(rev0)} → {nf(rev1)} млн в квартал.",
                         "cost": cost})

    # Что получилось
    max_lev = max([e["pl"]["lev"] for e in log] + [0])
    if not any(e["pl"]["forced"] for e in log):
        goods.append("Ни одного кассового разрыва")
    if max_lev <= 2.5 and log:
        goods.append(f"Долговая нагрузка под контролем: максимум {nf(max_lev, 1)}×")
    if good_choices:
        goods.append(f"Верно защитились или усилились на событиях: {good_choices} раз")
    if not g["bad"] and equity(s) > EQ0:
        goods.append(f"Капитал вырос: {EQ0} → {nf(equity(s))} млн")
    if s["div"] > 0 and not g["bad"]:
        goods.append(f"Выплатили акционерам {nf(s['div'])} млн")

    return {"grade": g, "mistakes": mistakes, "goods": goods, "flags": flags}


def render_report(s):
    a = analyze(s)
    g, log = a["grade"], s["log"]
    out = ["<b>📋 Разбор игры</b>"]
    if g["bad"]:
        out.append(f"Итог: <b>банкротство</b> на ходу {len(log)}. {s['over']}")
    else:
        out.append(f"Итог: <b>{g['name']}</b>, счёт {nf(g['ratio'], 2)}× "
                   f"(капитал {nf(equity(s))} + дивиденды {nf(s['div'])} против {EQ0} млн)")

    icons = {"ok": "🟢", "warn": "🟡", "bad": "🔴"}
    line = " ".join(f"{e['q'] + 1}{icons[a['flags'][e['q']]]}" for e in log)
    out.append(f"\n<b>Хронология по ходам</b>\n{line}\n🟢 без ошибок · 🟡 спорное решение · 🔴 серьёзная ошибка")

    ms = sorted(a["mistakes"], key=lambda m: m["q"])
    if ms:
        top = max(ms, key=lambda m: m["cost"])
        if g["bad"]:
            crit = [m for m in ms if m["title"] in ("Кассовый разрыв", "Долг/EBITDA выше 3,5")]
            if crit:
                out.append(f"\n<b>Точка невозврата:</b> {stage(crit[0]['q'])}, {crit[0]['title'].lower()}.")
        out.append("\n<b>Что пошло не так</b>")
        for m in ms[:8]:
            where = m.get("span") or stage(m["q"])
            star = " ⭐ <i>главная ошибка</i>" if m is top else ""
            cost = f" · ≈ −{nf(m['cost'], 1)} млн" if m["cost"] >= 0.5 else ""
            out.append(f"\n<b>{where}</b> — {m['title']}{cost}{star}\n{m['detail']}")
        if len(ms) > 8:
            out.append(f"\n…и ещё {len(ms) - 8} мелких замечаний.")
    else:
        out.append("\n<b>Ошибок не найдено.</b> Чистая игра.")

    if a["goods"]:
        out.append("\n<b>Что получилось</b>\n" + "\n".join(f"✅ {x}" for x in a["goods"]))

    tips = []
    titles = {m["title"] for m in ms}
    if "Кассовый разрыв" in titles:
        tips.append("Держите подушку 40–60 млн и смотрите прогноз денег перед закрытием квартала.")
    if "Долг/EBITDA выше 3,5" in titles:
        tips.append("Следите за долг/EBITDA: выше 2,5 — сигнал притормозить с кредитами.")
    if "Деньги лежали, а долг стоял" in titles or "Дорогой кредит лёг на счёт" in titles:
        tips.append("Долг стоит дороже, чем приносят деньги на счёте: лишнее гасите.")
    if "Мощности проедались" in titles:
        tips.append("Вкладывайте хотя бы на уровне износа, иначе выручка тает.")
    if any("реакция" in t for t in titles):
        tips.append("На событиях считайте: разовая цена решения против ущерба за все кварталы.")
    if "Дивиденды не вовремя" in titles:
        tips.append("Дивиденды платите из излишка, а не из подушки.")
    if tips:
        out.append("\n<b>В следующий раз</b>\n" + "\n".join(f"• {t}" for t in tips[:4]))
    return "\n".join(out)
