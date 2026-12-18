"""Small offline intent matcher. No external API or raw conversation logs."""
import random
import re
import time
from collections import OrderedDict, deque
from datetime import datetime
from difflib import get_close_matches

from config import TZ
from database.db import db
from services.slavchan_model import predict, RESPONSES

CALL = re.compile(r"^(?:славчан|slavchan|ckfdxfy)(?=$|[\s,.:;!?()–—-])[\s,.:;!?–—-]*", re.I)
HISTORY = OrderedDict()
GAMES = ("мафия", "крокодил", "бункер", "правда или действие", "шахматы", "роблокс", "майнкрафт", "дота", "кс", "фортнайт")
HELP = ("я Славчан, местный чат-бот) отвечай на мои сообщения или зови по имени.\n\n"
        "«зови меня Лис» и «моя любимая игра бункер» сохранят ник и игру. "
        "«память» покажет записи, «забудь» удалит их.\n\n"
        "«предложить ну это база» отправит фразу на проверку. без личных данных.")
ADMIN = ("славчан запомни как оно = потихоньку)\nславчан предложения\n"
         "славчан одобри 1\nславчан отклони 1\nславчан фразы\nславчан удали 1")
BLOCK = re.compile(r"казино|ставк|слот|рулетк|азарт|фишк|покер|букмекер|славбакс|беттинг|"
                   r"питон|пайтон|python|скрипт|программир|javascript|луау|напиши код|код для|"
                   r"парол|токен|телефон|адрес|паспорт|18\+|порн|https?[:/]|@|t\.me|\d{6}", re.I)
_ready = False


