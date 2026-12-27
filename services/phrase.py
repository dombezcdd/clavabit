"""One round of Продолжи фразу. Only the prompt rotation is persisted."""
import json
import random
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from database.state import state_get, state_set
from services.party import Party, normal
from services.prompt_rotation import draw


WRITE_SECONDS = 90
VOTE_SECONDS = 60
MAX_ENTRIES = 10
MAX_CHARS = 100
STARTS = (
    "Шёл по улице и вдруг…",
    "Друг сказал «доверься мне» и достал…",
    "В три часа ночи сосед пришёл одолжить…",
    "Я понял, что сел не в то такси, когда…",
    "Вместо «приятного аппетита» я зачем-то сказал…",
    "В семейный чат я случайно отправил…",
    "Мама попросила купить хлеб, а я вернулся с…",
    "Я думал, микрофон выключен, и на весь созвон…",
    "Весь класс молчал, пока с последней парты не раздалось…",
    "Курьер посмотрел на меня и тихо спросил…",
    "В кармане зимней куртки я нашёл…",
    "Если меня на час сделают админом, я…",
    "В лифте повесили объявление с просьбой больше не…",
    "Кот впервые заговорил и сразу потребовал…",
    "На собеседовании меня попросили показать…",
    "Когда я открыл камеру, за моей спиной…",
    "Бабушка научилась отправлять голосовые. Первое начиналось со слов…",
    "На кассе мне предложили вместо сдачи…",
    "Папа сказал, что починит всё за пять минут. Через час мы…",
    "Кто-то подписал мой контейнер в холодильнике словами…",
    "На первом свидании всё шло хорошо, пока…",
    "Когда учитель попросил открыть последнюю вкладку, я…",
    "Всё, что я помню с выпускного, это…",
    "Автобус остановился посреди дороги, и водитель объявил…",
    "В аэропорту меня встретили с табличкой…",
    "Я решил начать новую жизнь с понедельника, но в воскресенье…",
    "Соседи наконец перестали сверлить. Теперь они…",
    "Никто не заметил бы, что я проспал, если бы…",
    "Я случайно включил демонстрацию экрана в тот момент, когда…",
    "Мой будильник сработал прямо во время…",
    "Из всех людей на планете в очереди за мной оказался…",
    "Самая странная вещь, которую я когда-либо искал в интернете, это…",
    "Вместо пароля от вайфая на стене кафе было написано…",
    "Мне пришла посылка из будущего. Внутри лежала записка…",
    "На двери кабинета директора появилась надпись…",
    "В пустом вагоне метро кто-то шёпотом сказал…",
    "Кто-то позвонил в домофон и спросил, не живёт ли здесь…",
    "Я разрешил другу выбрать мне ник на сутки. Теперь я…",
    "Все спорили, кто последний съел торт, пока в комнату не вошёл…",
    "Через десять лет мы всё ещё будем спорить в этом чате о том, кто…",
)


def next_opening(chat):
    key = f"phrase:starts:v1:{chat}"
    try:
        prior = json.loads(state_get(key) or "{}")
    except (ValueError, TypeError):
        prior = {}
    phrase, cursor = draw(STARTS, prior)
    state_set(key, json.dumps(cursor, separators=(",", ":")))
    return phrase


def clean(text):
    text = " ".join(unicodedata.normalize("NFKC", text).split())
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))
    return text.strip()


def has_address(text):
    return re.search(r"@|(?:https?|tg):|www\.|[\w-]+\.(?:[a-z]{2,}|рф)\b|(?:\+?\d[ ()\-]*){10}", text, re.I)


def vote_word(n):
    if 11 <= n % 100 <= 14:
        return "голосов"
    return {1: "голос", 2: "голоса", 3: "голоса", 4: "голоса"}.get(n % 10, "голосов")


def entry_key(text):
    return "".join(c for c in normal(text) if c.isalnum())


@dataclass
class Phrase(Party):
    answers: dict = field(default_factory=dict)
    room_link: str | None = None

    def __post_init__(self):
        self.stage("write", WRITE_SECONDS)

    def submit(self, uid, nick, text):
        if self.phase != "write":
            raise ValueError("Приём вариантов уже закончился.")
        value = clean(text)
        key = entry_key(value)
        if not key or len(value) > MAX_CHARS:
            raise ValueError(f"Напиши продолжение словами, до {MAX_CHARS} символов.")
        if has_address(value):
            raise ValueError("Убери ссылки, телефоны и упоминания из продолжения.")
        if any(other != uid and key == entry_key(v) for other, v in self.answers.items()):
            raise ValueError("Так уже написали. Придумай другой вариант.")
        previous = uid in self.answers
        if not previous and len(self.answers) >= MAX_ENTRIES:
            raise ValueError("Все места заняты.")
        self.names[uid] = "Участник" if has_address(nick) else clean(nick)[:22] or "Участник"
        self.answers[uid] = value
        self.dirty = True
        if len(self.answers) == MAX_ENTRIES:
            self.open_vote()
        return previous

    def open_vote(self):
        if self.phase != "write" or len(self.answers) < 2:
            return False
        self.candidates = list(self.answers)
        random.shuffle(self.candidates)
        self.stage("choose", VOTE_SECONDS)
        return True

    def pick(self, voter, number):
        if self.phase != "choose" or not 1 <= number <= len(self.candidates):
            return "Этот вариант сейчас недоступен."
        target = self.candidates[number-1]
        if target == voter:
            return "Выбери чужое продолжение. За своё голосовать нельзя."
        if self.votes.get(voter) == target:
            return f"Твой голос уже у варианта №{number}."
        changed = voter in self.votes
        self.votes[voter] = target
        self.dirty = True
        return ("Голос изменён" if changed else "Голос принят") + f" · №{number}"

    def expire(self):
        if self.phase == "write":
            if not self.open_vote():
                self.finish("Для голосования нужны хотя бы два автора. В этот раз вариантов не хватило.")
        elif self.phase == "choose":
            if not self.votes:
                self.finish("Никто не проголосовал. Раунд завершён без победителя.")
                return
            score = Counter(self.votes.values())
            best = max(score.values())
            leaders = [uid for uid in self.candidates if score[uid] == best]
            if len(leaders) > 1:
                parts = [f"🤝 Ничья · по {best} {vote_word(best)}", self.story]
                parts += [f"{self.names[u]} · {self.answers[u]}" for u in leaders]
                self.finish("\n\n".join(parts))
                return
            winner = leaders[0]
            self.finish(f"🏆 {self.names[winner]} · {best} {vote_word(best)} из {len(self.votes)}\n\n"
                        f"{self.story}\n{self.answers[winner]}", [winner])
