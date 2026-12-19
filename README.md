<p align="center">
  <a id="top"></a>
  <picture>
    <source media="(max-width: 576px) and (prefers-color-scheme: light)" srcset="docs/readme/compact-light.svg">
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/cover-light.svg">
    <img src="docs/readme/cover.svg" alt="Nova Store — Цифровые товары в Telegram" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://t.me/NovaStoreDemo4144bot"><img src="docs/readme/demo-violet.svg" alt="Демо" width="105"></a> &nbsp;
  <a href="#start"><img src="docs/readme/start.svg" alt="Запуск" width="112"></a> &nbsp;
  <a href="https://rnsnwk-afk.github.io/nova-store-bot/"><img src="docs/showcase/site.svg" alt="Обзор" width="115"></a>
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

<p align="center">
  <a href="#stats">Статистика</a> · <a href="https://github.com/rnsnwk-afk/nova-store-bot/discussions">Обсуждения</a> · <a href="https://github.com/rnsnwk-afk/nova-store-bot/releases">Релизы</a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/nova-store-bot/#flow"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/demo-light.svg"><img src="docs/showcase/demo.svg" alt="Каталог → Корзина → Автовыдача" width="100%"></picture></a>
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

<p align="center">
  <img src="docs/showcase/line.svg" alt="" width="100%">
</p>

<a id="stats"></a>

<details>
<summary><strong>Статистика проекта · языки, коммиты и календарь</strong></summary>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/nova-store-bot/stargazers"><img src="https://img.shields.io/github/stars/rnsnwk-afk/nova-store-bot?style=flat&amp;label=%D0%B7%D0%B2%D1%91%D0%B7%D0%B4%D1%8B&amp;labelColor=202E3D&amp;color=bd99ff" alt="Звёзды GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/nova-store-bot/forks"><img src="https://img.shields.io/github/forks/rnsnwk-afk/nova-store-bot?style=flat&amp;label=%D1%84%D0%BE%D1%80%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=bd99ff" alt="Форки GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/nova-store-bot/commits/main/"><img src="https://img.shields.io/github/last-commit/rnsnwk-afk/nova-store-bot/main?style=flat&amp;label=%D0%BA%D0%BE%D0%BC%D0%BC%D0%B8%D1%82&amp;labelColor=202E3D&amp;color=bd99ff" alt="Последнее изменение в main"></a>
  <a href="https://github.com/rnsnwk-afk/nova-store-bot/tree/main"><img src="https://img.shields.io/github/repo-size/rnsnwk-afk/nova-store-bot?style=flat&amp;label=%D1%80%D0%B0%D0%B7%D0%BC%D0%B5%D1%80&amp;labelColor=202E3D&amp;color=bd99ff" alt="Размер репозитория"></a>
  <a href="https://github.com/rnsnwk-afk/nova-store-bot/releases"><img src="https://img.shields.io/github/downloads/rnsnwk-afk/nova-store-bot/total?style=flat&amp;label=%D0%B7%D0%B0%D0%B3%D1%80%D1%83%D0%B7%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=bd99ff" alt="Загрузки вложений релизов"></a>
  <a href="https://github.com/rnsnwk-afk/nova-store-bot/actions"><img src="https://github.com/rnsnwk-afk/nova-store-bot/actions/workflows/pages/pages-build-deployment/badge.svg" alt="Публикация сайта"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/nova-store-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chart-light.svg"><img src="docs/showcase/chart.svg" alt="9 коммитов в main. Языки проекта — Python, Shell" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/nova-store-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/grid-light.svg"><img src="docs/showcase/grid.svg" alt="Календарь активности. Активных дней — 2, рекорд подряд — 1" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/nova-store-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/events-light.svg"><img src="docs/showcase/events.svg" alt="Коммиты за последние 30 дней — 9" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/nova-store-bot/tree/main"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/terminal-light.svg"><img src="docs/showcase/terminal.svg" alt="Клонировать nova-store-bot через Git" width="100%"></picture></a>
</p>

Данные на 19 декабря 2026 г. Учтены коммиты в [основной ветке](https://github.com/rnsnwk-afk/nova-store-bot/commits/main/). Доли языков рассчитаны по объёму кода в GitHub Linguist.

<p align="center">
  <a href="https://rnsnwk-afk.github.io/nova-store-bot/#stats">Статистика на сайте</a> · <a href="https://github.com/rnsnwk-afk/nova-store-bot/activity">Активность</a> · <a href="https://github.com/rnsnwk-afk/nova-store-bot/actions">Сборки</a> · <a href="https://github.com/rnsnwk-afk/nova-store-bot/releases">Релизы</a>
</p>

</details>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chase-light.svg"><img src="docs/showcase/chase.svg" alt="Все проекты severom" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/nova-store-bot/discussions"><img src="docs/showcase/discuss.svg" alt="Обсудить" width="133"></a> &nbsp; <a href="https://github.com/rnsnwk-afk/nova-store-bot/releases/tag/showcase-2026.12"><img src="docs/showcase/assets.svg" alt="Оформление" width="161"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/">Портфолио</a> · <a href="https://github.com/rnsnwk-afk/nova-store-bot/releases">Релизы</a> · <a href="LICENSE">Лицензия</a> · <a href="docs/showcase/README.md">Об оформлении</a>
</p>

<p align="center">
  <a href="#top"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/footer-light.svg"><img src="docs/showcase/footer.svg" alt="Наверх" width="100%"></picture></a>
</p>
