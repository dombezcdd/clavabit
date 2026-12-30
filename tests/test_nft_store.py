import importlib,sys,sqlite3,unittest,threading,tempfile
from pathlib import Path
from unittest.mock import patch,AsyncMock
from types import SimpleNamespace as NS


class Store(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"test.db"
        d=self.d=sqlite3.connect(self.path)
        self.addCleanup(d.close)
        d.row_factory=sqlite3.Row
        d.executescript("""CREATE TABLE users(user_id PRIMARY KEY,coins,gift_until);
            INSERT INTO users VALUES(1,900,0),(2,900,0);
            CREATE TABLE orders(id INTEGER PRIMARY KEY,user_id,name,item,price,created,status);""")
        env=patch.dict(sys.modules,{"database.db":NS(db=d),"database.state":NS(state_get=lambda k:None),
            "config":NS(OWNER_ID="10",ALLOWED={-1},SHOP_PRICE_MULT=1),
            "core.utils":NS(urow=lambda u:d.execute("select * from users where user_id=?",(u,)).fetchone(),
              is_owner=lambda u:u.id==10,disp=lambda u:"Мира",touch=lambda u:None),
            "services.finance":NS(mark_gift_bought=lambda uid:None,GIFT_PAUSE_H=48,GIFT_VAT=.12)})
        env.start()
        self.addCleanup(env.stop)
        self.s=importlib.import_module("services.nft_shop")
        self.s.setup()
        self.s.setup()
        self.url="https://t.me/nft/ToyBear-74"
        self.num=self.s.add(self.url,"650")

    def test_duplicates(self):
        for x in [self.url.lower(),"http://example.org/nft/A-2",self.url+"?x=3"]:
            with self.assertRaises(ValueError):self.s.add(x,"800")
        self.assertTrue(self.s.remove(self.num))
        self.assertNotEqual(self.num,self.s.add(self.url,"700"))

    def test_balance(self):
        self.d.execute("UPDATE users SET coins=500")
        with self.assertRaises(ValueError): self.s.reserve(1,"A",self.num,650)
        self.assertTrue(self.s.find(self.num))
        self.assertEqual(self.d.execute("select count(*) from orders").fetchone()[0],0)

    def test_race(self):
        from concurrent.futures import ThreadPoolExecutor
        gate=threading.Barrier(2)
        def run(uid):
            db=sqlite3.connect(self.path)
            db.row_factory=sqlite3.Row
            try:
                spec=importlib.util.spec_from_file_location("worker",self.s.__file__)
                worker=importlib.util.module_from_spec(spec)
                spec.loader.exec_module(worker)
                worker.db=db
                gate.wait(timeout=3)
                worker.reserve(uid,"X",self.num,650)
                return True
            except ValueError:return False
            finally:db.close()
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(run,[1,2])),1)
        self.assertEqual(self.d.execute("select sum(coins) from users").fetchone()[0],1150)
        self.assertEqual(self.d.execute("select count(*) from orders").fetchone()[0],1)
        self.assertFalse(self.s.items())
        with self.assertRaises(ValueError):self.s.add(self.url,"700")

    async def test_buttons(self):
        h=importlib.import_module("handlers.nft_shop")
        h.store=self.s
        q=NS(message=NS(chat_id=-1,message_id=45,animation=True),from_user=NS(id=1),
             answer=AsyncMock(),edit_message_caption=AsyncMock(),data="nshop:1:open:1")
        ctx=NS(user_data={},bot=NS(send_message=AsyncMock()))
        up=NS(callback_query=q)
        await h.button(up,ctx)
        keys=q.edit_message_caption.await_args.kwargs["reply_markup"].inline_keyboard
        self.assertEqual(keys[0][0].url,self.url)
        q.data=keys[1][0].callback_data
        q.from_user.id=2
        await h.button(up,ctx)
        self.assertTrue(self.s.items())
        q.from_user.id=1
        await h.button(up,ctx)
        await h.button(up,ctx)
        self.assertFalse(self.s.items())
        ctx.bot.send_message.assert_awaited_once()
