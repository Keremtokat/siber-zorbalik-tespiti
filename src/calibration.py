"""Doğrusal SVM karar puanlarını olasılığa çeviren yardımcı sınıf."""

import numpy as np
from sklearn.linear_model import LogisticRegression


class ScoreCalibrator:
    """Platt ölçekleme: ham karar puanını lojistik regresyonla olasılığa çevirir."""

    def __init__(self) -> None:
        self._model = LogisticRegression(solver="lbfgs")

    def fit(self, scores: np.ndarray, y: np.ndarray) -> "ScoreCalibrator":
        self._model.fit(np.asarray(scores).reshape(-1, 1), y)
        return self

    def predict_proba(self, scores: np.ndarray) -> np.ndarray:
        return self._model.predict_proba(np.asarray(scores).reshape(-1, 1))[:, 1]
