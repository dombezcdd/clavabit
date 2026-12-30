import importlib
import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch, AsyncMock
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import BadRequest, TimedOut


class Cover(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        old_keys = K([[B("Крокодил",callback_data="party:start:croc")]])
        mock = patch.dict(sys.modules, {
            "config": NS(CHAT_ID=-1,BOT_VERSION=238,ALLOWED={-1},HTML="HTML",NOPREV=None,CHAT_TAG="@sample_chat"),
            "content.texts": NS(ADMIN_HELP="",HELP_TEXT="",START_TEXT="Привет"),
            "core.helpers": NS(reply=None), "core.logger": NS(log=None),
            "core.ranks": NS(need=lambda k:lambda fn:fn,rank_of=None),
            "core.utils": NS(esc=str,disp=str), "database.state": NS(state_get=lambda k:None),
            "database.db": NS(db=None), "handlers.member_tags":NS(private_text=AsyncMock(return_value=False)),
            "services.telegraph": NS(telegraph_sync=None),
            "handlers.minigames":NS(GAMES={},GAME_LIST_WORDS={"мини игры"},GAME_STOP_WORDS=set(),
                                     games_kb=lambda:old_keys,game_launch=None),
            "handlers.miniapp":NS(claim_from_start=None), "handlers.phrase": NS(TITLE="Продолжи фразу",board=None,invite=None),
            "services.phrase": NS(Phrase=None,next_opening=None),
            "services.party": NS(LABELS={},MAX_PLAYERS=8,Party=None,normal=str.casefold)})
        mock.start()
        self.addCleanup(mock.stop)
        self.cover=importlib.import_module("handlers.game_cover")
        self.cover._file_ids.clear()
        self.menu=importlib.import_module("handlers.menu")
        self.party=importlib.import_module("handlers.party")
        self.user=NS(id=6,is_bot=False)
        self.chat=NS(id=6,type="private")
        self.bot=NS(id=23,username="sample_bot")
        self.sent=NS(animation=NS(file_id="telegram_file"))
        self.msg=NS(get_bot=lambda:self.bot,chat=self.chat,text="🎮 Мини-игры",
                    reply_animation=AsyncMock(return_value=self.sent),reply_text=AsyncMock(),
                    reply_to_message=None,sender_chat=None,forward_origin=None,via_bot=None)
        self.up=NS(effective_message=self.msg,effective_chat=self.chat,effective_user=self.user)
        self.context=NS(user_data={},bot=self.bot)

    async def test_private(self):
        for text in ("🎮 Мини-игры","мини игры","миниигры"):
            self.msg.text=text
            await self.menu.private_menu(self.up,self.context)
        self.assertEqual(self.msg.reply_animation.await_count,3)
        self.msg.reply_text.assert_not_awaited()
        calls=self.msg.reply_animation.await_args_list
        self.assertEqual(calls[0].kwargs["animation"].name,str(self.cover.VIDEO))
        self.assertEqual(calls[1].kwargs["animation"],"telegram_file")
        keys=calls[0].kwargs["reply_markup"].inline_keyboard
        self.assertEqual(keys[0][0].callback_data,"gamesinfo:list")
        self.assertEqual(keys[1][0].url,"https://t.me/sample_chat")
        self.up.callback_query=NS(message=self.msg,from_user=self.user,answer=AsyncMock())
        await self.cover.rules(self.up,self.context)
        self.assertEqual(self.msg.reply_text.await_args.args[0],self.menu.SECTION_GAMES)

    async def test_group(self):
        self.chat.type="supergroup"
        self.chat.id=-1
        self.assertTrue(await self.party.handle_party(self.up,self.context,"мини игры"))
        params=self.msg.reply_animation.await_args.kwargs
        self.assertNotIn("caption",params)
        self.assertEqual([x[0].callback_data for x in params["reply_markup"].inline_keyboard],
                         ["party:start:phrase","party:start:croc"])
        self.msg.reply_text.assert_not_awaited()
        self.chat.id=-2
        self.assertFalse(await self.party.handle_party(self.up,self.context,"мини игры"))

    async def test_stale(self):
        self.cover._file_ids[23,"minigames.mp4"]="bad"
        self.msg.reply_animation.side_effect=[BadRequest("wrong file identifier"),self.sent]
        await self.menu.private_menu(self.up,self.context)
        self.assertEqual(self.cover._file_ids[23,"minigames.mp4"],"telegram_file")
        self.assertEqual(self.msg.reply_animation.await_count,2)

    async def test_fallback(self):
        with patch.object(self.cover,"VIDEO",self.cover.VIDEO.with_name("absent.mp4")):
            await self.menu.private_menu(self.up,self.context)
        self.assertEqual(self.msg.reply_text.await_args.args[0],self.menu.SECTION_GAMES)

    async def test_network_uncertain(self):
        self.msg.reply_animation.side_effect=TimedOut()
        with self.assertRaises(TimedOut):
            await self.menu.private_menu(self.up,self.context)
        self.msg.reply_text.assert_not_awaited()

    async def test_main_menu(self):
        main=importlib.import_module("handlers.basic")
        await main.cmd_start(self.up,self.context)
        params=self.msg.reply_animation.await_args.kwargs
        self.assertEqual(params["caption"],"Привет")
        self.assertTrue(params["animation"].name.endswith("menu.mp4"))
        self.assertEqual(params["reply_markup"],self.menu.menu_kb())
        self.msg.text="меню"
        await self.menu.private_menu(self.up,self.context)
        self.assertEqual(self.msg.reply_animation.await_args.kwargs["animation"],"telegram_file")
        self.msg.text="мини игры"
        await self.menu.private_menu(self.up,self.context)
        self.assertTrue(self.msg.reply_animation.await_args.kwargs["animation"].name.endswith("minigames.mp4"))

    async def test_menu_group(self):
        self.chat.type="supergroup"
        self.chat.id=-1
        await importlib.import_module("handlers.basic").cmd_menu(self.up,self.context)
        kb=self.msg.reply_animation.await_args.kwargs["reply_markup"]
        self.assertEqual(kb.inline_keyboard[0][0].url,"https://t.me/sample_bot?start=menu")
