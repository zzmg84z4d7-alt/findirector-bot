"""Тексты и клавиатуры бота."""
import io

from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb

from engine import NQ, EQ0, OPT, allowed, current_event, debt_rate, equity, grade_of, q_label, step
from fmt import lev_txt, nf, sg

START_TEXT = (
    "<b>📒 Финдиректор</b>\n"
    "Учебный симулятор\n\n"
    "Вы финансовый директор производственной компании. Три года, двенадцать кварталов. "
    "Каждый квартал решаете, сколько вложить в мощности, взять или вернуть кредит и платить ли дивиденды. "
    "Ключевая ставка, курс и конкуренты вмешиваются без предупреждения.\n\n"
    "<b>Стартовый баланс, млн ₽</b>\n"
    "Деньги — <b>120</b>\n"
    "Основные средства — <b>400</b>\n"
    "Долг под 19% — <b>200</b>\n"
    "Капитал — <b>320</b>\n\n"
    "🎯 Цель: к концу третьего года вырастить капитал и выплатить дивиденды, "
    "не допустив кассового разрыва и банкротства.\n\n"
    "В конце бот разберёт игру: что пошло не так и на каком ходу."
)

RULES_TEXT = (
    "<b>Как считается</b>\n"
    "• Выручка растёт вместе с основными средствами, но с убывающей отдачей, и зависит от спроса.\n"
    "• EBITDA = выручка × маржа 22% с поправками от событий.\n"
    "• Налог на прибыль 20%.\n"
    "• Кредит стоит ключевая ставка + спред 3 п.п. Деньги на счёте приносят ставку − 4 п.п.\n"
    "• Долг/EBITDA выше 3,5 — банк поднимает спред на 2 п.п. и запрещает дивиденды.\n"
    "• Кассовый разрыв — экстренный кредит и +2 п.п. к спреду. Второй разрыв = банкротство.\n"
    "• Счёт: (капитал + дивиденды) / 320.\n"
    "Все цифры условные."
)

START_KB = Kb(inline_keyboard=[[Btn(text="▶️ Начать игру", callback_data="start")],
                               [Btn(text="📖 Как считается", callback_data="rules")]])


# Короткие подписи для кнопок: Telegram обрезает длинный текст
SHORT = {
    "fx_down": ["Хедж", "Без хеджа"], "season": ["Нарастить", "Обычный режим"],
    "slump": ["Лояльность", "Переждать"], "rival": ["Промокампания", "Не реагировать"],
    "audit": ["Оспорить", "Заплатить"], "supplier": ["2-й поставщик", "Принять цены"],
    "contract": ["Под контракт", "Стандартно"], "accident": ["Страховка", "За свой счёт"],
    "wages": ["Автоматизация", "Поднять оклады"], "sanctions": ["Логистика", "Адаптироваться"],
    "launch": ["Продвижение", "Без рекламы"], "limits": ["Реструктуризация", "Принять условия"],
}
NUM = ["1️⃣", "2️⃣", "3️⃣"]


def _short(ev, i):
    return SHORT.get(ev["id"], [c["t"] for c in ev["choices"]])[i]


def _tags(ev):
    def dur(n):
        return "навсегда" if n >= 99 else f"{n} кв."
    t = []
    if ev.get("rate"):
        t.append(f"Ставка ЦБ {sg(ev['rate'], 1)} п.п.")
    if ev.get("demand"):
        t.append(f"Спрос {sg(ev['demand'][0])}% · {dur(ev['demand'][1])}")
    if ev.get("margin"):
        t.append(f"Маржа {sg(ev['margin'][0])} п.п. · {dur(ev['margin'][1])}")
    if ev.get("spread"):
        t.append(f"Спред {sg(ev['spread'][0], 1)} п.п. · {dur(ev['spread'][1])}")
    if ev.get("hit"):
        t.append(f"Разовые расходы {ev['hit']} млн")
    return " | ".join(t)


