"""All user-facing texts (HTML parse mode). Anything typed by users or admins
goes through h() before it is put into HTML."""
from __future__ import annotations

from datetime import datetime
from html import escape
from typing import Any

from bot.ui import LINE, e, plural

STATUS = {
    "pending": ("⏳", "ждёт оплаты"),
    "paid": ("💰", "оплачен"),
    "delivered": ("✅", "выдан"),
    "expired": ("🕒", "истёк"),
    "cancelled": ("❌", "отменён"),
    "refunded": ("💸", "возврат"),
    "paid_no_stock": ("⚠️", "оплачен, нет товара"),
}
METHOD = {"stars": "Telegram Stars", "sbp": "СБП"}


def h(text: Any) -> str:
    return escape(str(text or ""), quote=False)


def stars(n: int) -> str:
    return f"{n} ⭐"


def rub(n: int) -> str:
    return f"{n:,} ₽".replace(",", " ")


def dt(ts: int | None) -> str:
    return datetime.fromtimestamp(ts).strftime("%d.%m %H:%M") if ts else "—"


def status_line(st: str) -> str:
    icon, label = STATUS.get(st, ("•", st))
    return f"{e(icon)} {label}"


# ---- main -------------------------------------------------------------------
def welcome(name: str, shop: str, cart_n: int) -> str:
    cart = f"\n{e('🛒')} В корзине: <b>{plural(cart_n, 'товар', 'товара', 'товаров')}</b>" if cart_n else ""
    return (
        f"{e('✨')} <b>{h(shop)}</b>\n"
        f"<i>цифровые товары с мгновенной выдачей</i>\n"
        f"{LINE}\n"
        f"Привет, <b>{h(name)}</b>! {e('🙌')}\n\n"
        f"{e('⚡')} Выдача сразу после оплаты, прямо в этот чат\n"
        f"{e('⭐')} Оплата <b>Telegram Stars</b> или по <b>СБП</b>\n"
        f"{e('🛡')} Товар резервируется за тобой на время оплаты"
        f"{cart}"
    )


HELP = (
    f"{e('ℹ️')} <b>Как купить</b>\n{LINE}\n"
    f"<b>1.</b> Открой {e('🛍')} <b>Каталог</b> и выбери товар\n"
    f"<b>2.</b> Добавь его в {e('🛒')} <b>корзину</b>, при желании введи промокод\n"
    f"<b>3.</b> Выбери способ оплаты: {e('⭐')} Stars или {e('⚡')} СБП\n"
    f"<b>4.</b> После оплаты товар сразу придёт сюда; он также есть в {e('📦')} <b>Моих покупках</b>\n\n"
    f"<blockquote expandable>{e('🛡')} <b>Гарантии</b>\n"
    f"• Пока ты оплачиваешь, товар закреплён за тобой и не уйдёт другому покупателю.\n"
    f"• Если товар закончится до оплаты, Telegram не спишет звёзды: заказ проверяется "
    f"прямо перед списанием.\n"
    f"• Повторное уведомление об оплате не приведёт ни к двойному списанию, ни к двойной выдаче.</blockquote>\n\n"
    f"Вопросы по оплате: /paysupport · Условия: /terms"
)


def paysupport(support: str | None) -> str:
    contact = f"напиши @{h(support)}" if support else "напиши администратору магазина"
    return (
        f"{e('🆘')} <b>Поддержка по оплате</b>\n{LINE}\n"
        f"Если оплата прошла, а товар не пришёл, или нужен возврат, {contact} "
        f"и укажи <b>номер заказа</b> из «Моих покупок».\n\n"
        f"{e('⭐')} Возврат звёзд делается через Telegram: они вернутся на твой баланс."
    )


def terms(shop: str) -> str:
    return (
        f"{e('📝')} <b>Условия покупки — {h(shop)}</b>\n{LINE}\n"
        "• Товары цифровые и выдаются автоматически сразу после подтверждения оплаты.\n"
        "• Если товар оказался недействительным, мы заменим его или вернём оплату.\n"
        "• Возврат за выданный рабочий товар не производится.\n"
        "• Оплачивая заказ, ты соглашаешься с этими условиями."
    )


