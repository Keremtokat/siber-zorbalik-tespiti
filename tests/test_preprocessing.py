import unittest

from src.preprocessing import normalize, turkish_lower


class PreprocessingTests(unittest.TestCase):
    def test_turkish_lowercase(self):
        self.assertEqual(turkish_lower("IŞIK İÇİN IĞDIR"), "ışık için ığdır")

    def test_mention_and_url_tokens(self):
        text = normalize("bak @ahmet https://ornek.com/x?y=1 gerçekten")
        self.assertIn("@user", text)
        self.assertIn("url", text)
        self.assertNotIn("ahmet", text)
        self.assertNotIn("https", text)

    def test_negation_preserved(self):
        self.assertEqual(normalize("Bu hiç değil iyi değil!"), "bu hiç değil iyi değil")

    def test_punctuation_and_whitespace(self):
        self.assertEqual(normalize("  Çok   güzel!!!   "), "çok güzel")

    def test_hashtag_keeps_word(self):
        self.assertEqual(normalize("#siberZorbalık"), "siberzorbalık")

    def test_empty_values(self):
        self.assertEqual(normalize(None), "")
        self.assertEqual(normalize("   "), "")


if __name__ == "__main__":
    unittest.main()
