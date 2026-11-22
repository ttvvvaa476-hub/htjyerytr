import asyncio
import logging
import uuid
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery, LabeledPrice, PreCheckoutQuery,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.client.default import DefaultBotProperties
from rollypay import RollyPayClient

# ====== НАСТРОЙКИ ======
BOT_TOKEN = "9000976358:AAFm1FFWsOlh77Raw6ecIKLZz9hJb45-WHk"
ROLLYPAY_API_KEY = "ВАШ_API_КЛЮЧ_ROLLYPAY"  # <-- ЗАМЕНИТЕ НА РЕАЛЬНЫЙ
ADMIN_USERNAME = "gloibox"

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()

# Инициализация клиента RollyPay
rolly_client = RollyPayClient(api_key=ROLLYPAY_API_KEY)

# ====== БАЗЫ В ПАМЯТИ ======
users_db: dict = {}
payments_db: list = []
pending_sbp: dict = {}

# ====== ДАННЫЕ МОДЕЛЕЙ ======
MODELS = {
    "1": {
        "name": "Анастасия",
        "prices": {"1 час": 4000, "2 часа": 7000, "Ночь": 16000},
        "stars_prices": {"1 час": 2000, "2 часа": 3500, "Ночь": 8000},
        "info": "Все ваши прихоти входят в стоимость если девушка не против них, обговаривайте эти моменты с самой девушкой.",
    }
}

# ====== УТИЛИТЫ ======
def is_admin(user) -> bool:
    return bool(user and user.username and user.username.lower() == ADMIN_USERNAME.lower())

def save_user(user):
    uid = user.id
    if uid not in users_db:
        users_db[uid] = {
            "username": user.username or "",
            "first_name": user.first_name or "",
            "payments": [],
            "total_rub": 0,
            "total_stars": 0,
        }
    else:
        users_db[uid]["username"] = user.username or ""
        users_db[uid]["first_name"] = user.first_name or ""
    return uid

def register_payment(user, amount, method, period=None, model_id=None):
    uid = save_user(user)
    record = {
        "user_id": uid,
        "username": user.username or "",
        "first_name": user.first_name or "",
        "amount": amount,
        "method": method,
        "period": period,
        "model_id": model_id,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    payments_db.append(record)
    users_db[uid]["payments"].append(record)
    if method == "Stars":
        users_db[uid]["total_stars"] += amount
    else:
        users_db[uid]["total_rub"] += amount
    return record

def find_admin_id():
    for uid, data in users_db.items():
        if data["username"].lower() == ADMIN_USERNAME.lower():
            return uid
    return None

async def notify_admin(record: dict):
    admin_id = find_admin_id()
    if not admin_id:
        logging.warning(f"Админ @{ADMIN_USERNAME} ещё не писал боту")
        return
    text = (
        f"💳 <b>Новая оплата</b>\n\n"
        f"Сумма: <b>{record['amount']} {record['method']}</b>\n"
        f"ID покупателя: <code>{record['user_id']}</code>\n"
        f"Имя: {record['first_name']}\n"
        f"Username: @{record['username'] or '—'}\n"
        f"Способ: {record['method']}\n"
        f"Модель: {record['model_id'] or '—'}\n"
        f"Период: {record['period'] or '—'}\n"
        f"Время: {record['timestamp']}"
    )
    try:
        await bot.send_message(admin_id, text)
    except Exception as e:
        logging.error(f"Не удалось отправить уведомление: {e}")

# ====== КЛАВИАТУРЫ ======
def main_menu_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="💃 Выбрать модель", callback_data="book_model")
    return kb.as_markup()

def model_card_kb(model_id: str):
    kb = InlineKeyboardBuilder()
    kb.button(text="ℹ️ Что входит в стоимость", callback_data=f"info:{model_id}")
    kb.button(text="💳 Оформить", callback_data=f"pay:{model_id}")
    kb.button(text="🔙 Назад", callback_data="back_main")
    kb.adjust(1)
    return kb.as_markup()

