from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup as Kb

from bot.texts import STATUS, rub, stars
from bot.ui import DANGER, PRIMARY, SUCCESS, btn, markup


def main_menu(cart_n: int = 0, is_admin: bool = False) -> Kb:
    cart = f"Корзина · {cart_n}" if cart_n else "Корзина"
    rows = [
        [btn("Каталог", "🛍", style=PRIMARY, callback_data="cat")],
        [btn(cart, "🛒", style=SUCCESS if cart_n else None, callback_data="cart"),
         btn("Мои покупки", "📦", callback_data="orders")],
        [btn("Как купить", "ℹ️", callback_data="help"), btn("Поддержка", "🆘", callback_data="support")],
    ]
    if is_admin:
        rows.append([btn("Админ-панель", "⚙️", callback_data="adm")])
    return markup(*rows)


def back_menu() -> Kb:
    return markup([btn("Меню", "⬅️", callback_data="menu")])


def categories(cats) -> Kb:
    rows = [[btn(f"{c['title']} · {c['n']}", c["emoji"], callback_data=f"c:{c['id']}")] for c in cats]
    rows.append([btn("Меню", "⬅️", callback_data="menu")])
    return markup(*rows)


def products(cat_products) -> Kb:
    rows = []
    for p in cat_products:
        out = p["kind"] == "stock" and not p["free"]
        rows.append([btn(f"{p['title']} · {stars(p['price_stars'])}", "🚫" if out else "🛍",
                         callback_data=f"p:{p['id']}")])
    rows.append([btn("Категории", "⬅️", callback_data="cat"), btn("Корзина", "🛒", callback_data="cart")])
    return markup(*rows)


def product(p, in_cart: int) -> Kb:
    pid = p["id"]
    available = p["kind"] == "static" or p["free"] > 0
    rows = []
    if in_cart:
        rows.append([btn("−", None, callback_data=f"q:{pid}:-1"),
                     btn(f"{in_cart} шт.", "🛒", callback_data="cart"),
                     btn("+", None, callback_data=f"q:{pid}:1")])
        rows.append([btn("Оформить заказ", "💰", style=SUCCESS, callback_data="checkout")])
    elif available:
        rows.append([btn("В корзину", "🛒", style=SUCCESS, callback_data=f"q:{pid}:1")])
        rows.append([btn("Купить сейчас", "⚡", style=PRIMARY, callback_data=f"buy:{pid}")])
    rows.append([btn("Назад", "⬅️", callback_data=f"c:{p['category_id']}")])
    return markup(*rows)


def cart(v) -> Kb:
    rows = []
    for ln in v.lines:
        rows.append([btn("−", None, callback_data=f"cq:{ln['id']}:-1"),
                     btn(f"{ln['title'][:22]} · {ln['qty']}", None, callback_data=f"p:{ln['id']}"),
                     btn("+", None, callback_data=f"cq:{ln['id']}:1")])
    if v.lines:
        rows.append([btn("Оформить заказ", "💰", style=SUCCESS, callback_data="checkout")])
        promo = btn("Убрать промокод", "🎟", callback_data="promo_off") if v.promo \
            else btn("Промокод", "🎟", callback_data="promo")
        rows.append([promo, btn("Очистить", "🗑", style=DANGER, callback_data="cart_clear")])
    rows.append([btn("Каталог", "🛍", callback_data="cat"), btn("Меню", "⬅️", callback_data="menu")])
    return markup(*rows)


def methods(v, sbp_available: bool) -> Kb:
    rows = [[btn(f"Telegram Stars · {stars(v.total_stars)}", "⭐", style=PRIMARY, callback_data="pay:stars")]]
    if sbp_available:
        rows.append([btn(f"СБП · {rub(v.total_rub)}", "⚡", style=SUCCESS, callback_data="pay:sbp")])
    rows.append([btn("Назад в корзину", "⬅️", callback_data="cart")])
    return markup(*rows)


def order_stars(oid: int, demo: bool) -> Kb:
    rows = []
    if demo:
        rows.append([btn("Демо-оплата (без списания)", "🧪", style=SUCCESS, callback_data=f"demo:{oid}")])
    rows.append([btn("Отменить заказ", "❌", style=DANGER, callback_data=f"ocancel:{oid}")])
    return markup(*rows)


def order_sbp(oid: int, url: str | None, demo: bool) -> Kb:
    rows = []
    if url:
        rows.append([btn("Оплатить по СБП", "⚡", style=SUCCESS, url=url)])
        rows.append([btn("Я оплатил, проверить", "🔄", style=PRIMARY, callback_data=f"ocheck:{oid}")])
    if demo:
        rows.append([btn("Демо-оплата (имитация банка)", "🧪", style=SUCCESS, callback_data=f"demo:{oid}")])
    rows.append([btn("Отменить заказ", "❌", style=DANGER, callback_data=f"ocancel:{oid}")])
    return markup(*rows)


def to_cart() -> Kb:
    return markup([btn("Корзина", "🛒", callback_data="cart"), btn("Меню", "⬅️", callback_data="menu")])


def after_purchase() -> Kb:
    return markup([btn("Мои покупки", "📦", callback_data="orders"), btn("Каталог", "🛍", callback_data="cat")])


