"""OffensEval-TR 2020 veri kümesini indirir ve açar.

Kaynak: https://coltekin.github.io/offensive-turkish/
Lisans: CC-BY 2.0 (Çöltekin, 2020)
"""

import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://coltekin.github.io/offensive-turkish/offenseval2020-turkish.zip"
ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
ZIP_PATH = RAW_DIR / "offenseval2020-turkish.zip"
TARGET = RAW_DIR / "offenseval2020-turkish"


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if TARGET.exists():
        print(f"Veri kümesi zaten mevcut: {TARGET}")
        return 0

    print(f"İndiriliyor: {URL}")
    urllib.request.urlretrieve(URL, ZIP_PATH)
    print(f"İndirilen dosya: {ZIP_PATH} ({ZIP_PATH.stat().st_size / 1_048_576:.1f} MB)")

    with zipfile.ZipFile(ZIP_PATH) as zf:
        zf.extractall(RAW_DIR)
    print(f"Açıldı: {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
