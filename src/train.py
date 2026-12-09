"""TF-IDF + Naive Bayes / Lojistik Regresyon / SVM eğitim ve değerlendirme hattı.

Kullanım:
    python -m src.train
"""

import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from .calibration import ScoreCalibrator
from .data import load_test, load_train, to_binary
from .preprocessing import TOKEN_PATTERN, normalize

SEED = 42
VAL_SIZE = 0.15

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "model.joblib"
METRICS_PATH = ROOT / "models" / "metrics.json"

DISPLAY_NAMES = {
    "naive_bayes": "Naive Bayes",
    "logistic_regression": "Lojistik Regresyon",
    "linear_svc": "Destek Vektör Makinesi (SVM)",
}

TFIDF_KWARGS = {
    "ngram_range": (1, 2),
    "min_df": 2,
    "max_features": 150_000,
    "sublinear_tf": True,
    "lowercase": False,
    "token_pattern": TOKEN_PATTERN,
    "dtype": np.float32,
}

PARAM_GRIDS = {
    "naive_bayes": [{"alpha": a} for a in (0.1, 0.3, 0.5, 1.0)],
    "logistic_regression": [{"C": c} for c in (0.5, 1.0, 2.0, 4.0, 8.0)],
    "linear_svc": [{"C": c} for c in (0.1, 0.25, 0.5, 1.0)],
}


def build_classifier(family: str, params: dict):
    if family == "naive_bayes":
        return MultinomialNB(**params)
    if family == "logistic_regression":
        return LogisticRegression(
            **params,
            class_weight="balanced",
            solver="liblinear",
            max_iter=2000,
            random_state=SEED,
        )
    if family == "linear_svc":
        return LinearSVC(
            **params,
            class_weight="balanced",
            dual="auto",
            max_iter=5000,
            random_state=SEED,
        )
    raise ValueError(f"Bilinmeyen model: {family}")


def build_pipeline(family: str, params: dict) -> Pipeline:
    return Pipeline(
        [
            ("tfidf", TfidfVectorizer(**TFIDF_KWARGS)),
            ("clf", build_classifier(family, params)),
        ]
    )


def raw_scores(clf, X) -> np.ndarray:
    if hasattr(clf, "predict_proba"):
        return clf.predict_proba(X)[:, 1]
    return clf.decision_function(X)


def tune_threshold(y_true: np.ndarray, probs: np.ndarray) -> tuple[float, float]:
    grid = np.linspace(0.05, 0.95, 181)
    best_threshold, best_f1 = 0.5, -1.0
    for threshold in grid:
        pred = (probs >= threshold).astype(int)
        score = f1_score(y_true, pred, average="macro", zero_division=0)
        if score > best_f1:
            best_threshold, best_f1 = float(threshold), float(score)
    return best_threshold, best_f1


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "off_precision": round(
            float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)), 4
        ),
        "off_recall": round(
            float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)), 4
        ),
        "off_f1": round(
            float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)), 4
        ),
        "macro_f1": round(
            float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4
        ),
        "weighted_f1": round(
            float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4
        ),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
        "support": int(len(y_true)),
        "off_support": int(y_true.sum()),
    }


def probabilities(model, calibrator, scores: np.ndarray) -> np.ndarray:
    return calibrator.predict_proba(scores) if calibrator is not None else scores


