"""Live end-to-end test with two real user sessions (buyer + admin).
The bot must run with DEMO_PAYMENTS=1 and a seeded catalog.

    BOT_USERNAME=... ./run_e2e.sh
"""
from __future__ import annotations

import asyncio
import os
import re

from telethon import TelegramClient
from telethon.errors import DataInvalidError
from telethon.tl.functions.messages import GetBotCallbackAnswerRequest
from telethon.tl.types import MessageMediaInvoice

BOT = os.environ["BOT_USERNAME"]
STEP = float(os.getenv("STEP", "2.5"))


def ok(cond: bool, what: str) -> None:
    if not cond:
        raise AssertionError(what)
    print(f"  ✓ {what}")


class User:
    def __init__(self, client: TelegramClient) -> None:
        self.c = client

    async def last(self, n: int = 1):
        msgs = await self.c.get_messages(BOT, limit=n)
        return msgs if n > 1 else msgs[0]

    async def send(self, text: str):
        await self.c.send_message(BOT, text)
        await asyncio.sleep(STEP)
        return await self.last()

    def buttons(self, msg) -> list:
        return [b for row in (msg.buttons or []) for b in row]

    async def click(self, msg, data_prefix: str | None = None, text: str | None = None):
        for b in self.buttons(msg):
            d = (b.data or b"").decode()
            hit = d == data_prefix[:-1] if data_prefix and data_prefix.endswith("$") else \
                bool(data_prefix) and d.startswith(data_prefix)
            if hit or (text and text in (b.text or "")):
                answer = await b.click()
                await asyncio.sleep(STEP)
                return answer
        raise AssertionError(f"button {data_prefix or text!r} not found in {[b.text for b in self.buttons(msg)]}")

    async def raw_callback(self, msg, data: str):
        """Press a button that is NOT on the message. Telegram itself rejects
        such forged data (DATA_INVALID); returns None in that case."""
        try:
            return await self.c(GetBotCallbackAnswerRequest(peer=BOT, msg_id=msg.id, data=data.encode()))
        except DataInvalidError:
            return None
        finally:
            await asyncio.sleep(STEP)


