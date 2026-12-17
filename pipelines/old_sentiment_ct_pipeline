import argparse
import logging
from pathlib import Path
from kfp import compiler, dsl
from kfp.dsl import Input, Model
from pipelines.components.ct_components import (
    BASE_IMAGE,
    evaluate_and_gate_op,
    prepare_data_op,
    train_model_op,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

@dsl.component(base_image=BASE_IMAGE)
def register_or_promote_op(
    trained_model: Input[Model],
    model_name: str = "sentiment-classifier",
    target_stage: str = "Staging",
) -> str:
    """Promotion gate action triggered only when evaluate_and_gate_op returns True."""
    framework = trained_model.metadata.get("framework", "unknown")
    c_val = trained_model.metadata.get("C", "unknown")
    msg = (
        f"PROMOTION APPROVED: Model '{model_name}' (framework={framework}, C={c_val}) "
        f"at '{trained_model.path}' is ready for {target_stage}."
    )
    print(msg)
    return msg

@dsl.pipeline(
    name="sentiment-classifier-ct-pipeline",
    description="Continuous Training & Quality Gate Pipeline with conditional promotion.",
)
def sentiment_ct_pipeline(
    raw_csv_path: str = "data/sample/sentiment_train.csv",
    test_size: float = 0.2,
    c_param: float = 2.0,
    max_features: int = 5000,
    min_f1: float = 0.80,
    model_name: str = "sentiment-classifier",
):
    prep_task = prepare_data_op(
        raw_csv_path=raw_csv_path,
        test_size=test_size,
    )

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
        register_or_promote_op(
            trained_model=train_task.outputs["trained_model"],
            model_name=model_name,
            target_stage="Staging",
        )

def compile_pipeline(output_path: Path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    compiler.Compiler().compile(
        pipeline_func=sentiment_ct_pipeline,
        package_path=str(output_path),
    )
    logging.info(f"Successfully compiled KFP v2 IR YAML to: {output_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compile KFP v2 sentiment CT pipeline to IR YAML.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("pipelines/compiled/sentiment_ct_pipeline.yaml"),
        help="Destination path for compiled KFP v2 YAML",
    )
    args = parser.parse_args()
    compile_pipeline(args.output)

