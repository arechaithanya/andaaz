import io
import json
import wave
from unittest.mock import Mock, AsyncMock

import httpx

import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.main import app
from backend.agents.recipe import Analysis, Draft, Vision, Workflow
from backend.providers.ollama_provider import OllamaStrandsAdapter, LocalModel
from backend.providers.local_recipe_provider import LocalReviewProvider
from backend.services.recipe_service import LocalTranscriber

META = dict(dish="Family", description="", mode="local")
SELECT = dict(cooking=[0], unclear=[])
STEP = dict(ingredients=[], instructions=[0], timing=[], preparation=[])


def recording(*texts):
    return dict(text=" ".join(texts), language="en",
                segments=[dict(text=t, start=i, end=i+1) for i, t in enumerate(texts)])


def job(*texts):
    return Workflow(LocalReviewProvider().extract(recording(*texts), [], META), Mock())


def reply(value):
    response = Mock()
    response.message.content = value if isinstance(value, str) else json.dumps(value)
    return response


@pytest.fixture
def runtime(monkeypatch):
    ollama = pytest.importorskip("ollama")
    pytest.importorskip("strands.models.ollama")
    monkeypatch.setattr(config, "AGENT_PROVIDER", "ollama")
    monkeypatch.setattr(config, "OLLAMA_HOST", "http://127.0.0.1:11434")
    monkeypatch.setattr(config, "OLLAMA_MODEL", "test-local")
    from backend.providers import ollama_provider
    monkeypatch.setattr(ollama_provider, "model_info", Mock(return_value={"capabilities": ["vision"]}))
    chat = AsyncMock()
    monkeypatch.setattr(ollama.AsyncClient, "chat", chat)
    return chat


def test_transcript_excludes_tentative_and_model_unclear():
    flow = job("Whisk eggs.", "Add salt.", "Cook.")
    flow.recipe.segments[1]["review"] = True
    flow.client.ask.return_value = Analysis(cooking=[0, 2], unclear=[2])
    flow.transcript()
    assert list(flow.lines) == [0] and flow.lines[0]["start"] == 0
    assert [p["id"] for p in flow.client.ask.call_args.args[1]] == [0, 2]
    assert flow.notes


def test_visual_only():
    flow = job()
    flow.frames = [(4, b"jpeg")]
    flow.client.ask.return_value = Vision(observations=[dict(frame=0, visible="pouring")])
    flow.visual()
    assert flow.visible == ["Visual only at 4s (unconfirmed): pouring"]
    assert not flow.recipe.ingredients and not flow.recipe.instructions


def test_extract_never_receives_visual_claims():
    flow = job()
    flow.visible = ["chopping"]
    flow.extract()
    flow.client.ask.assert_not_called()
    flow.lines = {0: {"text": "Whisk eggs."}}
    flow.client.ask.return_value = Draft(**STEP)
    flow.extract()
    assert flow.client.ask.call_args.args[1] == flow.passages()
    assert flow.draft.instructions == [0]


def test_validation_rejects_incorrect_labels_and_ids():
    flow = job("Welcome back.")
    flow.lines = {0: dict(text="Welcome back.", start=0)}
    flow.draft = Draft(ingredients=[0], instructions=[0, -1], timing=[0], preparation=[8])
    flow.validate()
    assert not flow.accepted and flow.notes


def test_refinement_preserves_review():
    flow = job("Whisk eggs.")
    flow.lines = {0: dict(text="Whisk eggs.", start=0)}
    flow.accepted = [("instructions", 0, "Whisk eggs.")]
    flow.refine()
    assert flow.result.instructions == ["Whisk eggs."]
    assert flow.result.quality != "High confidence"
    assert "0s" in flow.result.uncertainties[-1]


def test_graph_grounded_conflicts_and_ranges(runtime):
    t = recording("Add half a cup of milk.", "Add 2 cups of milk.", "Cook for 10 to 15 minutes.", "Add salt.")
    runtime.side_effect = [reply(dict(cooking=[0, 1, 2, 3], unclear=[])),
                           reply(dict(STEP, ingredients=[0, 1, 3], instructions=[2], timing=[2]))]
    result = OllamaStrandsAdapter().extract(t, [], META)
    assert runtime.call_count == 2
    assert [i.quantity for i in result.ingredients] == ["1/2", "2", None]
    assert result.cooking_time == "10–15 minutes"
    assert result.segments == t["segments"]
    assert "Conflicting" in str(result.validation_notes)
    assert "Quantity not specified" in str(result.validation_notes)
    assert not result.uncertainties


