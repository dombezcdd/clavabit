"""CPU inference for the locally trained topic network. Standard library only."""
import base64
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from content.slavchan_dialogues import DIALOGUES

MODEL = Path(__file__).with_name("slavchan_weights.json")
RESPONSES = {k:(a.split("|"),b.split("|")) for k,_,a,b in DIALOGUES if k!="отказ"}
STOP = set("я ты а и бы как мне что у вас где за из в или на то там тебе меня ну еще по для вот тут кто почему про это есть мне мой мы".split())


def features(text):
    result = set()
    for word in re.findall("[а-яa-z0-9]+", text.lower().replace("ё","е")):
        if word in STOP:
            continue
        result.add("="+word)
        word = "^"+word+"$"
        for n in (3,4):
            result.update(word[i:i+n] for i in range(len(word)-n+1))
    return result


@lru_cache(maxsize=32)
def anchors(label):
    examples = next(lines for key,lines,_,_ in DIALOGUES if key==label)
    return roots(examples)


def roots(text):
    common = {"сделай","какая","какие","какой","тебя","хочу","посоветуй","расскажи",
              "меня","сегодня","очень","давай","можно","сколько","такое","сейчас"}
    return {w[:4] for w in re.findall("[а-яa-z0-9]+",text.lower().replace("ё","е"))
            if len(w)>=3 and w not in common and w not in STOP}


@lru_cache(maxsize=1)
def weights():
    try:
        data = json.loads(MODEL.read_text(encoding="utf-8"))
        matrix = memoryview(base64.b64decode(data["matrix"])).cast("b")
        if len(matrix) == len(data["vocab"])*len(data["bias"]):
            return data,matrix
    except (OSError,ValueError,KeyError):
        pass
    return None


def predict(text):
    params = weights()
    if not params:
        return None
    d,w = params
    feats = features(text)
    indices = sorted(d["vocab"][v] for v in feats if v in d["vocab"])
    if len(indices)<3 or len(indices)<len(feats)*.35:
        return None
    hidden = [0]*len(d["bias"])
    for idx in indices:
        off = idx*len(hidden)
        for j in range(len(hidden)):
            hidden[j] += w[off+j]
    scale = d["scale"]/math.sqrt(len(indices))
    h = [max(0,x*scale+b) for x,b in zip(hidden,d["bias"])]
    scores = [b+sum(x*y for x,y in zip(h,row)) for row,b in zip(d["out"],d["offset"])]
    best = max(range(len(scores)),key=scores.__getitem__)
    confidence = 1/sum(math.exp(v-scores[best]) for v in scores)
    label = d["labels"][best]
    if confidence < .72 or label not in RESPONSES or not anchors(label).intersection(roots(text)):
        return None
    return label
