import unittest

from src.monitor import TextBlock, group_blocks, is_candidate


def block(text, left, top, right, bottom):
    return TextBlock(text, left, top, right, bottom)


class GroupingTests(unittest.TestCase):
    def test_same_row_fragments_merge(self):
        merged = group_blocks(
            [block("Bugün hava", 10, 10, 120, 30), block("çok güzel", 125, 10, 200, 30)]
        )
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].text, "Bugün hava çok güzel")
        self.assertEqual((merged[0].left, merged[0].right), (10, 200))

    def test_adjacent_lines_merge_into_paragraph(self):
        merged = group_blocks(
            [
                block("Bu kadar beceriksiz olduğunu", 10, 10, 250, 30),
                block("bilmiyordum, rezil oldun.", 10, 33, 240, 53),
            ]
        )
        self.assertEqual(len(merged), 1)
        self.assertIn("rezil oldun", merged[0].text)

    def test_separate_posts_stay_separate(self):
        merged = group_blocks(
            [
                block("Birinci yorum metni burada.", 10, 10, 250, 30),
                block("İkinci yorum metni burada.", 10, 90, 250, 110),
            ]
        )
        self.assertEqual(len(merged), 2)

    def test_username_line_not_merged_with_body(self):
        merged = group_blocks(
            [
                block("@kerem_k", 10, 10, 90, 30),
                block("Bu kadar beceriksiz olduğunu bilmiyordum.", 10, 37, 300, 58),
            ]
        )
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0].text, "@kerem_k")

    def test_non_overlapping_columns_not_merged(self):
        merged = group_blocks(
            [
                block("Sol taraf metni uzun", 10, 10, 200, 30),
                block("Sağdaki düğme", 900, 10, 990, 30),
            ]
        )
        self.assertEqual(len(merged), 1)


class CandidateFilterTests(unittest.TestCase):
    def test_accepts_sentence(self):
        self.assertTrue(is_candidate("Bugün hava çok güzel, parkta yürüyüş yapacağım."))

    def test_rejects_metadata(self):
        self.assertFalse(is_candidate("12 beğeni"))
        self.assertFalse(is_candidate("3 sa"))
        self.assertFalse(is_candidate("@kerem_tokat"))
        self.assertFalse(is_candidate("kısa"))

    def test_rejects_single_word(self):
        self.assertFalse(is_candidate("rezilsin"))

    def test_rejects_author_line(self):
        self.assertFalse(is_candidate("Burak A. @burak_a"))
        self.assertFalse(is_candidate("B Burak A. @burak_a"))

    def test_accepts_sentence_with_mention(self):
        self.assertTrue(is_candidate("Bugün @ayse_k ile parkta buluşacağız."))
