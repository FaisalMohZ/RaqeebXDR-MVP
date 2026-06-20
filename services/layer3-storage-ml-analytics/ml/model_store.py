from __future__ import annotations

from pathlib import Path


MODEL_FILENAME = "raqeeb_iforest_v0_5.joblib"
MODEL_CARD_FILENAME = "raqeeb_iforest_v0_5.json"

MODEL_RELATIVE_PATH = Path("models") / MODEL_FILENAME
GENERATED_MODEL_CARD_RELATIVE_PATH = Path("generated") / "model-cards" / MODEL_CARD_FILENAME
CONFIG_MODEL_CARD_RELATIVE_PATH = Path("configs") / "ml" / "model_card.json"


def artifact_path(repo_root: Path) -> Path:
    return repo_root / MODEL_RELATIVE_PATH


def artifact_path_for_card() -> str:
    return MODEL_RELATIVE_PATH.as_posix()


def generated_model_card_path(repo_root: Path) -> Path:
    return repo_root / GENERATED_MODEL_CARD_RELATIVE_PATH


def config_model_card_path(repo_root: Path) -> Path:
    return repo_root / CONFIG_MODEL_CARD_RELATIVE_PATH
