"""/compact: what the agent gets, the reply, idle sessions, resume after a restart, bots without it. No network."""
import asyncio
from types import SimpleNamespace

from telegram_bridge import bridge
from telegram_bridge.runner import RunStats
from test_resume import make


def send(s, arg=""):
    """Send /compact and run what it queued. Returns the texts of direct replies to the command."""
    direct = []

    async def reply_text(t, **kw):
        direct.append(t)

    async def go():
        msg = SimpleNamespace(reply_text=reply_text, message_id=9)
        await s.command(SimpleNamespace(effective_message=msg), "compact", arg, 5, 5)
        while not s.queue.empty():
            chat, _uid, item = s.queue.get_nowait()
            await s.run_one(chat, item)
    asyncio.run(go())
    return direct


def script(s, seen, final="", compacted=True):
    async def run(prompt, session_id=None, on_event=None):
        seen.append((prompt, session_id))
        s.runner.stats = RunStats(compacted=compacted)
        return final, session_id, False
    s.runner.run = run


def with_session(s, tokens=84000, last=None):
    s.sessions[5] = "sid"
    s.ctx[5] = {"tokens": tokens, "window": 200000, "pct": 42, "warned": [], "trimmed": False, "last": last or s.wall()}


def test_compacts_the_session_with_instructions(tmp_path):
    s, seen = make(tmp_path), []
    with_session(s)
    s.voice_on.add(5)   # the voice note must not end up in the summary instructions
    s.voice_cfg = None
    script(s, seen)
    send(s, "keep the open tasks")
    assert seen == [("/compact keep the open tasks", "sid")]
    assert "compacted (it had ~84k tokens)" in s.app.bot.sent[-1][1]
    assert s.sessions[5] == "sid" and s.context_status(5) == []   # the old size is not shown as the current one


def test_idle_session_is_compacted_not_replaced(tmp_path):
    s, seen = make(tmp_path), []
    with_session(s, last=s.wall() - 5 * 3600)
    s.cfg = {**s.cfg, "idle_new_session_minutes": 60, "idle_new_session_tokens": 30000}
    assert s.idle_reset_due(5)
    script(s, seen)
    send(s)
    assert seen == [("/compact", "sid")] and not s.parked


def test_refusal_of_the_agent_is_passed_on(tmp_path):
    s, seen = make(tmp_path), []
    with_session(s)
    script(s, seen, final="Not enough messages to compact.", compacted=False)
    send(s)
    assert s.app.bot.sent[-1][1] == "Not enough messages to compact." and s.ctx[5]["tokens"] == 84000


def test_without_a_session_nothing_runs(tmp_path):
    s, seen = make(tmp_path), []
    script(s, seen)
    send(s)
    assert not seen and s.app.bot.sent == [(5, "Nothing to compact yet.")]


def test_resumed_after_a_restart_it_is_still_a_compact(tmp_path):
    s = make(tmp_path)
    s.sessions[5] = "sid"
    record = s.record(5, 5, {"mode": "compact", "prompt": "/compact keep x"})
    item = s.item_from(record, resumed=True)
    assert (item["mode"], item["prompt"], item["session_id"]) == ("compact", "/compact keep x", "sid")


def test_local_model_bot_has_no_compact(tmp_path):
    s = make(tmp_path, bot="qwen")
    assert send(s)[0].startswith("Unknown command") and s.queue.empty()
    assert not any(c == "compact" for c, _ in bridge.commands_for(s.cfg))
