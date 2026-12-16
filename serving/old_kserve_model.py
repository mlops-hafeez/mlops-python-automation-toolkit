import logging
import time
from typing import Any, Dict, List, Union
import kserve
from kserve.errors import InvalidInput
from pydantic import ValidationError
from transformers import pipeline
from serving.schemas import PredictRequest

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

MODEL_NAME = "distilbert-base-uncased-finetuned-sst-2-english"
MODEL_VERSION = "distilbert-sst2-v1.0.0"

class SentimentKServeModel(kserve.Model):
    def __init__(self, name: str):
        super().__init__(name)
        self.name = name
        self.ready = False
        self.classifier = None

    def load(self) -> bool:
        """Load HuggingFace weights once on startup and mark model ready for KServe probes."""
        logging.info(f"Loading HuggingFace model '{MODEL_NAME}' for KServe predictor '{self.name}'...")
        start_time = time.perf_counter()
        self.classifier = pipeline("sentiment-analysis", model=MODEL_NAME)
        elapsed = time.perf_counter() - start_time
        self.ready = True
        logging.info(f"KServe model '{self.name}' ready in {elapsed:.2f}s.")
        return self.ready

    def preprocess(self, payload: Union[Dict[str, Any], Any], headers: Dict[str, str] = None) -> List[str]:
        """Validate incoming KServe V1/V2 JSON payload using Pydantic schemas."""
        if not isinstance(payload, dict):
            raise InvalidInput("Request payload must be a valid JSON object.")

        # Support KServe V1 ('instances') or V2 ('inputs') payload keys
        raw_items = payload.get("instances") or payload.get("inputs")
        if not raw_items or not isinstance(raw_items, list):
            raise InvalidInput("Payload must contain a non-empty 'instances' list, e.g. {'instances': [{'text': '...'}]}")

        cleaned_texts: List[str] = []
        for idx, item in enumerate(raw_items):
            try:
                if isinstance(item, str):
                    validated = PredictRequest(text=item)
                elif isinstance(item, dict):
                    validated = PredictRequest(**item)
                else:
                    raise InvalidInput(f"Instance at index {idx} must be a dict or string.")
                cleaned_texts.append(validated.text)
            except ValidationError as exc:
                raise InvalidInput(f"Validation failed at instance {idx}: {exc.errors()}") from exc

        return cleaned_texts

    def predict(self, inputs: List[str], headers: Dict[str, str] = None) -> List[Dict[str, Any]]:
        """Execute batched model inference and measure latency."""
        start_time = time.perf_counter()
        raw_outputs = self.classifier(inputs)
        latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        logging.info(
            f"KServe Predict | model={self.name} | batch_size={len(inputs)} | latency_ms={latency_ms}"
        )

        for item in raw_outputs:
            item["latency_ms"] = latency_ms
        return raw_outputs

    def postprocess(self, predictions: List[Dict[str, Any]], headers: Dict[str, str] = None) -> Dict[str, Any]:
        """Format raw pipeline outputs into KServe's standard 'predictions' response envelope."""
        formatted = [
            {
                "label": pred["label"],
                "score": round(float(pred["score"]), 4),
                "model_version": MODEL_VERSION,
                "latency_ms": pred["latency_ms"],
            }
            for pred in predictions
        ]
        return {"predictions": formatted}

if __name__ == "__main__":
    model = SentimentKServeModel("sentiment-classifier")
    model.load()
    kserve.ModelServer().start([model])

