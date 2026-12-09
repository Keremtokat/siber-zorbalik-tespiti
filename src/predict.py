"""Eğitilmiş modelle tek mesaj tahmini."""

from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np

from .explain import explain
from .preprocessing import normalize

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "model.joblib"


@dataclass
class Prediction:
    label: str
    probability: float
    threshold: float
    model_name: str
    clean_text: str
    toward_off: list = field(default_factory=list)
    toward_not: list = field(default_factory=list)


def load_bundle(path: Path | str = MODEL_PATH) -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Model bulunamadı: {path}\n"
            "Önce 'python -m src.train' komutunu çalıştırın."
        )
    return joblib.load(path)


def predict(bundle: dict, text: str, with_explanation: bool = True) -> Prediction:
    clean = normalize(text)
    if not clean:
        raise ValueError("Analiz edilecek bir metin girin.")

    pipeline = bundle["pipeline"]
    vectorizer = pipeline.named_steps["tfidf"]
    classifier = pipeline.named_steps["clf"]
    matrix = vectorizer.transform([clean])

    if hasattr(classifier, "predict_proba"):
        probability = float(classifier.predict_proba(matrix)[0, 1])
    else:
        raw = float(classifier.decision_function(matrix)[0])
        calibrator = bundle.get("calibrator")
        if calibrator is not None:
            probability = float(calibrator.predict_proba(np.array([raw]))[0])
        else:
            probability = 1.0 / (1.0 + np.exp(-raw))

    threshold = float(bundle["threshold"])
    toward_off, toward_not = explain(bundle, text) if with_explanation else ([], [])

    return Prediction(
        label="OFF" if probability >= threshold else "NOT",
        probability=probability,
        threshold=threshold,
        model_name=bundle.get("display_name", bundle.get("family", "model")),
        clean_text=clean,
        toward_off=toward_off,
        toward_not=toward_not,
    )
