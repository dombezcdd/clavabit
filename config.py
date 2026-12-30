# -*- coding: utf-8 -*-
"""Project configuration. Keep secrets in environment variables, not in Git."""
import os
from datetime import timedelta, timezone
from telegram import LinkPreviewOptions
from telegram.constants import ParseMode

# ============================ НАСТРОЙКИ ============================
BASE = os.path.dirname(os.path.abspath(__file__))

TOKEN = ""                    # вставь токен от @BotFather ИЛИ положи его в файл token.txt рядом с bot.py
CHAT_ID = int(os.environ.get("CHAT_ID") or -1002299660550)          # основной чат (можно задать в переменных хоста)
TEST_CHAT_ID = int(os.environ.get("TEST_CHAT_ID") or -1004318004202)                # id тестовой группы (0 = нет). Там бот тоже отвечает на команды
OWNER_USERNAME = "bloya"        # владелец (без @)
OWNER_ID = (os.environ.get("OWNER_ID") or "").strip()   # числовой id владельца (надёжнее имени), можно задать в переменных хостинга
CHANNEL = "@clubClaveka"
CHAT_TAG = "@clavekchat"

TZ_HOURS = 3                    # Москва (МСК, UTC+3)
MIN_MSGS = 50                   # норма сообщений за день для награды
MIN_LETTERS = 4                 # минимум букв в сообщении
SPAM_SEC = 3                    # пауза между засчитанными сообщениями
MIN_REACTIONS = 3               # минимум реакций для «лучшего сообщения дня»
QUESTION_TIME = (10, 0)         # вопрос дня
QUIZ_TIME = (18, 0)             # викторина
SUMMARY_TIME = (23, 55)         # итоги дня
QUIZ_MINUTES = 60
PROMO_MIN_MIN, PROMO_MAX_MIN = 180, 240   # реклама/напоминания: одно сообщение раз в 3-4 часа (случайно)
QUIET_HOURS = (1, 8)            # ночью (с 1 до 8) реклама и напоминания молчат
QUEST_XP = 40
QUEST_ALL_BONUS_XP = 100
QUIZ_XP = 10
BANNER = "banner.jpg"           # необязательная картинка для итогов
RP_DIR = "rp"                   # необязательные картинки/гифки: rp/обнять.jpg, rp/ударить.gif ...
DB_FILE = "activity.db"
# ===================================================================

# True = в тестовом чате тоже считаются сообщения, опыт, квесты (для проверки). В основной чат
# это не влияет, но данные общие: когда проверишь, поставь False.
TEST_CHAT_COUNTS = True

ALLOWED = {CHAT_ID} | ({TEST_CHAT_ID} if TEST_CHAT_ID else set())
TZ = timezone(timedelta(hours=TZ_HOURS))
FMT = "%Y-%m-%d"
NOPREV = LinkPreviewOptions(is_disabled=True)
HTML = ParseMode.HTML

# ---- экономика (меняй числа здесь) ----
MSG_COINS_EVERY = 60       # 1 монета за каждые N сообщений
SHOP_PRICE_MULT = 5        # множитель цен в магазине подарков (цена из «добавить товар» умножается)
JOB_PAY_MULT = 0.4         # множитель зарплаты на работах (меньше = монет меньше)

# ---- Mini App (игры в Telegram) ----
WALLET_URL = os.getenv("WALLET_URL", "https://dombezcdd.github.io/clavabit/wallet.html")   # кошелёк-мини-апп (GitHub Pages)
DRAW_URL = os.getenv("DRAW_URL", "https://dombezcdd.github.io/clavabit/draw.html")   # страница «Рисовалки» (GitHub Pages)
MINI_APP = "work"          # короткое имя приложения из BotFather (/newapp). Пусто = мини-приложение выключено
MINI_SESSION_MIN = 15      # секунд: результат, пришедший быстрее, не засчитывается
# множитель зарплаты за результат мини-игры (очки 0..100): (от скольки очков, множитель)
MINI_MULT = ((80, 1.2), (50, 1.1), (20, 1.0), (0, 0.7))

# ---- Монополия в чате ----
MONO_MAX_PLAYERS = 6       # игроков в партии (люди и боты)
MONO_MAX_ROUNDS = 25       # кругов до подсчёта богатства
MONO_TURN_TIMEOUT = 120    # секунд на ход, потом бот сам бросит кубики
MONO_IDLE_END = 1200       # секунд без действий людей: игра закрывается

EXCHANGE_URL = os.getenv("EXCHANGE_URL", "https://dombezcdd.github.io/clavabit/exchange.html")
WORLD_URL = os.getenv("WORLD_URL", "https://dombezcdd.github.io/clavabit/world.html")
BOT_VERSION = 236
