# ============================================================
# PRIME SIM HUB — SINGLE FILE FULL BOT
# Button-only | UZ/RU/EN | Multi-admin | Markup (sum+%) | Orders | Profit Stats
# Developer button: @pyprdmin
#
# Tech: aiogram v3 + aiohttp + sqlite3
# ------------------------------------------------------------
# SETUP:
#   pip install aiogram aiohttp
#   python bot.py
# ------------------------------------------------------------
# NOTE:
#   Provider API endpoints/params MAY differ. Edit API_* mapping below.
# ============================================================

import asyncio
import logging
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional, List, Dict, Tuple

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import (
    Message, CallbackQuery,
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

# =========================
# CONFIG (EDIT THESE)
# =========================

BOT_TOKEN = "857710209:AAGFJPd_7hglfaKWATGordpd1xl-jqg"

API_BASE_URL = "https://api-uzbekchasim.mukammalsmm.uz"  # no trailing slash
API_KEY = "6ea573a9a2a78a7"

# Put your Telegram IDs here (super admins)
SUPER_ADMINS = {8203017415}  # <-- EDIT

# Telegram only for now
SERVICES = [{"code": "telegram", "title_key": "service.telegram"}]

# SMS check rule from you:
# "Kod olish" bosilganda tekshiradi, 30 soniya oralig'ida (1 marta)
SMS_CHECK_INTERVAL_SECONDS = 30

# Provider mapping (EDIT if needed)
API_ENDPOINTS = {
    "balance": "/balance",
    "countries": "/countries",
    "prices": "/prices",
    "buy": "/buy",
    "sms": "/sms",
    "cancel": "/cancel",
}

API_PARAMS = {
    "key": "api_key",      # if provider uses "key" instead, change it
    "service": "service",
    "country": "country",
    "order_id": "id",      # if provider uses "order_id", change it
}

# =========================
# DATABASE
# =========================

DB_PATH = "prime_sim_hub.db"
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.row_factory = sqlite3.Row

def db_exec(sql: str, params: tuple = ()) -> None:
    db.execute(sql, params)
    db.commit()

def db_one(sql: str, params: tuple = ()) -> Optional[sqlite3.Row]:
    cur = db.execute(sql, params)
    return cur.fetchone()

def db_all(sql: str, params: tuple = ()) -> List[sqlite3.Row]:
    cur = db.execute(sql, params)
    return cur.fetchall()

def init_db():
    db_exec("""
    CREATE TABLE IF NOT EXISTS users(
        tg_id INTEGER PRIMARY KEY,
        lang TEXT DEFAULT 'uz',
        balance INTEGER DEFAULT 0,
        created_at TEXT DEFAULT ''
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS admins(
        tg_id INTEGER PRIMARY KEY,
        role TEXT DEFAULT 'admin',        -- 'super_admin' or 'admin'
        is_active INTEGER DEFAULT 1
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS pricing(
        id INTEGER PRIMARY KEY CHECK (id = 1),
        markup_sum INTEGER DEFAULT 0,
        markup_percent INTEGER DEFAULT 0
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_tg_id INTEGER NOT NULL,
        service TEXT NOT NULL,
        country TEXT NOT NULL,
        provider_order_id TEXT NOT NULL,
        phone_number TEXT NOT NULL,
        price_api INTEGER DEFAULT 0,
        price_final INTEGER DEFAULT 0,
        status TEXT DEFAULT 'waiting',    -- waiting/sms/cancelled
        sms_code TEXT DEFAULT NULL,
        created_at TEXT DEFAULT ''
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS support_tickets(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_tg_id INTEGER NOT NULL,
        message TEXT NOT NULL,
        created_at TEXT DEFAULT ''
    )
    """)
    # seed pricing row
    db_exec("INSERT OR IGNORE INTO pricing(id, markup_sum, markup_percent) VALUES (1, 0, 0)")
    # seed super admins in db
    for aid in SUPER_ADMINS:
        db_exec("INSERT OR REPLACE INTO admins(tg_id, role, is_active) VALUES (?, 'super_admin', 1)", (aid,))

init_db()

# =========================
# I18N
# =========================

TEXT = {
    "uz": {
        # Buttons
        "btn.buy": "📞 Raqam sotib olish",
        "btn.balance": "💰 Hisobim",
        "btn.topup": "💳 Hisob to‘ldirish",
        "btn.referral": "🔥 Pul ishlash",
        "btn.guide": "📚 Qo‘llanma",
        "btn.support": "📩 Support",
        "btn.developer": "👨‍💻 Dasturchi",
        "btn.lang": "🌐 Til",
        "btn.admin": "👑 Admin panel",
        "btn.back": "🔙 Ortga",
        "btn.cancel": "❌ Bekor qilish",

        # Inline
        "in.confirm": "✅ Tasdiqlash",
        "in.refresh": "🔄 Yangilash",
        "in.get_code": "📩 Kod olish",
        "in.cancel": "❌ Bekor qilish",
        "in.back": "🔙 Ortga",

        # Admin menu
        "adm.pricing": "💰 Ustama sozlash",
        "adm.admins": "👥 Adminlar",
        "adm.stats": "📊 Statistika",
        "adm.orders": "📦 Buyurtmalar",
        "adm.support": "📩 Support (ko‘rish)",
        "adm.media": "🖼 Rasmlar (keyin)",

        # Common texts
        "home.welcome": "Prime Sim Hub botiga xush kelibsiz!",
        "home.menu": "Asosiy menyu",
        "home.choose_lang": "Tilni tanlang:",
        "err.try_again": "Nimadir xato ketdi. Qayta urinib ko‘ring.",

        # Sections
        "developer.text": "👨‍💻 Dasturchi\nBot yaratuvchisi: @pyprdmin",
        "guide.text": "📚 Qo‘llanma\n1) Raqam sotib oling\n2) SMS kodni oling\n3) Kodni ishlating\n\nHar bo‘limda 🔙 Ortga va ❌ Bekor qilish bor.",
        "topup.text": "💳 Hisob to‘ldirish\nHozircha to‘lov integratsiyasi qo‘shilmagan (keyin ulaymiz).",
        "ref.text": "🔥 Referal\nHozircha soddalashtirilgan (keyin bonus, top va hisob-kitob qo‘shiladi).",
        "support.ask": "📩 Support\nXabaringizni yozing — adminlarga yuboriladi.",
        "support.sent": "✅ Xabaringiz yuborildi. Tez orada javob beramiz.",

        # Buy flow
        "service.telegram": "Telegram",
        "buy.choose_service": "Servisni tanlang:",
        "buy.choose_country": "Davlatni tanlang:",
        "buy.price": "Narx (API): {api}\nUstama: +{sum} so‘m, +{pct}%\nYakuniy: {final}\n\nSotib olasizmi?",
        "buy.balance_low": "Balansingiz yetarli emas.\n💰 Balans: {bal}\nKerak: {need}",
        "buy.order_created": "✅ Buyurtma yaratildi.\n📞 Raqam: {num}\n🆔 Order ID: {oid}\n\n📩 Kod olish tugmasini bosing.",
        "buy.sms_wait": "⏳ SMS hali kelmadi. 30 soniyadan so‘ng yana 'Kod olish' ni bosing.",
        "buy.sms": "📩 SMS kodi: {code}",
        "buy.cancelled": "❌ Buyurtma bekor qilindi.",
        "buy.state_cancelled": "Bekor qilindi.",

        # Balance
        "balance.text": "💰 Balans: {bal}",

        # Admin texts
        "admin.only": "Bu bo‘lim faqat adminlar uchun.",
        "admin.title": "👑 Admin panel",
        "admin.pricing.current": "Joriy ustama:\n+{sum} so‘m, +{pct}%",
        "admin.pricing.choose": "Qaysini o‘zgartirasiz?",
        "admin.pricing.set_sum": "Summa ustamasini kiriting (so‘m):",
        "admin.pricing.set_pct": "Foiz ustamasini kiriting (%):",
        "admin.saved": "✅ Saqlandi.",
        "admin.admins.list": "Adminlar:\n{items}",
        "admin.admins.choose": "Admin boshqaruvi:",
        "admin.admins.add": "➕ Admin qo‘shish",
        "admin.admins.remove": "➖ Admin o‘chirish",
        "admin.admins.ask_add": "Qo‘shiladigan admin Telegram ID sini kiriting:",
        "admin.admins.ask_remove": "O‘chiriladigan admin Telegram ID sini kiriting:",
        "admin.orders.title": "📦 Buyurtmalar",
        "admin.orders.none": "Hozircha buyurtma yo‘q.",
        "admin.orders.item": "🆔 #{id}\n👤 User: {uid}\n📞 {num}\n🌍 {cty}\n💰 API {api} | Final {final}\n📌 Status: {st}\n🕒 {dt}",
        "admin.orders.actions": "Amallar:",
        "admin.orders.next": "▶️ Keyingi",
        "admin.orders.prev": "◀️ Oldingi",
        "admin.orders.check": "🔄 SMS tekshirish",
        "admin.orders.cancel": "❌ Bekor qilish",
        "admin.stats.title": "📊 Statistika",
        "admin.stats.body": "Users: {users}\nOrders: {orders}\nSMS orders: {sms}\nCancelled: {cancel}\n\nTushum (SMS): {rev}\nFoyda (SMS): {profit}",
        "admin.media.off": "🖼 Rasm funksiyasi hozircha o‘chiq. Keyin admin paneldan yoqiladi.",
    },
    "ru": {
        "btn.buy": "📞 Купить номер",
        "btn.balance": "💰 Баланс",
        "btn.topup": "💳 Пополнить",
        "btn.referral": "🔥 Реферал",
        "btn.guide": "📚 Инструкция",
        "btn.support": "📩 Поддержка",
        "btn.developer": "👨‍💻 Разработчик",
        "btn.lang": "🌐 Язык",
        "btn.admin": "👑 Админ панель",
        "btn.back": "🔙 Назад",
        "btn.cancel": "❌ Отмена",

        "in.confirm": "✅ Подтвердить",
        "in.refresh": "🔄 Обновить",
        "in.get_code": "📩 Получить код",
        "in.cancel": "❌ Отмена",
        "in.back": "🔙 Назад",

        "adm.pricing": "💰 Наценка",
        "adm.admins": "👥 Админы",
        "adm.stats": "📊 Статистика",
        "adm.orders": "📦 Заказы",
        "adm.support": "📩 Поддержка (просмотр)",
        "adm.media": "🖼 Картинки (позже)",

        "home.welcome": "Добро пожаловать в Prime Sim Hub!",
        "home.menu": "Главное меню",
        "home.choose_lang": "Выберите язык:",
        "err.try_again": "Ошибка. Попробуйте ещё раз.",

        "developer.text": "👨‍💻 Разработчик\nСоздатель: @pyprdmin",
        "guide.text": "📚 Инструкция\n1) Купите номер\n2) Получите SMS\n3) Используйте код\n\nВезде есть 🔙 Назад и ❌ Отмена.",
        "topup.text": "💳 Пополнение\nПлатежи пока не подключены (позже).",
        "ref.text": "🔥 Реферал\nПока упрощённо (позже добавим бонусы и топ).",
        "support.ask": "📩 Поддержка\nНапишите сообщение — отправим админам.",
        "support.sent": "✅ Отправлено. Скоро ответим.",

        "service.telegram": "Telegram",
        "buy.choose_service": "Выберите сервис:",
        "buy.choose_country": "Выберите страну:",
        "buy.price": "Цена (API): {api}\nНаценка: +{sum} сум, +{pct}%\nИтого: {final}\n\nПокупаем?",
        "buy.balance_low": "Недостаточно средств.\n💰 Баланс: {bal}\nНужно: {need}",
        "buy.order_created": "✅ Заказ создан.\n📞 Номер: {num}\n🆔 ID: {oid}\n\nНажмите 'Получить код'.",
        "buy.sms_wait": "⏳ SMS ещё не пришло. Через 30 секунд нажмите 'Получить код' снова.",
        "buy.sms": "📩 Код: {code}",
        "buy.cancelled": "❌ Заказ отменён.",
        "buy.state_cancelled": "Отменено.",

        "balance.text": "💰 Баланс: {bal}",

        "admin.only": "Раздел только для админов.",
        "admin.title": "👑 Админ панель",
        "admin.pricing.current": "Текущая наценка:\n+{sum} сум, +{pct}%",
        "admin.pricing.choose": "Что изменить?",
        "admin.pricing.set_sum": "Введите наценку суммой (сум):",
        "admin.pricing.set_pct": "Введите наценку процентом (%):",
        "admin.saved": "✅ Сохранено.",
        "admin.admins.list": "Админы:\n{items}",
        "admin.admins.choose": "Управление админами:",
        "admin.admins.add": "➕ Добавить",
        "admin.admins.remove": "➖ Удалить",
        "admin.admins.ask_add": "Введите Telegram ID для добавления:",
        "admin.admins.ask_remove": "Введите Telegram ID для удаления:",
        "admin.orders.title": "📦 Заказы",
        "admin.orders.none": "Заказов нет.",
        "admin.orders.item": "🆔 #{id}\n👤 User: {uid}\n📞 {num}\n🌍 {cty}\n💰 API {api} | Final {final}\n📌 Status: {st}\n🕒 {dt}",
        "admin.orders.actions": "Действия:",
        "admin.orders.next": "▶️ Далее",
        "admin.orders.prev": "◀️ Назад",
        "admin.orders.check": "🔄 Проверить SMS",
        "admin.orders.cancel": "❌ Отменить",
        "admin.stats.title": "📊 Статистика",
        "admin.stats.body": "Users: {users}\nOrders: {orders}\nSMS orders: {sms}\nCancelled: {cancel}\n\nRevenue (SMS): {rev}\nProfit (SMS): {profit}",
        "admin.media.off": "🖼 Функция картинок выключена. Позже включим из админки.",
    },
    "en": {
        "btn.buy": "📞 Buy number",
        "btn.balance": "💰 My balance",
        "btn.topup": "💳 Top up",
        "btn.referral": "🔥 Earn money",
        "btn.guide": "📚 Guide",
        "btn.support": "📩 Support",
        "btn.developer": "👨‍💻 Developer",
        "btn.lang": "🌐 Language",
        "btn.admin": "👑 Admin panel",
        "btn.back": "🔙 Back",
        "btn.cancel": "❌ Cancel",

        "in.confirm": "✅ Confirm",
        "in.refresh": "🔄 Refresh",
        "in.get_code": "📩 Get code",
        "in.cancel": "❌ Cancel",
        "in.back": "🔙 Back",

        "adm.pricing": "💰 Markup",
        "adm.admins": "👥 Admins",
        "adm.stats": "📊 Stats",
        "adm.orders": "📦 Orders",
        "adm.support": "📩 Support (view)",
        "adm.media": "🖼 Images (later)",

        "home.welcome": "Welcome to Prime Sim Hub!",
        "home.menu": "Main menu",
        "home.choose_lang": "Choose a language:",
        "err.try_again": "Something went wrong. Please try again.",

        "developer.text": "👨‍💻 Developer\nBot creator: @pyprdmin",
        "guide.text": "📚 Guide\n1) Buy a number\n2) Get SMS\n3) Use the code\n\nEverywhere has 🔙 Back and ❌ Cancel.",
        "topup.text": "💳 Top up\nPayments are not connected yet (later).",
        "ref.text": "🔥 Referral\nSimplified for now (later bonuses and leaderboard).",
        "support.ask": "📩 Support\nWrite your message — we will send it to admins.",
        "support.sent": "✅ Sent. We will reply soon.",

        "service.telegram": "Telegram",
        "buy.choose_service": "Choose a service:",
        "buy.choose_country": "Choose a country:",
        "buy.price": "API price: {api}\nMarkup: +{sum} UZS, +{pct}%\nTotal: {final}\n\nProceed?",
        "buy.balance_low": "Not enough balance.\n💰 Balance: {bal}\nNeed: {need}",
        "buy.order_created": "✅ Order created.\n📞 Number: {num}\n🆔 Order ID: {oid}\n\nPress 'Get code'.",
        "buy.sms_wait": "⏳ No SMS yet. After 30 seconds press 'Get code' again.",
        "buy.sms": "📩 SMS code: {code}",
        "buy.cancelled": "❌ Order cancelled.",
        "buy.state_cancelled": "Cancelled.",

        "balance.text": "💰 Balance: {bal}",

        "admin.only": "Admins only.",
        "admin.title": "👑 Admin panel",
        "admin.pricing.current": "Current markup:\n+{sum} UZS, +{pct}%",
        "admin.pricing.choose": "What to change?",
        "admin.pricing.set_sum": "Enter markup sum (UZS):",
        "admin.pricing.set_pct": "Enter markup percent (%):",
        "admin.saved": "✅ Saved.",
        "admin.admins.list": "Admins:\n{items}",
        "admin.admins.choose": "Admins management:",
        "admin.admins.add": "➕ Add",
        "admin.admins.remove": "➖ Remove",
        "admin.admins.ask_add": "Enter Telegram user ID to add:",
        "admin.admins.ask_remove": "Enter Telegram user ID to remove:",
        "admin.orders.title": "📦 Orders",
        "admin.orders.none": "No orders yet.",
        "admin.orders.item": "🆔 #{id}\n👤 User: {uid}\n📞 {num}\n🌍 {cty}\n💰 API {api} | Final {final}\n📌 Status: {st}\n🕒 {dt}",
        "admin.orders.actions": "Actions:",
        "admin.orders.next": "▶️ Next",
        "admin.orders.prev": "◀️ Prev",
        "admin.orders.check": "🔄 Check SMS",
        "admin.orders.cancel": "❌ Cancel",
        "admin.stats.title": "📊 Stats",
        "admin.stats.body": "Users: {users}\nOrders: {orders}\nSMS orders: {sms}\nCancelled: {cancel}\n\nRevenue (SMS): {rev}\nProfit (SMS): {profit}",
        "admin.media.off": "🖼 Images feature is off for now. Later can be enabled from admin panel.",
    }
}

def get_lang(tg_id: int) -> str:
    row = db_one("SELECT lang FROM users WHERE tg_id=?", (tg_id,))
    return (row["lang"] if row else "uz") or "uz"

def tr(tg_id: int, key: str, **kwargs) -> str:
    lang = get_lang(tg_id)
    text = TEXT.get(lang, TEXT["uz"]).get(key, TEXT["uz"].get(key, key))
    try:
        return text.format(**kwargs)
    except Exception:
        return text

# =========================
# HELPERS
# =========================

def ensure_user(tg_id: int):
    if not db_one("SELECT tg_id FROM users WHERE tg_id=?", (tg_id,)):
        db_exec("INSERT INTO users(tg_id, lang, balance, created_at) VALUES(?, 'uz', 0, ?)",
                (tg_id, datetime.utcnow().isoformat()))

def is_admin(tg_id: int) -> bool:
    if tg_id in SUPER_ADMINS:
        return True
    row = db_one("SELECT is_active FROM admins WHERE tg_id=?", (tg_id,))
    return bool(row and row["is_active"] == 1)

def is_super_admin(tg_id: int) -> bool:
    if tg_id in SUPER_ADMINS:
        return True
    row = db_one("SELECT role, is_active FROM admins WHERE tg_id=?", (tg_id,))
    return bool(row and row["is_active"] == 1 and row["role"] == "super_admin")

def get_pricing() -> Tuple[int, int]:
    row = db_one("SELECT markup_sum, markup_percent FROM pricing WHERE id=1")
    return int(row["markup_sum"]), int(row["markup_percent"])

def set_pricing(markup_sum: Optional[int] = None, markup_percent: Optional[int] = None):
    cur_sum, cur_pct = get_pricing()
    if markup_sum is None:
        markup_sum = cur_sum
    if markup_percent is None:
        markup_percent = cur_pct
    db_exec("UPDATE pricing SET markup_sum=?, markup_percent=? WHERE id=1", (int(markup_sum), int(markup_percent)))

def apply_markup(api_price: int, markup_sum: int, markup_percent: int) -> int:
    api_price = int(api_price)
    markup_sum = int(markup_sum)
    markup_percent = int(markup_percent)
    total = api_price + markup_sum + (api_price * markup_percent // 100)
    return max(total, 0)

def add_balance(tg_id: int, amount: int):
    ensure_user(tg_id)
    row = db_one("SELECT balance FROM users WHERE tg_id=?", (tg_id,))
    bal = int(row["balance"])
    bal += int(amount)
    db_exec("UPDATE users SET balance=? WHERE tg_id=?", (bal, tg_id))

def get_balance(tg_id: int) -> int:
    ensure_user(tg_id)
    row = db_one("SELECT balance FROM users WHERE tg_id=?", (tg_id,))
    return int(row["balance"])

def get_active_order(tg_id: int) -> Optional[sqlite3.Row]:
    return db_one("SELECT * FROM orders WHERE user_tg_id=? AND status='waiting' ORDER BY id DESC LIMIT 1", (tg_id,))

# =========================
# API CLIENT
# =========================

class ProviderAPIError(Exception):
    pass

async def api_get(endpoint_key: str, params: Dict[str, Any] | None = None) -> Any:
    if params is None:
        params = {}
    path = API_ENDPOINTS.get(endpoint_key)
    if not path:
        raise ProviderAPIError(f"Unknown endpoint: {endpoint_key}")
    q = dict(params)
    q[API_PARAMS["key"]] = API_KEY
    url = API_BASE_URL.rstrip("/") + path
    async with aiohttp.ClientSession() as session:
        async with session.get(url, params=q, timeout=aiohttp.ClientTimeout(total=20)) as resp:
            txt = await resp.text()
            if resp.status >= 400:
                raise ProviderAPIError(f"HTTP {resp.status}: {txt[:200]}")
            try:
                return await resp.json()
            except Exception:
                return txt

def extract_countries(raw: Any) -> List[Dict[str, str]]:
    # expected list or {"data": [...]}
    if isinstance(raw, dict) and isinstance(raw.get("data"), list):
        arr = raw["data"]
    elif isinstance(raw, list):
        arr = raw
    else:
        arr = []
    out = []
    for c in arr:
        if not isinstance(c, dict):
            continue
        code = str(c.get("code") or c.get("id") or c.get("country") or "")
        name = str(c.get("name") or c.get("title") or code)
        if code:
            out.append({"code": code, "name": name})
    return out

def extract_price(raw: Any) -> int:
    # Try common keys
    if isinstance(raw, dict):
        for k in ["price", "cost", "amount"]:
            v = raw.get(k)
            if v is not None and str(v).isdigit():
                return int(v)
        if isinstance(raw.get("data"), dict):
            d = raw["data"]
            for k in ["price", "cost", "amount"]:
                v = d.get(k)
                if v is not None and str(v).isdigit():
                    return int(v)
    return 0

def extract_buy(raw: Any) -> Tuple[str, str]:
    # returns (order_id, number)
    if isinstance(raw, dict):
        oid = raw.get("id") or raw.get("order_id") or raw.get("activation") or ""
        num = raw.get("number") or raw.get("phone") or raw.get("phone_number") or ""
        return str(oid), str(num)
    if isinstance(raw, str):
        return "unknown", raw
    return "", ""

def extract_sms(raw: Any) -> Optional[str]:
    # returns code if found
    if isinstance(raw, dict):
        for k in ["code", "sms", "text"]:
            v = raw.get(k)
            if v:
                return str(v)
        if isinstance(raw.get("data"), dict):
            d = raw["data"]
            for k in ["code", "sms", "text"]:
                v = d.get(k)
                if v:
                    return str(v)
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None

# =========================
# KEYBOARDS
# =========================

def kb_main(tg_id: int) -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text=tr(tg_id, "btn.buy"))],
        [KeyboardButton(text=tr(tg_id, "btn.balance")), KeyboardButton(text=tr(tg_id, "btn.topup"))],
        [KeyboardButton(text=tr(tg_id, "btn.referral")), KeyboardButton(text=tr(tg_id, "btn.guide"))],
        [KeyboardButton(text=tr(tg_id, "btn.support")), KeyboardButton(text=tr(tg_id, "btn.developer"))],
        [KeyboardButton(text=tr(tg_id, "btn.lang"))],
    ]
    if is_admin(tg_id):
        buttons.append([KeyboardButton(text=tr(tg_id, "btn.admin"))])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def ikb_lang() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇺🇿 O‘zbek", callback_data="lang:uz")],
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en")],
    ])

