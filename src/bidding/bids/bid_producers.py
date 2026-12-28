from bidding.bids.bid_records import BidRecord
from bidding.bids.bid_senses import BidSense
from bidding.bids.bids import Bid, Camp, Forcing
from bidding.bids.hands import RichHand
from bidding.bids.hazes import Fit, Haze
from bidding.bids.slams import Slam

BID_3SA = Bid("3SA")
BID_6SA = Bid("6SA")


class BidProducer:
    """
    This class produces bidding without help of SEF rules.
    It is based on information gathered along previous bidding.
    This class shall be instantiated only once, to keep pointer to slam instance.
    Slam instance shall be used for a unique camp, the one who called it first.
    Here a unique public function 'run' gathers all needed information at each call
    whatever the camp is, and provides a bid of type BidSense.

    Properties
    slam:           An instance to manage slam bids sequences for a given camp.
                    Only 1st camp starting controls or blackwood gets slam instance.
    hand:           Player's hand.
    record:         BidRecord of all bids made since beginning of game.
    haze:           Information on each player's hand deducted from bidding.
    camp:           Camp the player belongs to.
    player_rank:    Current player rank.
    partner_rank:   Rank of current player's partner.
    partner_bid:    Last bid made by partner.
    forcing:        Forcing of partner last bid, or None if no forcing.
    last_normal_bid: Last bid made which was not a special one (X, XX, passe).
    """

    def __init__(self):
        self.slam: Slam = None

    def run(self, hand: RichHand, record: BidRecord, haze: Haze) -> BidSense:
        self.hand = hand
        self.record = record
        self.haze = haze
        self.player_rank = BidRecord.next_rank(record.last.rank)
        self.camp = Camp.from_rank(self.player_rank)
        self.partner_rank = self.camp.other_rank(self.player_rank)
        self.partner_bid = record.second_last
        self.forcing = Forcing.from_value(record.second_last.sense.forcing)
        self.last_normal_bid = record.last_normal_bid()
        return self._make_bid()

    def _make_bid(self) -> BidSense:
        if self.forcing == Forcing.PASS:
            return BidSense.passe()

        fit = self.haze.fit(self.hand.cards_count, self.partner_rank)
        camp_points = self._compute_camp_points(fit)
        if fit.length >= 8:
            if fit.minor() and camp_points < 31:
                return self._steer_minor_fit(fit, camp_points)
            else:
                return self._make_fitted_bid(fit, camp_points)
        else:
            return self._make_unfitted_bid(fit, camp_points)

    def _steer_minor_fit(self, fit: Fit, pts: int) -> BidSense:
        if self.last_normal_bid < BID_3SA and pts >= 25 and self.haze.stop_opp_suits(self.camp):
            return self._make_SA_bid(pts)
        else:
            return self._make_fitted_bid(fit, pts)

    def _make_fitted_bid(self, fit: Fit, pts: int) -> BidSense:
        """fitted means a fit with at least 8 cards"""
        if self._camp_is_slamming(fit, pts):
            return self.slam.next_bid(self.hand, self.partner_bid, self.last_normal_bid)
        elif (fit.major() and pts >= 26) or (fit.minor() and pts >= 28):
            next_bid = Bid(("4" if fit.major() else "5") + fit.suit.code)
            if next_bid > self.last_normal_bid:
                return BidSense(id=0, raw_bid=next_bid.raw, forcing=Forcing.PASS.value)
        
        return self._make_lowest_fitted_bid_or_pass(fit, pts)

    def _camp_is_slamming(self, fit: Fit, pts: int) -> bool:
        """Returns True if camp aims a slam"""
        if pts >= 31 and not self.slam:
            self.slam = Slam(self.camp, fit, pts, self.haze.declared_controls(self.camp))
            self.haze.set_implicit_fit(fit.suit, self.camp, self.partner_rank)
        return self.slam and self.slam.camp == self.camp

    def _make_lowest_fitted_bid_or_pass(self, fit: Fit, pts: int) -> BidSense:
        next_bid = self.last_normal_bid.first_bid_above_or_pass(fit.suit)
        trump_count = "6" if self.partner_bid.is_NT() and next_bid.a_color else ""
        if next_bid.level <= Bid.highest_level(pts):            
            return BidSense(id=0, raw_bid=next_bid.raw, suit_count=trump_count)
        elif self.forcing and self.forcing != Forcing.PASS:
            return BidSense(id=0, raw_bid=next_bid.raw, suit_count=trump_count,
                            forcing=Forcing.PASS.value)
        else:
            return BidSense.passe()

    def _make_unfitted_bid(self, fit: Fit, pts: int) -> BidSense:
        """Arg fit: maximum length is 7, because camp is unfitted."""
        if self.haze.stop_opp_suits(self.camp):
            return self._make_SA_bid(pts)
        else:
            return self._make_lowest_bid(fit, pts)

    def _make_SA_bid(self, pts: int) -> BidSense:
        if pts >= 32 and self.last_normal_bid < BID_6SA:
            return BidSense(id=0, raw_bid=BID_6SA.raw)
        elif pts >= 25 and self.last_normal_bid < BID_3SA:
            return BidSense(id=0, raw_bid=BID_3SA.raw)
        else:
            return BidSense.passe()

    def _make_lowest_bid(self, fit: Fit, pts: int) -> BidSense:
        """Returns lowest bid for a fit with 7 cards, or pass if opponents have talk
        or if partner did already bid on this fit suit, or if camp points are too low
        for level 5 and above."""
        if self.last_normal_bid.camp == self.camp:
            bid = self.last_normal_bid.first_bid_above_or_pass(fit.suit)
            if bid.level <= max(4, Bid.highest_level(pts)):
                return BidSense(id=0, raw_bid=bid.raw, forcing=Forcing.PASS.value)
        return BidSense.passe()

    def _compute_camp_points(self, fit: Fit) -> int:
        if fit.length >= 8:
            player_points = self.hand.points_HLD(fit.suit, fit.partner_count)
        else:
            player_points = self.hand.points_HL
        return player_points + self.haze.hands[self.partner_rank].points.min
