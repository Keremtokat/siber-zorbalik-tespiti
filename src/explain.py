"""Doğrusal model katsayılarından kelime katkılarını çıkarır."""

import numpy as np

from .preprocessing import normalize


def explain(bundle: dict, text: str, top_k: int = 6) -> tuple[list, list]:
    """Mesajdaki belirteçlerin karara katkısını döndürür.

    Dönüş: (zorbalık yönünde en etkili belirteçler, temiz yönünde en etkili belirteçler)
    Her öğe (belirteç, katkı) biçimindedir.
    """
    pipeline = bundle["pipeline"]
    vectorizer = pipeline.named_steps["tfidf"]
    classifier = pipeline.named_steps["clf"]

    if hasattr(classifier, "coef_"):
        weights = np.asarray(classifier.coef_).ravel()
    elif hasattr(classifier, "feature_log_prob_"):
        weights = classifier.feature_log_prob_[1] - classifier.feature_log_prob_[0]
    else:
        return [], []

    matrix = vectorizer.transform([normalize(text)]).tocoo()
    feature_names = vectorizer.get_feature_names_out()

    contributions: dict[str, float] = {}
    for index, value in zip(matrix.col, matrix.data):
        term = str(feature_names[index])
        contributions[term] = (
            contributions.get(term, 0.0) + float(value) * float(weights[index])
        )

    ranked = sorted(contributions.items(), key=lambda item: item[1], reverse=True)
    toward_off = [(term, round(score, 4)) for term, score in ranked if score > 0][:top_k]
    toward_not = [
        (term, round(score, 4)) for term, score in reversed(ranked) if score < 0
    ][:top_k]
    return toward_off, toward_not