@pytest.mark.parametrize("bad", ["{", dict(STEP, quantity="4 cups"), dict(STEP, instructions=["0"])])
def test_invalid_model_output(runtime, bad):
    runtime.side_effect = [reply(SELECT), reply(bad)]
    result = OllamaStrandsAdapter().extract(recording("Add salt."), [], META)
    assert result.ingredients[0].quantity is None
    assert "Recipe analysis unavailable" in str(result.uncertainties)


def test_graph_video_only(runtime, tmp_path):
    cv2 = pytest.importorskip("cv2")
    import numpy as np
    frames = []
    for i in range(20):
        name = f"{i}.jpg"
        assert cv2.imwrite(str(tmp_path / name), np.full((40, 900, 3), i*10, dtype=np.uint8))
        frames.append(dict(seconds=i, filename=name))
    runtime.return_value = reply(dict(observations=[dict(frame=7, visible="steam")]))
    result = OllamaStrandsAdapter(frames, tmp_path).extract(recording(), [], META)
    runtime.assert_called_once()
    request = runtime.call_args.kwargs
    assert request["model"] == "test-local"
    images = [img for m in request["messages"] for img in m.get("images", [])]
    assert len(images) == 8
    assert cv2.imdecode(np.frombuffer(images[0], np.uint8), 1).shape[1] == 768
    assert "19s" in result.observations[-1]
    assert not result.ingredients and not result.instructions


def test_limit_counts_transient_failures(runtime, monkeypatch):
    runtime.side_effect = httpx.ReadTimeout("hidden")
    client = LocalModel()
    for _ in range(2):
        with pytest.raises(httpx.ReadTimeout):
            client.ask("task", {}, Analysis)
    with pytest.raises(RuntimeError, match="budget"):
        client.ask("task", {}, Analysis)
    assert runtime.call_count == 4


def test_api_error_sanitized(runtime, caplog):
    runtime.side_effect = ConnectionError("PRIVATE")
    result = OllamaStrandsAdapter().extract(recording("Add salt."), [], META)
    assert "Local extraction retained" in str(result.uncertainties)
    assert "PRIVATE" not in caplog.text + str(result)
    runtime.assert_called_once()


def test_telugu_uncertain_preserved(runtime):
    t = recording("ఒక కప్పు బియ్యం వేయాలి.")
    t["language"] = "te"
    t["segments"][0]["issue"] = "unclear"
    result = OllamaStrandsAdapter().extract(t, [], META)
    runtime.assert_not_called()
    assert result.original_transcript == t["text"] and result.segments == t["segments"]
    assert not result.instructions and result.quality != "High confidence"


def test_default_off():
    with TestClient(app) as client:
        assert client.post("/api/process/test", json=dict(mode="local", recipe_provider="ollama")).status_code == 422


def test_explicit_api_and_pdf(runtime, monkeypatch):
    monkeypatch.setattr(LocalTranscriber, "transcribe", lambda *args: recording("Whisk eggs."))
    runtime.side_effect = [reply(SELECT), reply(STEP)]
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        f.writeframes(bytes(32000))
    with TestClient(app) as client:
        rid = client.post("/api/upload", files={"file": ("test.wav", data.getvalue(), "audio/wav")}).json()["recording_id"]
        url = "/api/process/" + rid
        assert client.post(url, json=dict(mode="local")).status_code == 202
        status = client.get("/api/status/" + rid).json()
        assert status["state"] == "complete"
        path = "/api/recipes/" + status["recipe_id"]
        assert client.get(path).json()["instructions"] == ["Whisk eggs."]
        edited = client.put(path, json=dict(recipe_name="Edited", instructions=["Whisk gently."],
                                            corrections=["Whisk gently."])).json()
        assert edited["original_transcript"] == "Whisk eggs."
        assert edited["corrections"] == ["Whisk gently."]
        assert client.post(path + "/save").json()["saved"]
        assert client.get(path + "/pdf").content.startswith(b"%PDF")
        assert runtime.call_count == 2


def test_graph_both_modalities_at_budget(runtime, monkeypatch):
    monkeypatch.setattr("backend.providers.ollama_provider.sample", lambda *_: [(7, b"sample")])
    timeout = httpx.ReadTimeout("hidden")
    runtime.side_effect = [timeout, reply(SELECT), timeout, reply(dict(observations=[dict(frame=0, visible="steam")]))]
    result = OllamaStrandsAdapter([{}]).extract(recording("Add salt."), [], META)
    assert runtime.call_count == 4
    assert result.ingredients[0].name == "salt"
    assert "Visual only at 7s" in result.observations[-1]
    assert "Local extraction retained" in str(result.uncertainties)


def test_graph_recovers_measured_object(runtime):
    runtime.side_effect = [reply(SELECT), reply(dict(STEP, ingredients=[0]))]
    result = OllamaStrandsAdapter().extract(recording("Whisk 1/2 cup of milk."), [], META)
    assert [(i.name, i.quantity, i.unit) for i in result.ingredients] == [("milk", "1/2", "cup")]
    assert result.ingredients[0].confidence == "low"
    assert result.quality == "Needs review"


