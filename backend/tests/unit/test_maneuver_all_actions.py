"""TEST rule (game designer, 2026-12-15, Easy Price, `maneuver_requires_all_actions`): a maneuvered
officer must take all three sub-actions (move / arrest / confiscate), in the order the player
prefers, as far as each is possible and affordable. No voluntary stop while one remains. And no
maneuver in pieces: it only starts with the whole package in hand, $3 per officer ($3, $6, $9).

To end the test the key is removed from `data_packs/easy_price/game_config.overrides.json`; these
tests then go with it (or are deleted with the revert commit)."""

import pytest
from test_officers import (
    _bus,
    _enter_main_action,
    _first_criminal_pawn_id,
    _new_game,
    _place_cop,
    _place_fed,
)

from dope_engine.application.command_bus import CommandFailure, CommandSuccess
from dope_engine.application.legal_actions import get_legal_decision
from dope_engine.domain.commands import ChooseManeuverAction, ManeuverOfficer
from dope_engine.domain.enums import ActionType, ActiveStep, PawnRole
from dope_engine.domain.ids import SkillId
from dope_engine.rules import economy, officers

KEY = "maneuver_requires_all_actions"


def _start_cop_maneuver(game_data, price_tracks, *, rule_on=True, money=None):
    """A Cop in the Hood of the player's first Criminal (Dope there, a Criminal to arrest, a
    revealed neighbour to move to), the maneuver just started."""
    state, _ = _new_game(game_data)
    if rule_on:
        state.configuration[KEY] = True
    bus = _bus(price_tracks)
    player = _enter_main_action(state, ActionType.MANEUVER_OFFICER)
    if money is not None:
        player.money = money
    pawn_id = _first_criminal_pawn_id(state, player)
    hood_id = state.pawns[pawn_id].location.hood_id
    officer_id = _place_cop(state, hood_id)
    outcome = bus.dispatch(
        state,
        ManeuverOfficer(
            game_id=state.game_id,
            player_id=player.player_id,
            expected_revision=state.revision,
            maneuvers=((pawn_id, officer_id),),
        ),
    )
    assert isinstance(outcome, CommandSuccess), outcome
    return outcome.state, bus, player.player_id, hood_id


def _decision(state, player_id, price_tracks, link_extra_action_types):
    decision = get_legal_decision(state, player_id, price_tracks, link_extra_action_types)
    assert decision is not None and decision.decision_type == "maneuver_action"
    return decision


def _act(bus, state, player_id, action, target_id=None):
    return bus.dispatch(
        state,
        ChooseManeuverAction(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            action=action,
            target_id=target_id,
        ),
    )


def _offered_actions(decision):
    return {option.payload["action"] for option in decision.options}


