import importlib
import sqlite3
import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch


class Shop(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE shop_items(id INTEGER PRIMARY KEY,name,price,stock,active,stars)")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE users(user_id PRIMARY KEY,coins,gift_until);
        INSERT INTO users VALUES(1,1200,0);
        CREATE TABLE orders(id INTEGER PRIMARY KEY,user_id,name,item,price,created,status);
        """)
        self.event=False
        self.limit=False
        env=patch.dict(sys.modules,{"database.db":NS(db=db),
             "database.state":NS(state_get=lambda k:"1" if self.limit else "0"),
             "services.jobs":NS(has_business=lambda uid:uid==2),
             "services.events":NS(ev_on=lambda k:self.event),
             "core.utils":NS(urow=lambda uid:db.execute("SELECT * FROM users WHERE user_id=?",(uid,)).fetchone(),
                             disp=lambda u:"Мира",touch=lambda u:None,esc=str,owner_mention=lambda:"@owner",link=lambda i,n:n),
             "core.durations":NS(fmt_minutes=str),
             "services.finance":NS(mark_gift_bought=lambda uid:None,GIFT_PAUSE_H=48,GIFT_VAT=.12),
             "config":NS(SHOP_PRICE_MULT=1,CHAT_TAG="@sample_chat",ALLOWED={-1})})
        env.start()
        self.addCleanup(env.stop)
        self.shop=importlib.import_module("handlers.shop_view")
        self.item=dict(name="Роза 25 ⭐",id=4,stars=25,price=485,stock=3)

    def test_price(self):
        name,detail,reason=self.shop.product(1,self.item,500)
        self.assertEqual(name,"Роза 25 ⭐")
        self.assertEqual(detail,"500 славКоинов")
        self.assertFalse(reason)
        self.event=True
        self.assertIn("403 славКоина",self.shop.product(1,self.item,500)[1])

    def test_business(self):
        for stars,locked in ((25,False),(50,False),(51,True),(0,True)):
            item=dict(self.item,name="Мишка",stars=stars)
            self.assertEqual(bool(self.shop.product(2,item,900)[2]),locked)

    def test_stock(self):
        self.assertFalse(self.shop.product(1,dict(self.item,stock=0),900)[2])
        self.assertNotIn("осталось",self.shop.product(1,dict(self.item,stock=-1),900)[1])
        self.assertIn("Не хватает 1 славКоин",self.shop.product(1,self.item,499)[2])
        self.limit=True
        self.assertTrue(self.shop.product(1,dict(self.item,stars=100),900)[2])

    def test_limit_and_catalog(self):
        self.db.executemany("INSERT INTO shop_items VALUES(?,?,?,?,?,?)", [
            (8,"Букет",370,7,1,50),(5,"Мишка",190,0,1,15),(9,"Мишка",200,2,1,15),
            (7,"Роза 25 ⭐",500,3,1,0),(2,"Цветы",300,2,1,51),
            (1,"Мишка",100,5,0,15),(3,"Роза",220,3,1,0)])
        self.assertEqual([it["id"] for _,it in self.shop.catalog()],[5,7,8])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM shop_items").fetchone()[0],7)

    async def test_confirmation(self):
        from unittest.mock import AsyncMock
        self.db.executemany("INSERT INTO shop_items VALUES(?,?,?,?,?,?)",[
            (2,"Мишка",485,3,1,15),(3,"Роза",500,3,1,25),(4,"Букет",700,3,1,50)])
        caption,kb=self.shop.panel(1)
        self.assertEqual([x.text for x in kb.inline_keyboard[0]],["🧸 Мишка","🌹 Роза","💐 Цветы"])
        m=NS(chat_id=-1,message_id=77,animation=True,reply_text=AsyncMock())
        q=NS(message=m,from_user=NS(id=1),answer=AsyncMock(),edit_message_caption=AsyncMock(),
             data=kb.inline_keyboard[0][0].callback_data)
        up,ctx=NS(callback_query=q),NS(user_data={})
        async def click():
            await self.shop.button(up,ctx)
        await click()
        self.assertEqual(self.shop.coins_of(1),1200)
        buy=q.edit_message_caption.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
        q.data=buy
        q.from_user.id=5
        await click()
        self.assertEqual(self.shop.coins_of(1),1200)
        q.from_user.id=1
        await click()
        await click()
        self.assertEqual(self.shop.coins_of(1),700)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM orders").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT stock FROM shop_items WHERE id=2").fetchone()[0],3)

    def test_limit_and_price_in_transaction(self):
        service=importlib.import_module("services.economy")
        self.db.execute("INSERT INTO shop_items VALUES(1,'Мишка',485,1,1,51)")
        with self.assertRaises(ValueError):
            service.purchase_gift(1,"Мира",1,-1,22)
        self.db.execute("UPDATE shop_items SET stars=50")
        with self.assertRaises(ValueError):
            service.purchase_gift(1,"Мира",1,-1,22,expected=(1,"Мишка",50,450))
        self.assertEqual(service.coins_of(1),1200)
        self.assertEqual(service.purchase_gift(1,"Мира",1,-1,22)[2],500)

    def test_unlimited(self):
        service=importlib.import_module("services.economy")
        self.db.execute("INSERT INTO shop_items VALUES(1,'Мишка',485,0,1,15)")
        service.purchase_gift(1,"Мира",1,-1,21)
        service.purchase_gift(1,"Мира",1,-1,22)
        self.assertEqual(service.coins_of(1),200)
        self.assertNotIn("шт.",self.shop.panel(1)[0])
