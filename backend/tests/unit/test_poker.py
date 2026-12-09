"""Milestone 4 (Poker) scenario tests: launching a match, the one
shared Gamble slot per round, the round-end betting step, reveal
restrictions, hand resolution (clear win, full tie/jackpot carry), and
win/loss consequences (Chip banking, cash, Preti Link evolution, Gambler
arrest).

Most tests construct a `PokerMatchState` directly and drive
`poker.resolve_round_match` (bypassing `LaunchPoker`) for precise control
over the Hood-free, purely symbol-driven ranking logic — mirroring how
tests/unit/test_brawl.py calls `brawl.start_brawl` directly. The launch
tests go through the real `LaunchPoker` command instead, since that's
exactly what they're checking.
"""

from types import SimpleNamespace

from dope_engine.application.command_bus import CommandBus, CommandFailure, CommandSuccess
from dope_engine.application.legal_actions import build_command_from_selection, get_legal_decision
from dope_engine.domain.commands import (
    ChooseGritAction,
    LaunchPoker,
    PassOptionalStep,
    PlacePokerBet,
    PlayCustomerCardBoost,
    PlayPokerCard,
)
from dope_engine.domain.entities import PawnLocation
from dope_engine.domain.enums import ActiveStep, PawnRole, PokerSymbolColor
from dope_engine.domain.ids import ContactId, GameId
from dope_engine.domain.state import GameState, PokerMatchState, find_player
from dope_engine.rules import customer_cards, jail, poker, turn_flow
from dope_engine.rules.setup import create_initial_state

PRETI = ContactId("preti")
ARANCIONE = PokerSymbolColor.ARANCIONE
ROSA = PokerSymbolColor.ROSA


def _bus(
    game_data,
    banco_override=None,
    poker_override=None,
    stonk_count_by_card_id=None,
    with_card_effects=False,
):
    bus = CommandBus()
    card_contact_by_id = {c.card_id: c.contact_id for c in game_data.customer_cards}
    action_type_by_card_id = {c.card_id: c.action_type for c in game_data.customer_cards}
    card_effect_by_id = (
        {c.card_id: c.effect for c in game_data.customer_cards} if with_card_effects else None
    )
    banco_symbols_by_card_id = {c.card_id: c.banco_symbols for c in game_data.customer_cards}
    poker_symbols_by_card_id = {c.card_id: c.poker_symbols for c in game_data.customer_cards}
    if banco_override:
        banco_symbols_by_card_id.update(banco_override)
    if poker_override:
        poker_symbols_by_card_id.update(poker_override)
    poker.register_handlers(
        bus,
        banco_symbols_by_card_id=banco_symbols_by_card_id,
        poker_symbols_by_card_id=poker_symbols_by_card_id,
        card_contact_by_id=card_contact_by_id,
        action_type_by_card_id=action_type_by_card_id,
        stonk_count_by_card_id=stonk_count_by_card_id,
        card_effect_by_id=card_effect_by_id,
    )
    turn_flow.register_handlers(
        bus,
        card_contact_by_id=card_contact_by_id,
        stonk_count_by_card_id=stonk_count_by_card_id,
        action_type_by_card_id=action_type_by_card_id,
        card_effect_by_id=card_effect_by_id,
    )
    if with_card_effects:
        customer_cards.register_handlers(
            bus,
            card_effect_by_id=card_effect_by_id,
            action_type_by_card_id=action_type_by_card_id,
            card_contact_by_id=card_contact_by_id,
            stonk_count_by_card_id=stonk_count_by_card_id,
        )
    return bus


def _new_game(game_data, seed=1, human_seat=0):
    return create_initial_state(game_data, game_id=GameId("g"), seed=seed, human_seat=human_seat)


def _preti_card_id(game_data) -> str:
    return next(c.card_id for c in game_data.customer_cards if c.contact_id == PRETI)


def _preti_card_id_for_action(game_data, action_type: str) -> str:
    return next(
        c.card_id
        for c in game_data.customer_cards
        if c.contact_id == PRETI and c.action_type == action_type
    )


def _non_preti_card_id(game_data, *, exclude: set[str] = frozenset()) -> str:
    return next(
        c.card_id
        for c in game_data.customer_cards
        if c.contact_id != PRETI and c.card_id not in exclude
    )


def _put_gambler(state: GameState, pawn_id: str) -> None:
    pawn = state.pawns[pawn_id]
    pawn.role = PawnRole.GAMBLER
    pawn.location = PawnLocation.den()
    state.board.den_gambler_pawn_ids.append(pawn_id)


def _fresh_pawn(state: GameState, player_index: int) -> str:
    player = state.players[player_index]
    return next(pid for pid in player.pawn_ids if state.pawns[pid].role == PawnRole.IN_BASE)


def _prepare_for_launch(game_data, state, player, card_id: str) -> None:
    """§D2 (confirmed 2026-08-01): launching is only offered once the
    round's action_type matches the card's own — mirror that
    prerequisite (normally set up by rules/economy.py::
    _handle_choose_action_type) directly, since these tests dispatch
    `LaunchPoker` in isolation."""
    action_type = next(c.action_type for c in game_data.customer_cards if c.card_id == card_id)
    player.pending_action_type = action_type
    player.poker_launch_return_step = ActiveStep.WAITING_FOR_MAIN_ACTION_TARGETS
    state.active_step = ActiveStep.WAITING_FOR_POKER_LAUNCH
    state.current_player_id = player.player_id


# --- launch --------------------------------------------------------------


def test_launch_poker_charges_cashout_creates_match_and_continues_the_round(game_data) -> None:
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    card_id = _preti_card_id(game_data)
    player.hand_card_ids = [card_id]
    starting_money = player.money
    _prepare_for_launch(game_data, state, player, card_id)

    command = LaunchPoker(
        game_id=state.game_id,
        player_id=player_id,
        expected_revision=state.revision,
        card_id=card_id,
    )
    outcome = bus.dispatch(state, command)

    assert isinstance(outcome, CommandSuccess), outcome
    new_state = outcome.state
    assert new_state.poker.current_match is not None
    match = new_state.poker.current_match
    assert match.launched_by_player_id == player_id
    assert match.gamble_card_id == card_id
    new_player = find_player(new_state, player_id)
    assert new_player.money == starting_money + new_state.configuration["poker_launch_cashout"]
    assert card_id not in new_player.hand_card_ids
    # A fresh Criminal went from the Covo straight into the Den.
    assert len(new_state.board.den_gambler_pawn_ids) == 1
    gambler_pawn_id = new_state.board.den_gambler_pawn_ids[0]
    assert new_state.pawns[gambler_pawn_id].owner_player_id == player_id
    assert new_state.pawns[gambler_pawn_id].role == PawnRole.GAMBLER
    # Launching doesn't consume the round: it continues normally.
    assert new_state.active_step != ActiveStep.WAITING_FOR_POKER_LAUNCH
    assert "PokerLaunched" in [type(e).__name__ for e in outcome.events]


def test_launch_poker_rejects_second_gamble_card_same_round(game_data) -> None:
    """The single Gamble slot is shared by the whole table for the round
    (2026-09-04 redesign) — a launcher can't relaunch after their own
    match resolves, but the more common case is the *same* round: once
    `state.poker.current_match` is set, nobody, including the original
    launcher, can launch a second one until it resolves."""
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    card_a = _preti_card_id(game_data)
    action_type_a = next(c.action_type for c in game_data.customer_cards if c.card_id == card_a)
    preti_cards = [
        c.card_id
        for c in game_data.customer_cards
        if c.contact_id == PRETI and c.action_type == action_type_a
    ]
    card_b = next(cid for cid in preti_cards if cid != card_a)
    player.hand_card_ids = [card_a, card_b]
    _prepare_for_launch(game_data, state, player, card_a)

    outcome = bus.dispatch(
        state,
        LaunchPoker(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            card_id=card_a,
        ),
    )
    assert isinstance(outcome, CommandSuccess), outcome
    state = outcome.state
    # Re-enter the launch offer directly (bypassing the rest of the round)
    # to isolate the slot-already-taken check from turn_flow's own round
    # machinery.
    find_player(state, player_id).pending_action_type = action_type_a
    state.active_step = ActiveStep.WAITING_FOR_POKER_LAUNCH
    state.current_player_id = player_id

    outcome = bus.dispatch(
        state,
        LaunchPoker(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            card_id=card_b,
        ),
    )

    assert isinstance(outcome, CommandFailure)
    assert outcome.error.code == "gamble_slot_already_used_this_round"