def test_graph_cannot_promote_visual_ingredients(runtime, monkeypatch):
    monkeypatch.setattr("backend.providers.ollama_provider.sample", lambda *_: [(1, b"sample")])
    runtime.side_effect = [reply(SELECT), reply(dict(observations=[dict(frame=0, visible="1 cup milk")])), reply(STEP)]
    result = OllamaStrandsAdapter([{}]).extract(recording("Whisk eggs."), [], META)
    assert runtime.call_count == 3
    assert "milk" not in str(result)
    assert result.instructions == ["Whisk eggs."]
    assert "Visual analysis unavailable" in str(result.uncertainties)


def test_graph_failure_retains_local(runtime, monkeypatch):
    monkeypatch.setattr("backend.agents.graph.execute", Mock(side_effect=RuntimeError("hidden")))
    result = OllamaStrandsAdapter().extract(recording("Add salt."), [], META)
    assert result.ingredients[0].name == "salt"
    assert "workflow unavailable" in str(result.uncertainties)
    runtime.assert_not_called()


def test_sdk_configuration(runtime):
    runtime.return_value = reply(SELECT)
    model = LocalModel()
    assert model.ask("task", {}, Analysis).cooking == [0]
    assert runtime.call_args.kwargs["format"] == Analysis.model_json_schema()
    assert runtime.call_args.kwargs["stream"] is False
    assert model.model.host == "http://127.0.0.1:11434"


def test_vision_disabled_and_oversized_evidence(runtime):
    from backend.providers.ollama_provider import model_info
    model_info.return_value = {"capabilities": ["completion"]}
    with pytest.raises(ValueError, match="Vision"):
        LocalModel().ask("test", {}, Vision, [b"image"])
    with pytest.raises(ValueError, match="limit"):
        LocalModel().ask("test", {"text": "x" * 6001}, Analysis)
    result = OllamaStrandsAdapter([{}]).extract(recording(), [], META)
    assert "manual review" in result.observations[-1]
    runtime.assert_not_called()


def test_demo_skips_ai(runtime):
    OllamaStrandsAdapter().extract(recording("Add salt."), [], dict(META, mode="demo"))
    runtime.assert_not_called()


def test_server_unavailable(runtime):
    from backend.providers.ollama_provider import model_info
    model_info.side_effect = httpx.ConnectError("offline")
    result = OllamaStrandsAdapter().extract(recording("Add salt."), [], META)
    assert result.ingredients[0].name == "salt"
    assert "workflow unavailable" in str(result.uncertainties)
    runtime.assert_not_called()


def test_no_remote_model(runtime, monkeypatch):
    from backend.providers.ollama_provider import model_info
    model_info.return_value = {"remote_host": "remote"}
    with pytest.raises(ValueError, match="Remote"):
        LocalModel()
    monkeypatch.setattr(config, "OLLAMA_HOST", "https://example.org")
    with pytest.raises(ValueError, match="local"):
        LocalModel()
    runtime.assert_not_called()


def test_strands_hindi_speech_and_gesture(runtime, tmp_path):
    cv2 = pytest.importorskip("cv2")
    import numpy as np
    from backend.services.cooking_guide import guide

    frames = []
    for i in range(12):
        filename = f"frame-{i}.jpg"
        assert cv2.imwrite(str(tmp_path / filename), np.full((64, 64, 3), i*15, dtype=np.uint8))
        frames.append(dict(seconds=i, filename=filename))
    transcript = recording("थोड़ा सा घी डालें।")
    transcript["language"] = "hi"
    transcript["segments"][0].update(start=4, end=6)

    async def inference(**kwargs):
        images = [img for msg in kwargs["messages"] for img in msg.get("images", [])]
        if images:
            levels = [round(cv2.imdecode(np.frombuffer(image, np.uint8), 1).mean()/15) for image in images]
            return reply(dict(observations=[dict(frame=levels.index(5), visible="spoonful")]))
        return reply(SELECT if runtime.await_count == 1 else dict(STEP, ingredients=[0]))

    runtime.side_effect = inference
    result = OllamaStrandsAdapter(frames, tmp_path).extract(transcript, [], META)
    assert runtime.await_count == 3
    assert result.visual_evidence == [dict(seconds=5, visible="spoonful")]
    assert guide(result, frames)[0]["photos"][-1]["cues"] == ["spoonful"]
    assert [(i.name, i.quantity) for i in result.ingredients] == [("घी", None)]
    assert result.instructions == ["थोड़ा सा घी डालें"]
