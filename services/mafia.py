"""Движок мафии. Все проверки одинаковы для кнопок и для расчёта ночи."""
import random

MIN_PLAYERS, MAX_PLAYERS = 5, 12
ROLES = {
    "mafia": ("Мафия", "🎭", "mafia", "Ночью выбери цель вместе с командой. Днём постарайся не выдать себя."),
    "lawyer": ("Адвокат", "⚖️", "mafia", "Скрой союзника или себя от проверки. Если остался один в команде, действуй за мафию."),
    "maniac": ("Маньяк", "🌑", "solo", "Каждую ночь выбирай одну цель. Победи, оставшись один или вдвоём с мирным."),
    "dream": ("Кошмар", "🌘", "solo", "Лиши игрока хода. Если выбрать одну цель две ночи подряд, она выбывает, если её не спасут."),
    "comm": ("Комиссар", "🔎", "town", "Выбери одно действие за ночь. Проверь сторону игрока или сделай выстрел."),
    "doc": ("Доктор", "💉", "town", "Защити одного игрока от всех ночных атак. Себя можно лечить один раз. Нельзя лечить одного и того же две ночи подряд."),
    "beauty": ("Любовница", "💋", "town", "Выбери игрока, который пропустит ночной ход. Его команда сможет действовать без него."),
    "sgt": ("Сержант", "🎖", "town", "Если комиссар выбывает, ты занимаешь его место и получаешь его способности."),
    "immortal": ("Бессмертный", "✨", "town", "Переживи первое ночное покушение. Спасение доктором сохраняет твою защиту. Только для VIP."),
    "witch": ("Ведьма", "🧪", "town", "Одно зелье спасения от мафии и одно зелье яда за всю игру."),
    "hunter": ("Охотник", "🏹", "town", "При выбывании у тебя есть 30 секунд на последний ход. Исключение за неактивность не даёт хода."),
    "civ": ("Мирный житель", "🏡", "town", "Обсуждай события с другими игроками и голосуй днём. Ночью ты спишь."),
}
ACTIONS = {"mafia": {"k"}, "maniac": {"j"}, "comm": {"c", "shot"}, "beauty": {"b"},
           "doc": {"d"}, "dream": {"f"}, "lawyer": {"hide"}, "witch": {"wp", "ws", "wn"}}
KILL_TEXT = {
    "mafia": "🎭 Цель мафии · {n} ({r}).",
    "maniac": "🌑 Маньяк выбрал {n} ({r}).",
    "nightmare": "🌘 Из-за кошмара выбыл игрок {n} ({r}).",
    "poison": "🧪 Зелье ведьмы вывело из игры {n} ({r}).",
    "comm": "🔎 По решению комиссара выбыл игрок {n} ({r}).",
    "lynch": "⚖️ Город исключил {n} ({r}).",
    "hunter": "🏹 Последний ход охотника вывел из игры {n} ({r}).",
}


def assign_roles(n, horror=True):
    roles = ["mafia", "comm", "doc", "civ", "civ", "beauty", "maniac", "lawyer",
             "sgt", "dream" if horror else "civ", "witch", "hunter"][:n]
    random.shuffle(roles)
    return roles


class Player:
    def __init__(self, uid, name, role="civ"):
        self.uid, self.name, self.role, self.alive = uid, name, role, True
        self.doc_self = self.heal_used = self.poison_used = self.spared = False
        self.last_patient = None
        self.missed = 0
        self.afk = False

    @property
    def team(self):
        return ROLES[self.role][2]

    @property
    def title(self):
        return ROLES[self.role][0]