def ikb_back_cancel(tg_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=tr(tg_id, "in.back"), callback_data="nav:back"),
            InlineKeyboardButton(text=tr(tg_id, "in.cancel"), callback_data="nav:cancel"),
        ]
    ])

def ikb_services(tg_id: int) -> InlineKeyboardMarkup:
    rows = []
    for s in SERVICES:
        rows.append([InlineKeyboardButton(text=tr(tg_id, s["title_key"]), callback_data=f"buy:svc:{s['code']}")])
    rows.append([InlineKeyboardButton(text=tr(tg_id, "in.cancel"), callback_data="nav:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def ikb_countries(tg_id: int, countries: List[Dict[str, str]]) -> InlineKeyboardMarkup:
    rows = []
    for c in countries[:60]:
        rows.append([InlineKeyboardButton(text=c["name"], callback_data=f"buy:cty:{c['code']}")])
    rows.append([
        InlineKeyboardButton(text=tr(tg_id, "in.back"), callback_data="nav:back"),
        InlineKeyboardButton(text=tr(tg_id, "in.cancel"), callback_data="nav:cancel"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def ikb_confirm_buy(tg_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(tg_id, "in.confirm"), callback_data="buy:confirm")],
        [
            InlineKeyboardButton(text=tr(tg_id, "in.back"), callback_data="nav:back"),
            InlineKeyboardButton(text=tr(tg_id, "in.cancel"), callback_data="nav:cancel"),
        ]
    ])

def ikb_wait_sms(tg_id: int) -> InlineKeyboardMarkup:
    # per your request: only "Kod olish" triggers check, and it checks after 30 seconds interval.
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(tg_id, "in.get_code"), callback_data="buy:get_code")],
        [InlineKeyboardButton(text=tr(tg_id, "in.cancel"), callback_data="nav:cancel")],
    ])