def test_launch_poker_rejects_a_different_player_the_same_round(game_data) -> None:
    """The slot is global, not per-player: once player_0 has launched,
    player_1 can't launch their own match the same round either, even
    though *they* haven't played a Gamble card yet."""
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    launcher_id = state.current_player_id
    launcher = find_player(state, launcher_id)
    card_a = _preti_card_id(game_data)
    launcher.hand_card_ids = [card_a]
    _prepare_for_launch(game_data, state, launcher, card_a)

    outcome = bus.dispatch(
        state,
        LaunchPoker(
            game_id=state.game_id,
            player_id=launcher_id,
            expected_revision=state.revision,
            card_id=card_a,
        ),
    )
    assert isinstance(outcome, CommandSuccess), outcome
    state = outcome.state

    other_id = next(pid for pid in state.player_order if pid != launcher_id)
    other = find_player(state, other_id)
    action_type_a = next(c.action_type for c in game_data.customer_cards if c.card_id == card_a)
    other_preti_card = next(
        c.card_id
        for c in game_data.customer_cards
        if c.contact_id == PRETI and c.action_type == action_type_a and c.card_id != card_a
    )
    other.hand_card_ids = [other_preti_card]
    _prepare_for_launch(game_data, state, other, other_preti_card)

    outcome = bus.dispatch(
        state,
        LaunchPoker(
            game_id=state.game_id,
            player_id=other_id,
            expected_revision=state.revision,
            card_id=other_preti_card,
        ),
    )

    assert isinstance(outcome, CommandFailure)
    assert outcome.error.code == "gamble_slot_already_used_this_round"


def test_launch_poker_when_den_is_full_still_launches_without_a_gambler(game_data) -> None:
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    card_id = _preti_card_id(game_data)
    player.hand_card_ids = [card_id]
    den_capacity = state.configuration["den_capacity"]
    state.board.den_gambler_pawn_ids = [f"filler_{i}" for i in range(den_capacity)]
    _prepare_for_launch(game_data, state, player, card_id)

    outcome = bus.dispatch(
        state,
        LaunchPoker(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            card_id=card_id,
        ),
    )

    assert isinstance(outcome, CommandSuccess), outcome
    new_state = outcome.state
    # The launch itself (cashout, card discard, match creation) still
    # happened; only the "send a fresh Gambler" step was skipped.
    assert new_state.poker.current_match is not None
    new_player = find_player(new_state, player_id)
    assert card_id not in new_player.hand_card_ids
    assert len(new_state.board.den_gambler_pawn_ids) == state.configuration["den_capacity"]


# --- the launch asks whether to send a Gambler to the Den (2026-11-01) -----


def _launch_decision(game_data, price_tracks, link_extra_action_types, state, player_id):
    return get_legal_decision(
        state,
        player_id,
        price_tracks,
        link_extra_action_types,
        card_contact_by_id={c.card_id: c.contact_id for c in game_data.customer_cards},
        action_type_by_card_id={c.card_id: c.action_type for c in game_data.customer_cards},
    )


def test_launch_poker_without_a_gambler_leaves_the_pawn_in_the_covo_and_draws_nothing(
    game_data,
) -> None:
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    card_id = _preti_card_id(game_data)
    player.hand_card_ids = [card_id]
    pawns_in_covo = sum(1 for pid in player.pawn_ids if state.pawns[pid].role == PawnRole.IN_BASE)
    preti_deck = state.decks.customer_decks_by_contact[PRETI].draw_pile_card_ids
    cards_in_deck = len(preti_deck)
    _prepare_for_launch(game_data, state, player, card_id)

    outcome = bus.dispatch(
        state,
        LaunchPoker(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            card_id=card_id,
            send_gambler=False,
        ),
    )

    assert isinstance(outcome, CommandSuccess), outcome
    new_state = outcome.state
    new_player = find_player(new_state, player_id)
    # the launch itself happened, nobody went to the Den and no Preti card was drawn
    assert new_state.poker.current_match is not None
    assert new_state.board.den_gambler_pawn_ids == []
    assert (
        sum(1 for pid in new_player.pawn_ids if new_state.pawns[pid].role == PawnRole.IN_BASE)
        == pawns_in_covo
    )
    assert new_player.hand_card_ids == []
    assert len(new_state.decks.customer_decks_by_contact[PRETI].draw_pile_card_ids) == cards_in_deck
    launched = next(e for e in outcome.events if type(e).__name__ == "PokerLaunched")
    assert launched.gambler_pawn_id is None


