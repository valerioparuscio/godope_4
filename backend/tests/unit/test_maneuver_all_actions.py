"""TEST rule (game designer, 2026-12-15, Easy Price, `maneuver_requires_all_actions`): a maneuvered
officer must take all three sub-actions (move / arrest / confiscate), in the order the player
prefers, as far as each is possible and affordable. No voluntary stop while one remains.

To end the test the key is removed from `data_packs/easy_price/game_config.overrides.json`; these
tests then go with it (or are deleted with the revert commit)."""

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
from dope_engine.domain.enums import ActionType, ActiveStep
from dope_engine.rules import economy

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


def test_an_action_the_player_cannot_afford_is_skipped_so_the_stop_is_allowed(
    game_data, price_tracks, link_extra_action_types
) -> None:
    """ "Se possibili": with $1 only the first action is paid; the other two are as good as gone."""
    state, bus, player_id, _ = _start_cop_maneuver(game_data, price_tracks, money=1)
    decision = _decision(state, player_id, price_tracks, link_extra_action_types)
    move = next(o for o in decision.options if o.payload["action"] == "move")
    moved = _act(bus, state, player_id, "move", move.payload["target_id"])
    assert isinstance(moved, CommandSuccess), moved

    after = _decision(moved.state, player_id, price_tracks, link_extra_action_types)

    assert after.options == () and after.can_pass is True
    assert isinstance(_act(bus, moved.state, player_id, "skip"), CommandSuccess)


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