def pay_method_kb(model_id: str):
    kb = InlineKeyboardBuilder()
    kb.button(text="⭐ Stars — 1 час", callback_data=f"stars:1:{model_id}")
    kb.button(text="⭐ Stars — 2 часа", callback_data=f"stars:2:{model_id}")
    kb.button(text="⭐ Stars — Ночь", callback_data=f"stars:night:{model_id}")
    kb.button(text="💳 СБП — 1 час", callback_data=f"sbp:1:{model_id}")
    kb.button(text="💳 СБП — 2 часа", callback_data=f"sbp:2:{model_id}")
    kb.button(text="💳 СБП — Ночь", callback_data=f"sbp:night:{model_id}")
    kb.button(text="🔙 Назад", callback_data=f"back_to_model:{model_id}")
    kb.adjust(1)
    return kb.as_markup()

def admin_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="👥 Пользователи", callback_data="admin_users")
    kb.button(text="💰 Все платежи", callback_data="admin_payments")
    kb.button(text="📊 Статистика", callback_data="admin_stats")
    kb.button(text="🔄 Обновить", callback_data="admin_refresh")
    kb.adjust(2)
    return kb.as_markup()

# ====== СТАРТ И МЕНЮ ======
@dp.message(CommandStart())
async def cmd_start(message: Message):
    save_user(message.from_user)
    text = (
        f"👋 Приветствую, {message.from_user.full_name}!\n"
        "Вы попали в бота по выбору моделей.\n\n"
        "Нажмите «Выбрать модель», чтобы посмотреть каталог."
    )
    if is_admin(message.from_user):
        text += "\n\n🔧 Вы администратор. /admin — панель управления."
    await message.answer(text, reply_markup=main_menu_kb())

@dp.message(Command("admin"))
async def cmd_admin(message: Message):
    save_user(message.from_user)
    if not is_admin(message.from_user):
        await message.answer("⛔ Доступ запрещён.")
        return
    await message.answer("🔧 <b>Админ-панель</b>\n\nВыберите раздел:", reply_markup=admin_kb())

@dp.callback_query(F.data == "back_main")
async def back_main(callback: CallbackQuery):
    await callback.message.edit_text("Главное меню. Нажмите «Выбрать модель»:", reply_markup=main_menu_kb())
    await callback.answer()

@dp.callback_query(F.data == "book_model")
async def ask_model_name(callback: CallbackQuery):
    await callback.message.edit_text("✏️ Напишите <b>имя модели</b>:")
    await callback.answer()

@dp.message(F.text)
async def handle_model_input(message: Message):
    if message.text.startswith('/'):
        return

    save_user(message.from_user)
    user_input = message.text.strip().lower()
    
    model_id = None
    model = None

    for mid, mdata in MODELS.items():
        if user_input == mdata.get("name", "").lower():
            model_id = mid
            model = mdata
            break

    if not model:
        # Убрали строку с доступными моделями
        await message.answer(
            f"❌ Модель «{message.text}» не найдена.\n\n"
            "Попробуйте ввести имя ещё раз."
        )
        return

    caption = (
        f"💃 <b>{model['name']}</b>\n\n"
        f"🌁 1 час — {model['prices']['1 час']} ₽\n"
        f"🏙️ 2 часа — {model['prices']['2 часа']} ₽\n"
        f"🌃 Ночь — {model['prices']['Ночь']} ₽"
    )
    
    await message.answer(caption, reply_markup=model_card_kb(model_id))

@dp.callback_query(F.data.startswith("info:"))
async def show_info(callback: CallbackQuery):
    model_id = callback.data.split(":")[1]
    model = MODELS.get(model_id, {})
    # Выводим информацию, которая привязана к кнопке "Что входит в стоимость"
    await callback.message.answer(
        f"ℹ️ <b>Что входит в стоимость:</b>\n\n{model.get('info', 'Информация уточняется.')}"
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("back_to_model:"))
async def back_to_model(callback: CallbackQuery):
    model_id = callback.data.split(":")[1]
    model = MODELS.get(model_id, {})
    
    caption = (
        f"💃 <b>{model['name']}</b>\n\n"
        f"🌁 1 час — {model['prices']['1 час']} ₽\n"
        f"🏙️ 2 часа — {model['prices']['2 часа']} ₽\n"
        f"🌃 Ночь — {model['prices']['Ночь']} ₽"
    )
    
    await callback.message.edit_text(caption, reply_markup=model_card_kb(model_id))
    await callback.answer()

