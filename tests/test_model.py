from types import SimpleNamespace

from ci_fix_agent.model import AnthropicModel, ScriptedModel


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def fake_client(content, stop_reason="tool_use"):
    resp = SimpleNamespace(content=content, stop_reason=stop_reason)
    beta = FakeMessages(resp)
    plain = FakeMessages(resp)
    return SimpleNamespace(beta=SimpleNamespace(messages=beta), messages=plain), beta, plain


def test_anthropic_model_request_shape_and_parsing():
    content = [
        SimpleNamespace(type="thinking", thinking=""),
        SimpleNamespace(type="text", text="Reading."),
        SimpleNamespace(type="tool_use", id="toolu_1", name="read_file", input={"path": "a.py"}),
    ]
    client, beta, _ = fake_client(content)
    m = AnthropicModel(client=client)
    turn = m.respond("sys", [{"role": "user", "content": "hi"}], [{"name": "read_file"}])
    call = beta.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert call["thinking"] == {"type": "adaptive"}
    assert call["output_config"] == {"effort": "medium"}
    assert call["fallbacks"] == "default"
    assert "tool_choice" not in call
    assert turn.text == "Reading."
    assert turn.tool_calls[0].name == "read_file"
    assert turn.assistant_content == content  # thinking blocks preserved for the next turn


def test_anthropic_model_without_fallbacks_uses_plain_endpoint():
    client, beta, plain = fake_client([SimpleNamespace(type="text", text="ok")], "end_turn")
    AnthropicModel(model="claude-opus-5-5", client=client, server_fallbacks=False).respond("s", [], [])
    assert not beta.calls and plain.calls[0]["model"] == "claude-opus-5-5"


def test_refusal_or_truncation_never_runs_tools():
    content = [SimpleNamespace(type="tool_use", id="t", name="propose_patch", input={"diff": "--- a"})]
    for stop in ("refusal", "max_tokens"):
        client, _, _ = fake_client(content, stop)
        turn = AnthropicModel(client=client).respond("s", [], [])
        assert turn.tool_calls == []
        assert stop in turn.text


def test_scripted_model_resolves_patch_files(tmp_path):
    (tmp_path / "patches").mkdir()
    (tmp_path / "patches" / "fix.diff").write_text("DIFF")
    m = ScriptedModel(
        turns=[{"tool_calls": [{"name": "propose_patch", "input": {"patch_file": "patches/fix.diff"}}]}],
        base_dir=tmp_path,
    )
    turn = m.respond("s", [], [])
    assert turn.tool_calls[0].input == {"diff": "DIFF"}
    assert m.respond("s", [], []).tool_calls == []  # exhausted script gives up
