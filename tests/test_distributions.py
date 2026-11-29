import unittest

from bidding.deals.distributions import Distribution
from bidding.utils import MyDataException


def shapes(value: str) -> list[str]:
    return sorted(Distribution(value).get_all_shapes())


class TestDistribution(unittest.TestCase):
    def test_regular(self):
        self.assertEqual(shapes("4-3-3-3"), ["4-3-3-3", "régulier", "semi-régulier"])

    def test_unicolor_6322_is_semi_regular(self):
        self.assertEqual(shapes("6-3-2-2"), ["6-3-2-2", "irrégulier", "semi-régulier", "unicolore"])

    def test_bicolors(self):
        self.assertEqual(shapes("6-4-2-1"), ["6-4-2-1", "bicolore", "irrégulier"])
        self.assertEqual(shapes("5-5-2-1"), ["5-5-2-1", "bicolore", "bicolore 5/5", "irrégulier"])
        self.assertEqual(
            shapes("6-5-1-1"),
            ["6-5-1-1", "bicolore", "bicolore 5/5", "bicolore 6/5", "irrégulier"],
        )

    def test_tricolor(self):
        self.assertEqual(shapes("4-4-4-1"), ["4-4-4-1", "irrégulier", "tricolore"])

    def test_canonical_and_special_inputs(self):
        self.assertEqual(shapes("régulier"), ["régulier", "semi-régulier"])
        self.assertEqual(shapes("bicolore 5/5"), ["bicolore", "bicolore 5/5", "irrégulier"])

    def test_semi_regular(self):
        self.assertTrue(Distribution("5-4-2-2").semi_regular())
        self.assertFalse(Distribution("5-4-3-1").semi_regular())

    def test_invalid_distribution_raises(self):
        with self.assertRaises(MyDataException):
            Distribution("4-4-4-2")

    def test_every_listed_value_is_accepted(self):
        for value in Distribution.all_including_special():
            Distribution(value)


if __name__ == "__main__":
    unittest.main()
