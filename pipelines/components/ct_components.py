from kfp import dsl
from kfp.dsl import Dataset, Input, Metrics, Model, Output

BASE_IMAGE = "python:3.11-slim"
COMMON_PACKAGES = ["pandas==2.2.3", "scikit-learn==1.6.1", "joblib==1.4.2"]
PROMOTE_PACKAGES = ["scikit-learn==1.6.1", "joblib==1.4.2", "boto3>=1.35.0", "mlflow>=2.18.0"]

@dsl.component(base_image=BASE_IMAGE, packages_to_install=COMMON_PACKAGES)
def prepare_data_op(
    raw_csv_path: str,
    train_dataset: Output[Dataset],
    eval_dataset: Output[Dataset],
    test_size: float = 0.2,
    random_state: int = 42,
):
    """Validate raw dataset schema and write stratified train/eval splits to KFP Dataset artifacts."""
    import pandas as pd
    from sklearn.model_selection import train_test_split

    df = pd.read_csv(raw_csv_path)
    required_cols = {"text", "label"}
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Dataset missing required columns: {missing}")

    if df.empty or df[list(required_cols)].isnull().any().any():
        raise ValueError("Dataset is empty or contains null values in 'text'/'label'.")

    df["text"] = df["text"].astype(str).str.strip()
    df["label"] = df["label"].astype(int)

    train_df, eval_df = train_test_split(
        df,
        test_size=test_size,
        random_state=random_state,
        stratify=df["label"],
    )

    train_df.to_csv(train_dataset.path, index=False)
    eval_df.to_csv(eval_dataset.path, index=False)

    train_dataset.metadata["row_count"] = len(train_df)
    eval_dataset.metadata["row_count"] = len(eval_df)
    eval_dataset.metadata["test_size"] = test_size

@dsl.component(base_image=BASE_IMAGE, packages_to_install=COMMON_PACKAGES)
def train_model_op(
    train_dataset: Input[Dataset],
    trained_model: Output[Model],
    c_param: float = 2.0,
    max_features: int = 5000,
):
    """Train TF-IDF + LogisticRegression pipeline and serialize to KFP Model artifact."""
    import joblib
    import pandas as pd
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    train_df = pd.read_csv(train_dataset.path)

    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(max_features=max_features, ngram_range=(1, 2))),
        ("clf", LogisticRegression(C=c_param, max_iter=500, random_state=42)),
    ])
    pipeline.fit(train_df["text"], train_df["label"])

    joblib.dump(pipeline, trained_model.path)

    trained_model.metadata["framework"] = "scikit-learn"
    trained_model.metadata["C"] = c_param
    trained_model.metadata["max_features"] = max_features
    trained_model.metadata["train_rows"] = len(train_df)

@dsl.component(base_image=BASE_IMAGE, packages_to_install=COMMON_PACKAGES)
def evaluate_and_gate_op(
    eval_dataset: Input[Dataset],
    trained_model: Input[Model],
    eval_metrics: Output[Metrics],
    min_f1: float = 0.80,
) -> bool:
    """Evaluate trained model, log KFP UI metrics, and return quality gate boolean."""
    import joblib
    import pandas as pd
    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

    eval_df = pd.read_csv(eval_dataset.path)
    model = joblib.load(trained_model.path)

    preds = model.predict(eval_df["text"])

    f1 = round(float(f1_score(eval_df["label"], preds, zero_division=0)), 4)
    acc = round(float(accuracy_score(eval_df["label"], preds)), 4)
    prec = round(float(precision_score(eval_df["label"], preds, zero_division=0)), 4)
    rec = round(float(recall_score(eval_df["label"], preds, zero_division=0)), 4)

    eval_metrics.log_metric("f1_score", f1)
    eval_metrics.log_metric("accuracy", acc)
    eval_metrics.log_metric("precision", prec)
    eval_metrics.log_metric("recall", rec)
    eval_metrics.log_metric("min_f1_threshold", min_f1)

    return bool(f1 >= min_f1)

@dsl.component(base_image=BASE_IMAGE, packages_to_install=PROMOTE_PACKAGES)
def register_or_promote_op(
    trained_model: Input[Model],
    eval_metrics: Input[Metrics],
    model_name: str,
    model_version: str,
    s3_bucket: str,
) -> str:
    """Compute SHA-256, upload model to S3/MinIO, and promote in MLflow with @champion alias."""
    import hashlib
    import os
    from pathlib import Path
    import boto3
    import joblib
    import mlflow
    import mlflow.sklearn
    from mlflow.tracking import MlflowClient

    model_file = Path(trained_model.path)
    f1_val = float(eval_metrics.metadata.get("f1_score", 0.0))

    # 1. Streamed SHA-256 checksum
    sha256_hash = hashlib.sha256()
    with model_file.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256_hash.update(chunk)
    file_hash = sha256_hash.hexdigest()

    # 2. Upload versioned model artifact to S3 / MinIO
    s3_key = f"models/{model_name}/{model_version}/model.joblib"
    s3_client = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL"))
    s3_client.upload_file(
        Filename=str(model_file),
        Bucket=s3_bucket,
        Key=s3_key,
        ExtraArgs={
            "Metadata": {
                "sha256": file_hash,
                "f1_score": str(f1_val),
            }
        },
    )

    # 3. Register model in MLflow and assign @champion alias
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(f"{model_name}-ct")

    sk_model = joblib.load(model_file)
    with mlflow.start_run(run_name=f"kfp-promote-{model_version}"):
        mlflow.log_param("model_version", model_version)
        mlflow.log_param("s3_uri", f"s3://{s3_bucket}/{s3_key}")
        mlflow.log_metric("f1_score", f1_val)
        mlflow.set_tag("sha256", file_hash)

        model_info = mlflow.sklearn.log_model(sk_model=sk_model, artifact_path="model")
        mv = mlflow.register_model(model_uri=model_info.model_uri, name=model_name)

        client = MlflowClient()
        client.set_registered_model_alias(
            name=model_name,
            alias="champion",
            version=mv.version,
        )

    return f"s3://{s3_bucket}/{s3_key}|v{mv.version}|{file_hash}"