@dp.callback_query(F.data.startswith("pay:"))
async def choose_payment(callback: CallbackQuery):
    model_id = callback.data.split(":")[1]
    await callback.message.edit_text("💳 Выберите способ оплаты:", reply_markup=pay_method_kb(model_id))
    await callback.answer()

# ====== STARS ======
@dp.callback_query(F.data.startswith("stars:"))
async def send_stars_invoice(callback: CallbackQuery):
    _, period_key, model_id = callback.data.split(":")
    model = MODELS.get(model_id)
    if not model:
        await callback.answer("Модель не найдена.", show_alert=True)
        return

    period_map = {"1": "1 час", "2": "2 часа", "night": "Ночь"}
    if period_key not in period_map:
        await callback.answer("Ошибка.", show_alert=True)
        return

    period_label = period_map[period_key]
    stars_amount = model["stars_prices"][period_label]

    await bot.send_invoice(
        chat_id=callback.message.chat.id,
        title=f"Бронирование модели {model['name']}",
        description=f"Оплата за {period_label}",
        payload=f"model:{model_id}:{period_key}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{model['name']} — {period_label}", amount=stars_amount)],
        start_parameter="model-booking",
    )
    await callback.answer()

@dp.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    payload = message.successful_payment.invoice_payload
    parts = payload.split(":")
    model_id = parts[1] if len(parts) > 1 else "?"
    period_key = parts[2] if len(parts) > 2 else "?"

    period_map = {"1": "1 час", "2": "2 часа", "night": "Ночь"}
    period_label = period_map.get(period_key, period_key)
    amount = message.successful_payment.total_amount

    record = register_payment(message.from_user, amount, "Stars", period_label, model_id)
    await notify_admin(record)

    await message.answer(
        f"✅ Вы успешно оплатили счёт на сумму {amount} ⭐\n\n"
        f"Модель: {model_id} | Период: {period_label}\n"
        "Администратор свяжется с вами."
    )

# ====== СБП (RollyPay) ======
@dp.callback_query(F.data.startswith("sbp:"))
async def pay_sbp(callback: CallbackQuery):
    _, period_key, model_id = callback.data.split(":")
    model = MODELS.get(model_id)
    if not model:
        await callback.answer("Модель не найдена.", show_alert=True)
        return

    period_map = {"1": "1 час", "2": "2 часа", "night": "Ночь"}
    if period_key not in period_map:
        await callback.answer("Ошибка.", show_alert=True)
        return

    period_label = period_map[period_key]
    amount = model["prices"][period_label]
    order_id = f"{callback.from_user.id}_{model_id}_{period_key}_{uuid.uuid4().hex[:8]}"

    try:
        payment = rolly_client.payments.create(
            amount=f"{amount:.2f}",
            order_id=order_id,
            payment_method="sbp",
            description=f"Бронь модели {model['name']} ({period_label})",
        )
        pay_url = payment["pay_url"]
        payment_id = payment["payment_id"]

        pending_sbp[payment_id] = {
            "user_id": callback.from_user.id,
            "amount": amount,
            "model_id": model_id,
            "period": period_label,
            "order_id": order_id,
        }

        kb = InlineKeyboardBuilder()
        kb.button(text="🔗 Перейти к оплате", url=pay_url)
        kb.button(text="✅ Я оплатил", callback_data=f"sbp_check:{payment_id}")
        kb.adjust(1)

        await callback.message.answer(
            f"💳 <b>Счёт на оплату через СБП</b>\n\n"
            f"Сумма: <b>{amount} ₽</b>\n"
            f"Модель: {model['name']} | Период: {period_label}\n\n"
            "Перейдите по ссылке и оплатите. После оплаты нажмите «Я оплатил».",
            reply_markup=kb.as_markup(),
        )
    except Exception as e:
        logging.exception("RollyPay error")
        await callback.message.answer(f"❌ Не удалось создать счёт: {e}\nПопробуйте Stars.")
    await callback.answer()

