"""This module contains the laws of bidding: legal bids, end of bidding, and final contract."""

from collections.abc import Sequence

from bidding.bids.bids import PASS, Bid, SpecialBid
from bidding.bids.hands import MetaSuit

X, XX = SpecialBid.X.code, SpecialBid.XX.code
ALL_SUIT_BIDS = [
    f"{level}{suit.code}"
    for level in range(1, 8)
    for suit in sorted(MetaSuit, key=lambda s: s.rank)
]


def legal_bids(raw_bids: Sequence[str]) -> set[str]:
    """Returns raw bids the next player may make, given all raw bids made since dealer."""
    last_suit_bid = _last_suit_bid(raw_bids)
    first_allowed = ALL_SUIT_BIDS.index(last_suit_bid) + 1 if last_suit_bid else 0
    legal = {PASS, *ALL_SUIT_BIDS[first_allowed:]}

    pass_count = _last_pass_count(raw_bids)
    made_by_opponents = pass_count in (0, 2)
    if pass_count < len(raw_bids) and made_by_opponents:
        last_bid = raw_bids[-1 - pass_count]
        if last_bid == X:
            legal.add(XX)
        elif last_bid != XX:
            legal.add(X)
    return legal


def bidding_completed(raw_bids: Sequence[str]) -> bool:
    """Bidding ends with 3 passes after any bid, or with 4 passes."""
    return len(raw_bids) >= 4 and _last_pass_count(raw_bids) >= 3


def final_contract(raw_bids: Sequence[str]) -> tuple[Bid, str, int] | None:
    """
    Returns (bid, "" or "X" or "XX", turns from dealer to declarer), or None if
    everyone passed. Declarer is first player of his camp who named the final suit.
    """
    last_suit_bid = _last_suit_bid(raw_bids)
    if not last_suit_bid:
        return None
    last_index = len(raw_bids) - 1 - list(reversed(raw_bids)).index(last_suit_bid)
    bid = Bid(last_suit_bid)
    doubles = [b for b in raw_bids[last_index:] if b in (X, XX)]
    declarer_index = next(
        i
        for i in range(last_index % 2, last_index + 1, 2)
        if Bid(raw_bids[i]).suit_code == bid.suit_code
    )
    return bid, doubles[-1] if doubles else "", declarer_index % 4


def _last_suit_bid(raw_bids: Sequence[str]) -> str | None:
    return next((b for b in reversed(raw_bids) if b in ALL_SUIT_BIDS), None)


def _last_pass_count(raw_bids: Sequence[str]) -> int:
    count = 0
    for raw_bid in reversed(raw_bids):
        if raw_bid != PASS:
            break
        count += 1
    return count