class Game:
    def __init__(self, gid, chat_id, host, host_name):
        self.gid, self.chat_id, self.host = gid, chat_id, host
        self.players = {host: Player(host, host_name)}
        self.phase, self.day, self.horror = "lobby", 0, True
        self.actions, self.votes = {}, {}
        self.dream_prev = self.msg_id = self.task = None
        self.started_at = 0.0
        self.hunter_pending, self.hunter_choice = [], {}
        self.night_ev = self.vote_ev = self.hunter_ev = None
        self.active, self.saved = set(), set()
        self.promoted = []

    def add(self, uid, name):
        if self.phase != "lobby" or uid in self.players or len(self.players) >= MAX_PLAYERS:
            return False
        self.players[uid] = Player(uid, name)
        return True

    def remove(self, uid):
        if self.phase == "lobby" and uid in self.players and uid != self.host:
            del self.players[uid]
            return True
        return False

    def start(self, vip_ids=()):
        roles = assign_roles(len(self.players), self.horror)
        eligible = [i for i, uid in enumerate(self.players) if uid in vip_ids]
        if eligible:
            index = random.choice(eligible)
            ordinary = roles.index("civ")
            roles[ordinary], roles[index] = roles[index], "immortal"
        for p, r in zip(self.players.values(), roles):
            p.role = r
        self.phase, self.day = "night", 1

    def alive(self):
        return [p for p in self.players.values() if p.alive]

    def alive_ids(self):
        return [p.uid for p in self.alive()]

    def by_role(self, role):
        return [p for p in self.alive() if p.role == role]

    def mafia_team(self):
        return [p for p in self.alive() if p.team == "mafia"]

    def codes(self, p):
        if p.role == "lawyer" and not self.by_role("mafia"):
            return {"k"}
        if p.role == "witch":
            return ({"wp"} if not p.poison_used else set()) | ({"ws"} if not p.heal_used else set())
        return ACTIONS.get(p.role, set())

    def night_actors(self):
        return [p.uid for p in self.alive() if self.codes(p)]

    def targets_for(self, p):
        if self.codes(p) == {"k"}:
            return [a.uid for a in self.alive() if a.team != "mafia"]
        if p.role == "lawyer":
            return [a.uid for a in self.mafia_team()]
        if p.role == "doc":
            return [u for u in self.alive_ids() if u != p.last_patient and (u != p.uid or not p.doc_self)]
        return [u for u in self.alive_ids() if u != p.uid]

    def set_action(self, uid, code, target):
        p = self.players.get(uid)
        if self.phase != "night" or not p or not p.alive or uid in self.actions or not self.codes(p):
            return False
        if code != "wn" and code not in self.codes(p):
            return False
        if code in ("ws", "wn"):
            if target != 0:
                return False
        elif target not in self.targets_for(p):
            return False
        self.actions[uid] = (code, target)
        self.active.add(uid)
        return True

    def resolve_night(self):
        self.phase = "dawn"
        actions, self.actions = self.actions, {}
        blocked = {t for c, t in actions.values() if c == "b"}
        attacks, checks, notes = [], {}, []
        dream = None
        for uid, (code, target) in actions.items():
            if code == "f" and uid not in blocked:
                dream = target
                blocked.add(target)
                if self.dream_prev == target:
                    attacks.append((target, "nightmare"))
        self.dream_prev = dream
        for uid in blocked:
            checks[uid] = "Этой ночью тебя отвлекли. Ход не сработал."
        moves = {u: a for u, a in actions.items() if u not in blocked}
        hidden = {t for c, t in moves.values() if c == "hide"}
        self.saved.clear()
        for p in self.by_role("doc"):
            code, target = moves.get(p.uid, ("", None))
            p.last_patient = target if code == "d" else None
            if code == "d":
                self.saved.add(target)
                p.doc_self |= p.uid == target
        votes = [t for c, t in moves.values() if c == "k"]
        victim = None
        if votes:
            top = max(votes.count(t) for t in votes)
            victim = random.choice([t for t in set(votes) if votes.count(t) == top])
        witch_save = False
        for uid, (code, target) in moves.items():
            if code == "ws" and victim is not None:
                self.players[uid].heal_used = witch_save = True
                notes.append("saved")
            elif code == "wp":
                self.players[uid].poison_used = True
                attacks.append((target, "poison"))
            elif code in ("j", "shot"):
                attacks.append((target, "maniac" if code == "j" else "comm"))
            elif code == "c":
                p = self.players[target]
                team = "town" if target in hidden else p.team
                side = {"mafia": "мафия", "town": "город", "solo": "одиночка"}[team]
                checks[uid] = f"Проверка игрока {p.name} · {side}."
        if victim is not None and not witch_save:
            attacks.append((victim, "mafia"))
        deaths, protected = [], set(self.saved)
        for target, cause in attacks:
            p = self.players[target]
            if target in protected:
                notes.append("saved")
            elif p.role == "immortal" and not p.spared:
                p.spared = True
                protected.add(target)
                checks[target] = "Ночная защита сработала. Больше её нет."
                notes.append("saved")
            elif self.kill(target):
                deaths.append((target, cause))
        for uid, (code, target) in moves.items():
            if code == "shot":
                checks[uid] = ("Выстрел засчитан, но цель защищена." if target in protected
                               else "Выстрел засчитан. Цель выбыла.")
        self.saved = protected
        return {"deaths": deaths, "checks": checks, "notes": notes, "blocked": blocked}

    def set_vote(self, uid, target):
        if self.phase != "vote" or uid not in self.alive_ids() or uid in self.votes:
            return False
        if target != 0 and (target not in self.alive_ids() or target == uid):
            return False
        self.votes[uid] = target
        self.active.add(uid)
        return True

    def resolve_vote(self):
        self.phase = "evening"
        tally = {}
        for v in self.votes.values():
            if v:
                tally[v] = tally.get(v, 0) + 1
        self.votes = {}
        if not tally:
            return None
        top = max(tally.values())
        leaders = [u for u, c in tally.items() if c == top]
        if len(leaders) != 1:
            return None
        self.kill(leaders[0])
        return leaders[0]

    def remove_idle(self):
        removed = []
        for p in self.alive():
            p.missed = 0 if p.uid in self.active else p.missed + 1
            if p.missed >= 2:
                p.afk = True
                self.kill(p.uid)
                removed.append(p.uid)
        self.active.clear()
        return removed

    def kill(self, uid):
        p = self.players[uid]
        if not p.alive:
            return False
        p.alive = False
        if p.role == "comm":
            for deputy in self.by_role("sgt"):
                deputy.role = "comm"
                self.promoted.append(deputy.uid)
        return True

    def winner(self):
        alive = self.alive()
        if not alive:
            return "draw"
        m = len(self.mafia_team())
        s = sum(p.team == "solo" for p in alive)
        if not m and not s:
            return "town"
        if not m and s == 1 and len(alive) <= 2:
            return "solo"
        if m and not s and 2 * m >= len(alive):
            return "mafia"
        return None

    def winners(self, side):
        return [p.uid for p in self.players.values()
                if not p.afk and p.team == side and (side != "solo" or p.alive)]
