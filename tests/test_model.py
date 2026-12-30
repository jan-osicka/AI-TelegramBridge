"""/model: validation, the arguments the agent gets, persistence, bots without it. No network."""
import asyncio
import sys
from types import SimpleNamespace

from telegram_bridge import bridge
from telegram_bridge.runner import Runner
from telegram_bridge.state import StateStore
from test_frontend import make, run_task, script_run


def cmd(s, arg=""):
    sent = []

    async def reply_text(t, **kw):
        sent.append(t)
    asyncio.run(s.command(SimpleNamespace(effective_message=SimpleNamespace(reply_text=reply_text)), "model", arg, 5, 5))
    return sent[0]


def test_choice_reaches_the_run_and_default_goes_back():
    s = make()
    s.cfg["model_args"] = ["--settings", "{}"]
    script_run(s)
    run_task(s)
    assert s.runner.extra_args == []   # never used /model: the command line stays as configured
    assert "sonnet, high effort" in cmd(s, "Sonnet HIGH")
    run_task(s)
    assert s.runner.extra_args == ["--model", "sonnet", "--effort", "high", "--settings", "{}"]
    cmd(s, "haiku")
    run_task(s)
    assert s.runner.extra_args == ["--model", "haiku", "--settings", "{}"]
    cmd(s, "default")
    run_task(s)
    assert s.runner.extra_args == ["--model", "default"]


def test_bad_input_changes_nothing():
    s = make()
    cmd(s, "opus")
    for bad in ("gpt", "high", "sonnet banana", "sonnet high extra", "default high", "--dangerous"):
        assert cmd(s, bad).startswith("Usage"), bad
    assert s.models == {5: ["opus"]}


def test_show_names_the_model_that_answered():
    s = make()
    assert cmd(s).startswith("Model: default\nUsage")
    s.runner.stats.model = "claude-opus-5-6"
    assert "Last answer: claude-opus-5-6" in cmd(s)


def test_choice_survives_restart_and_exit(tmp_path):
    store = StateStore(tmp_path / "s.json")
    s = make(store=store)
    cmd(s, "sonnet low")
    s.reset_session(5)
    assert make(store=store).models == {5: ["sonnet", "low"]}


def test_local_model_bot_has_no_model_command():
    s = make("qwen")
    assert cmd(s, "sonnet").startswith("Unknown command") and not s.models
    assert not any(c == "model" for c, _ in bridge.commands_for(s.cfg))
    assert any(c == "model" for c, _ in bridge.commands_for(make().cfg))


def test_runner_puts_extra_args_on_the_command_line():
    r = Runner({"command": sys.executable, "args": ["-c", "import sys; sys.exit(' '.join(sys.argv[1:]))"]}, ".")
    r.extra_args = ["--model", "sonnet"]
    assert "--model sonnet" in asyncio.run(r.run("hi"))[0]