# ---- catalog ----------------------------------------------------------------
def catalog(cats: list) -> str:
    if not cats:
        return f"{e('📭')} <b>Каталог пока пуст</b>\n\nЗагляни чуть позже, скоро будут товары."
    return f"{e('🛍')} <b>Каталог</b>\n{LINE}\nВыбери категорию {e('👇')}"


def category(cat: Any, products: list) -> str:
    if not products:
        return f"{e(cat['emoji'])} <b>{h(cat['title'])}</b>\n\n{e('📭')} Здесь пока пусто."
    rows = []
    for p in products:
        avail = "∞" if p["kind"] == "static" else (f"{p['free']} шт." if p["free"] else "нет в наличии")
        rows.append(f"• <b>{h(p['title'])}</b> · {stars(p['price_stars'])} / {rub(p['price_rub'])} "
                    f"<i>({avail})</i>")
    return f"{e(cat['emoji'])} <b>{h(cat['title'])}</b>\n{LINE}\n" + "\n".join(rows)


def product(p: Any, in_cart: int) -> str:
    if p["kind"] == "static":
        avail = f"{e('✅')} В наличии"
    elif p["free"]:
        avail = f"{e('📦')} В наличии: <b>{p['free']} шт.</b>"
    else:
        avail = f"{e('🚫')} <b>Нет в наличии</b>"
    cart = f"\n{e('🛒')} В корзине: <b>{in_cart} шт.</b>" if in_cart else ""
    desc = f"\n{h(p['description'])}\n" if p["description"] else ""
    return (
        f"{e(p['cat_emoji'])} <b>{h(p['title'])}</b>\n"
        f"<i>{h(p['category'])}</i>\n{LINE}{desc}\n"
        f"{e('⭐')} <b>{p['price_stars']}</b> звёзд  ·  {e('⚡')} <b>{rub(p['price_rub'])}</b> по СБП\n"
        f"{avail}{cart}\n"
        f"{e('⚡')} Выдача мгновенно после оплаты"
    )


TOAST_GONE = "Товар больше не продаётся"
TOAST_LIMIT = "Больше добавить нельзя: столько нет в наличии"
TOAST_SOLD_OUT = "Товар закончился"
TOAST_REMOVED = "Убрано из корзины"


def toast_added(title: str, qty: int) -> str:
    return f"🛒 «{title[:40]}» в корзине: {qty} шт."


# ---- cart -------------------------------------------------------------------
def cart(v: Any) -> str:
    if v.empty and not v.problems:
        return f"{e('🛒')} <b>Корзина пуста</b>\n\nЗагляни в {e('🛍')} каталог, там много интересного."
    rows = []
    for i, ln in enumerate(v.lines, 1):
        rows.append(f"<b>{i}.</b> {h(ln['title'])} × {ln['qty']}\n"
                    f"    <code>{stars(ln['price_stars'] * ln['qty'])}</code> · "
                    f"<code>{rub(ln['price_rub'] * ln['qty'])}</code>")
    out = f"{e('🛒')} <b>Корзина</b>\n{LINE}\n" + "\n".join(rows)
    if v.problems:
        out += "\n\n" + "\n".join(f"{e('⚠️')} {p}" for p in v.problems)
    out += f"\n{LINE}\n"
    if v.promo:
        out += (f"{e('🎟')} Промокод <code>{h(v.promo['code'])}</code>: <b>−{v.discount}%</b>\n"
                f"<s>{stars(v.sub_stars)} · {rub(v.sub_rub)}</s>\n")
    out += f"{e('💰')} <b>Итого: {stars(v.total_stars)}</b>  или  <b>{rub(v.total_rub)}</b>"
    return out


def problem_inactive(title: str) -> str:
    return f"«{h(title)}» больше не продаётся, убери его из корзины"


