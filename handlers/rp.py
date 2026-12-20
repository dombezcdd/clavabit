# -*- coding: utf-8 -*-
"""РП-действия."""

from types import SimpleNamespace

from content.data import RP, RP_API
from core.helpers import reply, target_user
from core.utils import disp, link, urow
from services.media import send_with_pic
from services.relations import REL_GAIN, REL_PIC, ea, offended_block, pair_of, partner_of, rel_add


# ============================ ОБЫЧНЫЕ СООБЩЕНИЯ ============================
async def handle_rp(update, context, key, dot=False):
    me = update.effective_user
    if dot:
        pr = pair_of(me.id)
        if not pr:
            return await reply(update, "У тебя пока нет пары 💔 Сначала: «предложить отношения @юз». "
                                       f"А обычное «{key} @юз» работает без пары.")
        pid = partner_of(pr, me.id)
        prow = urow(pid)
        other = SimpleNamespace(id=pid, username=(prow["username"] if prow else None), is_bot=False,
                                full_name=(prow["name"] if prow else str(pid)))
    else:
        other = target_user(update)
    if not other:
        return await reply(update, f"Напиши «{key} @юзернейм» или ответь словом «{key}» на сообщение человека")
    if other.id == me.id:
        return await reply(update, "Давай лучше кого-нибудь другого 🙂")
    if offended_block(me.id, other.id):
        return await reply(update, "🙁 Ваша половинка обижена на вас, все действия недоступны.")
    tpl, emoji = RP[key]
    text = (emoji + " " + tpl.format(a=link(me.id, disp(me)), b=link(other.id, disp(other)))).replace("(а)", ea(me.id))
    actions = [key]
    gain = REL_GAIN.get(key) if dot else None
    if gain:
        res = rel_add(me.id, other.id, gain, key)
        if res is not None:
            add, sparks = res
            text += (f"\n🔥 +{add} искр (всего {sparks})" if add
                     else "\n🔥 На сегодня лимит искр от действий набран")
            if key in REL_PIC:
                actions.insert(0, "отн:" + REL_PIC[key])
    from services.pair_actions import record
    record(me.id, other.id, key)
    await send_with_pic(context.bot, update.effective_chat.id, text, actions,
                        reply_to=update.effective_message.message_id, api_cat=RP_API.get(key), anime=True)