def main() -> int:
    print("Veri kümesi okunuyor...")
    train_df = load_train()
    test_df = load_test()

    duplicate_count = int(train_df.duplicated(subset=["text"]).sum())
    train_df = train_df.drop_duplicates(subset=["text"]).reset_index(drop=True)

    train_df["clean"] = train_df["text"].map(normalize)
    test_df["clean"] = test_df["text"].map(normalize)
    empty_train = int((train_df["clean"] == "").sum())
    train_df = train_df[train_df["clean"] != ""].reset_index(drop=True)

    y_train = to_binary(train_df["label"]).to_numpy()
    y_test = to_binary(test_df["label"]).to_numpy()

    X_train_text, X_val_text, y_tr, y_val = train_test_split(
        train_df["clean"],
        y_train,
        test_size=VAL_SIZE,
        random_state=SEED,
        stratify=y_train,
    )

    print(
        f"Eğitim: {len(train_df)} kayıt (OFF oranı {y_train.mean():.3f}), "
        f"doğrulama: {len(y_val)}, test: {len(test_df)}"
    )

    vectorizer = TfidfVectorizer(**TFIDF_KWARGS)
    X_tr = vectorizer.fit_transform(X_train_text)
    X_val = vectorizer.transform(X_val_text)
    print(f"TF-IDF özellik sayısı: {X_tr.shape[1]}")

    results: dict[str, dict] = {}
    fitted_val_models: dict[str, tuple] = {}

    for family, grid in PARAM_GRIDS.items():
        best = None
        for params in grid:
            clf = build_classifier(family, params)
            clf.fit(X_tr, y_tr)
            scores = raw_scores(clf, X_val)
            calibrator = None
            if not hasattr(clf, "predict_proba"):
                calibrator = ScoreCalibrator().fit(scores, y_val)
            probs = probabilities(clf, calibrator, scores)
            threshold, _ = tune_threshold(y_val, probs)
            pred = (probs >= threshold).astype(int)
            metrics = compute_metrics(y_val, pred)
            if best is None or metrics["macro_f1"] > best["validation"]["macro_f1"]:
                best = {
                    "params": params,
                    "threshold": threshold,
                    "calibrator": calibrator,
                    "validation": metrics,
                    "clf": clf,
                }
        results[family] = {
            "display_name": DISPLAY_NAMES[family],
            "best_params": best["params"],
            "validation": {"threshold": round(best["threshold"], 3), **best["validation"]},
        }
        fitted_val_models[family] = (
            best["params"],
            best["threshold"],
            best["calibrator"],
        )
        print(
            f"{DISPLAY_NAMES[family]:<28} doğrulama makro-F1="
            f"{best['validation']['macro_f1']:.4f} (eşik {best['threshold']:.3f})"
        )

    selected = max(
        results, key=lambda name: results[name]["validation"]["macro_f1"]
    )
    print(f"Seçilen model (doğrulama makro-F1): {DISPLAY_NAMES[selected]}")

    full_bundle = None
    for family, (params, threshold, calibrator) in fitted_val_models.items():
        print(f"{DISPLAY_NAMES[family]} tüm eğitim verisiyle yeniden eğitiliyor...")
        pipeline = build_pipeline(family, params).fit(train_df["clean"], y_train)
        scores = raw_scores(pipeline.named_steps["clf"], pipeline.named_steps["tfidf"].transform(test_df["clean"]))
        probs = probabilities(pipeline.named_steps["clf"], calibrator, scores)
        pred = (probs >= threshold).astype(int)
        results[family]["test"] = compute_metrics(y_test, pred)
        print(
            f"  test: acc={results[family]['test']['accuracy']:.4f} "
            f"OFF-F1={results[family]['test']['off_f1']:.4f} "
            f"makro-F1={results[family]['test']['macro_f1']:.4f}"
        )
        if family == selected:
            full_bundle = {
                "pipeline": pipeline,
                "calibrator": calibrator,
                "threshold": threshold,
                "family": family,
            }

    metrics_payload = {
        "project": "Sosyal Medya Mesajlarında Siber Zorbalık Tespit Sistemi",
        "dataset": {
            "name": "OffensEval-TR 2020 (Çöltekin, 2020)",
            "url": "https://coltekin.github.io/offensive-turkish/",
            "license": "CC-BY 2.0",
            "train_size": int(len(train_df)),
            "test_size": int(len(test_df)),
            "duplicates_removed": duplicate_count,
            "empty_removed": empty_train,
            "off_ratio_train": round(float(y_train.mean()), 4),
            "off_ratio_test": round(float(y_test.mean()), 4),
        },
        "preprocessing": {
            "turkish_lowercase": "I->ı, İ->i",
            "url_token": "url",
            "mention_token": "@user",
            "negation_preserved": True,
        },
        "vectorizer": {
            "type": "TF-IDF",
            "ngram_range": [1, 2],
            "min_df": 2,
            "max_features": 150_000,
            "sublinear_tf": True,
            "vocabulary_size": int(X_tr.shape[1]),
        },
        "validation": {
            "size": int(len(y_val)),
            "off_ratio": round(float(y_val.mean()), 4),
            "size_ratio": VAL_SIZE,
        },
        "models": results,
        "selected_model": selected,
        "selected_display_name": DISPLAY_NAMES[selected],
        "selection_rule": "Doğrulama kümesi makro-F1 skoru (test kümesi seçimde kullanılmadı)",
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sklearn_version": sklearn.__version__,
        "python_version": platform.python_version(),
        "seed": SEED,
    }

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        **full_bundle,
        "display_name": DISPLAY_NAMES[selected],
        "metrics": metrics_payload,
    }
    joblib.dump(bundle, MODEL_PATH, compress=3)
    METRICS_PATH.write_text(
        json.dumps(metrics_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    size_mb = MODEL_PATH.stat().st_size / 1_048_576
    print(f"Model kaydedildi: {MODEL_PATH} ({size_mb:.1f} MB)")
    print(f"Metrikler kaydedildi: {METRICS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