def kb_admin_menu(tg_id: int) -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text=tr(tg_id, "adm.pricing"))],
        [KeyboardButton(text=tr(tg_id, "adm.orders")), KeyboardButton(text=tr(tg_id, "adm.stats"))],
        [KeyboardButton(text=tr(tg_id, "adm.admins")), KeyboardButton(text=tr(tg_id, "adm.support"))],
        [KeyboardButton(text=tr(tg_id, "adm.media"))],
        [KeyboardButton(text=tr(tg_id, "btn.back"))],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def ikb_admin_pricing(tg_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="➕ Sum", callback_data="adm:price:sum"),
            InlineKeyboardButton(text="➕ %", callback_data="adm:price:pct"),
        ],
        [InlineKeyboardButton(text=tr(tg_id, "in.back"), callback_data="adm:back")],
    ])

def ikb_admin_admins(tg_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=tr(tg_id, "admin.admins.add"), callback_data="adm:admins:add"),
            InlineKeyboardButton(text=tr(tg_id, "admin.admins.remove"), callback_data="adm:admins:remove"),
        ],
        [InlineKeyboardButton(text=tr(tg_id, "in.back"), callback_data="adm:back")],
    ])

def ikb_admin_orders_nav(tg_id: int, has_prev: bool, has_next: bool) -> InlineKeyboardMarkup:
    row = []
    if has_prev:
        row.append(InlineKeyboardButton(text=tr(tg_id, "admin.orders.prev"), callback_data="adm:orders:prev"))
    if has_next:
        row.append(InlineKeyboardButton(text=tr(tg_id, "admin.orders.next"), callback_data="adm:orders:next"))
    rows = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text=tr(tg_id, "in.back"), callback_data="adm:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def ikb_admin_order_actions(tg_id: int, order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=tr(tg_id, "admin.orders.check"), callback_data=f"adm:order:check:{order_id}"),
            InlineKeyboardButton(text=tr(tg_id, "admin.orders.cancel"), callback_data=f"adm:order:cancel:{order_id}"),
        ],
        [InlineKeyboardButton(text=tr(tg_id, "in.back"), callback_data="adm:back")],
    ])