def test_the_launch_decision_asks_whether_to_send_a_gambler_when_it_can(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, _ = _new_game(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    card_id = _preti_card_id(game_data)
    player.hand_card_ids = [card_id]
    _prepare_for_launch(game_data, state, player, card_id)

    decision = _launch_decision(game_data, price_tracks, link_extra_action_types, state, player_id)

    assert decision is not None and decision.decision_type == "launch_poker"
    assert decision.context["can_send_gambler"] is True
    assert {o.option_id: dict(o.payload) for o in decision.options} == {
        f"launch_poker_{card_id}_send_gambler": {"card_id": card_id, "send_gambler": True},
        f"launch_poker_{card_id}_no_gambler": {"card_id": card_id, "send_gambler": False},
    }
    assert decision.max_selections == 1 and decision.can_pass

    view = SimpleNamespace(game_id=state.game_id, revision=state.revision)
    for option in decision.options:
        command = build_command_from_selection(view, decision, (option.option_id,))
        assert isinstance(command, LaunchPoker)
        assert command.card_id == card_id
        assert command.send_gambler is option.payload["send_gambler"]


def test_the_launch_decision_has_nothing_to_ask_when_the_den_is_full_or_the_covo_is_empty(
    game_data, price_tracks, link_extra_action_types
) -> None:
    state, _ = _new_game(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    card_id = _preti_card_id(game_data)
    player.hand_card_ids = [card_id]
    _prepare_for_launch(game_data, state, player, card_id)

    # Den full
    den_capacity = state.configuration["den_capacity"]
    state.board.den_gambler_pawn_ids = [f"filler_{i}" for i in range(den_capacity)]
    decision = _launch_decision(game_data, price_tracks, link_extra_action_types, state, player_id)
    assert decision.context == {"can_send_gambler": False, "no_gambler_reason": "den_full"}
    assert [o.option_id for o in decision.options] == [f"launch_poker_{card_id}"]
    assert decision.options[0].payload["send_gambler"] is False

    # Den with room but nobody left in the Covo
    state.board.den_gambler_pawn_ids = []
    for pid in player.pawn_ids:
        if state.pawns[pid].role == PawnRole.IN_BASE:
            state.pawns[pid].role = PawnRole.CRIMINAL
    decision = _launch_decision(game_data, price_tracks, link_extra_action_types, state, player_id)
    assert decision.context == {"can_send_gambler": False, "no_gambler_reason": "no_pawn_in_base"}
    assert [o.option_id for o in decision.options] == [f"launch_poker_{card_id}"]


def test_a_launch_command_without_the_choice_still_sends_a_gambler(game_data) -> None:
    """What every recorded launch meant before the choice existed (replays, old clients)."""
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    card_id = _preti_card_id(game_data)
    player.hand_card_ids = [card_id]
    _prepare_for_launch(game_data, state, player, card_id)

    command = LaunchPoker(
        game_id=state.game_id,
        player_id=player_id,
        expected_revision=state.revision,
        card_id=card_id,
    )
    outcome = bus.dispatch(state, command)

    assert command.send_gambler is True
    assert isinstance(outcome, CommandSuccess), outcome
    assert len(outcome.state.board.den_gambler_pawn_ids) == 1


# --- resuming into a still-eligible Marketing offer (2026-08-24) ----------
# A Buy/Sell round eligible for *both* a Poker launch (a matching Preti
# card) and Marketing (a Stonk card) used to lose the Marketing offer
# entirely — economy.py's own `_handle_choose_action_type` only ever
# offered one or the other. Fixed by chaining into Marketing once the
# Poker offer resolves, via `turn_flow.resume_after_poker_launch_offer`
# (game designer, reported: "no Marketing offer after buying/selling and
# launching a Poker").


def test_launching_poker_then_offers_marketing_if_still_eligible(game_data) -> None:
    state, _ = _new_game(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    preti_card_id = _preti_card_id_for_action(game_data, "buy_dope")
    stonk_card_id = _non_preti_card_id(game_data, exclude={preti_card_id})
    player.hand_card_ids = [preti_card_id, stonk_card_id]
    bus = _bus(game_data, stonk_count_by_card_id={stonk_card_id: 2})
    _prepare_for_launch(game_data, state, player, preti_card_id)

    outcome = bus.dispatch(
        state,
        LaunchPoker(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            card_id=preti_card_id,
        ),
    )

    assert isinstance(outcome, CommandSuccess), outcome
    new_state = outcome.state
    new_player = find_player(new_state, player_id)
    assert new_state.active_step == ActiveStep.WAITING_FOR_CARD_USAGE
    assert new_player.marketing_offer_is_pre is True
    assert new_player.poker_launch_return_step is None


def test_declining_poker_then_offers_marketing_if_still_eligible(game_data) -> None:
    state, _ = _new_game(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    preti_card_id = _preti_card_id_for_action(game_data, "buy_dope")
    stonk_card_id = _non_preti_card_id(game_data, exclude={preti_card_id})
    player.hand_card_ids = [preti_card_id, stonk_card_id]
    bus = _bus(game_data, stonk_count_by_card_id={stonk_card_id: 2})
    _prepare_for_launch(game_data, state, player, preti_card_id)

    outcome = bus.dispatch(
        state,
        PassOptionalStep(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
        ),
    )

    assert isinstance(outcome, CommandSuccess), outcome
    assert outcome.state.active_step == ActiveStep.WAITING_FOR_CARD_USAGE


def test_launching_poker_without_a_stonk_card_skips_marketing_as_before(game_data) -> None:
    state, _ = _new_game(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    preti_card_id = _preti_card_id_for_action(game_data, "buy_dope")
    player.hand_card_ids = [preti_card_id]
    bus = _bus(game_data)
    _prepare_for_launch(game_data, state, player, preti_card_id)

    outcome = bus.dispatch(
        state,
        LaunchPoker(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            card_id=preti_card_id,
        ),
    )

    assert isinstance(outcome, CommandSuccess), outcome
    assert outcome.state.active_step == ActiveStep.WAITING_FOR_MAIN_ACTION_TARGETS


# --- Poker or Card Boost with the same action, never both (game designer, 2026-12-09) ---------


def _boost_card_id(game_data, action_type: str) -> str:
    return next(
        c.card_id
        for c in game_data.customer_cards
        if c.contact_id != PRETI and c.action_type == action_type and c.effect is not None
    )


def _launch_command(state, player_id, card_id):
    return LaunchPoker(
        game_id=state.game_id,
        player_id=player_id,
        expected_revision=state.revision,
        card_id=card_id,
        send_gambler=False,
    )


def _pass_command(state, player_id):
    return PassOptionalStep(
        game_id=state.game_id, player_id=player_id, expected_revision=state.revision
    )


def test_launching_poker_rules_out_a_card_boost_for_the_same_action(game_data) -> None:
    state, _ = _new_game(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    preti_card_id = _preti_card_id_for_action(game_data, "buy_dope")
    boost_card_id = _boost_card_id(game_data, "buy_dope")
    player.hand_card_ids = [preti_card_id, boost_card_id]
    bus = _bus(game_data, with_card_effects=True)
    _prepare_for_launch(game_data, state, player, preti_card_id)

    outcome = bus.dispatch(state, _launch_command(state, player_id, preti_card_id))

    assert isinstance(outcome, CommandSuccess), outcome
    new_player = find_player(outcome.state, player_id)
    assert new_player.poker_launched_this_action is True
    assert outcome.state.active_step == ActiveStep.WAITING_FOR_MAIN_ACTION_TARGETS
    assert boost_card_id in new_player.hand_card_ids  # still there, just not playable now


def test_declining_the_poker_still_offers_the_card_boost(game_data) -> None:
    state, _ = _new_game(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    preti_card_id = _preti_card_id_for_action(game_data, "buy_dope")
    player.hand_card_ids = [preti_card_id, _boost_card_id(game_data, "buy_dope")]
    bus = _bus(game_data, with_card_effects=True)
    _prepare_for_launch(game_data, state, player, preti_card_id)

    outcome = bus.dispatch(state, _pass_command(state, player_id))

    assert isinstance(outcome, CommandSuccess), outcome
    assert outcome.state.active_step == ActiveStep.WAITING_FOR_CARD_BOOST
    assert find_player(outcome.state, player_id).poker_launched_this_action is False


def test_poker_then_marketing_still_skips_the_card_boost(game_data) -> None:
    """The exclusion holds past the Marketing offer in between, which used to chain on to it."""
    state, _ = _new_game(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    preti_card_id = _preti_card_id_for_action(game_data, "buy_dope")
    boost_card_id = _boost_card_id(game_data, "buy_dope")
    player.hand_card_ids = [preti_card_id, boost_card_id]
    bus = _bus(game_data, stonk_count_by_card_id={boost_card_id: 1}, with_card_effects=True)
    _prepare_for_launch(game_data, state, player, preti_card_id)

    launched = bus.dispatch(state, _launch_command(state, player_id, preti_card_id))
    assert isinstance(launched, CommandSuccess), launched
    assert launched.state.active_step == ActiveStep.WAITING_FOR_CARD_USAGE  # Marketing first

    declined = bus.dispatch(launched.state, _pass_command(launched.state, player_id))

    assert isinstance(declined, CommandSuccess), declined
    assert declined.state.active_step == ActiveStep.WAITING_FOR_MAIN_ACTION_TARGETS


def test_a_card_boost_command_is_rejected_after_a_poker_launch(game_data) -> None:
    state, _ = _new_game(game_data)
    player_id = state.current_player_id
    player = find_player(state, player_id)
    boost_card_id = _boost_card_id(game_data, "buy_dope")
    player.hand_card_ids = [boost_card_id]
    player.pending_action_type = "buy_dope"
    player.card_boost_return_step = ActiveStep.WAITING_FOR_MAIN_ACTION_TARGETS
    player.poker_launched_this_action = True
    state.active_step = ActiveStep.WAITING_FOR_CARD_BOOST
    bus = _bus(game_data, with_card_effects=True)

    outcome = bus.dispatch(
        state,
        PlayCustomerCardBoost(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            card_id=boost_card_id,
        ),
    )

    assert isinstance(outcome, CommandFailure)
    assert outcome.error.code == "card_boost_excluded_by_poker"
    assert boost_card_id in find_player(state, player_id).hand_card_ids  # nothing was spent


def test_the_poker_exclusion_ends_with_the_action(game_data) -> None:
    state, _ = _new_game(game_data)
    player = find_player(state, state.current_player_id)
    player.poker_launched_this_action = True

    turn_flow.finish_action_or_extra(state, player, [])

    assert player.poker_launched_this_action is False


# --- betting ---------------------------------------------------------------


def test_place_poker_bet_rejects_more_bets_than_own_gamblers(game_data) -> None:
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    player_id = state.players[0].player_id
    # No Gambler in the Den at all: even the round's one open match is
    # more than this player can back.
    state.poker.current_match = PokerMatchState(
        match_id="m0",
        launched_by_player_id=player_id,
        gamble_card_id="card_x",
        banco_symbols=(ARANCIONE, ARANCIONE, ARANCIONE),
    )
    state.active_step = ActiveStep.WAITING_FOR_POKER_BETS
    state.current_player_id = player_id

    outcome = bus.dispatch(
        state,
        PlacePokerBet(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            match_ids=("m0",),
        ),
    )

    assert isinstance(outcome, CommandFailure)
    assert outcome.error.code == "not_enough_gamblers"


def test_place_poker_bet_rejects_not_enough_revealable_cards(game_data) -> None:
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    player_id = state.players[0].player_id
    player = find_player(state, player_id)
    _put_gambler(state, _fresh_pawn(state, 0))
    player.hand_card_ids = [_preti_card_id(game_data)]  # only a Preti card: 0 revealable
    state.poker.current_match = PokerMatchState(
        match_id="m0",
        launched_by_player_id=player_id,
        gamble_card_id="card_x",
        banco_symbols=(ARANCIONE, ARANCIONE, ARANCIONE),
    )
    state.active_step = ActiveStep.WAITING_FOR_POKER_BETS
    state.current_player_id = player_id

    outcome = bus.dispatch(
        state,
        PlacePokerBet(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            match_ids=("m0",),
        ),
    )

    assert isinstance(outcome, CommandFailure)
    assert outcome.error.code == "not_enough_cards_to_reveal"


# --- reveal + resolution ---------------------------------------------------


def _setup_two_bettor_match(game_data, state, *, banco, card_a_symbols, card_b_symbols):
    """player_0 and player_1 each get a Gambler and one hand card whose
    `poker_symbols` are overridden so the resulting 5-symbol hand is
    fully deterministic. Returns (bus, match, card_a_id, card_b_id)."""
    player_0 = find_player(state, state.players[0].player_id)
    player_1 = find_player(state, state.players[1].player_id)
    card_a = _non_preti_card_id(game_data)
    card_b = _non_preti_card_id(game_data, exclude={card_a})
    player_0.hand_card_ids = [card_a]
    player_1.hand_card_ids = [card_b]
    _put_gambler(state, _fresh_pawn(state, 0))
    _put_gambler(state, _fresh_pawn(state, 1))

    bus = _bus(game_data, poker_override={card_a: card_a_symbols, card_b: card_b_symbols})
    match = PokerMatchState(
        match_id="m0",
        launched_by_player_id=player_0.player_id,
        gamble_card_id=_preti_card_id(game_data),
        banco_symbols=banco,
    )
    state.poker.current_match = match

    events: list = []
    poker.resolve_round_match(state, events)
    return bus, match, card_a, card_b


def _place_all_bets(bus, state):
    while state.active_step == ActiveStep.WAITING_FOR_POKER_BETS:
        current = state.current_player_id
        outcome = bus.dispatch(
            state,
            PlacePokerBet(
                game_id=state.game_id,
                player_id=current,
                expected_revision=state.revision,
                match_ids=("m0",),
            ),
        )
        assert isinstance(outcome, CommandSuccess), outcome
        state = outcome.state
    return state


def _reveal_all_cards(bus, state, card_id_by_player):
    """Reveals in whichever order `current_player_id` actually dictates
    (rotation from `first_player_id`, not necessarily seat order) —
    `card_id_by_player` maps every bettor to the card they hold."""
    outcome = None
    while state.active_step == ActiveStep.WAITING_FOR_POKER_CARD:
        current = state.current_player_id
        outcome = bus.dispatch(
            state,
            PlayPokerCard(
                game_id=state.game_id,
                player_id=current,
                expected_revision=state.revision,
                match_id="m0",
                card_ids=(card_id_by_player[current],),
            ),
        )
        assert isinstance(outcome, CommandSuccess), outcome
        state = outcome.state
    return state, outcome


def test_clear_winner_gets_cash_chip_and_link_evolution_loser_is_arrested(game_data) -> None:
    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_two_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, ARANCIONE),  # -> 4 ARANCIONE + 1 ROSA: "poker"
        card_b_symbols=(ROSA, ROSA),  # -> 2 ARANCIONE + 3 ROSA: "full"
    )
    player_0_id = state.players[0].player_id
    player_1_id = state.players[1].player_id
    state = _place_all_bets(bus, state)
    assert state.active_step == ActiveStep.WAITING_FOR_POKER_CARD

    state, outcome = _reveal_all_cards(bus, state, {player_0_id: card_a, player_1_id: card_b})

    resolved_events = [e for e in outcome.events if type(e).__name__ == "PokerMatchResolved"]
    assert len(resolved_events) == 1
    resolved = resolved_events[0]
    assert resolved.winner_id == player_0_id
    assert resolved.tied_ids == ()
    assert resolved.loser_ids == (player_1_id,)
    assert resolved.cash_won == state.configuration["poker_win_cash_per_chip"] * 2

    winner = find_player(state, player_0_id)
    loser = find_player(state, player_1_id)
    assert winner.base_inventory.poker_chip_count == 1
    assert loser.base_inventory.poker_chip_count == 0
    assert winner.player_id not in [
        state.pawns[pid].owner_player_id for pid in state.board.den_gambler_pawn_ids
    ]
    winner_link_pawns = [
        pid
        for pid in winner.pawn_ids
        if state.pawns[pid].role == PawnRole.LINK and state.pawns[pid].contact_id == PRETI
    ]
    assert len(winner_link_pawns) == 1
    loser_rat_pawns = [pid for pid in loser.pawn_ids if state.pawns[pid].role == PawnRole.RAT]
    assert len(loser_rat_pawns) == 1
    assert loser_rat_pawns[0] not in state.board.den_gambler_pawn_ids


def test_second_defeated_gambler_is_arrested_right_after_the_first_triggers_evasion(
    game_data,
) -> None:
    """§A1/§C5 (confirmed by the game designer, 2026-08-02, resolving
    RULES_PENDING.md #15): the Jail is never actually "full" at the
    moment a Gambler needs arresting — with the Jail one Rat short of
    full and 2 Poker losers, the first loser's arrest fills the last
    slot and triggers Evasion immediately (`rules/jail.py::arrest_pawn`),
    emptying every slot back to 0 before that same call returns; the
    second loser's arrest then lands cleanly in the now-empty slot 0.
    The per-loser loop in `rules/poker.py::_resolve_match` already
    re-checks `jail.has_free_rat_slot` fresh for every arrest (not once
    up front), so this was already correct — this test locks in the
    exact scenario as a named regression."""
    state, _ = _new_game(game_data)
    filler_pawn_ids = state.players[3].pawn_ids[: len(state.jail.slots) - 1]
    events: list = []
    for pawn_id in filler_pawn_ids:
        jail.arrest_pawn(state, pawn_id, events)
    assert jail.has_free_rat_slot(state)  # exactly 1 slot still open

    player_0 = find_player(state, state.players[0].player_id)
    player_1 = find_player(state, state.players[1].player_id)
    player_2 = find_player(state, state.players[2].player_id)
    card_a = _non_preti_card_id(game_data)
    card_b = _non_preti_card_id(game_data, exclude={card_a})
    card_c = _non_preti_card_id(game_data, exclude={card_a, card_b})
    player_0.hand_card_ids = [card_a]
    player_1.hand_card_ids = [card_b]
    player_2.hand_card_ids = [card_c]
    _put_gambler(state, _fresh_pawn(state, 0))
    _put_gambler(state, _fresh_pawn(state, 1))
    _put_gambler(state, _fresh_pawn(state, 2))

    bus = _bus(
        game_data,
        poker_override={
            card_a: (ARANCIONE, ARANCIONE),  # -> 4 ARANCIONE + 1 ROSA: "poker" (winner)
            card_b: (ROSA, ROSA),  # -> 2 ARANCIONE + 3 ROSA: "full" (loser)
            card_c: (ROSA, ROSA),  # -> same "full": tied loser
        },
    )
    match = PokerMatchState(
        match_id="m0",
        launched_by_player_id=player_0.player_id,
        gamble_card_id=_preti_card_id(game_data),
        banco_symbols=(ARANCIONE, ARANCIONE, ROSA),
    )
    state.poker.current_match = match
    enter_events: list = []
    poker.resolve_round_match(state, enter_events)

    state = _place_all_bets(bus, state)
    state, outcome = _reveal_all_cards(
        bus,
        state,
        {player_0.player_id: card_a, player_1.player_id: card_b, player_2.player_id: card_c},
    )

    resolved = next(e for e in outcome.events if type(e).__name__ == "PokerMatchResolved")
    assert set(resolved.loser_ids) == {player_1.player_id, player_2.player_id}
    assert any(type(e).__name__ == "JailEscapeTriggered" for e in outcome.events)
    # player_0's own hand ("poker", the winning shape) names the whole
    # match's top_hand_shape — the two tied losers' own "full" shape
    # never surfaces there, only on their own hands_by_player_id entry.
    assert resolved.top_hand_shape == "poker"
    assert set(resolved.arrested_loser_ids) == {player_1.player_id, player_2.player_id}
    assert resolved.winner_evolved_to_link is True
    last_outcome = state.poker.last_outcome
    assert last_outcome is not None
    assert last_outcome.top_hand_shape == "poker"
    assert set(last_outcome.arrested_loser_ids) == {player_1.player_id, player_2.player_id}
    assert last_outcome.hands_by_player_id[player_0.player_id].count(ARANCIONE) == 4
    assert last_outcome.hands_by_player_id[player_1.player_id].count(ROSA) == 3
    # shape_by_player_id (2026-09-24, for the redesigned result modal):
    # unlike top_hand_shape (the winner's category only), every bettor's
    # own shape is kept — the tied losers' "full" surfaces here even
    # though it never appears on top_hand_shape/resolved.top_hand_shape.
    assert last_outcome.shape_by_player_id[player_0.player_id] == "poker"
    assert last_outcome.shape_by_player_id[player_1.player_id] == "full"
    assert last_outcome.shape_by_player_id[player_2.player_id] == "full"
    for pawn_id in filler_pawn_ids:
        assert state.pawns[pawn_id].role == PawnRole.IN_BASE

    # Whichever loser was processed first became the 6th Rat and evolved
    # straight into a Politici Link instead of staying a Rat (§A1); the
    # other landed as a plain Rat in the now-empty Jail's slot 0.
    loser_1 = find_player(state, player_1.player_id)
    loser_2 = find_player(state, player_2.player_id)
    loser_pawns = [
        state.pawns[pid]
        for player in (loser_1, loser_2)
        for pid in player.pawn_ids
        if state.pawns[pid].role in (PawnRole.RAT, PawnRole.LINK)
    ]
    rats = [p for p in loser_pawns if p.role == PawnRole.RAT]
    evolved = [p for p in loser_pawns if p.role == PawnRole.LINK]
    assert len(rats) == 1
    assert len(evolved) == 1
    assert evolved[0].contact_id == "politici"
    assert evolved[0].link_level == 1
    assert state.jail.slots[0].rat_pawn_id == rats[0].pawn_id
    for slot in state.jail.slots[1:]:
        assert slot.rat_pawn_id is None


def test_full_tie_carries_jackpot_to_next_match_without_naming_a_winner(game_data) -> None:
    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_two_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        # -> ARANCIONE,ARANCIONE,ROSA,ROSA,ROSA: full (3 ROSA/2 ARANCIONE)
        card_a_symbols=(ROSA, ROSA),
        card_b_symbols=(ROSA, ROSA),  # -> identical multiset: exact tie
    )
    player_0_id = state.players[0].player_id
    player_1_id = state.players[1].player_id
    state = _place_all_bets(bus, state)

    state, outcome = _reveal_all_cards(bus, state, {player_0_id: card_a, player_1_id: card_b})

    resolved = next(e for e in outcome.events if type(e).__name__ == "PokerMatchResolved")
    assert resolved.winner_id is None
    assert set(resolved.tied_ids) == {player_0_id, player_1_id}
    assert resolved.loser_ids == ()
    assert state.poker.pending_jackpot_chips == 2

    p0 = find_player(state, player_0_id)
    p1 = find_player(state, player_1_id)
    assert p0.base_inventory.poker_chip_count == 0
    assert p1.base_inventory.poker_chip_count == 0
    # Neither tied bettor's Gambler was touched (no win, no loss).
    assert len(state.board.den_gambler_pawn_ids) == 2


def test_winner_chip_count_is_capped_at_three(game_data) -> None:
    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_two_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, ARANCIONE),
        card_b_symbols=(ROSA, ROSA),
    )
    player_0_id = state.players[0].player_id
    player_1_id = state.players[1].player_id
    find_player(state, player_0_id).base_inventory.poker_chip_count = 3
    state = _place_all_bets(bus, state)

    state, _ = _reveal_all_cards(bus, state, {player_0_id: card_a, player_1_id: card_b})

    winner = find_player(state, player_0_id)
    assert winner.base_inventory.poker_chip_count == 3


def test_cannot_reveal_a_preti_gamble_card(game_data) -> None:
    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_two_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, ARANCIONE),
        card_b_symbols=(ROSA, ROSA),
    )
    state = _place_all_bets(bus, state)
    revealer = state.current_player_id
    preti_card_id = _preti_card_id(game_data)
    find_player(state, revealer).hand_card_ids.append(preti_card_id)

    outcome = bus.dispatch(
        state,
        PlayPokerCard(
            game_id=state.game_id,
            player_id=revealer,
            expected_revision=state.revision,
            match_id="m0",
            card_ids=(preti_card_id,),
        ),
    )

    assert isinstance(outcome, CommandFailure)
    assert outcome.error.code == "cannot_reveal_gamble_card"


# --- Preti-1: reveal 2 cards, choose 2 of the 4 symbols --------------------


def _setup_one_bettor_match(game_data, state, *, banco, card_a_symbols, card_b_symbols):
    """player_0 gets a Gambler and 2 hand cards with overridden
    `poker_symbols`, for testing the Preti-1 2-card reveal in isolation
    (no second bettor to compete against)."""
    player_0 = find_player(state, state.players[0].player_id)
    card_a = _non_preti_card_id(game_data)
    card_b = _non_preti_card_id(game_data, exclude={card_a})
    player_0.hand_card_ids = [card_a, card_b]
    _put_gambler(state, _fresh_pawn(state, 0))

    bus = _bus(game_data, poker_override={card_a: card_a_symbols, card_b: card_b_symbols})
    match = PokerMatchState(
        match_id="m0",
        launched_by_player_id=player_0.player_id,
        gamble_card_id=_preti_card_id(game_data),
        banco_symbols=banco,
    )
    state.poker.current_match = match

    events: list = []
    poker.resolve_round_match(state, events)
    return bus, match, card_a, card_b


def test_revealing_two_cards_without_the_skill_is_rejected(game_data) -> None:
    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_one_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, ROSA),
        card_b_symbols=(ROSA, ROSA),
    )
    state = _place_all_bets(bus, state)
    player_id = state.current_player_id

    outcome = bus.dispatch(
        state,
        PlayPokerCard(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            match_id="m0",
            card_ids=(card_a, card_b),
        ),
    )

    assert isinstance(outcome, CommandFailure)
    assert outcome.error.code == "cannot_reveal_two_cards"