def test_with_the_rule_on_no_stop_is_offered_while_an_action_remains(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, bus, player_id, hood_id = _start_cop_maneuver(game_data, price_tracks)
    before = _decision(state, player_id, price_tracks, link_extra_action_types)
    assert _offered_actions(before) == {"move", "arrest", "confiscate"}
    assert before.can_pass is False and before.min_selections == 1
    assert before.context["all_required"] is True

    confiscate = next(o for o in before.options if o.payload["action"] == "confiscate")
    outcome = _act(bus, state, player_id, "confiscate", confiscate.payload["target_id"])
    assert isinstance(outcome, CommandSuccess), outcome

    after = _decision(outcome.state, player_id, price_tracks, link_extra_action_types)
    # The old rule offered "Fatto" here, after one action; now two actions are still to do.
    assert _offered_actions(after) >= {"move"}
    assert after.can_pass is False


def test_skip_is_rejected_while_an_action_remains_and_changes_nothing(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, bus, player_id, _ = _start_cop_maneuver(game_data, price_tracks)
    moved = _act(bus, state, player_id, "move", _first_adjacent_hood(state))
    assert isinstance(moved, CommandSuccess), moved
    state = moved.state
    revision = state.revision

    outcome = _act(bus, state, player_id, "skip")

    assert isinstance(outcome, CommandFailure)
    assert outcome.error.code == "maneuver_actions_required"
    assert state.revision == revision
    assert state.pending_maneuver is not None


def _first_adjacent_hood(state):
    officer = next(iter(state.board.officers.values()))
    return next(
        hood_id
        for hood_id in state.board.hoods[officer.hood_id].adjacent_hood_ids
        if state.board.hoods[hood_id].revealed
    )


def test_the_maneuver_ends_by_itself_after_all_three_actions_in_any_order(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, bus, player_id, _ = _start_cop_maneuver(game_data, price_tracks)
    money = next(p for p in state.players if p.player_id == player_id).money

    # The player's preferred order: confiscate, arrest, then move last.
    for action in ("confiscate", "arrest", "move"):
        decision = _decision(state, player_id, price_tracks, link_extra_action_types)
        option = next(o for o in decision.options if o.payload["action"] == action)
        outcome = _act(bus, state, player_id, action, option.payload["target_id"])
        assert isinstance(outcome, CommandSuccess), (action, outcome)
        state = outcome.state

    assert state.pending_maneuver is None  # nothing left to ask
    assert next(p for p in state.players if p.player_id == player_id).money == money - 3


def test_a_possible_action_cannot_be_dropped_even_after_two(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, bus, player_id, _ = _start_cop_maneuver(game_data, price_tracks)
    for action in ("confiscate", "arrest"):
        decision = _decision(state, player_id, price_tracks, link_extra_action_types)
        option = next(o for o in decision.options if o.payload["action"] == action)
        outcome = _act(bus, state, player_id, action, option.payload["target_id"])
        assert isinstance(outcome, CommandSuccess), (action, outcome)
        state = outcome.state

    last = _decision(state, player_id, price_tracks, link_extra_action_types)
    assert _offered_actions(last) == {"move"} and last.can_pass is False
    assert isinstance(_act(bus, state, player_id, "skip"), CommandFailure)


def test_an_action_that_became_unaffordable_midway_is_skipped_so_the_stop_is_allowed(
    game_data, price_tracks, link_extra_action_types
) -> None:
    """The safety net behind "se possibili": the package is paid in hand before starting, so this
    only happens if the money disappears afterwards (forced here); the stop then opens."""
    state, bus, player_id, _ = _start_cop_maneuver(game_data, price_tracks, money=3)
    decision = _decision(state, player_id, price_tracks, link_extra_action_types)
    move = next(o for o in decision.options if o.payload["action"] == "move")
    moved = _act(bus, state, player_id, "move", move.payload["target_id"])
    assert isinstance(moved, CommandSuccess), moved
    next(p for p in moved.state.players if p.player_id == player_id).money = 0

    after = _decision(moved.state, player_id, price_tracks, link_extra_action_types)

    assert after.options == () and after.can_pass is True
    assert isinstance(_act(bus, moved.state, player_id, "skip"), CommandSuccess)


# --- no maneuver in pieces: $3 per officer in hand before it starts ------------------------------


def _officers_setup(game_data, *, money, cops=1, rule_on=True):
    """`cops` Criminals, each with a Cop in its Hood; Grit = `cops`; `money` dollars."""
    state, _ = _new_game(game_data)
    if rule_on:
        state.configuration[KEY] = True
    player = _enter_main_action(state, ActionType.MANEUVER_OFFICER, grit_value=cops)
    player.money = money
    pawn_ids = [pid for pid in player.pawn_ids if state.pawns[pid].role == PawnRole.CRIMINAL][:cops]
    assert len(pawn_ids) == cops
    maneuvers = []
    for index, pawn_id in enumerate(pawn_ids):
        hood_id = state.pawns[pawn_id].location.hood_id
        officer_id = _place_cop(state, hood_id, officer_id=f"officer_cop_{index + 1}")
        maneuvers.append((pawn_id, officer_id))
    return state, player, tuple(maneuvers)


def _start(bus, state, player, maneuvers):
    return bus.dispatch(
        state,
        ManeuverOfficer(
            game_id=state.game_id,
            player_id=player.player_id,
            expected_revision=state.revision,
            maneuvers=maneuvers,
        ),
    )


@pytest.mark.parametrize("cops", [1, 2, 3])
def test_a_maneuver_needs_three_dollars_per_officer_in_hand_to_start(
    game_data, price_tracks, cops
) -> None:
    """Grit 1, 2, 3 → at least $3, $6, $9: "se non hai abbastanza soldi non puoi farla"."""
    bus = _bus(price_tracks)
    state, player, maneuvers = _officers_setup(game_data, money=3 * cops - 1, cops=cops)
    revision = state.revision

    refused = _start(bus, state, player, maneuvers)

    assert isinstance(refused, CommandFailure)
    assert refused.error.code == "insufficient_funds"
    assert refused.error.details == {"required": 3 * cops, "available": 3 * cops - 1}
    assert state.revision == revision and state.pending_maneuver is None

    state, player, maneuvers = _officers_setup(game_data, money=3 * cops, cops=cops)
    assert isinstance(_start(bus, state, player, maneuvers), CommandSuccess)


def test_the_decision_offers_only_as_many_officers_as_the_money_covers(
    game_data, price_tracks, link_extra_action_types
) -> None:
    """Grit 2 and two Cops in reach: $5 pays one whole maneuver, $6 two, $2 none (not in pieces)."""
    chosen = {}
    for money in (2, 5, 6):
        state, player, _ = _officers_setup(game_data, money=money, cops=2)
        decision = get_legal_decision(
            state, player.player_id, price_tracks, link_extra_action_types
        )
        assert decision is not None
        chosen[money] = (decision.decision_type, decision.max_selections)

    assert chosen[5] == ("maneuver_officer", 1)
    assert chosen[6] == ("maneuver_officer", 2)
    assert chosen[2][1] == 0  # nothing to choose: the action cannot be done


def test_exactly_three_dollars_pay_all_three_actions_in_any_order(
    game_data, price_tracks, link_extra_action_types
) -> None:
    for order in (("move", "arrest", "confiscate"), ("arrest", "confiscate", "move")):
        bus = _bus(price_tracks)
        state, player, maneuvers = _officers_setup(game_data, money=3)
        started = _start(bus, state, player, maneuvers)
        assert isinstance(started, CommandSuccess), started
        state = started.state
        for action in order:
            decision = _decision(state, player.player_id, price_tracks, link_extra_action_types)
            option = next(o for o in decision.options if o.payload["action"] == action)
            outcome = _act(bus, state, player.player_id, action, option.payload["target_id"])
            assert isinstance(outcome, CommandSuccess), (order, action, outcome)
            state = outcome.state
        assert state.pending_maneuver is None
        assert next(p for p in state.players if p.player_id == player.player_id).money == 0


def test_a_discount_lowers_the_package_that_has_to_be_in_hand(game_data, price_tracks) -> None:
    """Politici-1 takes $1 off the first order: a whole maneuver then needs $2, not $3."""
    bus = _bus(price_tracks)
    state, player, maneuvers = _officers_setup(game_data, money=1)
    player.skill_ids = [SkillId("skill_politici_1")]
    assert officers.maneuver_full_package_cost(state, player) == 2
    assert isinstance(_start(bus, state, player, maneuvers), CommandFailure)

    state, player, maneuvers = _officers_setup(game_data, money=2)
    player.skill_ids = [SkillId("skill_politici_1")]
    assert isinstance(_start(bus, state, player, maneuvers), CommandSuccess)


def test_without_the_key_a_single_dollar_still_starts_a_maneuver(game_data, price_tracks) -> None:
    bus = _bus(price_tracks)
    state, player, maneuvers = _officers_setup(game_data, money=1, rule_on=False)

    assert officers.maneuver_full_package_cost(state, player) == 3  # only used by the test rule
    assert isinstance(_start(bus, state, player, maneuvers), CommandSuccess)


def test_a_fed_must_take_every_possible_action_too(
    game_data, price_tracks, link_extra_action_types
) -> None:
    """A Spot with Dope sold there and a neighbour, and (at the start of a game) no Link to arrest:
    move and confiscate are possible. After the confiscation the move is still compulsory."""
    state, _ = _new_game(game_data)
    state.configuration[KEY] = True
    bus = _bus(price_tracks)
    player = _enter_main_action(state, ActionType.MANEUVER_OFFICER)
    pawn_id = _first_criminal_pawn_id(state, player)
    spot_id = next(
        spot.spot_id
        for spot in state.board.spots.values()
        if spot.adjacent_spot_ids
        and economy.has_presence_at_spot(state, state.pawns[pawn_id], spot.spot_id)
    )
    spot = state.board.spots[spot_id]
    spot.sold_dope_tokens = [spot.accepted_dope_type]
    fed_id = _place_fed(state, spot_id)
    started = bus.dispatch(
        state,
        ManeuverOfficer(
            game_id=state.game_id,
            player_id=player.player_id,
            expected_revision=state.revision,
            maneuvers=((pawn_id, fed_id),),
        ),
    )
    assert isinstance(started, CommandSuccess), started
    state = started.state
    assert state.active_step == ActiveStep.WAITING_FOR_MANEUVER_ACTION
    decision = _decision(state, player.player_id, price_tracks, link_extra_action_types)
    assert _offered_actions(decision) == {"move", "confiscate"} and decision.can_pass is False

    confiscated = _act(bus, state, player.player_id, "confiscate")
    assert isinstance(confiscated, CommandSuccess), confiscated
    after = _decision(confiscated.state, player.player_id, price_tracks, link_extra_action_types)
    assert _offered_actions(after) == {"move"} and after.can_pass is False


def test_without_the_key_the_old_optional_stop_is_unchanged(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, bus, player_id, _ = _start_cop_maneuver(game_data, price_tracks, rule_on=False)
    assert KEY not in state.configuration
    moved = _act(bus, state, player_id, "move", _first_adjacent_hood(state))
    assert isinstance(moved, CommandSuccess), moved

    decision = _decision(moved.state, player_id, price_tracks, link_extra_action_types)

    assert decision.can_pass is True and "all_required" not in decision.context
    assert isinstance(_act(bus, moved.state, player_id, "skip"), CommandSuccess)