# =========================
# STATES (FSM)
# =========================

class BuyFlow(StatesGroup):
    choosing_service = State()
    choosing_country = State()
    confirming = State()
    waiting_sms = State()

class SupportFlow(StatesGroup):
    writing = State()

class AdminPricingFlow(StatesGroup):
    set_sum = State()
    set_pct = State()

class AdminsFlow(StatesGroup):
    add = State()
    remove = State()

class AdminOrdersFlow(StatesGroup):
    browsing = State()

# =========================
# BOT
# =========================

bot = Bot(BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# =========================
# HOME / LANGUAGE
# =========================

@dp.message(CommandStart())
async def cmd_start(m: Message, state: FSMContext):
    ensure_user(m.from_user.id)
    await state.clear()
    await m.answer(tr(m.from_user.id, "home.welcome"))
    await m.answer(tr(m.from_user.id, "home.menu"), reply_markup=kb_main(m.from_user.id))

@dp.message(F.text.in_([TEXT["uz"]["btn.lang"], TEXT["ru"]["btn.lang"], TEXT["en"]["btn.lang"]]))
async def choose_lang(m: Message):
    ensure_user(m.from_user.id)
    await m.answer(tr(m.from_user.id, "home.choose_lang"), reply_markup=ikb_lang())

@dp.callback_query(F.data.startswith("lang:"))
async def set_lang(c: CallbackQuery):
    ensure_user(c.from_user.id)
    lang = c.data.split(":")[1]
    if lang not in ("uz", "ru", "en"):
        await c.answer()
        return
    db_exec("UPDATE users SET lang=? WHERE tg_id=?", (lang, c.from_user.id))
    await c.message.answer(tr(c.from_user.id, "home.menu"), reply_markup=kb_main(c.from_user.id))
    await c.answer()

# =========================
# STATIC SECTIONS
# =========================

@dp.message(F.text.in_([TEXT["uz"]["btn.balance"], TEXT["ru"]["btn.balance"], TEXT["en"]["btn.balance"]]))
async def show_balance(m: Message):
    ensure_user(m.from_user.id)
    bal = get_balance(m.from_user.id)
    await m.answer(tr(m.from_user.id, "balance.text", bal=bal), reply_markup=kb_main(m.from_user.id))

@dp.message(F.text.in_([TEXT["uz"]["btn.topup"], TEXT["ru"]["btn.topup"], TEXT["en"]["btn.topup"]]))
async def show_topup(m: Message):
    ensure_user(m.from_user.id)
    await m.answer(tr(m.from_user.id, "topup.text"), reply_markup=kb_main(m.from_user.id))

@dp.message(F.text.in_([TEXT["uz"]["btn.guide"], TEXT["ru"]["btn.guide"], TEXT["en"]["btn.guide"]]))
async def show_guide(m: Message):
    ensure_user(m.from_user.id)
    await m.answer(tr(m.from_user.id, "guide.text"), reply_markup=kb_main(m.from_user.id))

@dp.message(F.text.in_([TEXT["uz"]["btn.referral"], TEXT["ru"]["btn.referral"], TEXT["en"]["btn.referral"]]))
async def show_ref(m: Message):
    ensure_user(m.from_user.id)
    await m.answer(tr(m.from_user.id, "ref.text"), reply_markup=kb_main(m.from_user.id))

@dp.message(F.text.in_([TEXT["uz"]["btn.developer"], TEXT["ru"]["btn.developer"], TEXT["en"]["btn.developer"]]))
async def show_dev(m: Message):
    ensure_user(m.from_user.id)
    await m.answer(tr(m.from_user.id, "developer.text"), disable_web_page_preview=True, reply_markup=kb_main(m.from_user.id))

# =========================
# SUPPORT
# =========================

@dp.message(F.text.in_([TEXT["uz"]["btn.support"], TEXT["ru"]["btn.support"], TEXT["en"]["btn.support"]]))
async def support_start(m: Message, state: FSMContext):
    ensure_user(m.from_user.id)
    await state.set_state(SupportFlow.writing)
    await m.answer(tr(m.from_user.id, "support.ask"))

@dp.message(SupportFlow.writing, F.text)
async def support_send(m: Message, state: FSMContext):
    ensure_user(m.from_user.id)
    msg = (m.text or "").strip()
    if not msg:
        await m.answer(tr(m.from_user.id, "err.try_again"))
        return
    db_exec("INSERT INTO support_tickets(user_tg_id, message, created_at) VALUES(?,?,?)",
            (m.from_user.id, msg, datetime.utcnow().isoformat()))
    # notify admins
    admins = db_all("SELECT tg_id FROM admins WHERE is_active=1")
    admin_ids = set(SUPER_ADMINS) | {int(a["tg_id"]) for a in admins}
    for aid in admin_ids:
        try:
            await bot.send_message(aid, f"📩 Support\nFrom: {m.from_user.id}\n\n{msg}")
        except Exception:
            pass
    await m.answer(tr(m.from_user.id, "support.sent"), reply_markup=kb_main(m.from_user.id))
    await state.clear()

# =========================
# BUY FLOW (BUTTON ONLY)
# =========================

@dp.message(F.text.in_([TEXT["uz"]["btn.buy"], TEXT["ru"]["btn.buy"], TEXT["en"]["btn.buy"]]))
async def buy_start(m: Message, state: FSMContext):
    ensure_user(m.from_user.id)
    await state.set_state(BuyFlow.choosing_service)
    await m.answer(tr(m.from_user.id, "buy.choose_service"), reply_markup=ikb_services(m.from_user.id))

@dp.callback_query(BuyFlow.choosing_service, F.data.startswith("buy:svc:"))
async def buy_choose_service(c: CallbackQuery, state: FSMContext):
    svc = c.data.split(":")[2]
    await state.update_data(service=svc)
    await state.set_state(BuyFlow.choosing_country)

    try:
        raw = await api_get("countries", {API_PARAMS["service"]: svc})
        countries = extract_countries(raw)
        if not countries:
            # fallback minimal
            countries = [{"code": "RU", "name": "Russia"}, {"code": "ID", "name": "Indonesia"}]
        await c.message.edit_text(tr(c.from_user.id, "buy.choose_country"), reply_markup=ikb_countries(c.from_user.id, countries))
    except Exception as e:
        await c.message.answer(tr(c.from_user.id, "err.try_again"))
    await c.answer()

@dp.callback_query(BuyFlow.choosing_country, F.data.startswith("buy:cty:"))
async def buy_choose_country(c: CallbackQuery, state: FSMContext):
    country = c.data.split(":")[2]
    data = await state.get_data()
    svc = data.get("service")
    await state.update_data(country=country)

    try:
        raw = await api_get("prices", {API_PARAMS["service"]: svc, API_PARAMS["country"]: country})
        api_price = extract_price(raw)
        msum, mpct = get_pricing()
        final_price = apply_markup(api_price, msum, mpct)
        await state.update_data(api_price=api_price, final_price=final_price)
        await state.set_state(BuyFlow.confirming)
        await c.message.edit_text(
            tr(c.from_user.id, "buy.price", api=api_price, sum=msum, pct=mpct, final=final_price),
            reply_markup=ikb_confirm_buy(c.from_user.id)
        )
    except Exception:
        await c.message.answer(tr(c.from_user.id, "err.try_again"))
    await c.answer()

@dp.callback_query(BuyFlow.confirming, F.data == "buy:confirm")
async def buy_confirm(c: CallbackQuery, state: FSMContext):
    ensure_user(c.from_user.id)
    data = await state.get_data()
    svc = data.get("service")
    cty = data.get("country")
    api_price = int(data.get("api_price") or 0)
    final_price = int(data.get("final_price") or 0)

    bal = get_balance(c.from_user.id)
    if bal < final_price:
        await c.message.answer(tr(c.from_user.id, "buy.balance_low", bal=bal, need=final_price))
        await c.answer()
        return

    try:
        raw = await api_get("buy", {API_PARAMS["service"]: svc, API_PARAMS["country"]: cty})
        provider_id, number = extract_buy(raw)
        if not provider_id or not number:
            await c.message.answer(tr(c.from_user.id, "err.try_again"))
            await c.answer()
            return

        # deduct balance
        add_balance(c.from_user.id, -final_price)

        # save order
        db_exec("""INSERT INTO orders(user_tg_id, service, country, provider_order_id, phone_number,
                   price_api, price_final, status, created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (c.from_user.id, svc, cty, provider_id, number, api_price, final_price, "waiting", datetime.utcnow().isoformat()))

        await state.update_data(provider_order_id=provider_id)
        await state.set_state(BuyFlow.waiting_sms)

        await c.message.edit_text(tr(c.from_user.id, "buy.order_created", num=number, oid=provider_id),
                                  reply_markup=ikb_wait_sms(c.from_user.id))
    except Exception:
        await c.message.answer(tr(c.from_user.id, "err.try_again"))
    await c.answer()

@dp.callback_query(BuyFlow.waiting_sms, F.data == "buy:get_code")
async def buy_get_code(c: CallbackQuery, state: FSMContext):
    # YOUR RULE: when pressed, wait 30s then check once.
    data = await state.get_data()
    provider_id = data.get("provider_order_id")

    await c.answer("⏳")

    await asyncio.sleep(SMS_CHECK_INTERVAL_SECONDS)

    try:
        raw = await api_get("sms", {API_PARAMS["order_id"]: provider_id})
        code = extract_sms(raw)
        if code:
            # update order in DB
            db_exec("UPDATE orders SET status='sms', sms_code=? WHERE provider_order_id=?",
                    (code, provider_id))
            await c.message.answer(tr(c.from_user.id, "buy.sms", code=code), reply_markup=kb_main(c.from_user.id))
            await state.clear()
        else:
            await c.message.answer(tr(c.from_user.id, "buy.sms_wait"), reply_markup=ikb_wait_sms(c.from_user.id))
    except Exception:
        await c.message.answer(tr(c.from_user.id, "err.try_again"))
    await c.answer()

# Universal cancel/back for inline buy flow
@dp.callback_query(F.data == "nav:cancel")
async def nav_cancel(c: CallbackQuery, state: FSMContext):
    # cancel active order if exists
    ord_row = get_active_order(c.from_user.id)
    if ord_row:
        provider_id = ord_row["provider_order_id"]
        try:
            await api_get("cancel", {API_PARAMS["order_id"]: provider_id})
        except Exception:
            pass
        db_exec("UPDATE orders SET status='cancelled' WHERE id=?", (ord_row["id"],))
    await state.clear()
    await c.message.answer(tr(c.from_user.id, "buy.state_cancelled"), reply_markup=kb_main(c.from_user.id))
    await c.answer()

@dp.callback_query(F.data == "nav:back")
async def nav_back(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer(tr(c.from_user.id, "home.menu"), reply_markup=kb_main(c.from_user.id))
    await c.answer()

# =========================
# ADMIN PANEL (BUTTON ONLY)
# =========================

@dp.message(F.text.in_([TEXT["uz"]["btn.admin"], TEXT["ru"]["btn.admin"], TEXT["en"]["btn.admin"]]))
async def admin_open(m: Message, state: FSMContext):
    ensure_user(m.from_user.id)
    if not is_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    await state.clear()
    await m.answer(tr(m.from_user.id, "admin.title"), reply_markup=kb_admin_menu(m.from_user.id))

@dp.message(F.text.in_([TEXT["uz"]["btn.back"], TEXT["ru"]["btn.back"], TEXT["en"]["btn.back"]]))
async def back_to_main(m: Message, state: FSMContext):
    # This "Back" is used inside admin menu too
    await state.clear()
    await m.answer(tr(m.from_user.id, "home.menu"), reply_markup=kb_main(m.from_user.id))

# ---- Admin: Pricing ----
@dp.message(F.text.in_([TEXT["uz"]["adm.pricing"], TEXT["ru"]["adm.pricing"], TEXT["en"]["adm.pricing"]]))
async def admin_pricing(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    msum, mpct = get_pricing()
    await m.answer(tr(m.from_user.id, "admin.pricing.current", sum=msum, pct=mpct),
                   reply_markup=ikb_admin_pricing(m.from_user.id))

@dp.callback_query(F.data == "adm:price:sum")
async def adm_price_sum(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        await c.message.answer(tr(c.from_user.id, "admin.only"))
        await c.answer()
        return
    await state.set_state(AdminPricingFlow.set_sum)
    await c.message.answer(tr(c.from_user.id, "admin.pricing.set_sum"))
    await c.answer()

@dp.message(AdminPricingFlow.set_sum, F.text)
async def adm_price_sum_save(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    val = (m.text or "").strip()
    if not val.lstrip("-").isdigit():
        await m.answer(tr(m.from_user.id, "err.try_again"))
        return
    set_pricing(markup_sum=int(val))
    await m.answer(tr(m.from_user.id, "admin.saved"), reply_markup=kb_admin_menu(m.from_user.id))
    await state.clear()

@dp.callback_query(F.data == "adm:price:pct")
async def adm_price_pct(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        await c.message.answer(tr(c.from_user.id, "admin.only"))
        await c.answer()
        return
    await state.set_state(AdminPricingFlow.set_pct)
    await c.message.answer(tr(c.from_user.id, "admin.pricing.set_pct"))
    await c.answer()

@dp.message(AdminPricingFlow.set_pct, F.text)
async def adm_price_pct_save(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    val = (m.text or "").strip()
    if not val.lstrip("-").isdigit():
        await m.answer(tr(m.from_user.id, "err.try_again"))
        return
    set_pricing(markup_percent=int(val))
    await m.answer(tr(m.from_user.id, "admin.saved"), reply_markup=kb_admin_menu(m.from_user.id))
    await state.clear()

@dp.callback_query(F.data == "adm:back")
async def adm_back_inline(c: CallbackQuery):
    await c.message.answer(tr(c.from_user.id, "admin.title"), reply_markup=kb_admin_menu(c.from_user.id))
    await c.answer()

# ---- Admin: Admins management ----
@dp.message(F.text.in_([TEXT["uz"]["adm.admins"], TEXT["ru"]["adm.admins"], TEXT["en"]["adm.admins"]]))
async def admin_admins(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    admins = db_all("SELECT tg_id, role FROM admins WHERE is_active=1 ORDER BY role DESC, tg_id ASC")
    items = "\n".join([f"- {a['tg_id']} ({a['role']})" for a in admins]) or "-"
    await m.answer(tr(m.from_user.id, "admin.admins.list", items=items), reply_markup=ikb_admin_admins(m.from_user.id))

@dp.callback_query(F.data == "adm:admins:add")
async def admin_add_admin_prompt(c: CallbackQuery, state: FSMContext):
    if not is_super_admin(c.from_user.id):
        await c.message.answer(tr(c.from_user.id, "admin.only"))
        await c.answer()
        return
    await state.set_state(AdminsFlow.add)
    await c.message.answer(tr(c.from_user.id, "admin.admins.ask_add"))
    await c.answer()

@dp.message(AdminsFlow.add, F.text)
async def admin_add_admin_save(m: Message, state: FSMContext):
    if not is_super_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    val = (m.text or "").strip()
    if not val.isdigit():
        await m.answer(tr(m.from_user.id, "err.try_again"))
        return
    db_exec("INSERT OR REPLACE INTO admins(tg_id, role, is_active) VALUES (?, 'admin', 1)", (int(val),))
    await m.answer(tr(m.from_user.id, "admin.saved"), reply_markup=kb_admin_menu(m.from_user.id))
    await state.clear()

@dp.callback_query(F.data == "adm:admins:remove")
async def admin_remove_admin_prompt(c: CallbackQuery, state: FSMContext):
    if not is_super_admin(c.from_user.id):
        await c.message.answer(tr(c.from_user.id, "admin.only"))
        await c.answer()
        return
    await state.set_state(AdminsFlow.remove)
    await c.message.answer(tr(c.from_user.id, "admin.admins.ask_remove"))
    await c.answer()

@dp.message(AdminsFlow.remove, F.text)
async def admin_remove_admin_save(m: Message, state: FSMContext):
    if not is_super_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    val = (m.text or "").strip()
    if not val.isdigit():
        await m.answer(tr(m.from_user.id, "err.try_again"))
        return
    db_exec("UPDATE admins SET is_active=0 WHERE tg_id=?", (int(val),))
    await m.answer(tr(m.from_user.id, "admin.saved"), reply_markup=kb_admin_menu(m.from_user.id))
    await state.clear()

# ---- Admin: Orders control ----
@dp.message(F.text.in_([TEXT["uz"]["adm.orders"], TEXT["ru"]["adm.orders"], TEXT["en"]["adm.orders"]]))
async def admin_orders(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    await state.set_state(AdminOrdersFlow.browsing)
    await state.update_data(order_offset=0)
    await show_orders_page(m.from_user.id, m, state)

async def show_orders_page(tg_id: int, target: Message | CallbackQuery, state: FSMContext):
    data = await state.get_data()
    offset = int(data.get("order_offset") or 0)
    orders = db_all("SELECT * FROM orders ORDER BY id DESC LIMIT 1 OFFSET ?", (offset,))
    total_row = db_one("SELECT COUNT(*) AS c FROM orders")
    total = int(total_row["c"]) if total_row else 0

    if not orders:
        # no orders on this page
        if isinstance(target, Message):
            await target.answer(tr(tg_id, "admin.orders.none"), reply_markup=kb_admin_menu(tg_id))
        else:
            await target.message.answer(tr(tg_id, "admin.orders.none"), reply_markup=kb_admin_menu(tg_id))
        return

    o = orders[0]
    dt = o["created_at"] or ""
    text = tr(
        tg_id, "admin.orders.item",
        id=o["id"], uid=o["user_tg_id"], num=o["phone_number"], cty=o["country"],
        api=o["price_api"], final=o["price_final"], st=o["status"], dt=dt
    )

    has_prev = offset + 1 < total
    has_next = offset > 0

    # Note: offset means "how many records skipped from top"
    # prev -> offset+1, next -> offset-1
    nav_kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            *( [InlineKeyboardButton(text=tr(tg_id, "admin.orders.prev"), callback_data="adm:orders:prev")] if has_prev else [] ),
            *( [InlineKeyboardButton(text=tr(tg_id, "admin.orders.next"), callback_data="adm:orders:next")] if has_next else [] ),
        ],
        [InlineKeyboardButton(text=tr(tg_id, "admin.orders.check"), callback_data=f"adm:order:check:{o['id']}")],
        [InlineKeyboardButton(text=tr(tg_id, "admin.orders.cancel"), callback_data=f"adm:order:cancel:{o['id']}")],
        [InlineKeyboardButton(text=tr(tg_id, "in.back"), callback_data="adm:back")],
    ])

    if isinstance(target, Message):
        await target.answer(text, reply_markup=nav_kb)
    else:
        await target.message.answer(text, reply_markup=nav_kb)

@dp.callback_query(AdminOrdersFlow.browsing, F.data == "adm:orders:prev")
async def admin_orders_prev(c: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    offset = int(data.get("order_offset") or 0)
    offset += 1
    await state.update_data(order_offset=offset)
    await show_orders_page(c.from_user.id, c, state)
    await c.answer()

@dp.callback_query(AdminOrdersFlow.browsing, F.data == "adm:orders:next")
async def admin_orders_next(c: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    offset = int(data.get("order_offset") or 0)
    offset = max(0, offset - 1)
    await state.update_data(order_offset=offset)
    await show_orders_page(c.from_user.id, c, state)
    await c.answer()

@dp.callback_query(F.data.startswith("adm:order:cancel:"))
async def admin_order_cancel(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.message.answer(tr(c.from_user.id, "admin.only"))
        await c.answer()
        return
    oid = int(c.data.split(":")[3])
    row = db_one("SELECT * FROM orders WHERE id=?", (oid,))
    if not row:
        await c.answer()
        return
    provider_id = row["provider_order_id"]
    try:
        await api_get("cancel", {API_PARAMS["order_id"]: provider_id})
    except Exception:
        pass
    db_exec("UPDATE orders SET status='cancelled' WHERE id=?", (oid,))
    await c.message.answer(tr(c.from_user.id, "admin.saved"), reply_markup=kb_admin_menu(c.from_user.id))
    await c.answer()

@dp.callback_query(F.data.startswith("adm:order:check:"))
async def admin_order_check(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.message.answer(tr(c.from_user.id, "admin.only"))
        await c.answer()
        return
    oid = int(c.data.split(":")[3])
    row = db_one("SELECT * FROM orders WHERE id=?", (oid,))
    if not row:
        await c.answer()
        return
    provider_id = row["provider_order_id"]

    await c.answer("⏳")
    try:
        raw = await api_get("sms", {API_PARAMS["order_id"]: provider_id})
        code = extract_sms(raw)
        if code:
            db_exec("UPDATE orders SET status='sms', sms_code=? WHERE id=?", (code, oid))
            await c.message.answer(tr(c.from_user.id, "buy.sms", code=code), reply_markup=kb_admin_menu(c.from_user.id))
        else:
            await c.message.answer(tr(c.from_user.id, "buy.sms_wait"), reply_markup=kb_admin_menu(c.from_user.id))
    except Exception:
        await c.message.answer(tr(c.from_user.id, "err.try_again"))
    await c.answer()

# ---- Admin: Stats (profit) ----
@dp.message(F.text.in_([TEXT["uz"]["adm.stats"], TEXT["ru"]["adm.stats"], TEXT["en"]["adm.stats"]]))
async def admin_stats(m: Message):
    if not is_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    users = int(db_one("SELECT COUNT(*) AS c FROM users")["c"])
    orders = int(db_one("SELECT COUNT(*) AS c FROM orders")["c"])
    sms = int(db_one("SELECT COUNT(*) AS c FROM orders WHERE status='sms'")["c"])
    cancel = int(db_one("SELECT COUNT(*) AS c FROM orders WHERE status='cancelled'")["c"])
    rev = db_one("SELECT COALESCE(SUM(price_final),0) AS s FROM orders WHERE status='sms'")["s"]
    prof = db_one("SELECT COALESCE(SUM(price_final - price_api),0) AS s FROM orders WHERE status='sms'")["s"]

    await m.answer(tr(m.from_user.id, "admin.stats.body",
                      users=users, orders=orders, sms=sms, cancel=cancel,
                      rev=int(rev), profit=int(prof)),
                   reply_markup=kb_admin_menu(m.from_user.id))

# ---- Admin: Support view (simple) ----
@dp.message(F.text.in_([TEXT["uz"]["adm.support"], TEXT["ru"]["adm.support"], TEXT["en"]["adm.support"]]))
async def admin_support_view(m: Message):
    if not is_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    rows = db_all("SELECT * FROM support_tickets ORDER BY id DESC LIMIT 10")
    if not rows:
        await m.answer("No tickets.", reply_markup=kb_admin_menu(m.from_user.id))
        return
    text = "📩 Support tickets (last 10):\n\n" + "\n\n".join(
        [f"#{r['id']} from {r['user_tg_id']}\n{r['message']}\n{r['created_at']}" for r in rows]
    )
    await m.answer(text[:3500], reply_markup=kb_admin_menu(m.from_user.id))

# ---- Admin: Media placeholder ----
@dp.message(F.text.in_([TEXT["uz"]["adm.media"], TEXT["ru"]["adm.media"], TEXT["en"]["adm.media"]]))
async def admin_media(m: Message):
    if not is_admin(m.from_user.id):
        await m.answer(tr(m.from_user.id, "admin.only"))
        return
    await m.answer(tr(m.from_user.id, "admin.media.off"), reply_markup=kb_admin_menu(m.from_user.id))

# =========================
# RUN
# =========================

async def main():
    logging.basicConfig(level=logging.INFO)
    if "PUT_YOUR_BOT_TOKEN" in BOT_TOKEN:
        raise SystemExit("EDIT BOT_TOKEN in the code.")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