def test_preti_1_reveal_two_cards_then_choose_symbols_end_to_end(game_data) -> None:
    """§A10 Preti-1: reveals both hand cards at once (both discarded
    immediately, matching the normal single-card case), pauses at
    WAITING_FOR_POKER_SYMBOL_CHOICE with all 4 symbols available, then
    picks 2 that *aren't* just "both symbols of one card" — proving the
    choice can genuinely mix symbols from the two revealed cards."""
    from dope_engine.domain.commands import ChoosePokerSymbols
    from dope_engine.domain.ids import SkillId

    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_one_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, PokerSymbolColor.VERDE),
        card_b_symbols=(PokerSymbolColor.GRIGIO, ROSA),
    )
    player_0 = find_player(state, state.players[0].player_id)
    player_0.skill_ids = [SkillId("skill_preti_1")]
    state = _place_all_bets(bus, state)
    player_id = state.current_player_id
    assert player_id == player_0.player_id

    reveal_outcome = bus.dispatch(
        state,
        PlayPokerCard(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            match_id="m0",
            card_ids=(card_a, card_b),
        ),
    )
    assert isinstance(reveal_outcome, CommandSuccess), reveal_outcome
    from dope_engine.domain.events import SkillEffectApplied

    assert {e.skill_id for e in reveal_outcome.events if isinstance(e, SkillEffectApplied)} == {
        SkillId("skill_preti_1")
    }
    state = reveal_outcome.state

    assert state.active_step == ActiveStep.WAITING_FOR_POKER_SYMBOL_CHOICE
    assert state.current_player_id == player_id
    pending = state.poker.pending_symbol_choice
    assert pending is not None
    assert pending.match_id == "m0"
    assert pending.player_id == player_id
    assert set(pending.available_symbols) == {
        ARANCIONE,
        PokerSymbolColor.VERDE,
        PokerSymbolColor.GRIGIO,
        ROSA,
    }
    new_player = find_player(state, player_id)
    assert card_a not in new_player.hand_card_ids
    assert card_b not in new_player.hand_card_ids

    # Mix one symbol from each revealed card instead of keeping a card's
    # own original pair together.
    chosen = (ARANCIONE, PokerSymbolColor.GRIGIO)
    choice_outcome = bus.dispatch(
        state,
        ChoosePokerSymbols(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            match_id="m0",
            chosen_symbols=chosen,
        ),
    )
    assert isinstance(choice_outcome, CommandSuccess), choice_outcome
    state = choice_outcome.state

    assert state.poker.pending_symbol_choice is None
    chosen_event = next(
        e for e in choice_outcome.events if type(e).__name__ == "PokerSymbolsChosen"
    )
    assert chosen_event.player_id == player_id
    assert chosen_event.chosen_symbols == chosen
    # Single bettor, nothing left to reveal -> match resolution completes
    # and `finish_round_poker_and_advance` clears `current_match`; the
    # resolved outcome lands in `last_outcome` instead.
    assert state.active_step != ActiveStep.WAITING_FOR_POKER_SYMBOL_CHOICE
    assert state.active_step != ActiveStep.WAITING_FOR_POKER_CARD
    assert state.poker.current_match is None
    assert state.poker.last_outcome is not None
    assert state.poker.last_outcome.match_id == "m0"


