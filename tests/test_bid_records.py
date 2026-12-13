import unittest

from bidding.bids.bid_records import BidRecord
from bidding.bids.bid_senses import BidSense
from bidding.bids.bids import Bid
from tests.helpers import make_record


def complies(record: BidRecord, hist_bid: str, partial: bool = False) -> bool:
    """Mirrors RuleAnalyzer._hist_bid_check: requested bids are given most recent first."""
    return record.comply_with([Bid(raw) for raw in reversed(hist_bid.split())], partial)


class TestComplyWith(unittest.TestCase):
    def test_exact_history(self):
        self.assertTrue(complies(make_record("1C", "passe", "2C"), "1C passe 2C"))
        self.assertFalse(complies(make_record("1C", "passe", "2C"), "1C passe 3C"))

    def test_any_bid(self):
        self.assertTrue(complies(make_record("1C", "X", "2C"), "1C o 2C"))

    def test_symbol_represents_the_same_suit_each_time(self):
        self.assertTrue(complies(make_record("1C", "passe", "2C"), "1M passe 2M"))
        self.assertFalse(complies(make_record("1C", "passe", "2P"), "1M passe 2M"))

    def test_partial_history(self):
        record = make_record("1C", "passe", "2C")
        self.assertTrue(complies(record, "passe 2C", partial=True))
        self.assertFalse(complies(record, "passe 2C", partial=False))

    def test_initial_pass_are_ignored(self):
        for count in range(4):
            with self.subTest(initial_pass=count):
                record = make_record(*["passe"] * count, "1SA", "passe")
                self.assertTrue(complies(record, "1SA passe"))
                self.assertFalse(complies(record, "passe"))
                self.assertFalse(complies(record, "1SA passe 2C"))

    def test_pass_after_opening_are_not_ignored(self):
        self.assertFalse(complies(make_record("passe", "1C", "passe", "passe"), "1C passe"))

    def test_requested_longer_than_history(self):
        self.assertFalse(complies(make_record("1C"), "1C passe", partial=True))

    def test_E_must_be_a_new_suit(self):
        self.assertTrue(complies(make_record("1C", "passe", "2T"), "1C passe 2E"))
        self.assertFalse(complies(make_record("1C", "passe", "2C"), "1C passe 2E"))
        self.assertFalse(complies(make_record("1C", "passe", "2C"), "1M passe 2E"))

    def test_E_may_replace_a_suit_of_an_artificial_bid(self):
        record = BidRecord()
        record.add_bidding(BidSense(id=0, raw_bid="1T", artificial=True))
        record.add_bidding(BidSense(id=0, raw_bid="passe"))
        record.add_bidding(BidSense(id=0, raw_bid="1T"))
        self.assertTrue(complies(record, "1T passe 1E"))


class TestRecordNavigation(unittest.TestCase):
    def test_lap_and_rank(self):
        record = make_record("passe", "1C", "passe", "2C", "passe")
        self.assertEqual(
            [(b.lap, b.rank) for b in record.all], [(0, 1), (1, 1), (1, 2), (1, 3), (1, 4)]
        )
        self.assertEqual(record.next_lap_and_rank(False), (2, 1))

    def test_last_bids(self):
        record = make_record("1C", "X", "passe")
        self.assertEqual(
            (record.last.raw, record.second_last.raw, record.third_last.raw), ("passe", "X", "1C")
        )
        self.assertEqual(record.last_normal_bid().raw, "1C")
        self.assertIsNone(BidRecord().last)
        self.assertIsNone(make_record("passe").last_normal_bid())


if __name__ == "__main__":
    unittest.main()