@dp.callback_query(F.data.startswith("sbp_check:"))
async def check_sbp_payment(callback: CallbackQuery):
    payment_id = callback.data.split(":")[1]

    try:
        payment = rolly_client.payments.get(payment_id)
        status = payment.get("status")
    except Exception as e:
        logging.error(f"Ошибка проверки статуса: {e}")
        await callback.answer("Не удалось проверить статус. Попробуйте позже.", show_alert=True)
        return

    if status != "succeeded":
        await callback.answer(f"Платёж не оплачен (статус: {status}). Попробуйте позже.", show_alert=True)
        return

    info = pending_sbp.pop(payment_id, None)
    if not info:
        await callback.answer("Информация о платеже не найдена.", show_alert=True)
        return

    record = register_payment(callback.from_user, info["amount"], "СБП", info["period"], info["model_id"])
    await notify_admin(record)

    await callback.message.answer(
        f"✅ Вы успешно оплатили счёт на сумму {info['amount']} ₽\n\n"
        f"Модель: {info['model_id']} | Период: {info['period']}"
    )
    await callback.answer()

# ====== АДМИН-ПАНЕЛЬ ======
@dp.callback_query(F.data == "admin_refresh")
async def admin_refresh(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔", show_alert=True)
        return
    await callback.message.edit_text("🔧 <b>Админ-панель</b>\n\nВыберите раздел:", reply_markup=admin_kb())
    await callback.answer("Обновлено")

@dp.callback_query(F.data == "admin_users")
async def admin_users(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔", show_alert=True)
        return

    if not users_db:
        await callback.message.edit_text("👥 <b>Пользователи</b>\n\nПока нет ни одного пользователя.", reply_markup=admin_kb())
        await callback.answer()
        return

    lines = ["👥 <b>Пользователи</b>\n"]
    for uid, data in users_db.items():
        lines.append(
            f"• ID: <code>{uid}</code>\n"
            f"  Имя: {data['first_name']} (@{data['username'] or '—'})\n"
            f"  Платежей: {len(data['payments'])}\n"
            f"  Сумма: {data['total_rub']} ₽ + {data['total_stars']} ⭐\n"
        )
    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:4000] + "\n\n... (обрезано)"
    await callback.message.edit_text(text, reply_markup=admin_kb())
    await callback.answer()

@dp.callback_query(F.data == "admin_payments")
async def admin_payments(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔", show_alert=True)
        return

    if not payments_db:
        await callback.message.edit_text("💰 <b>Все платежи</b>\n\nПока нет платежей.", reply_markup=admin_kb())
        await callback.answer()
        return

    lines = ["💰 <b>Все платежи</b> (последние 30)\n"]
    for p in payments_db[-30:]:
        lines.append(
            f"• {p['timestamp']} | {p['amount']} {p['method']}\n"
            f"  ID: <code>{p['user_id']}</code> (@{p['username'] or '—'})\n"
            f"  Модель: {p['model_id']}, Период: {p['period']}\n"
        )
    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:4000] + "\n\n... (обрезано)"
    await callback.message.edit_text(text, reply_markup=admin_kb())
    await callback.answer()

@dp.callback_query(F.data == "admin_stats")
async def admin_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔", show_alert=True)
        return

    total_rub = sum(p["amount"] for p in payments_db if p["method"] == "СБП")
    total_stars = sum(p["amount"] for p in payments_db if p["method"] == "Stars")

    text = (
        f"📊 <b>Статистика</b>\n\n"
        f"👥 Пользователей: {len(users_db)}\n"
        f"💰 Платежей: {len(payments_db)}\n\n"
        f"💳 СБП: {total_rub} ₽\n"
        f"⭐ Stars: {total_stars} ⭐"
    )
    await callback.message.edit_text(text, reply_markup=admin_kb())
    await callback.answer()

# ====== ЗАПУСК ======
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