def test_play_poker_card_decision_offers_two_selections_with_the_skill(
    game_data, price_tracks, link_extra_action_types
) -> None:
    from dope_engine.application.legal_actions import get_legal_decision
    from dope_engine.domain.ids import SkillId

    card_contact_by_id = {c.card_id: c.contact_id for c in game_data.customer_cards}

    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_one_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, ARANCIONE),
        card_b_symbols=(ROSA, ROSA),
    )
    state = _place_all_bets(bus, state)

    without_skill = get_legal_decision(
        state,
        state.current_player_id,
        price_tracks,
        link_extra_action_types,
        card_contact_by_id=card_contact_by_id,
    )
    assert without_skill is not None
    assert without_skill.decision_type == "play_poker_card"
    assert without_skill.min_selections == 1
    assert without_skill.max_selections == 1

    # `_place_all_bets` dispatches through the command bus, which returns
    # a fresh state each time (never mutates in place) -- must re-fetch
    # the player from the *current* `state`, not the one captured before.
    player_0 = find_player(state, state.current_player_id)
    player_0.skill_ids = [SkillId("skill_preti_1")]
    with_skill = get_legal_decision(
        state,
        state.current_player_id,
        price_tracks,
        link_extra_action_types,
        card_contact_by_id=card_contact_by_id,
    )
    assert with_skill is not None
    assert with_skill.decision_type == "play_poker_card"
    assert with_skill.min_selections == 1
    assert with_skill.max_selections == 2
    offered_card_ids = {o.payload["card_id"] for o in with_skill.options}
    assert offered_card_ids == {card_a, card_b}


