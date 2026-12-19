<p align="center">
  <picture>
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <img src="docs/readme/cover.svg" width="100%" alt="Nova Store — Цифровые товары в Telegram">
  </picture>
</p>

<p align="center">
  <a href="https://t.me/NovaStoreDemo4144bot"><img src="docs/readme/demo-violet.svg" alt="Демо" width="105"></a> &nbsp;
  <a href="#start"><img src="docs/readme/start.svg" alt="Запуск" width="112"></a>
</p>

<p align="center"><strong>Магазин цифровых товаров: каталог, корзина, автовыдача, оплата Stars и СБП.</strong></p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/nova-store-bot/actions/workflows/tests.yml"><img src="https://github.com/rnsnwk-afk/nova-store-bot/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/aiogram-3.x-2CA5E0?logo=telegram&logoColor=white" alt="aiogram 3">
  <img src="https://img.shields.io/badge/Telegram_Stars-F5B700?logo=telegram&logoColor=white" alt="Telegram Stars">
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-View_and_Reference-lightgrey" alt="View and Reference License"></a>
</p>

<p align="center"><b>Попробовать:</b> <a href="https://t.me/NovaStoreDemo4144bot">@NovaStoreDemo4144bot</a>. Открой каталог, положи товар в корзину и оформи заказ. Оплата в демо-режиме.</p>

## <a><img src="docs/readme/bag.svg" width="35" alt="" align="absmiddle"></a>Как выглядит

<p align="center"><img src="docs/chat.png" width="380" alt="чат с ботом"></p>

## <a><img src="docs/readme/bag.svg" width="35" alt="" align="absmiddle"></a>Описание

Бот-магазин на **aiogram 3**: каталог с обложками, корзина, промокоды, оплата **Telegram Stars** и **СБП через Platega**, мгновенная автовыдача товара и админ-панель прямо в Telegram.

## <a><img src="docs/readme/star.svg" width="35" alt="" align="absmiddle"></a>Возможности

**Покупателю**
- Каталог по категориям, карточки товаров со сгенерированными обложками и наличием на складе
- Корзина с кнопками `− / +`, «Купить сейчас» в один клик, промокоды на скидку
- Оплата звёздами (нативный счёт Telegram, `XTR`) или по СБП (QR / выбор банка)
- Товар приходит в чат сразу после оплаты. Ключи оформлены как `code`, их копируют одним нажатием
- «Мои покупки»: любой оплаченный заказ можно открыть заново
- `/paysupport` и `/terms`: Telegram требует их у ботов, которые принимают Stars

**Администратору** (`/admin`)
- Товары: создание через пошаговый мастер (категория → название → описание → цены → тип выдачи → фото), цены, фото, скрытие
- Склад: пополнение списком строк или `.txt`-файлом. Есть два типа товаров: *уникальные позиции* (ключи, аккаунты) и *одинаковый контент* (ссылка или файл)
- Категории, промокоды (процент, лимит активаций)
- Заказы: карточка заказа, **возврат звёзд** через `refundStarPayment`, повторная выдача
- Статистика за 24 часа и за всё время, топ товаров
- Уведомление о каждой продаже

## <a><img src="docs/readme/shield.svg" width="35" alt="" align="absmiddle"></a>Безопасность платежей