def problem_stock(title: str, free: int) -> str:
    return f"«{h(title)}»: в наличии только {free} шт." if free else f"«{h(title)}» закончился"


ASK_PROMO = f"{e('🎟')} <b>Промокод</b>\n\nОтправь промокод одним сообщением.\n<i>Отмена: /cancel</i>"
PROMO_BAD = f"{e('❌')} Такого промокода нет или он закончился. Попробуй другой или нажми /cancel."


def promo_ok(code: str, percent: int) -> str:
    return f"{e('✅')} Промокод <code>{h(code)}</code> применён: <b>−{percent}%</b> на весь заказ"


CART_EMPTY_TOAST = "Корзина пуста"
FIX_CART_TOAST = "Сначала поправь корзину: часть товаров недоступна"
SBP_OFF = "Оплата по СБП сейчас недоступна"
PAY_ERROR = "Не удалось создать платёж, попробуй ещё раз через минуту"


def choose_method(v: Any) -> str:
    return (f"{e('💰')} <b>Оплата заказа</b>\n{LINE}\n"
            f"К оплате: <b>{stars(v.total_stars)}</b> или <b>{rub(v.total_rub)}</b>\n\n"
            f"Выбери способ оплаты {e('👇')}")


# ---- orders & payment --------------------------------------------------------
def _items(items: list) -> str:
    return "\n".join(f"• {h(i['title'])} × {i['qty']}" for i in items)


def invoice_title(shop: str, oid: int) -> str:
    return f"{shop} · заказ #{oid}"[:32]


def invoice_description(items: list, discount: int) -> str:
    text = ", ".join(f"{i['title']} ×{i['qty']}" for i in items)
    if discount:
        text += f" (скидка {discount}%)"
    return text[:255]


def pay_description(shop: str, oid: int) -> str:
    return f"{shop}: оплата заказа #{oid}"


def order_stars(order: Any, items: list, demo: bool) -> str:
    demo_line = (f"\n\n{e('🧪')} <i>Демо-режим: кнопка ниже имитирует успешную оплату без списания звёзд.</i>"
                 if demo else "")
    return (f"{e('🧾')} <b>Заказ #{order['id']}</b> · {e('⭐')} Telegram Stars\n{LINE}\n{_items(items)}\n{LINE}\n"
            f"К оплате: <b>{stars(order['total_stars'])}</b>\n"
            f"{e('⏳')} Товар закреплён за тобой до <b>{dt(order['expires_at'])}</b>\n\n"
            f"{e('👆')} Нажми <b>«Заплатить»</b> в счёте выше.{demo_line}")


def order_sbp(order: Any, items: list, demo: bool) -> str:
    if demo:
        how = (f"{e('🧪')} <b>Демо-режим</b>: ключи Platega не подключены, поэтому реального счёта нет. "
               f"Кнопка ниже имитирует подтверждение платежа банком.")
    else:
        how = (f"{e('👇')} Нажми <b>«Оплатить по СБП»</b>, отсканируй QR или выбери банк. "
               f"Оплата подтвердится автоматически, товар придёт сюда.")
    return (f"{e('🧾')} <b>Заказ #{order['id']}</b> · {e('⚡')} СБП\n{LINE}\n{_items(items)}\n{LINE}\n"
            f"К оплате: <b>{rub(order['total_rub'])}</b>\n"
            f"{e('⏳')} Товар закреплён за тобой до <b>{dt(order['expires_at'])}</b>\n\n{how}")


def sbp_cancelled(oid: int) -> str:
    return f"{e('❌')} Платёж по заказу <b>#{oid}</b> отменён банком, резерв снят. Можно оформить заказ заново."


PRECHECK_BAD = "Счёт недействителен. Оформи заказ заново."
PRECHECK_CLOSED = "Этот заказ уже закрыт. Оформи новый в корзине."


def precheck_out_of_stock(title: str) -> str:
    return f"«{title}» закончился, пока заказ ждал оплаты. Звёзды не списаны."