def test_choose_poker_symbols_rejects_a_symbol_not_among_the_four_revealed(game_data) -> None:
    from dope_engine.domain.commands import ChoosePokerSymbols
    from dope_engine.domain.ids import SkillId

    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_one_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, ARANCIONE),
        card_b_symbols=(ROSA, ROSA),
    )
    player_0 = find_player(state, state.players[0].player_id)
    player_0.skill_ids = [SkillId("skill_preti_1")]
    state = _place_all_bets(bus, state)
    player_id = state.current_player_id

    reveal_outcome = bus.dispatch(
        state,
        PlayPokerCard(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            match_id="m0",
            card_ids=(card_a, card_b),
        ),
    )
    state = reveal_outcome.state

    outcome = bus.dispatch(
        state,
        ChoosePokerSymbols(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            match_id="m0",
            chosen_symbols=(ARANCIONE, PokerSymbolColor.VERDE),  # VERDE never revealed
        ),
    )

    assert isinstance(outcome, CommandFailure)
    assert outcome.error.code == "symbol_not_available"


# --- round-flow integration (2026-09-04 redesign) --------------------------


def test_round_end_poker_resolves_through_the_command_bus_before_the_next_round(
    game_data,
) -> None:
    """End-to-end through the real command bus (not a direct
    `resolve_round_match` call, unlike the other tests above): launching
    Poker mid-round, passing the rest of that round for every player, and
    confirming the match is bet on, revealed and resolved — landing in
    `last_outcome` and clearing `current_match` — *before*
    `turn_flow._start_new_round` advances to round 2. This is the one
    genuinely new piece of machinery in the 2026-09-04 redesign: Poker
    resolution folded into `_advance_to_next_player_or_phase`'s own tail,
    not a separate POKER_PHASE reached only after the turn's 3rd round."""
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    launcher_id = state.current_player_id
    assert launcher_id == state.first_player_id
    launcher = find_player(state, launcher_id)
    gamble_card_id = _preti_card_id(game_data)
    reveal_card_id = _non_preti_card_id(game_data)
    launcher.hand_card_ids = [gamble_card_id, reveal_card_id]
    _prepare_for_launch(game_data, state, launcher, gamble_card_id)

    outcome = bus.dispatch(
        state,
        LaunchPoker(
            game_id=state.game_id,
            player_id=launcher_id,
            expected_revision=state.revision,
            card_id=gamble_card_id,
        ),
    )
    assert isinstance(outcome, CommandSuccess), outcome
    state = outcome.state
    match_id = state.poker.current_match.match_id
    assert state.active_step == ActiveStep.WAITING_FOR_MAIN_ACTION_TARGETS
    assert state.current_player_id == launcher_id

    # Launcher's own main action: nothing to do here, just move on.
    outcome = bus.dispatch(
        state,
        PassOptionalStep(
            game_id=state.game_id, player_id=launcher_id, expected_revision=state.revision
        ),
    )
    assert isinstance(outcome, CommandSuccess), outcome
    state = outcome.state

    # The other 3 players each take a no-op round (Grit + pass): no Links,
    # no stain eligibility at starting money, so a bare Grit/Pass pair is
    # a full, legal round for each of them.
    while state.current_player_id != launcher_id:
        current = state.current_player_id
        player = find_player(state, current)
        assert state.active_step == ActiveStep.WAITING_FOR_GRIT_ACTION
        outcome = bus.dispatch(
            state,
            ChooseGritAction(
                game_id=state.game_id,
                player_id=current,
                expected_revision=state.revision,
                grit_value=player.available_grit_values[0],
            ),
        )
        assert isinstance(outcome, CommandSuccess), outcome
        state = outcome.state
        outcome = bus.dispatch(
            state,
            PassOptionalStep(
                game_id=state.game_id, player_id=current, expected_revision=state.revision
            ),
        )
        assert isinstance(outcome, CommandSuccess), outcome
        state = outcome.state

    # The round's last player just finished: the match must now be
    # resolving (betting), still within round 1 — not yet round 2.
    assert state.action_round_index == 1
    assert state.active_step == ActiveStep.WAITING_FOR_POKER_BETS
    assert state.current_player_id == launcher_id  # sole own Gambler in the Den

    outcome = bus.dispatch(
        state,
        PlacePokerBet(
            game_id=state.game_id,
            player_id=launcher_id,
            expected_revision=state.revision,
            match_ids=(match_id,),
        ),
    )
    assert isinstance(outcome, CommandSuccess), outcome
    state = outcome.state
    assert state.active_step == ActiveStep.WAITING_FOR_POKER_CARD

    outcome = bus.dispatch(
        state,
        PlayPokerCard(
            game_id=state.game_id,
            player_id=launcher_id,
            expected_revision=state.revision,
            match_id=match_id,
            card_ids=(reveal_card_id,),
        ),
    )
    assert isinstance(outcome, CommandSuccess), outcome
    state = outcome.state

    # Sole bettor: the match resolves immediately, then round 2 begins —
    # `current_match` cleared, `last_outcome` set, back to the first
    # player's own round-start offer point (the launcher, having just won
    # solo, evolved their Gambler into a fresh Preti Link — so round 2
    # opens on that Link's own extra-action offer rather than skipping
    # straight to Grit, exactly as it would for any other newly-acquired
    # Link).
    assert state.poker.current_match is None
    assert state.poker.last_outcome is not None
    assert state.poker.last_outcome.match_id == match_id
    assert state.action_round_index == 2
    assert state.current_player_id == launcher_id
    assert state.active_step in (
        ActiveStep.WAITING_FOR_GRIT_ACTION,
        ActiveStep.WAITING_FOR_LINK_EXTRA_ACTION,
    )


