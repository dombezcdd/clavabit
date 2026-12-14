"""Короткие командные игры с кнопками. Одно поле на чат, без ставок."""
import random
import secrets
import time
from dataclasses import dataclass, field

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K

from config import ALLOWED, HTML
from core.utils import disp, esc, touch
from services.battlepass import daily

ODD = (
    ("яблоко груша слива огурец", "В кулинарии огурец относят к овощам."),
    ("март июль май пятница", "Пятница является днём недели."),
    ("кит дельфин тюлень акула", "Акула относится к рыбам, остальные к млекопитающим."),
    ("гитара скрипка арфа флейта", "Только флейта относится к духовым."),
    ("Марс Земля Венера Луна", "Луна является спутником."),
    ("квадрат ромб трапеция треугольник", "У треугольника три стороны."),
    ("метр сантиметр километр литр", "Литрами измеряют объём."),
    ("Москва Париж Токио Сибирь", "Сибирь является регионом."),
    ("серебро медь золото стекло", "Стекло не относится к металлам."),
    ("сосна ель пихта берёза", "Берёза относится к лиственным деревьям."),
    ("красный зелёный синий круг", "Круг является фигурой."),
    ("вторник четверг суббота август", "Август является месяцем."),
)
WORDS = {"лишнее": "odd", "найди лишнее": "odd", "эстафета": "relay", "счёт по кругу": "relay"}
ROUNDS = 5
TTL = 120
GAMES = {}


@dataclass
class Round:
    kind: str
    owner: int
    expires: float
    token: str = field(default_factory=lambda:secrets.token_hex(4))
    step: int = 0
    last: int = 0
    last_at: float = 0
    message: int = 0
    names: dict = field(default_factory=dict)
    wrong: dict = field(default_factory=dict)
    deck: list = field(default_factory=lambda:random.sample(ODD,ROUNDS))
    busy: bool = False
    note: str = ""
    answer: str = ""
    prompt: str = ""
    hint: str = ""
    options: list = field(default_factory=list)

    def advance(self):
        if self.kind == "odd":
            line,self.hint = self.deck[self.step]
            self.options = line.split()
            self.answer = self.options[-1]
            self.prompt = "Какое слово лишнее?"
        else:
            a,b = random.randint(3,19),random.randint(2,9)
            op, result = random.choice([("+",a+b),("×",a*b),("−",a-b)])
            self.prompt = f"{a} {op} {b} = ?"
            self.answer = str(result)
            self.hint = ""
            self.options = [self.answer] + [str(result+i) for i in random.sample([-4,-3,-2,-1,1,2,3,4],3)]
        random.shuffle(self.options)
        self.wrong.clear()

    def screen(self):
        title = "Найди лишнее" if self.kind=="odd" else "Эстафета"
        head = f"🎮 <b>{title}</b> · {self.step+1}/{ROUNDS}\n\n"
        prefix = f"team:{self.token}:{self.step}:"
        keys = [B(v,callback_data=prefix+str(i)) for i,v in enumerate(self.options)]
        return (head + self.note + f"<b>{self.prompt}</b>\n\nПосле верного ответа передай ход другому. "
                "Если никто не ответит за 10 секунд, можешь продолжить сам.\nНа игру 2 минуты.",
                K([keys[:2],keys[2:],[B("Завершить",callback_data=prefix+"end")]]))


async def start(update, context, low):
    chat = update.effective_chat.id
    if chat not in ALLOWED or low not in WORDS:
        return False
    clock = time.monotonic()
    active = GAMES.get(chat)
    if active and active.expires>clock:
        await update.effective_message.reply_text("Раунд уже идёт. Ответь кнопкой под заданием.")
        return True
    game = Round(WORDS[low],update.effective_user.id,clock+TTL)
    game.advance()
    GAMES[chat] = game
    text,kb = game.screen()
    try:
        posted = await update.effective_message.reply_text(text,parse_mode=HTML,reply_markup=kb)
        game.message = posted.message_id
    except Exception:
        if GAMES.get(chat) is game:
            GAMES.pop(chat,None)
        raise
    return True


async def button(update, context):
    q = update.callback_query
    chat = q.message.chat_id if q.message else None
    game = GAMES.get(chat)
    parts = (q.data or "").split(":")
    if (chat not in ALLOWED or not game or len(parts)!=4 or q.message.message_id!=game.message
            or parts[1:3]!=[game.token,str(game.step)] or game.busy):
        return await q.answer("Этот ход уже завершён.")
    uid = q.from_user.id
    expired = time.monotonic() >= game.expires
    if parts[3]=="end" or expired:
        if not expired and game.owner!=uid:
            return await q.answer("Завершить игру может тот, кто её начал.")
        GAMES.pop(chat,None)
        await q.answer()
        return await q.edit_message_text(("Время вышло." if expired else "Игра завершена.")+
                                         f" Верных ответов · {game.step}/{ROUNDS}")
    if parts[3] not in ("0","1","2","3"):
        return await q.answer()
    if uid==game.last and time.monotonic()-game.last_at<10:
        return await q.answer("Дай другим 10 секунд на ответ.")
    if time.monotonic() < game.wrong.get(uid,0):
        return await q.answer("Попробуй ещё раз через несколько секунд.")
    if game.options[int(parts[3])] != game.answer:
        game.wrong[uid] = time.monotonic()+5
        return await q.answer("Пока мимо. Попробуй через 5 секунд.")
    game.busy = True
    try:
        touch(q.from_user)
        points = daily(uid,"team")
        game.last, game.last_at = uid, time.monotonic()
        name = esc(disp(q.from_user)[:32])
        game.names[uid] = name
        game.note = f"✓ {name} · {game.answer}. {game.hint}\n\n"
        game.step += 1
        await q.answer("Верно! +20 очков пасса" if points else "Верно!")
        if game.step==ROUNDS:
            GAMES.pop(chat,None)
            return await q.edit_message_text("🏁 <b>Все пять заданий решены!</b>\n\n"+game.note+
                                             "Участники · "+", ".join(game.names.values()),parse_mode=HTML)
        game.advance()
        text,kb = game.screen()
        await q.edit_message_text(text,parse_mode=HTML,reply_markup=kb)
    except Exception:
        if GAMES.get(chat) is game:
            GAMES.pop(chat,None)
        raise
    finally:
        game.busy = False