DEMO_OFF = "Демо-оплата отключена"
ORDER_NOT_FOUND = "Заказ не найден"
PAID_UNMATCHED = (f"{e('⚠️')} Оплата получена, но мы не смогли сопоставить её с заказом. "
                  f"Администратор уже уведомлён и свяжется с тобой. /paysupport")


def delivery(order: Any, content: list) -> str:
    blocks = []
    for title, items in content:
        body = "\n".join(f"<code>{h(x)}</code>" if "\n" not in x and len(x) < 120 else h(x) for x in items)
        blocks.append(f"{e('🔑')} <b>{h(title)}</b>\n<blockquote>{body}</blockquote>")
    paid = stars(order["total_stars"]) if order["method"] == "stars" else rub(order["total_rub"])
    return (f"{e('🎉')} <b>Оплата получена, спасибо!</b>\n"
            f"Заказ <b>#{order['id']}</b> · {METHOD[order['method']]} · {paid}\n{LINE}\n"
            + "\n\n".join(blocks)
            + f"\n{LINE}\n{e('📦')} Заказ сохранён в <b>«Моих покупках»</b>.\n"
              f"<i>Нажми на код, чтобы скопировать.</i>")


def paid_no_stock(order: Any) -> str:
    return (f"{e('⚠️')} <b>Оплата по заказу #{order['id']} получена</b>, но товар закончился, пока заказ "
            f"ждал подтверждения банка.\n\nАдминистратор уже уведомлён: он выдаст товар вручную "
            f"или вернёт деньги. /paysupport")


def refunded(order: Any) -> str:
    what = stars(order["total_stars"]) if order["method"] == "stars" else rub(order["total_rub"])
    return f"{e('💸')} По заказу <b>#{order['id']}</b> оформлен возврат: <b>{what}</b>."


def my_orders(orders: list) -> str:
    if not orders:
        return f"{e('📦')} <b>Мои покупки</b>\n\n{e('📭')} Покупок пока нет."
    rows = [f"<b>#{o['id']}</b> · {dt(o['paid_at'])} · "
            f"{stars(o['total_stars']) if o['method'] == 'stars' else rub(o['total_rub'])} · "
            f"{STATUS.get(o['status'], ('', o['status']))[1]}" for o in orders]
    return f"{e('📦')} <b>Мои покупки</b>\n{LINE}\n" + "\n".join(rows) + "\n\nНажми на заказ, чтобы открыть товар."


# ---- admin --------------------------------------------------------------------
ADMIN = f"{e('⚙️')} <b>Админ-панель</b>\n{LINE}\nУправление магазином {e('👇')}"
NOT_ADMIN = "Нет доступа"


def admin_stats(s: dict) -> str:
    top = "\n".join(f"{i}. {h(r['title'])} — {r['n']} шт." for i, r in enumerate(s["top"], 1)) or "—"
    warn = f"\n\n{e('⚠️')} Требуют внимания: <b>{s['problems']}</b> (оплачены без товара)" if s["problems"] else ""
    return (f"{e('📈')} <b>Статистика</b>\n{LINE}\n"
            f"<b>За 24 часа</b>\n{e('🧾')} Заказов: <b>{s['today']['n']}</b>\n"
            f"{e('⭐')} {stars(s['today']['stars'])}  ·  {e('⚡')} {rub(s['today']['rub'])}\n\n"
            f"<b>За всё время</b>\n{e('🧾')} Заказов: <b>{s['total']['n']}</b>\n"
            f"{e('⭐')} {stars(s['total']['stars'])}  ·  {e('⚡')} {rub(s['total']['rub'])}\n"
            f"{e('👥')} Покупателей в базе: <b>{s['users']}</b>\n\n"
            f"{e('🔥')} <b>Топ товаров</b>\n{top}{warn}")


def admin_products(products: list) -> str:
    if not products:
        return f"{e('📦')} <b>Товары</b>\n\nТоваров пока нет. Сначала создай категорию, потом товар."
    return f"{e('📦')} <b>Товары</b> ({len(products)})\n{LINE}\n🟢 в продаже · ⚪️ скрыт"