def test_a_round_with_no_launch_skips_the_betting_step_entirely(game_data) -> None:
    """No Gamble card played this round -> `resolve_round_match` finds
    `current_match is None` and advances straight to the next round,
    never entering `WAITING_FOR_POKER_BETS`."""
    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    assert state.action_round_index == 1

    while state.action_round_index == 1:
        current = state.current_player_id
        player = find_player(state, current)
        assert state.active_step == ActiveStep.WAITING_FOR_GRIT_ACTION
        outcome = bus.dispatch(
            state,
            ChooseGritAction(
                game_id=state.game_id,
                player_id=current,
                expected_revision=state.revision,
                grit_value=player.available_grit_values[0],
            ),
        )
        assert isinstance(outcome, CommandSuccess), outcome
        state = outcome.state
        outcome = bus.dispatch(
            state,
            PassOptionalStep(
                game_id=state.game_id, player_id=current, expected_revision=state.revision
            ),
        )
        assert isinstance(outcome, CommandSuccess), outcome
        state = outcome.state
        assert state.active_step != ActiveStep.WAITING_FOR_POKER_BETS

    assert state.action_round_index == 2
    assert state.poker.current_match is None
    assert state.active_step == ActiveStep.WAITING_FOR_GRIT_ACTION


# --- the cards are chosen in secret and turned over together ---------------
# (game designer, 2026-10-24: "i giocatori scelgono la carta segretamente e poi si rivelano
# tutte assieme")


def _event_names(events) -> list[str]:
    return [type(e).__name__ for e in events]


def _play_card(bus, state, player_id, card_ids):
    outcome = bus.dispatch(
        state,
        PlayPokerCard(
            game_id=state.game_id,
            player_id=player_id,
            expected_revision=state.revision,
            match_id="m0",
            card_ids=tuple(card_ids),
        ),
    )
    assert isinstance(outcome, CommandSuccess), outcome
    return outcome


def test_a_chosen_card_stays_secret_until_every_bettor_has_chosen(game_data) -> None:
    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_two_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, ARANCIONE),
        card_b_symbols=(ROSA, ROSA),
    )
    cards = {state.players[0].player_id: card_a, state.players[1].player_id: card_b}
    state = _place_all_bets(bus, state)
    first = state.current_player_id

    first_choice = _play_card(bus, state, first, [cards[first]])

    # Nobody is told which card: only that the player has chosen.
    assert _event_names(first_choice.events) == ["PokerCardCommitted"]
    assert first_choice.events[0].player_id == first and first_choice.events[0].card_count == 1
    state = first_choice.state
    assert state.active_step == ActiveStep.WAITING_FOR_POKER_CARD
    assert state.current_player_id != first
    assert state.poker.last_outcome is None  # nothing resolved yet
    # The card has left the hand, but it is only known to the server.
    assert cards[first] not in find_player(state, first).hand_card_ids
    assert state.poker.current_match.committed_card_ids_by_player_id == {first: (cards[first],)}

    second = state.current_player_id
    last_choice = _play_card(bus, state, second, [cards[second]])

    # The last choice turns every card over at once, in rotation order, and resolves the match.
    names = _event_names(last_choice.events)
    assert names[:3] == ["PokerCardCommitted", "PokerCardRevealed", "PokerCardRevealed"]
    assert names.index("PokerMatchResolved") > 2
    revealed = [e for e in last_choice.events if type(e).__name__ == "PokerCardRevealed"]
    assert [(e.player_id, e.card_id) for e in revealed] == [
        (first, cards[first]),
        (second, cards[second]),
    ]
    assert last_choice.state.poker.last_outcome is not None


def test_no_view_ever_names_a_card_chosen_for_the_match(game_data, price_tracks) -> None:
    from dope_engine.application.views import build_player_view

    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_two_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, ARANCIONE),
        card_b_symbols=(ROSA, ROSA),
    )
    cards = {state.players[0].player_id: card_a, state.players[1].player_id: card_b}
    state = _place_all_bets(bus, state)
    first = state.current_player_id
    state = _play_card(bus, state, first, [cards[first]]).state

    for viewer in state.player_order:
        view = build_player_view(state, viewer, price_tracks)
        assert cards[first] not in repr(view)


def test_two_cards_with_preti_1_are_chosen_and_their_symbols_picked_in_secret(game_data) -> None:
    from dope_engine.domain.commands import ChoosePokerSymbols
    from dope_engine.domain.ids import SkillId

    state, _ = _new_game(game_data)
    holder = state.players[0].player_id  # two cards and the Skill
    other = state.players[1].player_id  # one card
    card_a = _non_preti_card_id(game_data)
    card_x = _non_preti_card_id(game_data, exclude={card_a})
    card_b = _non_preti_card_id(game_data, exclude={card_a, card_x})
    find_player(state, holder).hand_card_ids = [card_a, card_x]
    find_player(state, holder).skill_ids = [SkillId("skill_preti_1")]
    find_player(state, other).hand_card_ids = [card_b]
    _put_gambler(state, _fresh_pawn(state, 0))
    _put_gambler(state, _fresh_pawn(state, 1))
    bus = _bus(
        game_data,
        poker_override={
            card_a: (ARANCIONE, PokerSymbolColor.VERDE),
            card_x: (PokerSymbolColor.GRIGIO, ROSA),
            card_b: (ROSA, ROSA),
        },
    )
    state.poker.current_match = PokerMatchState(
        match_id="m0",
        launched_by_player_id=holder,
        gamble_card_id=_preti_card_id(game_data),
        banco_symbols=(ARANCIONE, ARANCIONE, ROSA),
    )
    poker.resolve_round_match(state, [])
    state = _place_all_bets(bus, state)

    chosen = (ARANCIONE, PokerSymbolColor.GRIGIO)
    commands_run: list[list] = []
    while state.active_step in (
        ActiveStep.WAITING_FOR_POKER_CARD,
        ActiveStep.WAITING_FOR_POKER_SYMBOL_CHOICE,
    ):
        current = state.current_player_id
        if state.active_step == ActiveStep.WAITING_FOR_POKER_SYMBOL_CHOICE:
            outcome = bus.dispatch(
                state,
                ChoosePokerSymbols(
                    game_id=state.game_id,
                    player_id=current,
                    expected_revision=state.revision,
                    match_id="m0",
                    chosen_symbols=chosen,
                ),
            )
            assert isinstance(outcome, CommandSuccess), outcome
        else:
            outcome = _play_card(
                bus, state, current, [card_a, card_x] if current == holder else [card_b]
            )
        commands_run.append(_event_names(outcome.events))
        state = outcome.state

    *earlier, last = commands_run
    # Until the last player has chosen, no card or symbol is shown to anyone.
    for names in earlier:
        assert "PokerCardRevealed" not in names and "PokerSymbolsChosen" not in names
        assert "PokerMatchResolved" not in names
    # Then everything is shown together, and only then is the match resolved.
    assert last.count("PokerCardRevealed") == 3
    assert last.count("PokerSymbolsChosen") == 1
    assert last.index("PokerMatchResolved") > max(
        i for i, n in enumerate(last) if n in ("PokerCardRevealed", "PokerSymbolsChosen")
    )
    assert state.poker.last_outcome is not None
    assert state.poker.last_outcome.hands_by_player_id[holder] == (
        ARANCIONE,
        ARANCIONE,
        ROSA,
        *chosen,
    )


