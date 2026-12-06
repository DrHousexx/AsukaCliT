"""Pruebas sin red: simulan las APIs de OpenAI y Anthropic.

Ejecutar desde la raíz del proyecto:  python -m unittest -v
"""
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from core import storage
from core.api_client import APIClient, APIError
from core.assistant import Assistant, build_context

SETTINGS = {
    "provider": "openai",
    "openai_key": "sk-test",
    "openai_model": "gpt-test",
    "anthropic_key": "ak-test",
    "anthropic_model": "claude-test",
    "user_name": "Test",
    "context_messages": 10,
    "max_tokens": 512,
    "timeout": 10.0,
    "max_retries": 2,
}


def sse(events):
    """Convierte [(event, data_dict_o_str), ...] en un cuerpo SSE."""
    out = []
    for name, data in events:
        if name:
            out.append(f"event: {name}")
        out.append("data: " + (data if isinstance(data, str) else json.dumps(data)))
        out.append("")
    return ("\n".join(out) + "\n").encode()


def openai_body(chunks, finish="stop"):
    events = [(None, {"choices": [{"delta": {"role": "assistant"}, "finish_reason": None}]})]
    for c in chunks:
        events.append((None, {"choices": [{"delta": {"content": c}, "finish_reason": None}]}))
    events.append((None, {"choices": [{"delta": {}, "finish_reason": finish}]}))
    events.append((None, {"choices": [], "usage": {"prompt_tokens": 42, "completion_tokens": 7}}))
    events.append((None, "[DONE]"))
    return sse(events)