def admin_product(p: Any) -> str:
    stock = "∞ (одинаковый контент)" if p["kind"] == "static" else f"{p['free']} свободно · {p['sold']} продано"
    content = (f"\n{e('🔑')} Контент: <tg-spoiler>{h(p['static_content'])[:200]}</tg-spoiler>"
               if p["kind"] == "static" else "")
    return (f"{e('📦')} <b>{h(p['title'])}</b>  #{p['id']}\n{LINE}\n"
            f"{e('🗂')} {h(p['category'])}\n"
            f"{e('⭐')} {stars(p['price_stars'])}  ·  {e('⚡')} {rub(p['price_rub'])}\n"
            f"{e('📊')} Склад: <b>{stock}</b>\n"
            f"Статус: {'🟢 в продаже' if p['active'] else '⚪️ скрыт'}\n"
            f"Фото: {'есть' if p['photo'] else 'нет'}{content}")


def admin_categories(cats: list) -> str:
    rows = "\n".join(f"{'🟢' if c['active'] else '⚪️'} {h(c['emoji'])} {h(c['title'])} — {c['n']} тов." for c in cats)
    return f"{e('🗂')} <b>Категории</b>\n{LINE}\n{rows or 'Пока нет ни одной.'}\n\nНажми, чтобы скрыть/показать."


ASK_CATEGORY = (f"{e('🗂')} <b>Новая категория</b>\n\nОтправь эмодзи и название, например:\n"
                f"<code>🎮 Игры</code>\n<i>/cancel — отмена</i>")
ASK_P_CATEGORY = f"{e('📦')} <b>Новый товар</b> · шаг 1/6\n\nВыбери категорию:"
ASK_P_TITLE = f"{e('✏️')} <b>Шаг 2/6</b> · Название товара (до 60 символов):"
ASK_P_DESC = f"{e('📝')} <b>Шаг 3/6</b> · Описание (или «Пропустить»):"
ASK_P_PRICE = (f"{e('💰')} <b>Шаг 4/6</b> · Цены через пробел: <b>звёзды рубли</b>\n"
               f"Например: <code>50 199</code>")
ASK_P_KIND = (f"{e('🔑')} <b>Шаг 5/6</b> · Тип выдачи\n\n"
              f"<b>Уникальные позиции</b>: ключи/аккаунты, каждый продаётся один раз.\n"
              f"<b>Одинаковый контент</b>: ссылка/файл/текст, один для всех покупателей.")
ASK_P_STATIC = f"{e('🔑')} Отправь контент, который получит каждый покупатель (ссылка, текст):"
ASK_P_PHOTO = f"{e('🎨')} <b>Шаг 6/6</b> · Отправь фото товара (или «Пропустить»):"
ASK_STOCK = (f"{e('📦')} <b>Пополнение склада</b>\n\nОтправь позиции: <b>каждая строка = один товар</b>.\n"
             f"Можно прислать .txt файлом.\n<i>/cancel — отмена</i>")
ASK_PRICE_EDIT = f"{e('💰')} Новые цены через пробел: <b>звёзды рубли</b>, например <code>75 299</code>"
ASK_PHOTO_EDIT = f"{e('🎨')} Отправь новое фото товара:"
BAD_PRICE = f"{e('❌')} Нужно два целых числа больше нуля: <code>50 199</code>"
BAD_CATEGORY = f"{e('❌')} Формат: <code>🎮 Игры</code>"


def stock_added(n: int, title: str) -> str:
    return f"{e('✅')} Добавлено <b>{plural(n, 'позиция', 'позиции', 'позиций')}</b> в «{h(title)}»"


def product_created(title: str) -> str:
    return f"{e('🎉')} Товар <b>{h(title)}</b> создан!"