def setup():
    global _ready
    if _ready:
        return
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS sc214_people(
            room INTEGER, topic INTEGER, uid INTEGER, nick TEXT, game TEXT, score INTEGER,
            PRIMARY KEY(room,topic,uid))""")
        db.execute("""CREATE TABLE IF NOT EXISTS sc214_lines(
            id INTEGER PRIMARY KEY AUTOINCREMENT, trigger_text TEXT, phrase TEXT,
            UNIQUE(trigger_text,phrase))""")
    _ready = True


def norm(text):
    return " ".join(re.findall("[а-яa-z0-9]+", text.casefold().replace("ё","е")))


def safe(text):
    return bool(re.fullmatch(r"[а-яёА-ЯЁ ,!?()]{2,64}", text) and norm(text) and not BLOCK.search(text))


def learning(raw, q, owner, private):
    cmd = q.split(" ")[0]
    if cmd == "предложить":
        line = raw.partition(" ")[2].strip().lower()
        if not safe(line) or len(line.split()) > 6:
            return "предложи до шести слов на русском без имён, ссылок и личных данных"
        if db.execute("SELECT COUNT(*) FROM sc214_lines WHERE trigger_text='?'").fetchone()[0] >= 40:
            return "очередь предложений пока заполнена"
        with db:
            db.execute("INSERT OR IGNORE INTO sc214_lines VALUES(NULL,'?',?)", (line,))
        return "фраза на проверке. после одобрения смогу повторять её в других чатах"
    if cmd not in {"запомни","предложения","одобри","отклони","удали","фразы","обучение"}:
        return None
    if not owner:
        return "обучает меня только @bloya. свою фразу можно дать через «славчан предложить»"
    if cmd in {"фразы","предложения","обучение","одобри","отклони","удали"} and not private:
        return "управление фразами в личке бота. напиши «славчан обучение»"
    if cmd == "обучение":
        return ADMIN
    if cmd == "запомни":
        left, _, right = raw.partition(" ")[2].partition("=")
        left, right = left.strip(), right.strip().lower()
        if not safe(left) or not safe(right):
            return "пример без личных данных и ссылок\nславчан запомни как оно = да норм)"
        with db:
            db.execute("INSERT OR IGNORE INTO sc214_lines VALUES(NULL,?,?)", (norm(left),right))
        return "запомнил) список и удаление доступны в личке"
    num = int(q.split()[-1]) if re.fullmatch(r"\w+ [0-9]{1,12}", q) else 0
    if cmd in {"фразы","предложения"}:
        op = "=" if cmd == "предложения" else "!="
        rows = db.execute(f"SELECT * FROM sc214_lines WHERE trigger_text {op} '?' AND id>? ORDER BY id LIMIT 6", (num,)).fetchall()
        if not rows:
            return "тут пока пусто"
        result = "\n".join(f"{i}. {k if k not in ('?', '*') else 'реакция'} / {v}" for i,k,v in rows[:5])
        return result + (f"\nдальше «славчан {cmd} {rows[4][0]}»" if len(rows)>5 else "")
    if not num:
        return ADMIN
    with db:
        if cmd == "одобри":
            cur = db.execute("UPDATE OR IGNORE sc214_lines SET trigger_text='*' WHERE id=? AND trigger_text='?'", (num,))
            if not cur.rowcount:
                return "такого предложения нет или фраза уже одобрена"
        else:
            op = "=" if cmd == "отклони" else "!="
            cur = db.execute(f"DELETE FROM sc214_lines WHERE id=? AND trigger_text {op} '?'", (num,))
            if not cur.rowcount:
                return "не нашёл такую запись"
    return "готово)"


def mood():
    return ("сонный", "бодрый", "спокойный", "на приколе")[datetime.now(TZ).hour // 6]


def attitude(score):
    return "обижен" if score < 0 else "друг" if score >= 4 else "знакомый" if score else "нейтрально"


FACTS = {
    "лесен": "лесенка это когда дробишь фразу на кучу сообщений. лучше отправь одним, иначе бот может удалить",
    "спам": "одинаковые сообщения подряд и флуд запрещены. за накрутку активности могут снять монеты",
    "реклам": "сначала согласуй с админами. без разрешения рекламировать нельзя",
    "оскорб": "на личности и родственников не переходим. если начался конфликт, лучше позвать админа",
    "правил": "без спама, оскорблений и чужих личных данных. весь список по команде «правила»",
    "крокодил": "пиши «крокодил». открой слово кнопкой и объясни без однокоренных слов. у чата две минуты)",
    "бункер": "пиши «бункер» и собирай от 3 до 8 человек. каждый раунд открывай черту и объясняй, чем полезен",
    "профил": "пиши «профиль». если хочешь посмотреть чужой, ответь этой командой на сообщение участника",
    "работ": "начни с «найти работу». если уже устроился, пиши «работать». стаж глянь в «моя работа»",
    "пасс": "напиши «пасс», там задания и награды сезона. за квест дают 20 очков",
    "репутац": "ответь на сообщение участника командой «+реп»",
    "команд": "пиши «помощь» и выбери раздел. могу подсказать про профиль, работу или игры",
}
GREET = ("привет","прив","здарова","салам","ку","хай","йо","здравствуй","дарова")
TOPICS = {
    "скучно": ("мне скучно","скучно","что делать","во что поиграть","чем заняться"),
    "дела": ("как дела","как ты","как жизнь","как оно","че делаешь","как сам","как настроение"),
    "шутка": ("пошути","расскажи шутку","рассмеши","дай шутку"),
    "спасибо": ("спасибо","спс","благодарю","от души"),
    "пока": ("пока","спокойной ночи","я спать","до завтра"),
    "победа": ("я выиграл","я победил","я выиграла","мы победили","я затащил"),
    "проигрыш": ("проиграл","меня убили первым","я опять проиграл","мы проиграли","я проиграла"),
}
INTENTS = {v:k for k,variants in TOPICS.items() for v in variants}
INTENTS.update(dict.fromkeys(GREET,"привет"))

# Only translate recognised conversational words. Never autocorrect admin commands.
_KEYS = str.maketrans("qwertyuiop[]asdfghjkl;'zxcvbnm,.", "йцукенгшщзхъфывапролджэячсмитьбю")
_LATIN = dict(zip("a b v g d e z i j k l m n o p r s t u f h y".split(), "абвгдезийклмнопрстуфхы"))
_LATIN.update({"shch":"щ","sch":"щ","ch":"ч","sh":"ш","zh":"ж","kh":"х","ts":"ц",
               "ya":"я","yu":"ю","yo":"е","ja":"я","ju":"ю","iy":"ий","yj":"ый"})
_LATIN_RE = re.compile("|".join(sorted(_LATIN,key=len,reverse=True)))
_ALIAS = {
    "прв":"привет","приветик":"привет","приветос":"привет","прив":"привет","хеллоу":"привет",
    "хай":"привет","hi":"привет","hello":"привет","кд":"как дела","чд":"че делаешь",
    "какдела":"как дела","какделишки":"как дела","чо":"че","чё":"че","чемзанят":"че делаешь",
    "спс":"спасибо","спасиб":"спасибо","пасиб":"спасибо","сяб":"спасибо","thx":"спасибо",
    "сорри":"сори","сорян":"сори","сорь":"сори","сорянчик":"сори","соре":"сори",
    "sorry":"сори","sry":"сори","sorri":"сори","sori":"сори","sory":"сори","soryan":"сори",
    "извени":"извини","извиняй":"извини","простите":"прости","извините":"извини",
    "простии":"прости","пж":"пожалуйста","пжлст":"пожалуйста","братан":"бро",
    "рофл":"шутка","рофлил":"пошутил","рофлила":"пошутила","рофлю":"шучу",
    "скучна":"скучно","хз":"хз","hz":"хз","mb":"мб","bro":"бро","ty":"ты",
    "lyublyu":"люблю","tebya":"тебя","ia":"я","shutka":"шутка","izvini":"извини",
    "kakdela":"как дела","privetik":"привет","spasibo":"спасибо","che":"че",
}
_WORDS = set((" ".join(INTENTS)+" "+" ".join(_ALIAS)+" "+" ".join(_ALIAS.values())+
              " сори извини извиняюсь прости мир не нет я ты мы меня тебя люблю нравится грустно"
              " плохо устал одиноко пошутил пошутила шучу как что кто зовут создал правила бункер"
              " крокодил играть спасибо да ладно ну блин бро просто это шутка проиграл выиграл"
              " лучший тупой дурак сейчас обиделся давай еще настроение все прощения прошу").split())


def spoken(word):
    word = re.sub(r"(.)\1{2,}",r"\1",word)
    if word in _ALIAS:
        return _ALIAS[word]
    if word.isascii() and word.isalpha():
        for variant in (word.translate(_KEYS), _LATIN_RE.sub(lambda m:_LATIN[m[0]],word)):
            if variant in _WORDS:
                word = variant
                break
    if word not in _WORDS:
        short = re.sub(r"(.)\1+",r"\1",word)
        if short in _WORDS:
            word = short
    return _ALIAS.get(word,word)


def clauses(raw):
    text = " ".join(spoken(w) for w in re.findall(r"[а-яa-z0-9]+|[,;.!?\n]+",raw.casefold().replace("ё","е")))
    text = re.sub(r"[,;.!?\n]+"," | ",text)
    text = re.sub(r"^(привет|ку|здарова|йо|салам)\s+(?=[а-я])",r"\1 | ",text)
    text = re.sub(r"\s+(?:и|но|а еще)\s+(?=как |мне |я |расскажи |пошути|спасибо|что |кто )"," | ",text)
    text = re.sub(r"(?<=как дела) (?=мне |я |пошути)"," | ",text)
    return [part.strip() for part in text.split("|") if part.strip()][:6]


def social(q):
    if re.search(r"\b(?:не (?:очень |особо |сильно )?(?:люблю|нравишься)|разлюбил[аи]?|ненавижу)\b",q):
        return "дистанция"
    if re.search(r"\b(?:я тебя люблю|люблю тебя|ты мне нравишься|обожаю тебя)\b",q):
        return "тепло"
    if re.search(r"\b(?:не (?:буду |хочу |надо |стоит |собираюсь )?(?:извин\w*|прости\w*|сори|шучу|пошутил[а]?|шутка|прощу|просить прощения)|без извинений)\b",q):
        return "серьезно"
    if re.search(r"\bне (?:выиграл[а]?|проиграл[а]?|скучно|тупой|лучший|грустно|плохо)\b",q):
        return "отрицание"
    if re.search(r"\b(?:сори|извини|извиняюсь|прости|прошу прощения|пошутил[а]?|шучу)\b",q) or q in {"мир","это шутка","я просто прикалываюсь"}:
        return "мир"
    if "не" in q.split():
        return "отрицание"
    return ""


def intent(q):
    meaning = social(q)
    if meaning:
        return meaning
    if q in INTENTS:
        return INTENTS[q]
    if 5 <= len(q) <= 35:
        near = get_close_matches(q, INTENTS, n=1, cutoff=.79)
        if near:
            return INTENTS[near[0]]
    for word in q.split():
        if word in ("скучно","проиграл","выиграл","спасибо","проиграла","выиграла"):
            return {"проиграл":"проигрыш","выиграл":"победа",
                    "проиграла":"проигрыш","выиграла":"победа"}.get(word,word)
    return "привет" if q.partition(" ")[0] in GREET else ""


def conversation(q, topic, history, nick, game, score):
    used = {answer for _,answer in history}
    def pick(*options):
        return random.choice([x for x in options if x not in used] or options)

    last = history[-1][0] if history else ""
    if last in RESPONSES:
        follow = continuation(last,q)
        if follow:
            return last, pick(*follow)
    if topic == "серьезно":
        return topic, pick("понял, ты серьёзно. что случилось?","окей, тогда без шуток")
    if topic == "отрицание" and q in {"не хочу в школу","ничего не получается","меня никто не слушает"}:
        topic = ""
    if topic == "отрицание":
        if "не скучно" in q:
            return topic, pick("ну и отлично) чем занят?","тогда рассказывай, чем развлекаешься)")
        return topic, pick("понял тебя. а как тогда?","окей, уточни чутка)")
    if topic == "дистанция":
        return topic, pick("окей, без обид)","понял, всё норм")
    if topic == "тепло":
        return topic, pick("спасибо, бро)","приятно слышать, спс)")
    if topic == "мир":
        if score < 0:
            return topic, pick("мир) проехали","да понял я, всё норм ахах","ладно, забыли)")
        return topic, pick("всё норм)","без обид, бро","проехали)")
    if q in {"еще","давай еще","а еще","еще одну","дальше"} and last:
        topic = last
    if q in {"кто тебя создал","кто твой создатель","кто твой батя","кто тебя сделал"}:
        return "автор", "меня сделал @bloya. за мои шутки он ответственности не несёт ахах"
    if q in {"ты кто","кто ты","как тебя зовут","ты живой","ты бот","ты ии"}:
        return "имя", "я Славчан, чат-бот от @bloya. живу тут, в чате)"
    if q in {"как меня зовут","мой ник","кто я"}:
        return "ник", ("ты же "+nick+")" if nick else "пока хз. напиши «славчан зови меня Лис»")
    if q in {"какая у меня любимая игра","во что я люблю играть","что я люблю","моя любимая игра"}:
        return "игра", ("твоя любимая игра «"+game+"»" if game else "пока не знаю. напиши «славчан моя любимая игра бункер»")
    if q in {"как ты ко мне относишься","мы друзья","ты обиделся","отношения"}:
        return "отношения", {"друг":"считай, мы уже в одной тиме)","обижен":"чуть задело, но давай мирно",
                             "знакомый":"уже узнаю тебя)","нейтрально":"пока знакомимся)"}[attitude(score)]
    if re.search(r"мне (грустно|плохо|одиноко)|плохой день|я устал|нет настроения",q):
        return "поддержка", "что случилось? если не хочется рассказывать в чате, можно просто отвлечься"
    if last in {"поддержка","ссора"} and q in {"да","давай","хочу","отвлеки","хочу отвлечься","отвлечься","давай отвлечемся","давай отвлечься"}:
        return "выбор", "тогда выбирай. на день уметь читать мысли или на минуту останавливать время?"
    if last == "выбор" and ("мысл" in q or "врем" in q):
        return "выбор", ("и чьи мысли проверишь первыми?)" if "мысл" in q else "минута пошла) что сделаешь первым делом?")
    if q in {"ты тупой","дурак","ты дурак","тупой","ты тупишь","ты лох"}:
        return "подкол", pick("бро, у меня вообще мозгов нет, а ты со мной споришь ахах","ну спасибо, оценка за старание будет?)")
    if q in {"ты лучший","красава","молодец","легенда","ты топ"}:
        return "похвала", pick("ну всё, зазнался ахах","спс, бро)","запишу это в резюме)")
    if q in {"как играть","а как играть","как начать","давай","го","а как","как запустить","как в нее играть"}:
        for previous,_ in reversed(history):
            if previous in FACTS:
                return previous, FACTS[previous]
    if q in {"что я спрашивал","о чем мы говорили","что обсуждали"}:
        topics = list(dict.fromkeys(t for t,_ in history if t not in ("прочее","контекст","фраза")))
        return "контекст", ("вот что помню из тем " + ", ".join(topics) if topics else "пока ничего конкретного)")
    if topic == "привет":
        name = ", "+nick if nick else ""
        if score < 0:
            return topic, "привет"+name+". давай сегодня без наездов)"
        if score >= 4:
            return topic, pick("о, легенда вернулась"+name+")","бро"+name+", какие новости?)")
        return topic, pick("привет"+name+")","йо"+name+", как жизнь?","ку"+name+")")
    if topic == "дела":
        return topic, pick(*{"сонный":("сонный чутка. а ты чего не спишь?)","залипаю в чат, уже ночь оказывается"),
                             "бодрый":("бодро, я уже на связи) ты как?","утро норм, кто уже проснулся?)"),
                             "спокойный":("да норм, чиллю. а ты как?","всё тихо, читаю твой вопрос)"),
                             "на приколе":("настроение шутить, качество шуток не обещаю ахах","да норм, жду вечерних приколов)"),
                             }[mood()])
    if last == "дела" and q in {"норм","нормально","хорошо","отлично","круто","тоже","тоже норм"}:
        return "дела", pick("тогда день уже удался)","кайф","что сегодня интересного было?")
    if topic == "скучно" or (last in ("крокодил","бункер") and q in {"другое","другую","а еще","не хочу"}):
        choice = game if game in ("бункер","крокодил") else random.choice(("бункер","крокодил"))
        if last == choice:
            choice = "крокодил" if choice == "бункер" else "бункер"
        lead = f"помню, тебе нравится «{choice}». го ещё раунд?" if choice == game else f"мб сыграем в «{choice}»?"
        return choice, lead+(" собери ещё двоих)" if choice=="бункер" else " попробуй объяснить «холодильник» без слова «холод»)")
    if topic in {"победа","проигрыш","спасибо","пока","шутка"}:
        opts = {
            "победа": ("красава","ну всё, теперь рассказывай как затащил)","чел, вот это ты выдал ахах"),
            "проигрыш": ("блин, обидно. что там случилось?","пиздец, вот это невезение. реванш будет?)","ну всё, этот раунд был разминочный ахах"),
            "спасибо": ("пожалуйста","обращайся)","да без проблем, бро"),
            "пока": ("пока)","бывай, бро","до связи)"),
            "шутка": ("зашёл в бункер с профессией «ведущий прогноза погоды». теперь объясняю, зачем я им под землёй",
                      "в мафии сказал «я мирный» и вылетел. в следующий раз попробую вообще не заходить",
                      "хотел сыграть в крокодила. слово «молчание» объяснял так хорошо, что меня спросили, где я"),
        }
        return topic, pick(*opts[topic])
    if q in {"какая у тебя любимая игра","во что ты играешь","что тебе нравится"}:
        return "крокодил", "крокодил) я бы попробовал объяснить слово «интернет» без слова «лагает»"
    if q in {"ты тут","тут","на связи","статус","работаешь"}:
        return "статус", pick("тут)","ага","на связи, бро)")
    if q in {"ты как думаешь","как думаешь","что думаешь"}:
        return "выбор", "про что именно? дай два варианта, выберу один)"
    if q.count(" или ") == 1 and len(q.split()) <= 7:
        options = q.split(" или ")
        if all(x in GAMES for x in options):
            return "выбор", game if game in options else random.choice(options)
    if q in {"как дела у тебя","а у тебя","а ты"} and last=="дела":
        return "дела", "да потихоньку) жду, когда кто-нибудь позовёт в крокодила"
    if not topic or topic=="привет":
        predicted = predict(q)
        if predicted:
            options,extra = RESPONSES[predicted]
            return predicted, pick(*(extra if predicted==last else options))
    for stem,answer in FACTS.items():
        if stem in q:
            return stem, answer
    if q in {"ахах","ахаха","хах","хаха","жиза","согласен","согласна","точно","база","реально","хахаха"}:
        approved = [row[0] for row in db.execute("SELECT phrase FROM sc214_lines WHERE trigger_text='*' ORDER BY id DESC LIMIT 100")]
        if approved:
            phrase = pick(*approved)
            return "реакция", random.choice(("", "ахах, ", "бро, "))+phrase
        return "реакция", pick("жиза","ахах","ну а как иначе)")
    if q in {"да или нет","выбери да или нет"}:
        return "выбор", pick("да","нет")
    if q in {"да","нет","хз","мб"} and last == "проигрыш":
        return "реванш", "удачи в следующем раунде)" if q=="да" else "тогда перерыв, тоже вариант)"
    return "прочее", pick("не совсем понял, ты о чём?","хз, тут мне нужна подсказка)","а можешь другими словами?")


def continuation(last,q):
    if last=="музыка":
        if q in {"для учебы","для работы","для концентрации","чтобы учиться"}:
            return ("тогда инструментал без слов. а то вместо задания начнёшь подпевать ахах",)
        if q in {"выдохнуть","просто выдохнуть","просто так","отдохнуть"}:
            return ("тогда мб спокойный джаз или акустика. у тебя есть трек, который сразу напоминает про лето?",)
        if re.search(r"спокойн|расслаб|тихую|лофи|лоуфай",q):
            return ("мб лоуфай без слов или пианино? тебе для учёбы или просто выдохнуть?",)
        if re.search(r"бодр|энергич|быстр|поактив|драйв",q):
            return ("тогда мб драм-н-бейс. любишь с вокалом или чтобы один бит?",)
        if q in {"бит","ритм","текст","слова"}:
            return ("а в каком треке это прям идеально для тебя?",)
    if last=="кино":
        if "комеди" in q:
            return ("мб «Приключения Паддингтона»? там даже обычная ванна превращается в катастрофу ахах",)
        if "аниме" in q:
            return ("глянь «Мой сосед Тоторо», если хочется чего-то уютного. уже видел?",)
    if last=="игры":
        if q in {"двое","нас двое","вдвоем","2","нас 2","два"}:
            return (FACTS["крокодил"],)
        if re.fullmatch(r"(?:нас )?(?:[3-8]|трое|четверо|пятеро|шестеро|семеро|восьмеро)",q):
            return (FACTS["бункер"],)
    if last=="вопрос" and q in {"телепорт","остановка времени","остановить время","без игр","без музыки"}:
        if q=="телепорт":
            return ("в какую точку мира прыгнешь первым делом?)",)
        if "врем" in q:
            return ("время замерло на минуту. на что её потратишь?",)
        return ("а через сколько дней начнёшь скучать по этому?)",)
    if last=="животные" and q in {"кот","кошка","у меня кот","собака","пес","щенок"}:
        return ("он больше любит поиграть или делает вид, что тебя не слышит, пока не откроешь корм?)",)
    if last=="новичок" and q in {"играть","игры","люблю играть","поиграть"}:
        return (FACTS["крокодил"],)
    if last=="новичок" and q in {"болтать","общаться","поболтать"}:
        return ("тогда начнём с простого) какой трек ты бы сейчас поставил на весь чат?",)
    if last=="ссора" and ("помир" in q or "написать" in q):
        return ("можно начать так «слушай, не хочу ссориться. давай спокойно обсудим, что случилось?»",)
    if last in {"поддержка","ссора"} and q in {"выговориться","просто выговориться","рассказать"}:
        return ("рассказывай, если хочешь. только помни, тут общий чат, без личных данных)",)
    if q in {"а еще","еще","давай еще","дальше","подробнее","а потом","например","а как","расскажи подробнее"}:
        return RESPONSES[last][1]
    return ()


def dialogue(raw, recent, nick, game, score):
    # One reply per message, even when it contains several questions.
    parts = clauses(raw)
    if not parts:
        return "прочее","я тут)",score
    replies = []
    seen = set()
    context = deque(recent, maxlen=5)
    positive = False
    for part in parts:
        if part in {"бро","ну","блин","чел","ладно","да ладно","пожалуйста"} and len(parts)>1:
            continue
        part = re.sub(r"^(?:бро|чел|блин|ну|пожалуйста) +| +(?:бро|чел|пожалуйста)$","",part)
        if part in {"шутка","дай шутку"}:
            part = "пошути"
        meaning = intent(part)
        literal = norm(raw) if len(parts)==1 else part
        choices = [] if meaning in {"серьезно","отрицание","дистанция","мир"} or part in {"кто тебя создал","кто ты","ты бот","ты ии"} else [
            row[0] for row in db.execute("SELECT phrase FROM sc214_lines WHERE trigger_text IN (?,?) LIMIT 50",(literal,part))]
        if choices:
            previous = {v for _,v in context}
            label,reply = "фраза",random.choice([x for x in choices if x not in previous] or choices)
        else:
            label,reply = conversation(part,meaning,context,nick,game,score)
        if label == "прочее" or label in seen:
            continue
        if label == "подкол":
            score = -1
        elif label == "мир":
            score = max(0,score)
        elif label in {"похвала","спасибо","привет","дела","победа","тепло"} and not positive and score >= 0:
            if not recent or recent[-1][0]!=label:
                score = min(5,score+1)
            positive = True
        seen.add(label)
        replies.append((label,reply))
        context.append((label,reply))
        if len(replies)==3:
            break
    if not replies:
        label,reply = conversation("", "", recent, nick, game, score)
        return label,reply,score
    result = "\n".join(reply for _,reply in replies)
    if len(result.split())>50:
        result = " ".join(result.split()[:50]).rstrip(",.!?")+"…"
    return replies[-1][0],result,score


def respond(key, raw, owner=False, private=False):
    raw = raw.strip()
    if raw.startswith("(") and raw.endswith(")"):
        raw = raw[1:-1].strip()
    if len(raw)>500:
        return "чуть короче, пожалуйста)"
    q = norm(raw)
    if not q or q in {"помощь","что ты умеешь"}:
        return HELP
    setup()
    if q in {"забудь","забудь все","очисти память"}:
        HISTORY.pop(key,None)
        with db:
            db.execute("DELETE FROM sc214_people WHERE room=? AND topic=? AND uid=?",key)
        return "забыл ник, игру, отношение и диалог здесь. сообщения в телеграме остались"
    if BLOCK.search(raw) or BLOCK.search(q) or re.search(r"\b(код|кодить|скрипт|java|lua|sql|html|js|css|php|golang|ruby|bash|csharp|программу)\b",q):
        return "с этим не помогу. могу пообщаться или подсказать команды чата)"
    if q.startswith("предложить ") and (not safe(raw.partition(" ")[2]) or re.search(r"\b(меня зовут|мой ник|живу|фамилия|зови меня|моя почта)\b",q)):
        return "предлагай только общие фразы без личных данных"
    result = learning(raw,q,owner,private)
    if result is not None:
        return result
    row = db.execute("SELECT nick,game,score FROM sc214_people WHERE room=? AND topic=? AND uid=?",key).fetchone()
    nick,game,score = row or ("","",0)
    now = time.monotonic()
    while HISTORY and next(iter(HISTORY.values()))[0] < now-86400:
        HISTORY.popitem(last=False)
    recent = HISTORY.get(key,(0,deque(maxlen=5)))[1]
    if q in {"память","что ты помнишь","что ты обо мне знаешь"}:
        return (f"ник · {nick or 'не задан'}\nигра · {game or 'не задана'}\nотношение · {attitude(score)}"
                f"\nсообщений в контексте · {2*len(recent)} из 10\n\n«славчан забудь» очистит всё здесь")
    if q.startswith("зови меня "):
        name = raw.split(maxsplit=2)[-1].strip()
        if not re.fullmatch(r"[а-яёА-ЯЁa-zA-Z]{2,18}",name):
            return "напиши игровой ник одним словом, от 2 до 18 букв"
        nick = name
        topic,answer = "ник", "договорились, "+nick+")"
    elif q.startswith("моя любимая игра "):
        name = q.removeprefix("моя любимая игра ")
        if name not in GAMES:
            return "пока знаю эти игры · "+", ".join(GAMES)
        game = name
        topic,answer = "игра", "запомнил, твоя любимая игра «"+game+"»"
    else:
        topic,answer,score = dialogue(raw,recent,nick,game,score)
    if (nick,game,score) != (tuple(row) if row else ("","",0)):
        with db:
            db.execute("INSERT OR REPLACE INTO sc214_people VALUES(?,?,?,?,?,?)",(*key,nick,game,score))
    recent.append((topic,answer))
    HISTORY[key] = (now,recent)
    HISTORY.move_to_end(key)
    if len(HISTORY)>1024:
        HISTORY.popitem(last=False)
    return answer
