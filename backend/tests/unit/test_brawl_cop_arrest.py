"""Easy Price (game designer, 2026-12-08, `brawl_cop_arrests_losers`): a Rissa in a Hood that
already has a Cop does not send the defeated Criminals to a hidden Hood — they are arrested."""

from test_brawl import HOOD
from test_brawl_cards import (
    _answer_reward,
    _brawl_setup,
    _decline_link_evolution,
    _run_brawl,
)

from dope_engine.application.command_bus import CommandSuccess
from dope_engine.application.legal_actions import get_legal_decision
from dope_engine.domain.enums import PawnRole
from dope_engine.domain.ids import ContactId
from dope_engine.rules import economy, jail

HIDDEN_HOOD = "hood_q5"


def _setup(game_data, price_tracks, link_extra_action_types, *, cops: int, rule_on: bool = True):
    """The Rissa of `_brawl_setup` with no card boost, one Hood still hidden (so a relocation
    would be possible), `cops` Cops already in the Rissa's Hood."""
    state, bus, p0, p1 = _brawl_setup(
        game_data,
        price_tracks,
        link_extra_action_types,
        {"type": "provoker_gun_bonus_per_cop", "amount": 0},
    )
    state.players[0].active_card_boost = None
    state.configuration["brawl_cop_arrests_losers"] = rule_on
    state.board.hoods[HIDDEN_HOOD].revealed = False
    for _ in range(cops):
        economy.spawn_cop(state, state.board.hoods[HOOD], [])
    state.players[0].money = 10
    state.players[1].money = 10
    return state, bus, p0, p1


def _play_to_the_end_of_the_rewards(bus, state, p0, p1):
    state = _run_brawl(state, bus, p0, p1)
    assert state.pending_brawl.winner_id == p0 and state.pending_brawl.loser_ids == [p1]
    outcome = _answer_reward(bus, state, p0, p1)
    assert isinstance(outcome, CommandSuccess), outcome
    outcome = _decline_link_evolution(bus, outcome.state, p0)
    assert isinstance(outcome, CommandSuccess), outcome
    return outcome


def _rats_of(state, player_id):
    player = next(p for p in state.players if p.player_id == player_id)
    return [pid for pid in player.pawn_ids if state.pawns[pid].role == PawnRole.RAT]


def test_a_cop_already_in_the_hood_arrests_the_loser_instead_of_hiding_it(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, bus, p0, p1 = _setup(game_data, price_tracks, link_extra_action_types, cops=1)

    outcome = _play_to_the_end_of_the_rewards(bus, state, p0, p1)

    new = outcome.state
    assert new.pending_brawl is None  # no relocation step
    assert len(_rats_of(new, p1)) == 1
    assert sum(1 for s in new.jail.slots if s.rat_pawn_id is not None) == 1
    assert new.board.hoods[HIDDEN_HOOD].revealed is False
    # The winner's reward is still taken, the loser's other Criminal stays, and the Cop that
    # enters after the Rissa comes on top of the one that was already there.
    assert next(p for p in new.players if p.player_id == p0).money > 10
    assert len(new.board.hoods[HOOD].criminal_pawn_ids) == 3
    assert len(new.board.hoods[HOOD].cop_ids) == 2


def test_without_a_cop_in_the_hood_the_loser_still_goes_to_a_hidden_hood(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, bus, p0, p1 = _setup(game_data, price_tracks, link_extra_action_types, cops=0)

    outcome = _play_to_the_end_of_the_rewards(bus, state, p0, p1)

    new = outcome.state
    assert new.pending_brawl is not None
    decision = get_legal_decision(new, p0, price_tracks, link_extra_action_types)
    assert decision.decision_type == "choose_brawl_relocation_destination"
    assert _rats_of(new, p1) == []


def test_the_cop_that_enters_after_the_rissa_does_not_count(
    game_data, price_tracks, link_extra_action_types
) -> None:
    """With the rule on and no Cop yet, the new Cop appears only at the end: the loser still has
    a hidden Hood to go to (a Cop that always counted would make the rule apply every time)."""
    state, bus, p0, p1 = _setup(game_data, price_tracks, link_extra_action_types, cops=0)
    assert state.board.hoods[HOOD].cop_ids == []

    outcome = _play_to_the_end_of_the_rewards(bus, state, p0, p1)

    assert outcome.state.board.hoods[HOOD].cop_ids == []  # the Rissa is not over yet
    assert outcome.state.pending_brawl is not None


def test_the_rule_is_off_where_the_mode_does_not_ask_for_it(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, bus, p0, p1 = _setup(
        game_data, price_tracks, link_extra_action_types, cops=1, rule_on=False
    )
    del state.configuration["brawl_cop_arrests_losers"]  # a mode (or an old save) without the key

    outcome = _play_to_the_end_of_the_rewards(bus, state, p0, p1)

    new = outcome.state
    decision = get_legal_decision(new, p0, price_tracks, link_extra_action_types)
    assert decision.decision_type == "choose_brawl_relocation_destination"
    assert _rats_of(new, p1) == []


def test_an_arrest_that_fills_the_jail_triggers_the_evasion(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, bus, p0, p1 = _setup(game_data, price_tracks, link_extra_action_types, cops=1)
    for pawn_id in [
        pid for pid in state.players[2].pawn_ids if state.pawns[pid].role == PawnRole.IN_BASE
    ][: len(state.jail.slots) - 1]:
        jail.arrest_pawn(state, pawn_id, [])
    assert (
        sum(1 for s in state.jail.slots if s.rat_pawn_id is not None) == len(state.jail.slots) - 1
    )

    outcome = _play_to_the_end_of_the_rewards(bus, state, p0, p1)

    new = outcome.state
    assert new.pending_brawl is None
    assert all(s.rat_pawn_id is None for s in new.jail.slots)  # everyone out
    # The Rat that filled the Jail evolves into a Politici Link instead of going home.
    loser_pawns = [
        new.pawns[pid]
        for pid in next(p for p in new.players if p.player_id == p1).pawn_ids
        if new.pawns[pid].role == PawnRole.LINK
    ]
    assert [pawn.contact_id for pawn in loser_pawns] == [ContactId("politici")]