async def main() -> None:
    buyer_c = TelegramClient(os.environ["BUYER_SESSION"], int(os.environ["BUYER_API_ID"]), os.environ["BUYER_API_HASH"])
    admin_c = TelegramClient(os.environ["ADMIN_SESSION"], int(os.environ["API_ID"]), os.environ["API_HASH"])
    await buyer_c.connect()
    await admin_c.connect()
    buyer, admin = User(buyer_c), User(admin_c)
    try:
        # leftovers of an interrupted previous run: cancel open orders so stock counts are exact
        for old in await buyer.c.get_messages(BOT, limit=30):
            if any((b.data or b"").startswith(b"ocancel:") for b in buyer.buttons(old)):
                await buyer.click(old, "ocancel:")
        m = await buyer.send("/start")
        await buyer.click(m, "cart")
        m = await buyer.last()
        if any((b.data or b"") == b"cart_clear" for b in buyer.buttons(m)):
            await buyer.click(m, "cart_clear$")
        print("1. Витрина")
        m = await buyer.send("/start")
        ok("цифровые товары" in m.raw_text, "приветствие магазина")
        await buyer.click(m, "cat")
        m = await buyer.last()
        ok("Каталог" in m.raw_text and len(buyer.buttons(m)) >= 5, "каталог с категориями")
        await buyer.click(m, text="Игры")
        m = await buyer.last()
        await buyer.click(m, text="Ключ игры")
        m = await buyer.last()
        ok(m.photo is not None and "Ключ игры" in m.raw_text, "карточка товара с обложкой")
        free_before = int(re.search(r"В наличии: (\d+)", m.raw_text)[1])

        print("2. Корзина и промокод")
        await buyer.click(m, "q:")
        m = await buyer.last()
        ok("В корзине: 1" in m.raw_text, "товар добавлен в корзину")
        await buyer.click(m, text="+")
        m = await buyer.last()
        ok("В корзине: 2" in m.raw_text, "количество увеличено кнопкой +")
        await buyer.click(m, "cart")
        m = await buyer.last()
        if any((b.data or b"") == b"promo_off" for b in buyer.buttons(m)):  # leftover from a previous run
            await buyer.click(m, "promo_off$")
            m = await buyer.last()
        ok("98 ⭐" in m.raw_text, "корзина: 2 × 49 = 98 ⭐")
        await buyer.click(m, "promo$")
        await buyer.send("nova10")
        m = await buyer.last()
        ok("−10%" in m.raw_text and "89 ⭐" in m.raw_text, "промокод NOVA10: 98 → 89 ⭐")

        print("3. Оплата звёздами (счёт + демо-подтверждение)")
        await buyer.click(m, "checkout")
        m = await buyer.last()
        await buyer.click(m, "pay:stars")
        msgs = await buyer.last(2)
        invoice = next((x for x in msgs if isinstance(x.media, MessageMediaInvoice)), None)
        ok(invoice is not None, "пришёл счёт Telegram Stars")
        ok(invoice.media.currency == "XTR" and invoice.media.total_amount == 89, "в счёте XTR и 89 звёзд")
        order_msg = msgs[0]
        oid = int(re.search(r"Заказ #(\d+)", order_msg.raw_text)[1])
        ok("закреплён" in order_msg.raw_text, f"заказ #{oid} создан, товар зарезервирован")

        print("4. Защита: чужие действия")
        res = await admin.raw_callback(await admin.send("/start"), f"demo:{oid}")
        ok(res is None, "Telegram отклоняет поддельный callback «оплатить чужой заказ»")
        await buyer.send("/admin")
        m = await buyer.last()
        ok("Админ-панель" not in m.raw_text, "/admin не отвечает покупателю")
        res = await buyer.raw_callback(order_msg, "a:stats")
        m = await buyer.last()
        ok(res is None and "Статистика" not in m.raw_text, "поддельный callback админки отклонён")

        await buyer.click(order_msg, f"demo:{oid}")
        m = await buyer.last()
        keys = re.findall(r"SF-[A-Z0-9-]{19}", m.raw_text)
        ok("Оплата получена" in m.raw_text and len(set(keys)) == 2, f"выдано 2 уникальных ключа: {keys}")
        gone = await buyer_c.get_messages(BOT, ids=order_msg.id)
        ok(gone is None, "сообщение с кнопкой оплаты убрано после оплаты")

        print("5. Остаток склада")
        await buyer.send("/start")
        m = await buyer.last()
        await buyer.click(m, "cat")
        await buyer.click(await buyer.last(), text="Игры")
        await buyer.click(await buyer.last(), text="Ключ игры")
        m = await buyer.last()
        free_after = int(re.search(r"В наличии: (\d+)", m.raw_text)[1])
        ok(free_after == free_before - 2, f"склад: {free_before} → {free_after}")

        print("6. Покупка в один клик по СБП (демо)")
        await buyer.click(m, text="Назад")
        await buyer.click(await buyer.last(), "cat")
        await buyer.click(await buyer.last(), text="Обучение")
        await buyer.click(await buyer.last(), text="Гайд")
        await buyer.click(await buyer.last(), "buy:")
        m = await buyer.last()
        ok("299 ₽" in m.raw_text, "экран выбора оплаты: 299 ₽")
        await buyer.click(m, "pay:sbp")
        m = await buyer.last()
        ok("СБП" in m.raw_text and "Демо-режим" in m.raw_text, "заказ по СБП в демо-режиме")
        await buyer.click(m, "demo:")
        m = await buyer.last()
        ok("example.com/downloads/aiogram-guide.pdf" in m.raw_text, "выдан контент гайда")

        print("7. Отмена заказа освобождает резерв")
        await buyer.send("/start")
        await buyer.click(await buyer.last(), "cat")
        await buyer.click(await buyer.last(), text="Подписки")
        await buyer.click(await buyer.last(), text="VPN")
        m = await buyer.last()
        vpn_free = int(re.search(r"В наличии: (\d+)", m.raw_text)[1])
        await buyer.click(m, "buy:")
        await buyer.click(await buyer.last(), "pay:stars")
        await buyer.click(await buyer.last(), "ocancel:")
        m = await buyer.last()  # cancelling shows the cart
        ok("VPN" in m.raw_text, "после отмены товар остаётся в корзине")
        await buyer.click(m, "cart_clear$")

        print("8. Мои покупки")
        await buyer.click(await buyer.last(), "menu")
        await buyer.click(await buyer.last(), "orders")
        m = await buyer.last()
        ok(f"#{oid}" in m.raw_text, "заказ в истории покупок")
        await buyer.click(m, f"o:{oid}")
        m = await buyer.last()
        ok(len(re.findall(r"SF-", m.raw_text)) == 2, "ключи можно открыть повторно")

        print("9. Админка")
        m = await admin.send("/admin")
        ok("Админ-панель" in m.raw_text, "админ-панель открывается")
        await admin.click(m, "a:stats")
        m = await admin.last()
        ok("Статистика" in m.raw_text, "статистика")
        await admin.click(m, "adm")
        await admin.click(await admin.last(), "a:prods")
        await admin.click(await admin.last(), text="VPN")
        m = await admin.last()
        ok(f"{vpn_free} свободно" in m.raw_text, f"резерв VPN снят: {vpn_free} свободно")
        await admin.click(m, "a:stock:")
        await admin.send("vless-e2e-1\nvless-e2e-2\n\n  vless-e2e-3  ")
        m = await admin.last()
        ok(f"{vpn_free + 3} свободно" in m.raw_text, "склад пополнен на 3 позиции (пустые строки пропущены)")
        await admin.click(m, "a:prods")
        await admin.click(await admin.last(), "adm")
        await admin.click(await admin.last(), "a:promos")
        await admin.click(await admin.last(), "a:promonew")
        await admin.send("E2E15 15 3")
        m = await admin.last()
        ok("E2E15" in m.raw_text, "промокод создан")
        await admin.click(m, "a:promo:E2E15")  # выключить обратно
        await admin.click(await admin.last(), "adm")
        await admin.click(await admin.last(), "a:orders")
        await admin.click(await admin.last(), f"a:o:{oid}")
        m = await admin.last()
        ok(f"Заказ #{oid}" in m.raw_text and "выдан" in m.raw_text, "карточка заказа")
        await admin.click(m, "a:refund:")
        await admin.click(await admin.last(), "a:refund_ok:")
        m = await admin.last()
        ok("возврат" in m.raw_text, "возврат оформлен")
        msgs = await buyer.last(3)
        ok(any("оформлен возврат" in x.raw_text for x in msgs), "покупатель получил уведомление о возврате")
        print("\nE2E OK")
    finally:
        await buyer_c.disconnect()
        await admin_c.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