def admin_orders(orders: list) -> str:
    if not orders:
        return f"{e('🧾')} <b>Заказы</b>\n\nЗаказов пока нет."
    return f"{e('🧾')} <b>Последние заказы</b>\n{LINE}\nНажми на заказ для подробностей."


def admin_order(o: Any, items: list, buyer: Any) -> str:
    who = f"@{h(buyer['username'])}" if buyer and buyer["username"] else h(buyer["first_name"] if buyer else "")
    amount = stars(o["total_stars"]) if o["method"] == "stars" else rub(o["total_rub"])
    promo = f"\n{e('🎟')} {h(o['promo'])} (−{o['discount']}%)" if o["promo"] else ""
    charge = f"\n{e('🔗')} <code>{h(o['charge_id'])}</code>" if o["charge_id"] else ""
    return (f"{e('🧾')} <b>Заказ #{o['id']}</b>\n{LINE}\n{_items(items)}\n{LINE}\n"
            f"{e('👤')} {who} · <code>{o['user_id']}</code>\n"
            f"{e('💰')} {amount} · {METHOD[o['method']]}{promo}\n"
            f"Статус: {status_line(o['status'])}\n"
            f"Создан: {dt(o['created_at'])} · Оплачен: {dt(o['paid_at'])}{charge}")


def admin_promos(promos: list) -> str:
    rows = "\n".join(
        f"{'🟢' if p['active'] else '⚪️'} <code>{h(p['code'])}</code> −{p['percent']}% · "
        f"{p['used']}/{p['max_uses'] or '∞'}" for p in promos)
    return f"{e('🎟')} <b>Промокоды</b>\n{LINE}\n{rows or 'Пока нет.'}\n\nНажми, чтобы включить/выключить."


ASK_PROMO_NEW = (f"{e('🎟')} <b>Новый промокод</b>\n\nФормат: <b>КОД процент [лимит]</b>\n"
                 f"<code>NOVA10 10 100</code> = −10%, 100 активаций (0 или пусто = без лимита)\n"
                 f"<i>/cancel — отмена</i>")
BAD_PROMO = f"{e('❌')} Формат: <code>NOVA10 10 100</code> (код из латиницы/цифр, процент 1–90)"
PROMO_EXISTS = f"{e('❌')} Такой промокод уже есть"


def promo_created(code: str, percent: int, uses: int) -> str:
    return f"{e('✅')} Промокод <code>{h(code)}</code> −{percent}% создан ({uses or '∞'} активаций)"


REFUND_OK = "Возврат оформлен"
REFUND_FAIL = "Telegram не принял возврат, см. лог"
REFUND_NA = "Возврат недоступен для этого заказа"
CANCELLED_INPUT = f"{e('❌')} Ввод отменён."


def admin_sale(order: Any, items: list, problem: bool) -> str:
    amount = stars(order["total_stars"]) if order["method"] == "stars" else rub(order["total_rub"])
    head = f"{e('⚠️')} <b>Оплачен заказ без товара!</b>" if problem else f"{e('💰')} <b>Новая продажа!</b>"
    demo = " · 🧪 демо" if (order["charge_id"] or "").startswith("demo-") else ""
    return (f"{head}\n{LINE}\nЗаказ <b>#{order['id']}</b> · {amount} · {METHOD[order['method']]}{demo}\n"
            f"{_items(items)}\nПокупатель: <code>{order['user_id']}</code>")


def admin_unmatched(user: Any, sp: Any) -> str:
    return (f"{e('⚠️')} <b>Платёж Stars без заказа</b>\nОт: <code>{user.id}</code> · {sp.total_amount} ⭐\n"
            f"charge: <code>{h(sp.telegram_payment_charge_id)}</code>\nПроверь и при необходимости верни.")


def admin_amount_mismatch(order: Any, st: dict) -> str:
    return (f"{e('⚠️')} <b>СБП: сумма не совпала</b>\nЗаказ #{order['id']}: ждали {rub(order['total_rub'])}, "
            f"Platega вернула {h(st.get('amount'))} {h(st.get('currency'))}. Заказ не выдан.")
