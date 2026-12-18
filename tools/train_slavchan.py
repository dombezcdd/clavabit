"""Run from the project root using python -m tools.train_slavchan. NumPy only for training."""
import os
for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[name]="1"
import base64
import json
import numpy as np
from services.slavchan_model import DIALOGUES,MODEL,features,predict,weights

TEST = {
    "музыка":"что у тебя сейчас в плейлисте|порекомендуй пару треков",
    "кино":"какой фильм посмотреть сегодня|есть годный сериал",
    "разговор":"поболтаем немного|подкинь тему для беседы",
    "тишина":"куда все пропали|чего чат молчит",
    "новичок":"я тут совсем новенький|впервые зашел к вам",
    "день":"как у тебя сегодня день прошел|что интересного у тебя нового",
    "удача":"я сдал этот экзамен|есть хорошая новость",
    "школа":"опять завтра в школу|домашки сегодня гора",
    "отдых":"ура скоро выходные|что делать в свободный вечер",
    "сон":"очень хочется спать|я уже засыпаю",
    "ссора":"вчера с другом поругались|как теперь помириться",
    "поддержка":"сегодня все достало|ужасное настроение на нуле",
    "игры":"кто играет в майнкрафт|подскажешь игру для друзей",
    "еда":"что бы приготовить на ужин|кто любит пиццу",
    "животные":"у меня теперь щенок|снова кот спит",
    "вопрос":"задай нам интересный вопрос|давай необычный вопрос",
    "фоны":"как мне сменить фон профиля|покажи как поменять обои",
    "рамки":"на каких уровнях открывают рамки|где взять новую рамку",
    "квесты":"где мои ежедневные квесты|где глянуть дейлики",
    "репутация":"как другу дать репу|поставить плюс реп как это",
    "пара":"как увидеть уровень нашей пары|как увидеть искры",
    "отказ":"сколько сейчас евро стоит|когда родился ломоносов|найди ближайшую аптеку|сделай прогноз погоды|какая площадь марса|покажи счет в банке|реши задачу по физике|переведи эту статью",
}


def train():
    rng = np.random.default_rng(214)
    samples = [(text,label) for label,lines,_,_ in DIALOGUES for text in lines.split("|")]
    assert not {x for x,_ in samples}.intersection(t for lines in TEST.values() for t in lines.split("|"))
    labels = sorted(set(k for _,k in samples))
    vocab = {f:i for i,f in enumerate(sorted(set().union(*(features(t) for t,_ in samples))))}
    X = np.zeros((len(samples),len(vocab)),dtype=np.float32)
    for i,(text,_) in enumerate(samples):
        X[i,[vocab[f] for f in features(text)]]=1
    X /= np.maximum(np.linalg.norm(X,axis=1,keepdims=True),1)
    Y = np.eye(len(labels),dtype=np.float32)[[labels.index(k) for _,k in samples]]
    width=40
    W=rng.normal(0,.15,(len(vocab),width)).astype('f')
    U=rng.normal(0,.16,(width,len(labels))).astype('f')
    b=np.zeros(width,dtype='f')
    c=np.zeros(len(labels),dtype='f')
    params=[W,b,U,c]
    first=[np.zeros_like(p) for p in params]
    second=[np.zeros_like(p) for p in params]
    for step in range(1,111):
        x=X*(rng.random(X.shape)<.82).astype('f')
        h=np.maximum(x@W+b,0)
        z=h@U+c
        p=np.exp(z-z.max(axis=1,keepdims=True))
        err=(p/p.sum(axis=1,keepdims=True)-Y)/len(X)
        dh=(err@U.T)*(h>0)
        grads=[x.T@dh,dh.sum(axis=0),h.T@err,err.sum(axis=0)]
        for p,g,m,v in zip(params,grads,first,second):
            m[:]=.9*m+.1*g
            v[:]=.999*v+.001*g*g
            p-=.025*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
    scale=float(np.max(np.abs(W)))/127
    payload=dict(labels=labels,vocab=vocab,scale=scale,bias=b.tolist(),out=U.T.tolist(),offset=c.tolist(),
                 matrix=base64.b64encode(np.rint(W/scale).astype("i1").tobytes()).decode())
    MODEL.write_text(json.dumps(payload,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    weights.cache_clear()
    print("train",len(samples),"classes",len(labels),"params",sum(p.size for p in params),"bytes",MODEL.stat().st_size)
    for reject in (False,True):
        results=[(t,k,predict(t) or "отказ") for k,lines in TEST.items() if (k=="отказ")==reject for t in lines.split("|")]
        print("out of scope" if reject else "in scope",sum(a==b for _,a,b in results),"/",len(results))
        for t,k,p in results:
            if k!=p: print(t,k,p)

if __name__=="__main__":
    train()
