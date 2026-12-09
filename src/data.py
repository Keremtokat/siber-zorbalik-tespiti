"""OffensEval-TR 2020 veri kümesini okuma."""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "offenseval2020-turkish"
TRAIN_FILE = RAW_DIR / "offenseval-tr-training-v1" / "offenseval-tr-training-v1.tsv"
TEST_FILE = RAW_DIR / "offenseval-tr-testset-v1" / "offenseval-tr-testset-v1.tsv"
TEST_LABEL_FILE = RAW_DIR / "offenseval-tr-testset-v1" / "offenseval-tr-labela-v1.tsv"

LABELS = {"NOT": 0, "OFF": 1}


def _check_files() -> None:
    missing = [p for p in (TRAIN_FILE, TEST_FILE, TEST_LABEL_FILE) if not p.exists()]
    if missing:
        raise FileNotFoundError(
            "Veri kümesi bulunamadı. Önce 'python scripts/download_data.py' çalıştırın.\n"
            + "\n".join(str(p) for p in missing)
        )


def load_train() -> pd.DataFrame:
    """Eğitim bölümünü (id, text, label) olarak döndürür."""
    _check_files()
    rows = []
    with open(TRAIN_FILE, encoding="utf-8") as f:
        f.readline()
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            row_id, rest = line.split("\t", 1)
            text, label = rest.rsplit("\t", 1)
            rows.append((row_id, text, label.strip().upper()))

    df = pd.DataFrame(rows, columns=["id", "text", "label"])
    unknown = set(df["label"]) - set(LABELS)
    if unknown:
        raise ValueError(f"Bilinmeyen etiketler: {sorted(unknown)}")
    return df


def load_test() -> pd.DataFrame:
    """Resmî test bölümünü altın etiketlerle birlikte döndürür."""
    _check_files()
    texts = {}
    with open(TEST_FILE, encoding="utf-8") as f:
        f.readline()
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            row_id, text = line.split("\t", 1)
            texts[row_id] = text

    labels = {}
    with open(TEST_LABEL_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row_id, label = line.split(",")
            labels[row_id] = label.strip().upper()

    rows = [(i, texts[i], labels[i]) for i in texts if i in labels]
    df = pd.DataFrame(rows, columns=["id", "text", "label"])
    unknown = set(df["label"]) - set(LABELS)
    if unknown:
        raise ValueError(f"Bilinmeyen etiketler: {sorted(unknown)}")
    return df


def to_binary(labels: pd.Series) -> pd.Series:
    return labels.map(LABELS).astype(int)