| Риск | Защита |
|---|---|
| Двое купили последний ключ | Товар резервируется в транзакции при создании заказа (`BEGIN IMMEDIATE` + общий lock на соединение). Тест на 10 параллельных покупок подтверждает, что продаж больше остатка не бывает |
| Звёзды списались, а товара уже нет | В `pre_checkout_query` резерв проверяется ещё раз. Если товар кончился, Telegram отменяет оплату и ничего не списывает |
| Поддельный или чужой счёт | Payload `o:<id>:<случайный токен>`. Токен сверяется через `compare_digest`, плюс проверяются покупатель, валюта `XTR` и сумма |
| Повторное уведомление об оплате | `mark_paid` применяет оплату ровно один раз: условный `UPDATE` и уникальный индекс `(method, charge_id)`. Выдача не дублируется |
| Поддельный колбэк Platega | `X-MerchantId` и `X-Secret` сверяются через `compare_digest`, тело колбэка используется только как подсказка: статус и сумма всегда перечитываются через `GET /transaction/{id}` |
| Банк подтвердил платёж после истечения заказа | Товар резервируется заново. Если его уже нет, заказ получает статус `paid_no_stock`, админу уходит алерт, покупателю — сообщение |
| Сумма СБП не совпала с заказом | Товар не выдаётся, админ получает алерт |
| Брошенные заказы | Через `ORDER_TTL_MIN` резерв автоматически снимается. Новый заказ отменяет предыдущий неоплаченный |
| Доступ к админке | Фильтр `IsAdmin` на весь роутер. Подделать callback-данные нельзя: Telegram отклоняет данные, которых нет у кнопки (`DATA_INVALID`), это проверено в e2e |
| XSS в HTML-разметке | Всё, что вводят пользователи и админы, экранируется |

## <a><img src="docs/readme/wallet.svg" width="35" alt="" align="absmiddle"></a>Оплата

**Telegram Stars** не требуют ни ключей, ни провайдера: счёт выставляется с `currency="XTR"` и пустым `provider_token`.

**СБП (Platega)**: укажи в `.env` `PLATEGA_MERCHANT_ID` и `PLATEGA_SECRET` из личного кабинета Platega. Бот создаёт платёж (`POST /transaction/process`, `paymentMethod: 2`), отдаёт покупателю ссылку на платёжную форму и следит за статусом:
- опросом статуса каждые `PLATEGA_POLL_SEC` секунд (работает без публичного адреса);
- колбэками (необязательно): `WEBHOOK_HOST/PORT/PATH` за HTTPS-прокси, URL указывается в кабинете Platega → *Настройки → Callback URLs*.

**Демо-режим** (`DEMO_PAYMENTS=1`) добавляет кнопку «Демо-оплата», которая проходит тот же путь `mark_paid → выдача`, но без денег. Нужен для показа портфолио. **В проде держи `DEMO_PAYMENTS=0`.**

<a id="start"></a>

## <a><img src="docs/readme/terminal.svg" width="35" alt="" align="absmiddle"></a>Запуск

```bash
pip install -r requirements.txt
cp .env.example .env        # BOT_TOKEN, ADMIN_IDS, при необходимости ключи Platega
python -m bot.seed          # демо-каталог: 8 товаров, обложки, промокоды NOVA10 / WELCOME25
python -m bot.main
```

## <a><img src="docs/readme/check.svg" width="35" alt="" align="absmiddle"></a>Тесты

```bash
python -m unittest -v tests.test_shop   # 21 офлайн-тест денежной логики
./run_e2e.sh                            # живой сценарий двумя аккаунтами Telegram (покупатель + админ)
```

E2E проходит весь путь: витрина, корзина, промокод, счёт Stars (проверка `XTR` и суммы), демо-оплата, выдача уникальных ключей, остаток склада, покупка по СБП, отмена с возвратом резерва, история покупок, админка (склад, промокод, возврат), а также попытки подделать callback.

## <a><img src="docs/readme/folder.svg" width="35" alt="" align="absmiddle"></a>Структура

```
bot/
  main.py            запуск, роутеры, фоновые задачи, вебхук Platega
  config.py          настройки из .env
  db.py              SQLite: каталог, склад, корзина, заказы, промокоды
  services/shop.py   цены, оформление, Stars, СБП, выдача, возвраты
  services/platega.py клиент Platega API
  handlers/shop.py   покупатель
  handlers/admin.py  админ-панель
  texts.py, keyboards.py, ui.py  HTML-тексты, кнопки, премиум-эмодзи
  seed.py            демо-каталог и генерация обложек
  webhook.py         приём колбэков Platega
```

---

<p align="center">
  <a href="https://t.me/cunemu"><img src="docs/readme/dm-violet.svg" alt="Написать в Telegram" width="222"></a>
</p>

[Портфолио severom](https://github.com/rnsnwk-afk) · [Лицензия](LICENSE)