def play_text(G, D):
    ev = current_event(G)
    pre_s, _ = step(G, D)
    lev_icon = "🔴" if G["lev"] > 3.5 else "🟡" if G["lev"] > 2.5 else "🟢"
    tone = "🔴" if ev["tone"] == "neg" else "🟢"
    lines = [
        f"<b>{q_label(G['q'])}</b> · ход {G['q'] + 1} из {NQ} · ключевая {nf(G['rate'], 1)}%",
        f"\n💰 Деньги — <b>{nf(G['cash'])}</b> млн\n"
        f"🏦 Долг — <b>{nf(G['debt'])}</b> млн под {nf(debt_rate(G), 1)}%\n"
        f"🧾 Капитал — <b>{nf(equity(G))}</b> млн\n"
        f"📈 Выручка прошлого кв. — <b>{nf(G['last_rev'])}</b> млн\n"
        + (f"💵 Прибыль прошлого кв. — <b>{sg(G['last_ni'])}</b> млн\n" if G['last_ni'] is not None else "") +
        f"{lev_icon} Долг/EBITDA — <b>{lev_txt(G['lev'])}</b>, нагрузка {'выше 3,5 — банк штрафует' if G['lev'] > 3.5 else 'повышенная' if G['lev'] > 2.5 else 'в норме'}",
    ]
    if G["emerg"] > 0 and any(m["t"] == "spread" and m["v"] >= 2 for m in G["mods"]):
        lines.append("⚠️ После кассового разрыва банк держит повышенный спред. Ещё один разрыв — банкротство.")
    lines.append(f"\n{tone} <b>Новость: {ev['title']}</b>\n{ev['text']}\n<i>{_tags(ev)}</i>")
    if ev.get("choices"):
        lines.append("\n<b>Как реагируем?</b>")
        for i, c in enumerate(ev["choices"]):
            mark = " ✅" if D["ev"] == i else ""
            lines.append(f"{NUM[i]} <b>{c['t']}</b>{mark}\n     {c['note']}")
    lines.append(
        f"\n<b>Ваше решение</b>\n"
        f"Инвестиции: {D['capex'] or 'нет'} · Кредит: {'без изм.' if D['debt'] == 0 else (f"взять {D['debt']}" if D['debt'] > 0 else f"погасить {-D['debt']}")} · "
        f"Дивиденды: {D['div'] or 'нет'}\n"
        f"Износ ≈ {nf(G['B'] * 0.015, 1)} млн в кв.: без вложений мощности сжимаются."
    )
    if pre_s["emerg"] > G["emerg"]:
        lines.append("💸 <b>Прогноз денег: РАЗРЫВ.</b> Банк даст экстренный кредит, второй такой разрыв — банкротство.")
    else:
        lines.append(f"💰 Прогноз денег на конец квартала: <b>{nf(pre_s['cash'])} млн</b>")
    return "\n".join(lines)


def play_kb(G, D):
    ev = current_event(G)
    rows = []
    if ev.get("choices"):
        row = []
        for i, c in enumerate(ev["choices"]):
            cost = f" −{c['cost']}" if c["cost"] else ""
            label = f"{NUM[i]} {_short(ev, i)}{cost}"
            row.append(Btn(text=("✅ " if D["ev"] == i else "") + label, callback_data=f"set:ev:{i}"))
        rows.append(row)

    def seg(key, title, fmt):
        rows.append([Btn(text=f"— {title} —", callback_data="noop")])
        row = []
        for v in OPT[key]:
            if not allowed(G, key, v):
                row.append(Btn(text="🚫", callback_data="noop"))
                continue
            label = fmt(v)
            row.append(Btn(text=f"• {label} •" if D[key] == v else label, callback_data=f"set:{key}:{v}"))
        rows.append(row)

    seg("capex", "Инвестиции в мощности, млн", lambda v: str(v) if v else "Нет")
    seg("debt", "Кредит, млн", lambda v: "Без изм." if v == 0 else (f"Взять {v}" if v > 0 else f"Погасить {-v}"))
    seg("div", "Дивиденды, млн", lambda v: str(v) if v else "Нет")
    rows.append([Btn(text="📕 Закрыть квартал", callback_data="close")])
    return Kb(inline_keyboard=rows)