def my_orders(orders) -> Kb:
    rows = [[btn(f"Заказ #{o['id']}", STATUS.get(o["status"], ("📦",))[0], callback_data=f"o:{o['id']}")]
            for o in orders]
    rows.append([btn("Меню", "⬅️", callback_data="menu")])
    return markup(*rows)


def back_orders() -> Kb:
    return markup([btn("Мои покупки", "⬅️", callback_data="orders")])


def cancel_input() -> Kb:
    return markup([btn("Отмена", "❌", callback_data="input_cancel")])


# ---- admin -------------------------------------------------------------------
def admin() -> Kb:
    return markup(
        [btn("Товары", "📦", style=PRIMARY, callback_data="a:prods"), btn("Категории", "🗂", callback_data="a:cats")],
        [btn("Заказы", "🧾", callback_data="a:orders"), btn("Промокоды", "🎟", callback_data="a:promos")],
        [btn("Статистика", "📈", style=SUCCESS, callback_data="a:stats")],
        [btn("Меню магазина", "⬅️", callback_data="menu")],
    )


def back_admin() -> Kb:
    return markup([btn("Админ-панель", "⬅️", callback_data="adm")])


def admin_products(products) -> Kb:
    rows = [[btn(f"{'🟢' if p['active'] else '⚪️'} {p['title'][:30]} · "
                 f"{'∞' if p['kind'] == 'static' else p['free']}", None, callback_data=f"a:p:{p['id']}")]
            for p in products]
    rows.append([btn("Новый товар", "➕", style=SUCCESS, callback_data="a:pnew")])
    rows.append([btn("Админ-панель", "⬅️", callback_data="adm")])
    return markup(*rows)


def admin_product(p) -> Kb:
    pid = p["id"]
    rows = []
    if p["kind"] == "stock":
        rows.append([btn("Пополнить склад", "📦", style=SUCCESS, callback_data=f"a:stock:{pid}")])
    rows.append([btn("Цены", "💰", callback_data=f"a:price:{pid}"), btn("Фото", "🎨", callback_data=f"a:photo:{pid}")])
    rows.append([btn("Скрыть" if p["active"] else "Вернуть в продажу", "🚫" if p["active"] else "✅",
                     style=DANGER if p["active"] else SUCCESS, callback_data=f"a:ptoggle:{pid}")])
    rows.append([btn("Товары", "⬅️", callback_data="a:prods")])
    return markup(*rows)


def admin_categories(cats) -> Kb:
    rows = [[btn(f"{'🟢' if c['active'] else '⚪️'} {c['emoji']} {c['title']}", None, callback_data=f"a:ctoggle:{c['id']}")]
            for c in cats]
    rows.append([btn("Новая категория", "➕", style=SUCCESS, callback_data="a:cnew")])
    rows.append([btn("Админ-панель", "⬅️", callback_data="adm")])
    return markup(*rows)


def pick_category(cats) -> Kb:
    rows = [[btn(f"{c['emoji']} {c['title']}", None, callback_data=f"a:pc:{c['id']}")] for c in cats]
    rows.append([btn("Отмена", "❌", style=DANGER, callback_data="a:prods")])
    return markup(*rows)


def skip() -> Kb:
    return markup([btn("Пропустить", "➡️", callback_data="a:skip")])


def kinds() -> Kb:
    return markup([btn("Уникальные позиции", "🔑", style=PRIMARY, callback_data="a:kind:stock")],
                  [btn("Одинаковый контент", "🔗", callback_data="a:kind:static")])


def admin_orders(orders) -> Kb:
    rows = []
    for o in orders:
        amount = stars(o["total_stars"]) if o["method"] == "stars" else rub(o["total_rub"])
        rows.append([btn(f"#{o['id']} · {amount}", STATUS.get(o["status"], ("•",))[0], callback_data=f"a:o:{o['id']}")])
    rows.append([btn("Админ-панель", "⬅️", callback_data="adm")])
    return markup(*rows)


def admin_order(o) -> Kb:
    rows = []
    if o["method"] == "stars" and o["status"] in ("paid", "delivered", "paid_no_stock"):
        rows.append([btn("Вернуть звёзды", "💸", style=DANGER, callback_data=f"a:refund:{o['id']}")])
    if o["status"] == "paid":
        rows.append([btn("Повторить выдачу", "🔄", callback_data=f"a:redeliver:{o['id']}")])
    rows.append([btn("Заказы", "⬅️", callback_data="a:orders")])
    return markup(*rows)


def confirm_refund(oid: int) -> Kb:
    return markup([btn("Да, вернуть", "💸", style=DANGER, callback_data=f"a:refund_ok:{oid}"),
                   btn("Нет", "⬅️", callback_data=f"a:o:{oid}")])


def admin_promos(promos) -> Kb:
    rows = [[btn(f"{'🟢' if p['active'] else '⚪️'} {p['code']} −{p['percent']}%", None,
                 callback_data=f"a:promo:{p['code']}")] for p in promos]
    rows.append([btn("Новый промокод", "➕", style=SUCCESS, callback_data="a:promonew")])
    rows.append([btn("Админ-панель", "⬅️", callback_data="adm")])
    return markup(*rows)
