import importlib
import sqlite3
import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import telegram
from telegram.error import TelegramError


class MemberTags(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        self.addCleanup(db.close)
        self.now = 1000000
        env = patch.dict(sys.modules, {
            "database.db": NS(db=db),
            "database.state": NS(state_get=lambda k: None),
            "config": NS(CHAT_ID=-1, OWNER_ID="9", OWNER_USERNAME="owner",
                         HTML="HTML", NOPREV=None, ALLOWED={-1}, BOT_VERSION=238),
            "core.utils": NS(is_owner=lambda u: u.id==9, esc=str, disp=str, urow=lambda x:None, touch=lambda u:None),
            "core.ranks":NS(need=lambda k:lambda f:f), "core.logger": NS(log=None),
            "core.helpers":NS(reply=None), "handlers.miniapp":NS(claim_from_start=None),
            "content.texts":NS(ADMIN_HELP="",HELP_TEXT="",START_TEXT="hello"),
            "services.telegraph":NS(telegraph_sync=None),
            "services.vip":NS(STAR="⭐",stars_add=None, stars_of=None)
        })
        env.start()
        self.addCleanup(env.stop)
        t = patch("time.time", side_effect=lambda:self.now)
        t.start()
        self.addCleanup(t.stop)
        # Clear cached submodule bindings between isolated SQLite runs.
        for package in ("services","handlers"):
            mod=importlib.import_module(package)
            for name in ("member_tags","payments","menu","basic"):
                if hasattr(mod,name):
                    delattr(mod,name)
                sys.modules.pop(package+"."+name,None)
        self.s = importlib.import_module("services.member_tags")
        self.h = importlib.import_module("handlers.member_tags")
        self.s.setup()
        self.s.setup()
        self.me = NS(id=5)
        self.member = NS(status="member", tag="Старый")
        self.admin = NS(can_manage_tags=True)
        self.bot = NS(id=12,username="sample_bot",send_invoice=AsyncMock(),send_message=AsyncMock(),
                      set_chat_member_tag=AsyncMock(return_value=True),refund_star_payment=AsyncMock(return_value=True),
                      get_chat_member=AsyncMock(side_effect=lambda cid, uid:self.admin if uid==12 else self.member))
        self.ctx=NS(bot=self.bot, user_data={}, args=[])
        chat=NS(type="private",id=5)
        self.m = NS(text="⭐ Донат", reply_text=AsyncMock(),reply_to_message=None,chat=chat)
        self.up=NS(effective_user=self.me,effective_chat=chat,effective_message=self.m)
        self.up.callback_query=NS(message=self.m,from_user=self.me,answer=AsyncMock(),data="mytag:buy:7д")

    def order(self, term="7д"):
        return self.s.create(5,-1,term,"Вишня","Старый")

    def prepare(self, term="7д"):
        row=self.order(term)
        token=row["token"]
        self.assertTrue(self.s.checkout(token,5,"XTR",row["xtr"],-1))
        self.m.successful_payment=NS(invoice_payload="mytag:"+token,telegram_payment_charge_id="tx1",
                                     currency="XTR",total_amount=row["xtr"])
        return token

    async def test_real_private_menu_url_and_invoice(self):
        main=importlib.import_module("handlers.basic")
        menu=importlib.import_module("handlers.menu")
        self.assertEqual(menu.menu_kb().keyboard[-1][0].text,"⭐ Донат")
        await menu.private_menu(self.up,self.ctx)
        kb=self.m.reply_text.await_args.kwargs["reply_markup"]
        self.assertEqual(kb.inline_keyboard[0][0].url,"https://t.me/sample_bot?start=mytag")
        self.ctx.args=["mytag"]
        await main.cmd_start(self.up,self.ctx)
        self.assertEqual(len(self.m.reply_text.await_args.kwargs["reply_markup"].inline_keyboard),4)
        await self.h.callback(self.up,self.ctx)
        self.m.text="Вишня"
        await menu.private_menu(self.up,self.ctx)
        kw=self.bot.send_invoice.await_args.kwargs
        self.assertEqual((kw["currency"],kw["prices"][0].amount,kw["chat_id"]),("XTR",49,5))
        pay=importlib.import_module("handlers.payments")
        self.up.pre_checkout_query=NS(invoice_payload=kw["payload"],from_user=self.me,
                                     total_amount=49,currency="XTR",answer=AsyncMock())
        await pay.on_precheckout(self.up,self.ctx)
        self.up.pre_checkout_query.answer.assert_awaited_once_with(ok=True)
        self.m.successful_payment=NS(invoice_payload=kw["payload"],telegram_payment_charge_id="tx",
                                     currency="XTR",total_amount=49)
        await pay.on_paid(self.up,self.ctx)
        self.assertEqual(self.s.current(5),"Вишня")

    async def test_prices(self):
        self.m.text="цена тег 7д 80"
        self.assertFalse(await self.h.private_text(self.up,self.ctx))
        self.assertEqual(self.s.price("7д"),49)
        self.me.id=self.m.chat.id=9
        await self.h.private_text(self.up,self.ctx)
        self.assertEqual(self.s.price("7д"),80)
        self.up.callback_query.data="mytag:edit:7д"
        await self.h.callback(self.up,self.ctx)
        self.m.text="95"
        await self.h.private_text(self.up,self.ctx)
        self.assertEqual(self.s.price("7д"),95)
        for val in [0,-5,1.5,10001]:
            with self.assertRaises(ValueError):
                self.s.set_price("7д",val)

    async def test_validation(self):
        for bad in ("аД мин","moderaTor","oWner","💎","<b>x</b>","0123456","Т"*17,"Аdmin"):
            with self.assertRaises(ValueError):
                self.s.validate(bad)
        self.assertEqual(self.s.validate("  Зимний   лес "), "Зимний лес")

    async def test_no_access(self):
        self.admin.can_manage_tags=False
        await self.h.callback(self.up,self.ctx)
        self.m.text="Вишня"
        await self.h.private_text(self.up,self.ctx)
        self.bot.send_invoice.assert_not_awaited()

    async def test_checkout(self):
        t=self.order()["token"]
        for args in ((6,"XTR",49,-1),(5,"EUR",49,-1),(5,"XTR",48,-1),(5,"XTR",49,-2)):
            self.assertFalse(self.s.checkout(t,*args))
        self.s.set_price("7д",56)
        self.assertFalse(self.s.checkout(t,5,"XTR",49,-1))
        t=self.order()["token"]
        self.now+=901
        self.assertFalse(self.s.checkout(t,5,"XTR",56,-1))

    async def test_paid_once(self):
        t=self.prepare()
        self.assertFalse(self.s.checkout(t,5,"XTR",49,-1))
        await self.h.paid(self.up,self.ctx)
        await self.h.paid(self.up,self.ctx)
        self.bot.set_chat_member_tag.assert_awaited_once_with(-1,5,"Вишня")
        self.assertEqual(self.bot.send_message.await_args_list[0].args[0],9)
        self.assertEqual(self.s.current(5),"Вишня")
        with self.assertRaises(ValueError):
            self.order()
        self.member.tag="Вишня"
        self.now+=7*86400
        await self.h.tick(self.bot)
        self.bot.set_chat_member_tag.assert_awaited_with(-1,5,"Старый")
        self.assertEqual(self.s.current(5),"")

    async def test_permanent(self):
        self.prepare("навсегда")
        await self.h.paid(self.up,self.ctx)
        self.now+=800*86400
        await self.h.tick(self.bot)
        self.assertEqual(self.s.current(5),"Вишня")

    async def test_never_overwrite_later_tag(self):
        self.prepare("30д")
        await self.h.paid(self.up,self.ctx)
        self.now+=30*86400
        self.member.tag="Новый"
        await self.h.tick(self.bot)
        self.bot.set_chat_member_tag.assert_awaited_once()
        self.assertFalse(self.s.busy(5))

    async def test_refund(self):
        token=self.prepare()
        self.bot.set_chat_member_tag.side_effect=TelegramError("Forbidden")
        await self.h.paid(self.up,self.ctx)
        await self.h.paid(self.up,self.ctx)
        self.bot.refund_star_payment.assert_awaited_once_with(5,"tx1")
        self.assertEqual(self.s.get(token)["status"],"refunded")

    async def test_unknown_payment(self):
        self.prepare()
        self.m.successful_payment.total_amount=1
        await self.h.paid(self.up,self.ctx)
        await self.h.paid(self.up,self.ctx)
        self.bot.set_chat_member_tag.assert_not_awaited()
        self.bot.refund_star_payment.assert_awaited_once()

    async def test_failed_refund_reported(self):
        t=self.prepare()
        self.admin.can_manage_tags=False
        self.bot.refund_star_payment.side_effect=TelegramError("offline")
        await self.h.paid(self.up,self.ctx)
        self.assertEqual(self.s.get(t)["status"],"review")
        self.assertTrue(self.s.busy(5))
        self.assertIn("проверка",self.bot.send_message.await_args_list[0].args[1])

    async def test_crash_recovery(self):
        t=self.prepare()
        self.s.receive(t,5,"XTR",49,"tx1",-1)
        self.member.tag="Вишня"
        self.now+=121
        await self.h.tick(self.bot)
        self.assertEqual(self.s.current(5),"Вишня")
        self.bot.refund_star_payment.assert_not_awaited()

    async def test_donat_deeplink_and_navigation(self):
        main=importlib.import_module("handlers.basic")
        self.ctx.args=["donat"]
        await main.cmd_start(self.up,self.ctx)
        kb=self.m.reply_text.await_args.kwargs["reply_markup"]
        self.assertEqual(len(kb.inline_keyboard),2)
        await self.h.callback(self.up,self.ctx)
        self.m.text="📋 Команды"
        self.assertFalse(await self.h.private_text(self.up,self.ctx))
        self.assertNotIn("tag_step",self.ctx.user_data)
        self.bot.send_invoice.assert_not_awaited()

    async def test_expiry_retry(self):
        token=self.prepare()
        await self.h.paid(self.up,self.ctx)
        self.member.tag="Вишня"
        self.now+=7*86400
        self.bot.set_chat_member_tag.side_effect=TelegramError("offline")
        await self.h.tick(self.bot)
        await self.h.tick(self.bot)
        self.assertEqual(self.bot.set_chat_member_tag.await_count,2)
        self.now+=61
        self.bot.set_chat_member_tag.side_effect=None
        await self.h.tick(self.bot)
        self.assertEqual(self.s.get(token)["status"],"ended")

    async def test_price_change_at_checkout(self):
        token=self.order()["token"]
        self.s.set_price("7д",100)
        self.assertFalse(self.s.checkout(token,5,"XTR",49,-1))
        self.assertFalse(self.s.checkout(token,5,"XTR",100,-1))

    async def test_timeout_after_install(self):
        token=self.prepare()
        def install(*args):
            self.member.tag="Вишня"
            raise TelegramError("timeout")
        self.bot.set_chat_member_tag.side_effect=install
        await self.h.paid(self.up,self.ctx)
        self.assertEqual(self.s.get(token)["status"],"active")
        self.bot.refund_star_payment.assert_not_awaited()
