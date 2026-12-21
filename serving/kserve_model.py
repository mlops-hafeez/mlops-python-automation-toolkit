import logging
import time
from typing import Any, Dict, List, Union
from fastapi import APIRouter, HTTPException
import kserve
from kserve.errors import InvalidInput
from pydantic import ValidationError
from serving.model_loader import DEFAULT_HF_VERSION as MODEL_VERSION, LoadedModelWrapper, load_active_model
from serving.schemas import PredictRequest

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

class SentimentKServeModel(kserve.Model):
    def __init__(self, name: str):
        super().__init__(name)
        self.name = name
        self.ready = False
        self.model_wrapper: LoadedModelWrapper | None = None
        self.model_version: str = "unloaded"

    def load(self) -> bool:
        """Load active model via model_loader (HuggingFace, MLflow @champion, or verified S3)."""
        logging.info(f"Initializing KServe predictor '{self.name}' via load_active_model()...")
        start_time = time.perf_counter()
        wrapper = load_active_model()
        elapsed = time.perf_counter() - start_time

        self.model_wrapper = wrapper
        self.model_version = wrapper.resolved_version
        self.ready = True
        logging.info(
            f"KServe model '{self.name}' ready in {elapsed:.2f}s (version={self.model_version})."
        )
        return self.ready

    def get_metadata(self) -> Dict[str, Any]:
        if not self.ready or self.model_wrapper is None:
            raise HTTPException(status_code=503, detail="Model not loaded")
        return {
            "service_name": self.name,
            **self.model_wrapper.metadata(),
        }

    def preprocess(self, payload: Union[Dict[str, Any], Any], headers: Dict[str, str] = None) -> List[str]:
        """Validate incoming KServe V1/V2 JSON payload using Pydantic schemas."""
        if not isinstance(payload, dict):
            raise InvalidInput("Request payload must be a valid JSON object.")

        raw_items = payload.get("instances") or payload.get("inputs")
        if not raw_items or not isinstance(raw_items, list):
            raise InvalidInput(
                "Payload must contain a non-empty 'instances' list, e.g. {'instances': [{'text': '...'}]}"
            )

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
        """Execute batched model inference through unified LoadedModelWrapper."""
        if not self.ready or self.model_wrapper is None:
            raise RuntimeError("Model is not loaded.")

        start_time = time.perf_counter()
        raw_outputs = self.model_wrapper.predict_texts(inputs)
        latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        logging.info(
            f"KServe Predict | model={self.name} | version={self.model_version} "
            f"| batch_size={len(inputs)} | latency_ms={latency_ms}"
        )

        for item in raw_outputs:
            item["latency_ms"] = latency_ms
        return raw_outputs

    def postprocess(self, predictions: List[Dict[str, Any]], headers: Dict[str, str] = None) -> Dict[str, Any]:
        """Format raw outputs into KServe's standard 'predictions' response envelope."""
        formatted = [
            {
                "label": pred["label"],
                "score": round(float(pred["score"]), 4),
                "model_version": self.model_version,
                "latency_ms": pred["latency_ms"],
            }
            for pred in predictions
        ]
        return {"predictions": formatted}

def build_metadata_router(model: SentimentKServeModel) -> APIRouter:
    router = APIRouter()

    @router.get(f"/v1/models/{model.name}/metadata")
    def model_metadata():
        return model.get_metadata()

    return router

## if __name__ == "__main__":
##    model = SentimentKServeModel("sentiment-classifier")
##    model.load()
##    server = kserve.ModelServer()
##    server.app.include_router(build_metadata_router(model))
##    server.start([model])

if __name__ == "__main__":
    model = SentimentKServeModel("sentiment-classifier")
    model.load()
    server = kserve.ModelServer()
    rest_app = getattr(server, "app", None) or getattr(getattr(server, "_rest_server", None), "app", None)
    if rest_app is not None:
        rest_app.include_router(build_metadata_router(model))
    server.start([model])

