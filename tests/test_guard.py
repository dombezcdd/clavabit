import sqlite3
import unittest
import sys
import importlib
from unittest.mock import patch
from types import SimpleNamespace as NS


class Guard(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE chat_mutes(chat_id,user_id,name,until,reason,by_name,created)")
        self.addCleanup(db.close)
        state={}
        env=patch.dict(sys.modules,{"config":NS(MIN_LETTERS=4),
          "content.data":NS(KEYBOARD_ROWS=["йцукенгшщзхъ","qwertyuiop"]),
          "database.db":NS(db=db),"database.state":NS(state_get=state.get,state_set=state.__setitem__)})
        env.start()
        self.addCleanup(env.stop)
        self.guard=importlib.import_module("services.chat_guard")
        self.guard.setup()

    def send(self,s="",time=100,uid=1,chat=-1,off=(),**kwargs):
        msg=NS(text=s,caption="",reply_to_message=None,media_group_id=None,sticker=None,animation=None)
        vars(msg).update(kwargs)
        return self.guard.detect(chat,uid,msg,time,set(off))

    def test_duplicates(self):
        self.assertIsNone(self.send("Заходите к нам!"))
        self.assertIsNone(self.send("Заходите к нам 🔥",101))
        self.assertEqual(self.send("ЗАХО\u200bДИТЕ К НАМ...",102),"repeat")

    def test_separate_messages(self):
        for i in range(3):
            self.assertIsNone(self.send("Да",100+i,reply_to_message=True))
        for i in range(3):
            self.assertIsNone(self.send(f"Счёт {i}",110+i))
        for i in range(3):
            self.assertIsNone(self.send("https://t.me/room"+str(i),120+i))

    def test_list(self):
        for prefix in ("• ","- ","1. "):
            self.assertIsNone(self.send("\n".join(prefix+x for x in ("Хлеб","Сыр","Молоко","Яблоки","Кофе"))))
        self.assertEqual(self.send("я\nсейчас\nтут\nбуду\nписать"),"ladder")

    def test_reset_after_warning(self):
        g=self.guard
        for t in (101,102,103):
            result=self.send("повтор сообщения",t)
        self.assertEqual(result,"repeat")
        g.record(-1,1,1,103,"Имя","Повторы")
        self.assertEqual(g.next_stage(-1,1,110),0)
        self.assertIsNone(self.send("повтор сообщения",119))
        self.assertEqual(g.next_stage(-1,1,119),2)
        self.assertEqual(g.next_stage(-1,1,103+21600),1)

    def test_mute_limits(self):
        g=self.guard
        for stage,seconds,history in [(2,300,21600),(3,1800,86400)]:
            g.record(-1,1,stage,100,"Имя","Флуд")
            self.assertEqual(g.next_stage(-1,1,100+seconds-1),0)
            self.assertEqual(g.next_stage(-1,1,100+seconds),3)
            self.assertEqual(g.next_stage(-1,1,100+seconds+history),1)

    def test_media(self):
        for i in range(10):
            self.assertIsNone(self.send(time=100+i,media_group_id="a"))
        for key,limit,rule in (("sticker",5,"sticker"),("animation",4,"gif")):
            for i in range(limit):
                self.assertEqual(self.send(uid=limit,time=111+i,**{key:True}),rule if i+1==limit else None)

    def test_raid_and_isolation(self):
        g=self.guard
        self.assertFalse(g.join(-1,set(range(1,8)),100))
        self.assertTrue(g.join(-1,{8},110))
        for i in range(4):
            self.assertIsNone(self.send("ОБЫЧНАЯ ФРАЗА "+str(i),120+i,chat=-2))
            self.assertEqual(self.send("ОБЫЧНАЯ ФРАЗА "+str(i),120+i),"raid" if i==3 else None)

    def test_filters_off(self):
        for i in range(7):
            self.assertIsNone(self.send("привет",100+i,off=self.guard.RULES))

    def test_commands_not_exempt_from_flood(self):
        for i in range(6):
            self.assertIsNone(self.send("Профиль",100+i))
        self.assertEqual(self.send("Профиль",106),"flood")

    def test_dot_is_not_a_bypass(self):
        for i,s in enumerate(("Текст сообщения", ".текст сообщения!", "текст сообщения")):
            self.assertEqual(self.send(s,100+i),"repeat" if i==2 else None)

    def test_urls_alone_allowed(self):
        for i in range(5):
            self.assertIsNone(self.send(f"t.me/room{i}",100+i))
        self.assertIsNone(self.send("\n".join(f"www.test{i}.ru" for i in range(6)),120))

    def test_window_reset_is_scoped(self):
        for t in (100,101):
            self.send("общий текст",t)
            self.send("общий текст",t,uid=2)
        self.guard.reset_window(-1,1)
        self.assertIsNone(self.send("общий текст",120))
        self.assertEqual(self.send("общий текст",120,uid=2),"repeat")
