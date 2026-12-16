import pytest
from kserve.errors import InvalidInput
from serving.kserve_model import MODEL_VERSION, SentimentKServeModel
from serving.model_loader import LoadedModelWrapper

def make_stub_model() -> SentimentKServeModel:
    model = SentimentKServeModel("sentiment-classifier")

    def fake_classifier(inputs: list[str]) -> list[dict]:
        return [{"label": "POSITIVE", "score": 0.991234} for _ in inputs]

    model.model_wrapper = LoadedModelWrapper(
        predict_fn=fake_classifier,
        model_name="sentiment-classifier",
        model_source="stub",
        resolved_version=MODEL_VERSION,
        sha256_verified=True,
    )
    model.model_version = MODEL_VERSION
    model.ready = True
    return model

def test_preprocess_extracts_clean_text():
    model = make_stub_model()
    extracted = model.preprocess(
        {"instances": [{"text": "  KServe unit test  "}, {"text": "Second item"}]}
    )
    assert extracted == ["KServe unit test", "Second item"]

@pytest.mark.parametrize(
    "bad_payload",
    [
        {"instances": [{"text": ""}]},
        {"instances": [{"text": "   \t\n  "}]},
        {"instances": [{"text": "a" * 513}]},
        {"instances": []},
        {},
    ],
)
def test_preprocess_rejects_invalid_inputs(bad_payload: dict):
    model = make_stub_model()
    with pytest.raises(InvalidInput):
        model.preprocess(bad_payload)

def test_predict_attaches_non_negative_latency():
    model = make_stub_model()
    raw = model.predict(["Fast stub inference", "Second sentence"])

    assert len(raw) == 2
    for item in raw:
        assert item["label"] == "POSITIVE"
        assert isinstance(item["latency_ms"], float)
        assert item["latency_ms"] >= 0.0

def test_postprocess_formats_kserve_envelope():
    model = make_stub_model()
    raw = model.predict(["Fast stub inference"])
    response = model.postprocess(raw)

    assert set(response.keys()) == {"predictions"}
    assert len(response["predictions"]) == 1

    pred = response["predictions"][0]
    assert pred["label"] == "POSITIVE"
    assert pred["score"] == 0.9912
    assert pred["model_version"] == MODEL_VERSION
    assert pred["latency_ms"] >= 0.0