def test_a_saved_match_from_before_the_secret_choice_still_loads_and_resolves(game_data) -> None:
    from dope_engine.domain.serialization import from_json_dict, to_json_dict

    state, _ = _new_game(game_data)
    bus, match, card_a, card_b = _setup_two_bettor_match(
        game_data,
        state,
        banco=(ARANCIONE, ARANCIONE, ROSA),
        card_a_symbols=(ARANCIONE, ARANCIONE),
        card_b_symbols=(ROSA, ROSA),
    )
    old_save = to_json_dict(match)
    del old_save["committed_card_ids_by_player_id"]
    del old_save["committed_symbols_by_card_id"]

    loaded = from_json_dict(PokerMatchState, old_save)

    assert loaded.committed_card_ids_by_player_id == {}
    assert loaded.committed_symbols_by_card_id == {}
    # Everybody had already "revealed" the old way: resolving needs nothing committed.
    state.poker.current_match = loaded
    loaded.bets_by_player_id = {p.player_id: 1 for p in state.players[:2]}
    loaded.revealed_symbols_by_player_id = {
        state.players[0].player_id: (ARANCIONE, ARANCIONE),
        state.players[1].player_id: (ROSA, ROSA),
    }
    events: list = []
    poker._advance_current_match_resolution(state, events)
    assert "PokerMatchResolved" in _event_names(events)
    assert "PokerCardRevealed" not in _event_names(events)


def test_raid_stains_the_rep_of_a_job_completed_by_the_turns_last_poker(game_data) -> None:
    """Bug (game designer, 2026-11-26): in the turn's 3rd round the launcher won the Poker, got to
    2 Chips, completed the Poker Job and took their first REP — but that turn's lost Raid did
    not stain it. The Poker resolves inside the command that ends the round and the Raid ran in
    that same command, while a completed Job is only noticed after the command and its REP only
    lands when the reward is claimed. The Raid must wait for the reward, then find the token.

    Every player has 0 Rats, so the "fewest Criminals in Jail" Raid is an exact tie: it catches
    all four, whoever is in which team."""
    from dope_engine.domain.commands import ChooseJobReward
    from dope_engine.domain.enums import GamePhase
    from dope_engine.domain.ids import JobId
    from dope_engine.domain.invariants import validate_invariants
    from dope_engine.rules import jobs

    state, _ = _new_game(game_data)
    bus = _bus(game_data)
    job_by_id = {j.job_id: j for j in game_data.jobs}
    jobs.register_handlers(bus, job_by_id=job_by_id)
    jobs.register_post_success_hook(bus, job_by_id=job_by_id)

    state.action_round_index = 3  # the turn's last round
    launcher_id = state.current_player_id
    launcher = find_player(state, launcher_id)
    gamble_card_id = _preti_card_id(game_data)
    reveal_card_id = _non_preti_card_id(game_data)
    launcher.hand_card_ids = [gamble_card_id, reveal_card_id]
    _prepare_for_launch(game_data, state, launcher, gamble_card_id)

    # The Poker Job ("2 Chips") is the launcher's revealed tier-3 Job, and they hold 1 Chip: the
    # solo win below makes it 2. No REP on the board yet.
    launcher.base_inventory.poker_chip_count = 1
    poker_job = job_by_id[JobId("job_03")]
    progress = state.jobs.progress_by_player[launcher_id]
    progress.tier_piles[poker_job.tier] = [
        j for j in progress.tier_piles[poker_job.tier] if j != poker_job.job_id
    ]
    progress.revealed_job_id_by_tier[poker_job.tier] = poker_job.job_id
    assert not any(c.player_id == launcher_id for c in state.jobs.board)

    criterion_by_raid = state.configuration["raid_escape_criterion_by_raid_card_id"]
    state.raids.current_turn_card_id = next(
        raid_id
        for raid_id, criterion in criterion_by_raid.items()
        if criterion == "least_criminals_in_jail"
    )

    def dispatch(command):
        outcome = bus.dispatch(state, command)
        assert isinstance(outcome, CommandSuccess), outcome
        validate_invariants(outcome.state)
        return outcome

    outcome = dispatch(
        LaunchPoker(
            game_id=state.game_id,
            player_id=launcher_id,
            expected_revision=state.revision,
            card_id=gamble_card_id,
        )
    )
    state = outcome.state
    match_id = state.poker.current_match.match_id
    outcome = dispatch(
        PassOptionalStep(
            game_id=state.game_id, player_id=launcher_id, expected_revision=state.revision
        )
    )
    state = outcome.state
    while state.current_player_id != launcher_id:
        current = state.current_player_id
        player = find_player(state, current)
        state = dispatch(
            ChooseGritAction(
                game_id=state.game_id,
                player_id=current,
                expected_revision=state.revision,
                grit_value=player.available_grit_values[0],
            )
        ).state
        state = dispatch(
            PassOptionalStep(
                game_id=state.game_id, player_id=current, expected_revision=state.revision
            )
        ).state
    assert state.active_step == ActiveStep.WAITING_FOR_POKER_BETS
    state = dispatch(
        PlacePokerBet(
            game_id=state.game_id,
            player_id=launcher_id,
            expected_revision=state.revision,
            match_ids=(match_id,),
        )
    ).state
    outcome = dispatch(
        PlayPokerCard(
            game_id=state.game_id,
            player_id=launcher_id,
            expected_revision=state.revision,
            match_id=match_id,
            card_ids=(reveal_card_id,),
        )
    )
    state = outcome.state

    # The Poker is won and the Job completed, but the Raid is held back for the reward.
    assert state.poker.last_outcome is not None
    assert "RaidResolved" not in _event_names(outcome.events)
    assert state.turn_index == 1
    assert state.phase is GamePhase.SHOWDOWN_PHASE
    assert state.pending_showdown is True
    assert state.active_step == ActiveStep.WAITING_FOR_JOB_REWARD
    assert state.pending_job_reward.queue[0].player_id == launcher_id
    assert state.raids.last_outcome is None

    free_column = next(
        c.column_index for c in state.jobs.board if c.job_id == "job_03" and c.player_id is None
    )
    outcome = dispatch(
        ChooseJobReward(
            game_id=state.game_id,
            player_id=launcher_id,
            expected_revision=state.revision,
            column_index=free_column,
        )
    )
    state = outcome.state

    # The reward claimed, the Raid hits — and finds the REP.
    names = _event_names(outcome.events)
    assert "RaidResolved" in names and "TurnEnded" in names
    assert names.index("RaidResolved") < names.index("TurnEnded")
    assert state.pending_showdown is False
    assert state.turn_index == 2
    assert set(state.raids.last_outcome.caught_team) == {p.player_id for p in state.players}
    cells = [c for c in state.jobs.board if c.player_id == launcher_id]
    assert cells and all(c.stained for c in cells)
    assert "ReputationStained" in names