def result_text(G, p, ql):
    net = p["int_inc"] - p["int_exp"]

    def r(label, val):
        return f"{label} — <b>{val}</b>"
    pl = [r("Выручка", nf(p["rev"], 1)), r("EBITDA", nf(p["ebitda"], 1)),
          r("Маржа EBITDA", nf(p["margin"] * 100, 1) + "%"), r("Амортизация", "−" + nf(p["da"], 1)),
          r("Проценты, нетто", sg(net, 1))]
    if p["oneoff"]:
        pl.append(r("Разовые расходы", "−" + nf(p["oneoff"], 1)))
    pl += [r("Налог 20%", "−" + nf(p["tax"], 1)), r("Чистая прибыль", sg(p["ni"], 1))]
    cf = [r("Прибыль + амортизация", sg(p["ni"] + p["da"], 1)), r("Инвестиции", ("−" + nf(p["capex"], 1)) if p["capex"] else "0"),
          r("Кредит взят/погашен", sg(p["d_debt"], 1)), r("Дивиденды", ("−" + nf(p["div"], 1)) if p["div"] else "0")]
    if p["forced"]:
        cf.append(r("Экстренный кредит", "+" + nf(p["forced"], 1)))
    cf += [r("Изменение денег", sg(p["d_cash"], 1)), r("Деньги на конец", nf(G["cash"], 1)),
           r("Долг/EBITDA", lev_txt(p["lev"]))]
    out = [f"<b>Итоги · {ql}</b> · ставка {nf(p['rate'], 1)}%",
           "\n<b>Отчёт о прибылях</b>, млн ₽", "\n".join(pl),
           "\n<b>Движение денег</b>, млн ₽", "\n".join(cf)]
    if p["forced"]:
        out.append("🔴 Кассовый разрыв. Банк выдал экстренный кредит и поднял спред на три квартала.")
    if G["over"]:
        out.append(f"💀 {G['over']}")
    return "\n".join(out)


def result_kb(G):
    last = G["q"] >= NQ or G["over"]
    return Kb(inline_keyboard=[[Btn(text="🏁 Итоги игры" if last else "➡️ Следующий квартал", callback_data="next")]])


def end_text(G):
    g = grade_of(G)
    total_ni = sum(h["ni"] for h in G["hist"])
    stamp = "💀" if g["bad"] else "🏆" if g["ratio"] >= 1.54 else "🎖"
    lines = [f"{stamp} <b>{g['name'].upper()}</b>",
             f"Сыграно {len(G['hist'])} из {NQ} кварталов\n",
             f"Капитал — <b>{nf(equity(G))}</b> млн (было {EQ0})\n"
             f"Дивиденды — <b>{nf(G['div'])}</b> млн за всё время\n"
             f"Чистая прибыль — <b>{sg(total_ni)}</b> млн суммарно\n"
             f"Долг — <b>{nf(G['debt'])}</b> млн (было 200)\n"]
    if g["bad"]:
        lines.append(G["over"])
    else:
        lines.append(f"Счёт: (капитал + дивиденды) / {EQ0} = <b>{nf(g['ratio'], 2)}×</b>")
    return "\n".join(lines)


def end_kb():
    return Kb(inline_keyboard=[[Btn(text="🔁 Сыграть ещё раз", callback_data="start")],
                               [Btn(text="📋 Разбор ещё раз", callback_data="report")]])


def share_text(G):
    g = grade_of(G)
    return (f"Финдиректор: {g['name']}. Капитал {nf(equity(G))} млн ₽ плюс дивиденды "
            f"{nf(G['div'])} млн ₽ за {len(G['hist'])} кв.")


def chart_png(G):
    """PNG-график капитала по кварталам."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    vals = [EQ0] + [h["eq"] for h in G["hist"]]
    xs = list(range(len(vals)))
    labels = ["старт"] + [f"{q % 4 + 1}кв\n{str(2027 + q // 4)[2:]}" for q in range(len(G["hist"]))]
    ink, accent, bad, mute = "#15231B", "#1E6B4A", "#B93A25", "#566659"
    fig, ax = plt.subplots(figsize=(8, 4), dpi=150)
    fig.patch.set_facecolor("#F7F9F2")
    ax.set_facecolor("#F7F9F2")
    ax.plot(xs, vals, color=accent, lw=2.5)
    ax.fill_between(xs, vals, min(vals) * 0.96, color=accent, alpha=0.12)
    for e in G["log"]:
        if e["pl"]["forced"] > 0:
            ax.scatter([e["q"] + 1], [vals[e["q"] + 1]], color=bad, zorder=3, s=40)
    ax.scatter([xs[-1]], [vals[-1]], color=accent, zorder=3, s=40)
    ax.annotate(nf(vals[-1]), (xs[-1], vals[-1]), textcoords="offset points", xytext=(0, 8),
                ha="right", color=ink, fontweight="bold")
    ax.axhline(EQ0, color=mute, lw=0.8, ls="--")
    ax.set_xticks(xs, labels, fontsize=7, color=mute)
    ax.tick_params(axis="y", colors=mute, labelsize=8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#C5D0C0")
    ax.set_title("Капитал по кварталам, млн ₽ (красные точки — кассовые разрывы)", color=ink, fontsize=10, loc="left")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()
