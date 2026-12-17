import argparse
import logging
from pathlib import Path
from kfp import compiler, dsl
from kfp.dsl import Dataset, Output
from pipelines.components.ct_components import (
    BASE_IMAGE,
    detect_drift_op,
    evaluate_and_gate_op,
    prepare_data_op,
    register_or_promote_op,
    train_model_op,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

@dsl.component(base_image=BASE_IMAGE, packages_to_install=["pandas==2.2.3"])
def load_production_logs_op(
    prod_csv_path: str,
    production_dataset: Output[Dataset],
):
    """Ingest production inference logs into a typed KFP Dataset artifact."""
    import pandas as pd

    df = pd.read_csv(prod_csv_path)
    df.to_csv(production_dataset.path, index=False)
    production_dataset.metadata["row_count"] = len(df)

@dsl.pipeline(
    name="sentiment-classifier-ct-pipeline",
    description="Drift-Triggered Continuous Training & Quality Gate Pipeline with S3 & MLflow promotion.",
)
def sentiment_ct_pipeline(
    raw_csv_path: str = "data/sample/sentiment_train.csv",
    prod_csv_path: str = "data/sample/prod_inference_logs.csv",
    drift_threshold: float = 0.5,
    test_size: float = 0.2,
    c_param: float = 2.0,
    max_features: int = 5000,
    min_f1: float = 0.80,
    model_name: str = "sentiment-classifier",
    model_version: str = "v1.0.0",
    s3_bucket: str = "mlops-registry",
):
    prep_task = prepare_data_op(
        raw_csv_path=raw_csv_path,
        test_size=test_size,
    )

    prod_logs_task = load_production_logs_op(
        prod_csv_path=prod_csv_path,
    )

    drift_task = detect_drift_op(
        reference_dataset=prep_task.outputs["eval_dataset"],
        production_dataset=prod_logs_task.outputs["production_dataset"],
        drift_threshold=drift_threshold,
    )
    drift_task.set_caching_options(False)

    with dsl.If(drift_task.outputs["Output"] == True, name="drift-detected-retrain"):
        train_task = train_model_op(
            train_dataset=prep_task.outputs["train_dataset"],
            c_param=c_param,
            max_features=max_features,
        )

        eval_task = evaluate_and_gate_op(
            eval_dataset=prep_task.outputs["eval_dataset"],
            trained_model=train_task.outputs["trained_model"],
            min_f1=min_f1,
        )

        with dsl.If(eval_task.outputs["Output"] == True, name="quality-gate-passed"):
            promote_task = register_or_promote_op(
                trained_model=train_task.outputs["trained_model"],
                eval_metrics=eval_task.outputs["eval_metrics"],
                model_name=model_name,
                model_version=model_version,
                s3_bucket=s3_bucket,
            )
            promote_task.set_caching_options(False)

def compile_pipeline(output_path: Path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    compiler.Compiler().compile(
        pipeline_func=sentiment_ct_pipeline,
        package_path=str(output_path),
    )
    logging.info(f"Successfully compiled KFP v2 IR YAML to: {output_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compile KFP v2 drift-triggered CT pipeline to IR YAML.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("pipelines/compiled/sentiment_ct_pipeline.yaml"),
        help="Destination path for compiled KFP v2 YAML",
    )
    args = parser.parse_args()
    compile_pipeline(args.output)

