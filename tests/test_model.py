import unittest

from src.predict import MODEL_PATH, load_bundle, predict


@unittest.skipUnless(MODEL_PATH.exists(), "Eğitilmiş model bulunamadı")
class ModelSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = load_bundle()

    def test_offensive_message(self):
        result = predict(self.bundle, "Salak mısın sen, yürü git işine.")
        self.assertEqual(result.label, "OFF")
        self.assertGreater(result.probability, 0.5)
        self.assertTrue(result.toward_off)

    def test_clean_message(self):
        result = predict(self.bundle, "Bugün hava çok güzel, parkta yürüyüş yapacağım.")
        self.assertEqual(result.label, "NOT")
        self.assertLess(result.probability, 0.5)

    def test_empty_message(self):
        with self.assertRaises(ValueError):
            predict(self.bundle, "   ")


if __name__ == "__main__":
    unittest.main()
