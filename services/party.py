"""Состояние одной партии. Секреты не пишем в базу."""
import math
import random
import secrets
import time
from collections import Counter
from dataclasses import dataclass, field
from content.party import DECK, EVENTS, STORIES, TRAITS

LABELS = tuple(TRAITS)
MAX_PLAYERS = 8


def normal(text):
    return text.casefold().replace("ё","е").strip(" \t\r\n!.?,…«»")


@dataclass
class Party:
    kind: str
    host: int
    names: dict
    thread: int | None = None
    token: str = field(default_factory=lambda:secrets.token_hex(6))
    mid: int = 0
    phase: str = ""
    step: int = 0
    deadline: float = 0
    turn: int = 0
    hint: bool = False
    dirty: bool = False
    category: str = ""
    word: str = ""
    cards: dict = field(default_factory=dict)
    shown: dict = field(default_factory=dict)
    votes: dict = field(default_factory=dict)
    candidates: list = field(default_factory=list)
    seats: int = 0
    story: str = ""
    events: list = field(default_factory=list)
    notice: str = ""
    winners: tuple = ()
    result: str = ""

    def __post_init__(self):
        if self.kind=="croc":
            self.category,self.word = random.choice(DECK)
            self.stage("ready",60)
        else:
            self.story = random.choice(STORIES)
            self.events = random.sample(EVENTS,4)
            self.stage("lobby",180)

    def stage(self,phase,seconds):
        self.phase = phase
        self.step += 1
        self.deadline = time.monotonic()+seconds

    def finish(self,text,winners=()):
        self.result = text
        self.winners = tuple(winners)
        self.stage("done",0)

    def secret(self,uid):
        if self.kind=="croc" and uid==self.host and self.phase in ("ready","guess"):
            return f"Твоё слово · {self.word.upper()}\nОбъясняй без однокоренных слов."
        if uid in self.cards and uid in self.names:
            return "\n".join(("✓ " if i in self.shown[uid] else "") + label+" · "+self.cards[uid][i]
                             for i,label in enumerate(LABELS))
        return ""

    def begin(self):
        if self.phase!="lobby" or not 3<=len(self.names)<=MAX_PLAYERS:
            return False
        count = len(self.names)
        self.seats = math.ceil(count/2)
        columns = [random.sample(values,count) for values in TRAITS.values()]
        self.cards = dict(zip(self.names,zip(*columns)))
        self.shown = {uid:[0] for uid in self.names}
        self.next_turn()
        return True

    def next_turn(self):
        self.turn += 1
        self.votes.clear()
        self.candidates = list(self.names)
        self.stage("talk",45)

    def reveal(self,uid,index):
        if (self.phase!="talk" or uid not in self.names or index not in range(1,len(LABELS))
                or index in self.shown[uid] or len(self.shown[uid])>self.turn):
            return False
        self.shown[uid].append(index)
        if all(len(self.shown[u])>self.turn for u in self.names):
            self.stage("debate",30)
        return True

    def voting(self):
        self.stage("vote",45)

    def cast(self,uid,target):
        if (self.phase not in ("vote","tie") or uid not in self.names or target not in self.candidates
                or uid==target or uid in self.votes):
            return False
        self.votes[uid] = target
        if len(self.votes)==len(self.names):
            self.resolve()
        return True

    def resolve(self):
        if len(self.votes)<2:
            self.finish("Для решения нужны хотя бы два голоса. Партия завершена без победителей.")
            return
        score = Counter(self.votes.values())
        tied = [u for u in self.candidates if score[u]==max(score.values())]
        if len(tied)>1 and self.phase=="vote":
            self.candidates = tied
            self.votes.clear()
            self.stage("tie",30)
            return
        out = random.choice(tied)
        how = "Повторная ничья. По жребию выбывает" if len(tied)>1 else "Выбывает"
        self.notice = f"{how} {self.names.pop(out)} · голосов {score[out]}."
        if len(self.names)==self.seats:
            self.finish(self.notice+"\n\nМеста в бункере заняли\n"+"\n".join(self.names.values()),self.names)
        else:
            self.next_turn()

    def expire(self):
        if self.phase=="lobby":
            self.finish("Набор завершён. Начать новую партию можно командой «бункер».")
        elif self.phase=="ready":
            self.finish("Ведущий не открыл слово. Напиши «крокодил», чтобы начать заново.")
        elif self.phase=="guess":
            self.finish("Время вышло. Загаданное слово · "+self.word.upper())
        elif self.phase=="talk":
            for uid in self.names:
                if len(self.shown[uid])==self.turn:
                    self.reveal(uid,next(i for i in range(1,len(LABELS)) if i not in self.shown[uid]))
        elif self.phase=="debate":
            self.voting()
        elif self.phase in ("vote","tie"):
            self.resolve()