def anthropic_body(chunks, stop="end_turn"):
    events = [
        ("message_start", {"type": "message_start", "message": {"usage": {"input_tokens": 30, "output_tokens": 1}}}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ("ping", {"type": "ping"}),
    ]
    for c in chunks:
        events.append(("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                "delta": {"type": "text_delta", "text": c}}))
    events += [
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop}, "usage": {"output_tokens": 9}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    return sse(events)


class Recorder:
    """Transporte falso: responde en orden y guarda las peticiones."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        status, body = self.responses.pop(0)
        return httpx.Response(status, content=body, headers={"content-type": "text/event-stream"})


def make_client(provider, *responses):
    rec = Recorder(*responses)
    client = APIClient({**SETTINGS, "provider": provider}, transport=httpx.MockTransport(rec), sleep=lambda s: None)
    return client, rec


def collect(client, messages=None):
    events = list(client.stream(messages or [{"role": "user", "content": "hola"}], "sys"))
    text = "".join(e.text for e in events if e.type == "text")
    return text, events[-1]


class StreamingTests(unittest.TestCase):
    def test_openai_stream(self):
        client, rec = make_client("openai", (200, openai_body(["Hola", ", ", "baka"])))
        text, done = collect(client)
        self.assertEqual(text, "Hola, baka")
        self.assertEqual((done.type, done.stop_reason, done.input_tokens, done.output_tokens), ("done", "end", 42, 7))
        payload = json.loads(rec.requests[0].content)
        self.assertTrue(payload["stream"])
        self.assertEqual(payload["messages"][0], {"role": "system", "content": "sys"})
        self.assertEqual(payload["max_completion_tokens"], 512)

    def test_anthropic_stream(self):
        client, rec = make_client("anthropic", (200, anthropic_body(["Ho", "la"])))
        text, done = collect(client)
        self.assertEqual(text, "Hola")
        self.assertEqual((done.stop_reason, done.input_tokens, done.output_tokens), ("end", 30, 9))
        req = rec.requests[0]
        self.assertEqual(req.headers["x-api-key"], "ak-test")
        self.assertEqual(json.loads(req.content)["system"], "sys")

    def test_max_tokens_normalized(self):
        client, _ = make_client("openai", (200, openai_body([], finish="length")))
        text, done = collect(client)
        self.assertEqual((text, done.stop_reason), ("", "max_tokens"))
        client, _ = make_client("anthropic", (200, anthropic_body(["x"], stop="max_tokens")))
        self.assertEqual(collect(client)[1].stop_reason, "max_tokens")

    def test_retry_on_overload_then_success(self):
        err = json.dumps({"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}).encode()
        client, rec = make_client("anthropic", (529, err), (200, anthropic_body(["ok"])))
        self.assertEqual(collect(client)[0], "ok")
        self.assertEqual(len(rec.requests), 2)

    def test_auth_error_is_readable_and_not_retried(self):
        err = json.dumps({"error": {"message": "Incorrect API key provided", "code": "invalid_api_key"}}).encode()
        client, rec = make_client("openai", (401, err))
        with self.assertRaises(APIError) as ctx:
            collect(client)
        self.assertIn("API key inválida", str(ctx.exception))
        self.assertIn("Incorrect API key provided", str(ctx.exception))
        self.assertEqual(len(rec.requests), 1)

    def test_openai_insufficient_quota_not_retried(self):
        err = json.dumps({"error": {"message": "quota", "code": "insufficient_quota"}}).encode()
        client, rec = make_client("openai", (429, err))
        with self.assertRaises(APIError) as ctx:
            collect(client)
        self.assertIn("Sin saldo", str(ctx.exception))
        self.assertEqual(len(rec.requests), 1)

    def test_cut_stream_raises(self):
        body = sse([(None, {"choices": [{"delta": {"content": "a medias"}, "finish_reason": None}]})])
        client, rec = make_client("openai", (200, body))
        with self.assertRaises(APIError):
            collect(client)
        self.assertEqual(len(rec.requests), 1)  # ya había texto: no se reintenta

    def test_anthropic_midstream_error(self):
        body = sse([("message_start", {"type": "message_start", "message": {"usage": {}}}),
                    ("error", {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}})])
        client, rec = make_client("anthropic", (200, body), (200, anthropic_body(["bien"])))
        self.assertEqual(collect(client)[0], "bien")


class ContextTests(unittest.TestCase):
    def test_starts_with_user_and_alternates(self):
        history = [
            {"role": "assistant", "content": "huérfano"},
            {"role": "user", "content": "q1"},
            {"role": "assistant", "content": ""},
            {"role": "user", "content": "q2"},
            {"role": "assistant", "content": "a2"},
        ]
        msgs = build_context(history, "q3")
        self.assertEqual(msgs[0]["role"], "user")
        roles = [m["role"] for m in msgs]
        self.assertTrue(all(a != b for a, b in zip(roles, roles[1:])))
        self.assertEqual(msgs[0]["content"], "q1\n\nq2")
        self.assertEqual(msgs[-1], {"role": "user", "content": "q3"})


class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = storage.DB_PATH
        storage.DB_PATH = Path(self.tmp.name) / "t.db"

    def tearDown(self):
        storage.DB_PATH = self.old_db
        self.tmp.cleanup()

    def _assistant(self, provider, *responses):
        rec = Recorder(*responses)
        a = Assistant({**SETTINGS, "provider": provider}, transport=httpx.MockTransport(rec))
        a.client._sleep = lambda s: None
        return a, rec

    def test_saves_after_success_and_sends_context(self):
        a, rec = self._assistant("anthropic", (200, anthropic_body(["uno"])), (200, anthropic_body(["dos"])))
        self.assertEqual(a.ask("p1"), "uno")
        self.assertEqual(a.ask("p2"), "dos")
        sent = json.loads(rec.requests[1].content)["messages"]
        self.assertEqual([m["content"] for m in sent], ["p1", "uno", "p2"])
        self.assertEqual(len(storage.get_history()), 4)

    def test_empty_answer_not_saved(self):
        a, _ = self._assistant("openai", (200, openai_body([], finish="length")))
        self.assertEqual(a.ask("p"), "")
        self.assertEqual(storage.get_history(), [])

    def test_interrupted_answer_not_saved(self):
        a, _ = self._assistant("openai", (200, openai_body(["a", "b", "c"])))
        gen = a.ask_stream("p")
        next(gen)
        gen.close()  # lo mismo que pasa con Ctrl+C
        self.assertEqual(storage.get_history(), [])

    def test_odd_context_limit_works_with_anthropic(self):
        a, rec = self._assistant("anthropic", *[(200, anthropic_body([f"r{i}"])) for i in range(4)])
        a.context_limit = 5
        for i in range(4):
            a.ask(f"p{i}")
        sent = json.loads(rec.requests[-1].content)["messages"]
        self.assertEqual(sent[0]["role"], "user")


class UiTests(unittest.TestCase):
    def test_history_with_brackets_does_not_crash(self):
        from io import StringIO
        from rich.console import Console
        from interface import terminal
        old = terminal.console
        terminal.console = Console(file=StringIO(), width=40)
        try:
            terminal.print_history([{"role": "user", "content": "cierra [/bold] y [red]x", "created_at": "hoy"}])
            terminal.print_error("lista [1, 2] [/x]")
            out = terminal.console.file.getvalue()
        finally:
            terminal.console = old
        self.assertIn("[red]x", out)
        self.assertIn("[/x]", out)


class AvatarTests(unittest.TestCase):
    def test_frames_load_and_same_size(self):
        from interface.avatar import AVATAR_FILES, load_frames
        for path in AVATAR_FILES:
            frames = load_frames(path)
            self.assertTrue({"idle", "blink", "talk_1", "talk_2", "talk_3"} <= set(frames), path)
            sizes = {(len(rows), len(rows[0])) for rows in frames.values()}
            self.assertEqual(len(sizes), 1, path)
            self.assertTrue(all(len(r) == len(rows[0]) for rows in frames.values() for r in rows), path)

    def test_always_shown_regardless_of_screen(self):
        from rich.console import Console
        from interface.avatar import Avatar
        a = Avatar.from_files()
        for w, h in [(88, 53), (88, 30), (42, 20), (30, 12)]:
            self.assertTrue(a.fits(Console(width=w, height=h)))

    def test_small_screen_does_not_crash(self):
        from io import StringIO
        from rich.console import Console
        from core.api_client import StreamEvent
        from interface.avatar import Avatar
        from interface.stream_view import StreamView
        con = Console(file=StringIO(), width=40, height=18, force_terminal=True)
        with StreamView(con, Avatar.from_files()) as view:
            view.on_text("linea\n\n" * 30)
            view.on_done(StreamEvent("done", stop_reason="end"))
        self.assertIn("▀▄▄▀", con.file.getvalue())

    def test_talks_while_text_arrives_then_rests(self):
        from interface.avatar import Avatar
        a = Avatar.from_files()
        for v in a.variants:
            a.last_text = 100.0
            talking = [a.current(v, 100.0 + i / 6) for i in range(2)]
            self.assertTrue(all(f != v.frames["idle"] for f in talking))
            self.assertEqual(a.current(v, 101.0), v.frames["idle"])

    def test_stream_view_with_avatar_renders(self):
        from io import StringIO
        from rich.console import Console
        from core.api_client import StreamEvent
        from interface.avatar import Avatar
        from interface.stream_view import StreamView
        con = Console(file=StringIO(), width=85, height=60, force_terminal=True)
        with StreamView(con, Avatar.from_files()) as view:
            view.on_text("Hola **baka**")
            view.on_done(StreamEvent("done", stop_reason="end", input_tokens=5, output_tokens=2))
        out = con.file.getvalue()
        self.assertIn("baka", out)
        self.assertIn("▀▄▄▀", out)
        self.assertIn("tokens", out)


if __name__ == "__main__":
    unittest.main()
