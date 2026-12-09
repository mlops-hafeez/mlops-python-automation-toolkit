from pydantic import BaseModel, Field, field_validator


class PredictRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=512, description="Input text for sentiment classification")
    request_id: str | None = Field(default=None, description="Optional client correlation ID")

    @field_validator("text")
    @classmethod
    def reject_whitespace_only(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Input text must not be empty or whitespace-only.")
        return value.strip()


class BatchPredictRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1, max_length=32, description="Batch of input texts (1 to 32 items)")
    request_id: str | None = Field(default=None, description="Optional batch correlation ID")

    @field_validator("texts")
    @classmethod
    def validate_batch_items(cls, items: list[str]) -> list[str]:
        cleaned = []
        for idx, item in enumerate(items):
            if not item or not item.strip():
                raise ValueError(f"Item at index {idx} must not be empty or whitespace-only.")
            if len(item) > 512:
                raise ValueError(f"Item at index {idx} exceeds maximum length of 512 characters.")
            cleaned.append(item.strip())
        return cleaned


class PredictResponse(BaseModel):
    request_id: str
    label: str
    score: float
    model_version: str
    latency_ms: float


class BatchPredictResponse(BaseModel):
    request_id: str
    results: list[PredictResponse]
    total_items: int
    batch_latency_ms: float

