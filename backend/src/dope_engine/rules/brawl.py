"""Rissa/Brawl (RULES_CANONICAL.md §D1): triggered by rules/movement.py
the instant a Move brings the 5th Criminal into a Hood — never by
Placement (rules/economy.py caps Placement below that count).

A 2-phase interactive sub-flow — declare (ActiveStep.WAITING_FOR_
BRAWL_CARD — each participant, in turn, plays one hand card face-down or
passes), reward (WAITING_FOR_BRAWL_REWARD — the winner resolves 3 things
in sequence for each defeated participant: money-or-card, an optional
Link evolution of their own, and where the defeated Criminals go).
`state.pending_brawl` (a `BrawlProgress`) tracks which of these
sub-steps is active; nothing about it is exposed in a player's GameView
beyond what's already public (a played-but-not-yet-revealed card's
*identity* stays hidden, same as any other hand card).

Once every participant has declared, all played cards reveal and
resolve automatically in that same command — no separate reveal step:
a card's Guns always join its own owner's Force (game designer,
2026-09-25: "vorrei semplificare, facendo che le pistole vengono
assegnate sempre a sé stessi in positivo, senza chiedere a chi
assegnarle" — supersedes the 2026-08-01 "send to any one target, self
or an opponent" rule below, RULES_CANONICAL.md updated to match).

Confirmed by the game designer (2026-08-01, RULES_CANONICAL.md §D1):
- The winner's money-vs-card choice is independent per defeated
  participant.
- The winner picks which unrevealed Hood the defeated Criminals go to.
- The final tie-break ("il primo giocatore, o seguenti") is seat
  rotation from `first_player_id`.
- Exactly *one* Criminal per defeated participant is sent away, even if
  they have more than one of their own physically in the Hood
  contributing to their Force — the rest stay put.
- Only players with at least one physical Criminal in the Hood
  participate. A Link at the Hood's Contact adds to an
  *already-participating* player's Force — all 3 levels' worth, if a
  player holds Links at more than one level there — but never makes a
  Link-only player (no Criminal there) a participant on its own
  (`compute_participants`). A card's own Guns range 0-4 depending on
  which card is played; there's no fixed per-Rissa Gun total.

One PROVISIONAL call remains (docs/rules/RULES_PENDING.md): a stolen
card is picked at random rather than chosen by the winner, since hands
are hidden information the winner has no in-fiction way to see into.

Confirmed by the game designer (2026-08-02): the 5-card hand limit is
checked *only* at the end of a player's own turn, full stop — a
"bystander" (any Rissa participant other than `resume_player_id`) who
receives a reward or relocation card mid-turn simply holds onto the
overflow until their own next end-of-turn check, even across phases.
No auto-discard for anyone but the acting player at their own turn's
end.

"Easy Price" variant (game designer, 2026-10-20, `brawl_reward_mode: "steal_card"`): the winner no
longer chooses between money and a card — the reward is always a random card of each defeated
participant (nothing if that participant has none), applied automatically. The cards that add
something stay and add to it: SHAKE DOWN +4$ (2$ + its bonus), TAKE THE POT a Poker Chip, SPOILS a
Dope of the winner's choice (the only decision left, and only when the loser holds more than one
type of Dope).

Also "Easy Price" (game designer, 2026-12-08, `brawl_cop_arrests_losers`): when the Hood of the
Rissa already has a Cop, the defeated Criminals are not sent to a hidden Hood but arrested, exactly
like cards 33/34 "FALL GUY" (`cop_arrests_losers`, `_send_losers_to_jail_if_due`); no hidden Hood
is revealed and no card is drawn. The Cop that enters after the Rissa does not count.

Known gap, not yet handled: relocating a defeated Criminal into a
just-revealed Hood does not itself re-check for a *new* Rissa there —
with the one-Criminal-per-loser rule above and only 4 players in the
game, at most 3 losers (and so at most 3 Criminals) can ever converge
on one freshly revealed (and therefore empty) Hood in a single
resolution, safely under its capacity; a nested trigger is still
deliberately not attempted (would need a stack of pending Brawls), and
the capacity check on the relocation itself is kept only as a
defensive fallback.
"""

from __future__ import annotations

from dope_engine.application.command_bus import (
    CommandBus,
    CommandFailure,
    CommandOutcome,
    CommandSuccess,
)
from dope_engine.domain.commands import (
    ChooseBrawlLinkEvolution,
    ChooseBrawlLoserReward,
    ChooseBrawlRelocationDestination,
    PlayBrawlCard,
)
from dope_engine.domain.content import CoveredHoodTileDefinition
from dope_engine.domain.entities import HoodState, PawnLocation
from dope_engine.domain.enums import ActiveStep, DopeType, GamePhase, PawnRole
from dope_engine.domain.errors import DomainError, wrong_phase, wrong_player
from dope_engine.domain.events import (
    BrawlCardDeclared,
    BrawlCardRevealed,
    BrawlLoserRewardChosen,
    BrawlResolved,
    BrawlStarted,
    BrawlTriggerTollCollected,
    CoveredHoodRevealed,
    DomainEvent,
    PawnDefeatedInBrawl,
)
from dope_engine.domain.ids import CardId, ContactId, HoodId, PawnId, PlayerId, TileId
from dope_engine.domain.rng import GameRandom
from dope_engine.domain.state import (
    BrawlProgress,
    BrawlRewardSummary,
    GameState,
    LastBrawlOutcome,
    PlayerState,
    find_player,
)
from dope_engine.rules import economy, jail, links, skills, turn_flow
from dope_engine.rules.event_utils import emit as _emit
from dope_engine.rules.event_utils import emit_skill_effects

# The money a winner takes from a defeated participant who is "robbed" (cards add to it).
BASE_MONEY_REWARD = 2


def _take_poker_chip(state: GameState, winner: PlayerState, loser: PlayerState) -> None:
    """A Poker Chip passes from the loser's Covo to the winner's. A Covo never holds more than 3
    Chips (game designer, 2026-10-20: "il limite di chip per tipo nel Covo deve sempre essere 3"):
    over the cap the Chip is lost, like any other overflow (the Dope rule, §A2)."""
    loser.base_inventory.poker_chip_count -= 1
    cap = state.configuration["base_max_chips_per_category"]
    winner.base_inventory.poker_chip_count = min(cap, winner.base_inventory.poker_chip_count + 1)


def steal_card_mode(state: GameState) -> bool:
    """"Easy Price": the Rissa reward is always a card (see the module docstring)."""
    return state.configuration.get("brawl_reward_mode") == "steal_card"


def register_handlers(
    bus: CommandBus,
    *,
    gun_count_by_card_id: dict[CardId, int],
    card_contact_by_id: dict[CardId, ContactId],
    tile_by_id: dict[TileId, CoveredHoodTileDefinition],
) -> None:
    bus.register(
        PlayBrawlCard,
        lambda s, c: _handle_play_brawl_card(s, c, gun_count_by_card_id, card_contact_by_id),
    )
    bus.register(ChooseBrawlLoserReward, _handle_choose_brawl_loser_reward)
    bus.register(ChooseBrawlLinkEvolution, _handle_choose_brawl_link_evolution)
    bus.register(
        ChooseBrawlRelocationDestination,
        lambda s, c: _handle_choose_brawl_relocation_destination(s, c, tile_by_id),
    )


# --- starting a Rissa -------------------------------------------------


def compute_participants(state: GameState, hood: HoodState) -> set[PlayerId]:
    """§D1 (confirmed by the game designer): only players with at least
    one physical Criminal in this Hood participate. A Link at the
    Hood's Contact adds to an *already-participating* player's Force
    (see `_force_by_player`) — it never makes a player who has no
    Criminal here a participant on its own."""
    return {state.pawns[pid].owner_player_id for pid in hood.criminal_pawn_ids}


def _declaration_order(
    state: GameState, participants: set[PlayerId], triggering_player_id: PlayerId
) -> list[PlayerId]:
    start = state.player_order.index(triggering_player_id)
    rotation = state.player_order[start + 1 :] + state.player_order[: start + 1]
    return [player_id for player_id in rotation if player_id in participants]


def start_brawl(
    state: GameState,
    hood: HoodState,
    resume_player_id: PlayerId,
    remaining_moves: list[tuple[PawnId, HoodId, ContactId | None, ContactId | None]],
    events: list[DomainEvent],
) -> None:
    participants = compute_participants(state, hood)
    order = _declaration_order(state, participants, resume_player_id)
    progress = BrawlProgress(
        hood_id=hood.hood_id,
        triggering_player_id=resume_player_id,
        participants=order,
        resume_player_id=resume_player_id,
        remaining_moves=list(remaining_moves),
    )
    state.pending_brawl = progress
    _emit(
        state,
        events,
        BrawlStarted,
        hood_id=hood.hood_id,
        triggering_player_id=resume_player_id,
        participant_ids=tuple(order),
    )

    # Cards 024/030/040 "FIGHT!!" ("se inizi una Rissa, prendi 1$ da
    # ogni pedina nemica", game designer, 2026-08-31, confirmed scope:
    # every opposing Criminal physically in this Hood) — applies as soon
    # as the Rissa starts, independent of how it later resolves; a
    # single-participant Rissa naturally collects nothing (no opposing
    # Criminal ever put it there in the first place).
    triggering_player = find_player(state, resume_player_id)
    boost = triggering_player.active_card_boost
    if boost is not None and boost["type"] == "brawl_trigger_toll":
        amount_per_pawn = boost["amount_per_pawn"]
        pawn_count_by_victim: dict[PlayerId, int] = {}
        for pawn_id in hood.criminal_pawn_ids:
            owner_id = state.pawns[pawn_id].owner_player_id
            if owner_id == resume_player_id:
                continue
            pawn_count_by_victim[owner_id] = pawn_count_by_victim.get(owner_id, 0) + 1
        for victim_id, pawn_count in pawn_count_by_victim.items():
            victim = find_player(state, victim_id)
            amount = min(amount_per_pawn * pawn_count, victim.money)
            victim.money -= amount
            triggering_player.money += amount
            _emit(
                state,
                events,
                BrawlTriggerTollCollected,
                player_id=resume_player_id,
                victim_player_id=victim_id,
                pawn_count=pawn_count,
                amount=amount,
            )

    if len(order) <= 1:
        # No opponent to fight: the sole participant wins by default,
        # nothing to declare/assign/reward.
        progress.winner_id = order[0] if order else None
        _emit(
            state,
            events,
            BrawlResolved,
            hood_id=hood.hood_id,
            force_by_player_id={},
            winner_id=progress.winner_id,
            loser_ids=(),
            pawn_count_by_player_id={},
            gun_total_by_player_id={},
        )
        state.last_brawl_outcome = LastBrawlOutcome(
            hood_id=hood.hood_id,
            winner_id=progress.winner_id,
            loser_ids=(),
            force_by_player_id={},
            pawn_count_by_player_id={},
            gun_total_by_player_id={},
        )
        _finish_brawl(state, progress, events)
        return

    state.active_step = ActiveStep.WAITING_FOR_BRAWL_CARD
    state.current_player_id = order[0]


def _continue(state: GameState, events: list[DomainEvent]) -> CommandOutcome:
    state.event_log_cursor += len(events)
    return CommandSuccess(state=state, events=tuple(events))


def _validate_brawl_step(
    state: GameState, player_id: PlayerId, expected_step: ActiveStep
) -> DomainError | None:
    if state.phase != GamePhase.ACTION_PHASE:
        return wrong_phase(GamePhase.ACTION_PHASE.value, state.phase.value)
    if state.current_player_id != player_id:
        return wrong_player(str(state.current_player_id), str(player_id))
    if state.active_step != expected_step or state.pending_brawl is None:
        return DomainError(
            code="wrong_active_step",
            message=f"Not waiting for that Rissa step (state is at '{state.active_step.value}').",
            details={"actual_step": state.active_step.value},
        )
    return None


# --- declare step -----------------------------------------------------


def _handle_play_brawl_card(
    state: GameState,
    command: PlayBrawlCard,
    gun_count_by_card_id: dict[CardId, int],
    card_contact_by_id: dict[CardId, ContactId],
) -> CommandOutcome:
    error = _validate_brawl_step(state, command.player_id, ActiveStep.WAITING_FOR_BRAWL_CARD)
    if error is not None:
        return CommandFailure(error)

    progress = state.pending_brawl
    assert progress is not None
    player = find_player(state, command.player_id)
    if command.card_id is not None and command.card_id not in player.hand_card_ids:
        return CommandFailure(
            DomainError(
                code="card_not_in_hand",
                message=f"Card '{command.card_id}' is not in your hand.",
                details={},
            )
        )

    state.revision += 1
    events: list[DomainEvent] = []

    if command.card_id is not None:
        player.hand_card_ids.remove(command.card_id)
    progress.played_card_id_by_player[command.player_id] = command.card_id
    _emit(
        state,
        events,
        BrawlCardDeclared,
        player_id=command.player_id,
        played_a_card=command.card_id is not None,
    )

    progress.declare_index += 1
    if progress.declare_index < len(progress.participants):
        state.current_player_id = progress.participants[progress.declare_index]
        return _continue(state, events)
    return _reveal_cards_and_resolve(
        state, progress, events, gun_count_by_card_id, card_contact_by_id
    )


# --- reveal step --------------------------------------------------------


def _reveal_cards_and_resolve(
    state: GameState,
    progress: BrawlProgress,
    events: list[DomainEvent],
    gun_count_by_card_id: dict[CardId, int],
    card_contact_by_id: dict[CardId, ContactId],
) -> CommandOutcome:
    """Every participant declared — reveal every played card at once and
    discard it (2026-09-25: no per-player reveal step, no target to
    choose; a card's Guns always join its own owner's Force, computed in
    `_force_by_player`)."""
    for player_id in progress.participants:
        card_id = progress.played_card_id_by_player.get(player_id)
        if card_id is None:
            continue
        contact_id = card_contact_by_id[card_id]
        state.decks.customer_decks_by_contact[contact_id].discard_pile_card_ids.append(card_id)
        _emit(
            state,
            events,
            BrawlCardRevealed,
            player_id=player_id,
            card_id=card_id,
            gun_count=gun_count_by_card_id.get(card_id, 0),
        )
    return _resolve_forces_and_start_reward(state, progress, events, gun_count_by_card_id)


# --- force + winner/loser determination ----------------------------------


def _force_by_player(
    state: GameState, progress: BrawlProgress, gun_count_by_card_id: dict[CardId, int]
) -> tuple[dict[PlayerId, int], dict[PlayerId, int], dict[PlayerId, int]]:
    """Returns `(force, pawn_count, gun_total)` — `force` (the number
    that actually decides winner/loser, unchanged from before) alongside
    the breakdown it's built from, for the result modal (game designer,
    2026-08-23: "per ciascun partecipante deve essere chiaro il
    punteggio di pawns +/- pistole, il totale"). `pawn_count` is pure
    physical presence (Criminals + Links in the Hood); `gun_total` is
    every Gun adjustment — a Skill's own bonus plus a played card's own
    Guns, always added to that same card's owner (2026-09-25: no more
    choosing a target, so `gun_total` is never negative from this).
    `force[pid] == pawn_count[pid] + gun_total[pid]` always."""
    hood = state.board.hoods[progress.hood_id]
    pawn_count: dict[PlayerId, int] = {}
    gun_total: dict[PlayerId, int] = {}
    for player_id in progress.participants:
        criminal_count = sum(
            1 for pid in hood.criminal_pawn_ids if state.pawns[pid].owner_player_id == player_id
        )
        link_count = sum(
            1
            for pawn in state.pawns.values()
            if pawn.role == PawnRole.LINK
            and pawn.contact_id == hood.contact_id
            and pawn.owner_player_id == player_id
        )
        pawn_count[player_id] = criminal_count + link_count
        # §A10 Studenti-2 (corrected 2026-08-02): every participant in
        # this Hood always fights, whether or not they played a card
        # this Rissa — the bonus Gun is unconditional, not tied to the
        # card-assignment mechanism.
        gun_total[player_id] = skills.extra_gun_bonus(state, find_player(state, player_id))
        # Card 022 "FIGHT!!" ("se provochi una Rissa, hai +2 Pistole",
        # game designer, 2026-08-28 — replaces an earlier placeholder
        # text with no dice mechanic to back it): only the pawn whose own
        # move triggered this Rissa (`progress.triggering_player_id`)
        # gets it, unlike Studenti-2's unconditional bonus above.
        # `active_card_boost` survives this far unmodified — `start_brawl`
        # returns out of `process_move_queue` before that package's own
        # `finish_action_or_extra` call, which is the one place it gets
        # cleared (rules/turn_flow.py).
        if player_id == progress.triggering_player_id:
            boost = find_player(state, player_id).active_card_boost
            if boost is not None and boost["type"] == "provoker_gun_bonus":
                gun_total[player_id] += boost["amount"]
            elif boost is not None and boost["type"] == "provoker_gun_bonus_per_cop":
                # Card 22 "RIOT SQUAD" (game designer, 2026-10-15): +2 Guns for each Cop
                # already in the Hood (the Cop that enters after the Rissa does not count).
                gun_total[player_id] += boost["amount"] * len(hood.cop_ids)
        # 2026-09-25: a played card's Guns always join its own owner's
        # Force — no more choosing a target.
        gun_total[player_id] += _guns_played(progress, player_id, gun_count_by_card_id)

    force = {pid: pawn_count[pid] + gun_total[pid] for pid in progress.participants}
    return force, pawn_count, gun_total


def _effective_guns(card_id: CardId | None, gun_count_by_card_id: dict[CardId, int]) -> int:
    if card_id is None:
        return 0
    return gun_count_by_card_id.get(card_id, 0)


def _guns_played(
    progress: BrawlProgress,
    player_id: PlayerId,
    gun_count_by_card_id: dict[CardId, int],
) -> int:
    card_id = progress.played_card_id_by_player.get(player_id)
    return _effective_guns(card_id, gun_count_by_card_id)


def _break_tie_for_winner(
    state: GameState,
    progress: BrawlProgress,
    tied: list[PlayerId],
    gun_count_by_card_id: dict[CardId, int],
) -> PlayerId:
    if len(tied) == 1:
        return tied[0]

    min_guns = min(_guns_played(progress, p, gun_count_by_card_id) for p in tied)
    tied = [p for p in tied if _guns_played(progress, p, gun_count_by_card_id) == min_guns]
    if len(tied) == 1:
        return tied[0]

    if progress.triggering_player_id in tied:
        return progress.triggering_player_id

    start = state.player_order.index(state.first_player_id)
    rotation = state.player_order[start:] + state.player_order[:start]
    for player_id in rotation:
        if player_id in tied:
            return player_id
    return tied[0]  # unreachable: rotation always covers every player_order entry


def _resolve_forces_and_start_reward(
    state: GameState,
    progress: BrawlProgress,
    events: list[DomainEvent],
    gun_count_by_card_id: dict[CardId, int],
) -> CommandOutcome:
    force, pawn_count, gun_total = _force_by_player(state, progress, gun_count_by_card_id)
    for player_id in progress.participants:
        emit_skill_effects(
            state,
            events,
            player_id,
            skills.matching_skill_ids(state, find_player(state, player_id), "extra_gun"),
        )
    max_force = max(force.values())
    top = [p for p in progress.participants if force[p] == max_force]
    winner_id = _break_tie_for_winner(state, progress, top, gun_count_by_card_id)

    remaining = [p for p in progress.participants if p != winner_id]
    loser_ids: list[PlayerId] = []
    if remaining:
        min_force = min(force[p] for p in remaining)
        loser_ids = [p for p in remaining if force[p] == min_force]

    progress.winner_id = winner_id
    progress.loser_ids = loser_ids
    _emit(
        state,
        events,
        BrawlResolved,
        hood_id=progress.hood_id,
        force_by_player_id=dict(force),
        winner_id=winner_id,
        loser_ids=tuple(loser_ids),
        pawn_count_by_player_id=dict(pawn_count),
        gun_total_by_player_id=dict(gun_total),
    )
    outcome = LastBrawlOutcome(
        hood_id=progress.hood_id,
        winner_id=winner_id,
        loser_ids=tuple(loser_ids),
        force_by_player_id=dict(force),
        pawn_count_by_player_id=dict(pawn_count),
        gun_total_by_player_id=dict(gun_total),
    )
    if steal_card_mode(state) and loser_ids:
        # Published with what was taken, once every defeated participant has been dealt with.
        progress.pending_outcome = outcome
    else:
        state.last_brawl_outcome = outcome

    if not loser_ids:
        return _finish_brawl(state, progress, events)

    state.active_step = ActiveStep.WAITING_FOR_BRAWL_REWARD
    state.current_player_id = winner_id
    if steal_card_mode(state):
        _auto_resolve_steal_rewards(state, progress, events)
        if progress.reward_loser_index >= len(progress.loser_ids):
            return _after_loser_reward(state, progress, events)
    return _continue(state, events)


def _dope_types_held(player: PlayerState) -> list[DopeType]:
    return [dt for dt in DopeType if player.base_inventory.dope_counts.get(dt, 0) > 0]


def _needs_dope_choice(state: GameState, progress: BrawlProgress) -> bool:
    """"Easy Price": the only decision left in the reward step — which Dope SPOILS takes, when the
    next defeated participant holds more than one type."""
    winner = find_player(state, progress.winner_id)  # type: ignore[arg-type]
    boost = winner.active_card_boost
    if boost is None or boost["type"] != "brawl_reward_dope_theft":
        return False
    loser = find_player(state, progress.loser_ids[progress.reward_loser_index])
    return len(_dope_types_held(loser)) > 1


def _apply_steal_reward(
    state: GameState,
    progress: BrawlProgress,
    loser_id: PlayerId,
    events: list[DomainEvent],
    dope_type: DopeType | None,
) -> None:
    """"Easy Price" reward for one defeated participant: a random card of theirs (if they have
    one), plus what the winner's card adds — SHAKE DOWN money (2$ + its bonus, up to what the
    loser has), TAKE THE POT a Poker Chip, SPOILS a Dope (`dope_type`, or the only type held)."""
    winner = find_player(state, progress.winner_id)  # type: ignore[arg-type]
    loser = find_player(state, loser_id)
    boost = winner.active_card_boost

    stolen_card_id: CardId | None = None
    if loser.hand_card_ids:
        rng = GameRandom.from_state(state.rng_state)
        stolen_card_id = rng.choice(loser.hand_card_ids)
        state.rng_state = rng.get_state()
        loser.hand_card_ids.remove(stolen_card_id)
        winner.hand_card_ids.append(stolen_card_id)

    money = 0
    if boost is not None and boost["type"] == "brawl_reward_money_bonus":
        money = min(BASE_MONEY_REWARD + boost["amount"], loser.money)
        loser.money -= money
        winner.money += money

    took_chip = False
    if (
        boost is not None
        and boost["type"] == "brawl_reward_chip_theft"
        and loser.base_inventory.poker_chip_count > 0
    ):
        _take_poker_chip(state, winner, loser)
        took_chip = True

    stolen_dope: DopeType | None = None
    if boost is not None and boost["type"] == "brawl_reward_dope_theft":
        held = _dope_types_held(loser)
        stolen_dope = dope_type if dope_type is not None else (held[0] if len(held) == 1 else None)
        if stolen_dope is not None:
            loser.base_inventory.dope_counts[stolen_dope] -= 1
            jail.recover_dope(state, winner.player_id, stolen_dope, events)

    _emit(
        state,
        events,
        BrawlLoserRewardChosen,
        winner_id=winner.player_id,
        loser_id=loser_id,
        reward_type="card",
        stolen_card_id=stolen_card_id,
        stolen_dope_type=stolen_dope,
        money_taken=money,
        stolen_poker_chip=took_chip,
    )
    if progress.pending_outcome is not None:
        progress.pending_outcome.rewards = (
            *progress.pending_outcome.rewards,
            BrawlRewardSummary(
                loser_id=loser_id,
                stole_card=stolen_card_id is not None,
                money=money,
                poker_chip=took_chip,
                dope_type=stolen_dope,
            ),
        )


def _auto_resolve_steal_rewards(
    state: GameState, progress: BrawlProgress, events: list[DomainEvent]
) -> None:
    """Deals with every defeated participant that needs no decision, in order; stops at one whose
    Dope the winner must pick (`_needs_dope_choice`) or when all are done."""
    while progress.reward_loser_index < len(progress.loser_ids):
        if _needs_dope_choice(state, progress):
            return
        loser_id = progress.loser_ids[progress.reward_loser_index]
        _apply_steal_reward(state, progress, loser_id, events, None)
        progress.reward_loser_index += 1


def _after_loser_reward(
    state: GameState, progress: BrawlProgress, events: list[DomainEvent]
) -> CommandOutcome:
    """What follows a defeated participant's reward (`reward_loser_index` already advanced), shared
    by every mode: once all are done the recap is published, the Skill that gives a free Link
    applies, and FALL GUY sends the losers to the Jail."""
    winner = find_player(state, progress.winner_id)  # type: ignore[arg-type]
    all_done = progress.reward_loser_index >= len(progress.loser_ids)
    if all_done and progress.pending_outcome is not None:
        state.last_brawl_outcome = progress.pending_outcome
        progress.pending_outcome = None
    if all_done and skills.brawl_win_link_from_base(state, winner):
        _auto_apply_brawl_link_from_base(state, progress, winner, events)
    if _send_losers_to_jail_if_due(state, progress, events):
        return _finish_brawl(state, progress, events)
    return _continue(state, events)


def _handle_steal_mode_reward(
    state: GameState, command: ChooseBrawlLoserReward, progress: BrawlProgress, loser_id: PlayerId
) -> CommandOutcome:
    """"Easy Price": the only reward decision is which Dope SPOILS takes."""
    winner = find_player(state, progress.winner_id)  # type: ignore[arg-type]
    loser = find_player(state, loser_id)
    boost = winner.active_card_boost
    if (
        command.reward_type != "dope"
        or boost is None
        or boost["type"] != "brawl_reward_dope_theft"
    ):
        return CommandFailure(
            DomainError(
                code="unknown_reward_type",
                message=(
                    "In this variant the Rissa reward is always a card: the only choice is "
                    "which Dope to take with the SPOILS card."
                ),
                details={},
            )
        )
    held = {dt.value for dt in _dope_types_held(loser)}
    if command.dope_type is None or command.dope_type not in held:
        return CommandFailure(
            DomainError(
                code="invalid_dope_choice",
                message="Choose one of the Dope types the loser holds in the Covo.",
                details={},
            )
        )

    state.revision += 1
    events: list[DomainEvent] = []
    _apply_steal_reward(state, progress, loser_id, events, DopeType(command.dope_type))
    progress.reward_loser_index += 1
    _auto_resolve_steal_rewards(state, progress, events)
    if progress.reward_loser_index >= len(progress.loser_ids):
        return _after_loser_reward(state, progress, events)
    return _continue(state, events)


# --- reward step ----------------------------------------------------------


def _handle_choose_brawl_loser_reward(
    state: GameState, command: ChooseBrawlLoserReward
) -> CommandOutcome:
    error = _validate_brawl_step(state, command.player_id, ActiveStep.WAITING_FOR_BRAWL_REWARD)
    if error is not None:
        return CommandFailure(error)

    progress = state.pending_brawl
    assert progress is not None
    if progress.reward_loser_index >= len(progress.loser_ids):
        return CommandFailure(
            DomainError(code="no_pending_loser_reward", message="No reward is pending.", details={})
        )
    expected_loser = progress.loser_ids[progress.reward_loser_index]
    if command.loser_player_id != expected_loser:
        return CommandFailure(
            DomainError(
                code="wrong_loser_target",
                message=f"Expected a reward choice for '{expected_loser}'.",
                details={},
            )
        )
    if steal_card_mode(state):
        return _handle_steal_mode_reward(state, command, progress, expected_loser)
    if command.reward_type not in ("money", "card", "dope", "poker_chip"):
        return CommandFailure(
            DomainError(
                code="unknown_reward_type",
                message=f"'{command.reward_type}' is not a valid reward type.",
                details={},
            )
        )

    winner = find_player(state, progress.winner_id)  # type: ignore[arg-type]
    loser = find_player(state, expected_loser)
    winner_boost = winner.active_card_boost
    # Cards 021/023 (dope) / 028/039 (poker chip): these 2 reward types
    # only exist while the winner holds the matching boost — re-checked
    # here, not just left to the option generator
    # (`application/legal_actions.py::_brawl_loser_reward_decision`),
    # per CLAUDE.md §10.
    if command.reward_type == "dope" and (
        winner_boost is None or winner_boost["type"] != "brawl_reward_dope_theft"
    ):
        return CommandFailure(
            DomainError(
                code="unknown_reward_type",
                message="The 'dope' reward type requires cards 021/023's boost.",
                details={},
            )
        )
    if command.reward_type == "poker_chip" and (
        winner_boost is None or winner_boost["type"] != "brawl_reward_chip_theft"
    ):
        return CommandFailure(
            DomainError(
                code="unknown_reward_type",
                message="The 'poker_chip' reward type requires cards 028/039's boost.",
                details={},
            )
        )

    if command.reward_type == "dope" and command.dope_type is not None:
        valid = command.dope_type in {dt.value for dt in DopeType} and (
            loser.base_inventory.dope_counts.get(DopeType(command.dope_type), 0) > 0
        )
        if not valid:
            return CommandFailure(
                DomainError(
                    code="invalid_dope_choice",
                    message=f"The loser has no '{command.dope_type}' in the Covo to take.",
                    details={},
                )
            )

    state.revision += 1
    events: list[DomainEvent] = []

    stolen_card_id: CardId | None = None
    stolen_dope_type: DopeType | None = None
    if command.reward_type == "money":
        # Cards 037/038 "FIGHT!!" ("rubi 5$ invece di 3$", game
        # designer, 2026-08-31: the card's own "3$" no longer matches
        # this baseline, which is $2 — read as a flat "+2$" bump on top
        # of whatever the real baseline is, applied here only when the
        # *winner* is the one holding this boost, matching "se vinci",
        # not whoever triggered the Rissa).
        base_amount = BASE_MONEY_REWARD
        if winner_boost is not None and winner_boost["type"] == "brawl_reward_money_bonus":
            base_amount += winner_boost["amount"]
        amount = min(base_amount, loser.money)
        loser.money -= amount
        winner.money += amount
    elif command.reward_type == "card":
        if loser.hand_card_ids:
            rng = GameRandom.from_state(state.rng_state)
            stolen_card_id = rng.choice(loser.hand_card_ids)
            state.rng_state = rng.get_state()
            loser.hand_card_ids.remove(stolen_card_id)
            winner.hand_card_ids.append(stolen_card_id)
    elif command.reward_type == "dope":
        # Cards 021/023 "FIGHT!!" ("rubi una Merce allo sconfitto"): 1 unit of
        # the type the winner picks (`command.dope_type`, game designer,
        # 2026-10-15; the option generator offers one option per type the
        # loser holds). A command without one keeps the old behaviour: the
        # first type in stock.
        stolen_dope_type = (
            DopeType(command.dope_type)
            if command.dope_type is not None
            else next(
                (dt for dt in DopeType if loser.base_inventory.dope_counts.get(dt, 0) > 0), None
            )
        )
        if stolen_dope_type is not None:
            loser.base_inventory.dope_counts[stolen_dope_type] -= 1
            # jail.recover_dope (not a direct increment): the winner's own
            # Covo still can't exceed the 3-per-type cap (§A2) — overflow
            # is lost, same rule as any other Covo addition, not just
            # Jail/Evasion ones. Bug found by a bot sweep (2026-08-31,
            # seed 1093): a direct dict increment here let a player's
            # Covo count exceed 3, tripping `base_dope_overflow`.
            jail.recover_dope(state, winner.player_id, stolen_dope_type, events)
    elif loser.base_inventory.poker_chip_count > 0:
        # Cards 028/039 "FIGHT!!" ("rubi una Chip Poker allo sconfitto").
        _take_poker_chip(state, winner, loser)

    _emit(
        state,
        events,
        BrawlLoserRewardChosen,
        winner_id=progress.winner_id,
        loser_id=expected_loser,
        reward_type=command.reward_type,
        stolen_card_id=stolen_card_id,
        stolen_dope_type=stolen_dope_type,
    )

    progress.reward_loser_index += 1
    return _after_loser_reward(state, progress, events)


def _auto_apply_brawl_link_from_base(
    state: GameState, progress: BrawlProgress, winner: PlayerState, events: list[DomainEvent]
) -> None:
    """§A10 Studenti-3: replaces `_handle_choose_brawl_link_evolution`'s
    player choice with an automatic evolution of a fresh Covo pawn — no
    Hood Criminal is removed. Fallback (confirmed by the game designer,
    2026-08-02): with no free Covo pawn, falls back to the normal
    winner's-choice flow instead of skipping — leaving
    `link_evolution_done` False here means `_brawl_reward_decision`
    naturally offers `ChooseBrawlLinkEvolution` next, exactly as it
    would for a player without the Skill."""
    hood = state.board.hoods[progress.hood_id]
    fresh = next(
        (pid for pid in winner.pawn_ids if state.pawns[pid].role == PawnRole.IN_BASE), None
    )
    if fresh is None:
        return
    links.insert_link(
        state, winner.player_id, fresh, hood.contact_id, _winner_link_level(state, progress), events
    )
    economy.check_hood_cop_removal(state, hood, events)
    progress.link_evolution_done = True
    emit_skill_effects(
        state,
        events,
        winner.player_id,
        skills.matching_skill_ids(state, winner, "link_from_base_on_brawl_win"),
    )


def _handle_choose_brawl_link_evolution(
    state: GameState, command: ChooseBrawlLinkEvolution
) -> CommandOutcome:
    error = _validate_brawl_step(state, command.player_id, ActiveStep.WAITING_FOR_BRAWL_REWARD)
    if error is not None:
        return CommandFailure(error)

    progress = state.pending_brawl
    assert progress is not None
    if progress.reward_loser_index < len(progress.loser_ids):
        return CommandFailure(
            DomainError(
                code="loser_rewards_not_done",
                message="Resolve every defeated participant's reward first.",
                details={},
            )
        )
    if progress.link_evolution_done:
        return CommandFailure(
            DomainError(
                code="link_evolution_already_decided", message="Already decided.", details={}
            )
        )

    state.revision += 1
    events: list[DomainEvent] = []

    if command.pawn_id is not None:
        hood = state.board.hoods[progress.hood_id]
        pawn = state.pawns.get(command.pawn_id)
        eligible = (
            pawn is not None
            and pawn.owner_player_id == progress.winner_id
            and pawn.role == PawnRole.CRIMINAL
            and command.pawn_id in hood.criminal_pawn_ids
        )
        if not eligible:
            return CommandFailure(
                DomainError(
                    code="invalid_pawn",
                    message=f"'{command.pawn_id}' is not your Criminal in this Hood.",
                    details={},
                )
            )
        hood.criminal_pawn_ids.remove(command.pawn_id)
        links.insert_link(
            state,
            progress.winner_id,  # type: ignore[arg-type]
            command.pawn_id,
            hood.contact_id,
            _winner_link_level(state, progress),
            events,
        )
        economy.check_hood_cop_removal(state, hood, events)

    progress.link_evolution_done = True
    if _send_losers_to_jail_if_due(state, progress, events):
        return _finish_brawl(state, progress, events)
    return _continue(state, events)


def _winner_link_level(state: GameState, progress: BrawlProgress) -> int:
    """Card 35 "STREET CRED" (game designer, 2026-10-15): the winner's Link from the Rissa takes
    level 3 (pushing out whoever holds it) instead of level 1."""
    assert progress.winner_id is not None
    boost = find_player(state, progress.winner_id).active_card_boost
    if boost is not None and boost["type"] == "brawl_win_link_level":
        return int(boost["level"])
    return 1


def cop_arrests_losers(state: GameState, hood: HoodState) -> bool:
    """Easy Price (game designer, 2026-12-08, `brawl_cop_arrests_losers`): a Rissa in a Hood that
    already has a Cop does not send the defeated Criminals to a hidden Hood — they are arrested.
    "Already": the Cop that enters once the Rissa is over (`_finish_brawl`) does not count, or
    the rule would always apply."""
    return bool(state.configuration.get("brawl_cop_arrests_losers")) and bool(hood.cop_ids)


def _send_losers_to_jail_if_due(
    state: GameState, progress: BrawlProgress, events: list[DomainEvent]
) -> bool:
    """Instead of being relocated to a hidden Hood, each defeated participant's one pawn in the
    Hood goes to the Jail (the reward is still taken), in turn order starting after the winner; a
    Jail that fills triggers the Evasion as for any arrest. Due when the winner plays cards 33/34
    "FALL GUY" (game designer, 2026-10-15) or when the Hood already has a Cop in a mode with
    `brawl_cop_arrests_losers` (`cop_arrests_losers`). Runs once the rewards and the Link
    evolution are done; returns whether it handled the relocation step."""
    if progress.winner_id is None or progress.relocation_done:
        return False
    if progress.reward_loser_index < len(progress.loser_ids) or not progress.link_evolution_done:
        return False
    boost = find_player(state, progress.winner_id).active_card_boost
    fall_guy = boost is not None and boost["type"] == "brawl_losers_to_jail"
    if not fall_guy and not cop_arrests_losers(state, state.board.hoods[progress.hood_id]):
        return False
    order = state.player_order
    start = order.index(progress.winner_id) + 1
    turn_order = order[start:] + order[:start]
    hood = state.board.hoods[progress.hood_id]
    for loser_id in [p for p in turn_order if p in progress.loser_ids]:
        pawn_id = next(
            (pid for pid in hood.criminal_pawn_ids if state.pawns[pid].owner_player_id == loser_id),
            None,
        )
        if pawn_id is None:
            continue
        hood.criminal_pawn_ids.remove(pawn_id)
        jail.arrest_pawn(state, pawn_id, events)
    economy.check_hood_cop_removal(state, hood, events)
    progress.relocation_done = True
    return True


def _handle_choose_brawl_relocation_destination(
    state: GameState,
    command: ChooseBrawlRelocationDestination,
    tile_by_id: dict[TileId, CoveredHoodTileDefinition],
) -> CommandOutcome:
    error = _validate_brawl_step(state, command.player_id, ActiveStep.WAITING_FOR_BRAWL_REWARD)
    if error is not None:
        return CommandFailure(error)

    progress = state.pending_brawl
    assert progress is not None
    if progress.reward_loser_index < len(progress.loser_ids) or not progress.link_evolution_done:
        return CommandFailure(
            DomainError(code="wrong_reward_sub_step", message="Not this sub-step yet.", details={})
        )
    if progress.relocation_done:
        return CommandFailure(
            DomainError(code="relocation_already_decided", message="Already decided.", details={})
        )

    unrevealed_hood_ids = {hid for hid, h in state.board.hoods.items() if not h.revealed}
    if command.hood_id is not None:
        if command.hood_id not in unrevealed_hood_ids:
            return CommandFailure(
                DomainError(
                    code="invalid_relocation_destination",
                    message=f"'{command.hood_id}' is not an unrevealed Hood.",
                    details={},
                )
            )
    elif unrevealed_hood_ids:
        return CommandFailure(
            DomainError(
                code="destination_required",
                message="An unrevealed Hood is available; a destination must be chosen.",
                details={},
            )
        )

    state.revision += 1
    events: list[DomainEvent] = []

    hood = state.board.hoods[progress.hood_id]
    dest_hood = state.board.hoods.get(command.hood_id) if command.hood_id is not None else None
    for loser_id in progress.loser_ids:
        # §D1 (confirmed by the game designer): exactly *one* of the
        # loser's Criminals in this Hood is sent away, even if they have
        # more than one there contributing to their Force — the rest
        # stay put. Deterministic pick: first in the Hood's own pawn
        # order, same tie-break style already used elsewhere (e.g.
        # economy.py's package-sale Link choice) when the rules don't
        # say which specific pawn.
        pawn_id = next(
            (pid for pid in hood.criminal_pawn_ids if state.pawns[pid].owner_player_id == loser_id),
            None,
        )
        if pawn_id is None:
            continue
        hood.criminal_pawn_ids.remove(pawn_id)
        pawn = state.pawns[pawn_id]
        # A fresh unrevealed Hood starts empty, and with only 4 players
        # in the game at most 3 losers can ever exist (4 participants
        # max, 1 winner), so this can't actually overflow the
        # 5-criminal capacity under the single-pawn-per-loser rule above
        # — kept as a defensive safety net rather than assumed
        # impossible, same "overflow is lost, the action still happens"
        # precedent as a full Covo (2026-07-30, point 10).
        relocated = dest_hood is not None and len(dest_hood.criminal_pawn_ids) < dest_hood.capacity
        if relocated:
            _relocate_pawn_to_hood(state, pawn_id, command.hood_id, events, tile_by_id)  # type: ignore[arg-type]
        else:
            pawn.role = PawnRole.IN_BASE
            pawn.location = PawnLocation.base()
            _emit(
                state,
                events,
                PawnDefeatedInBrawl,
                player_id=loser_id,
                pawn_id=pawn_id,
                destination_hood_id=None,
            )
    economy.check_hood_cop_removal(state, hood, events)
    progress.relocation_done = True
    return _finish_brawl(state, progress, events)


def _relocate_pawn_to_hood(
    state: GameState,
    pawn_id: PawnId,
    hood_id: HoodId,
    events: list[DomainEvent],
    tile_by_id: dict[TileId, CoveredHoodTileDefinition],
) -> None:
    hood = state.board.hoods[hood_id]
    if not hood.revealed:
        _reveal_covered_hood(state, hood, events, tile_by_id)
    pawn = state.pawns[pawn_id]
    pawn.role = PawnRole.CRIMINAL
    pawn.location = PawnLocation.hood(hood_id)
    hood.criminal_pawn_ids.append(pawn_id)
    owner_id = pawn.owner_player_id
    _emit(
        state,
        events,
        PawnDefeatedInBrawl,
        player_id=owner_id,
        pawn_id=pawn_id,
        destination_hood_id=hood_id,
    )
    economy.draw_card(state, hood.contact_id, events, owner_id)


def _reveal_covered_hood(
    state: GameState,
    hood: HoodState,
    events: list[DomainEvent],
    tile_by_id: dict[TileId, CoveredHoodTileDefinition],
) -> None:
    tile_id, dope_type = state.board.covered_hood_tile_assignment[hood.hood_id]
    tile = tile_by_id[tile_id]
    available = state.market.supply_remaining_by_dope_type.get(dope_type, 0)
    count = min(tile.dope_count, available)

    hood.revealed = True
    hood.dope_type = dope_type
    hood.dope_stack = [dope_type] * count
    state.market.supply_remaining_by_dope_type[dope_type] = available - count
    _emit(
        state,
        events,
        CoveredHoodRevealed,
        hood_id=hood.hood_id,
        dope_type=dope_type,
        count=count,
        adds_cop=tile.adds_cop,
    )
    if tile.adds_cop:
        economy.spawn_cop(state, hood, events)


def _queue_winner_card_followups(
    state: GameState, player: PlayerState, progress: BrawlProgress, hood: HoodState
) -> None:
    """Cards 36 "AFTERSHOCK" (corrupt the Cop that just entered) and 37 "FOLLOW ME" (place a
    Criminal here for free) — game designer, 2026-10-15: the winner's optional last steps, in this
    order, once the rest of the Rissa (including the new Cop) is done."""
    boost = player.active_card_boost
    if boost is None or progress.winner_id != player.player_id:
        return
    if boost["type"] == "brawl_win_corrupt_cop" and hood.cop_ids:
        player.pending_move_followups.append(
            {"kind": "aftershock", "hood_id": hood.hood_id, "officer_id": hood.cop_ids[-1]}
        )
    elif boost["type"] == "brawl_win_free_place":
        player.pending_move_followups.append({"kind": "follow_me", "hood_id": hood.hood_id})


def _finish_brawl(
    state: GameState, progress: BrawlProgress, events: list[DomainEvent]
) -> CommandOutcome:
    hood = state.board.hoods[progress.hood_id]
    economy.spawn_cop(state, hood, events)

    if progress.winner_id is not None:
        # Milestone 5's Job 1 ("Vinci 1 Rissa") needs a cumulative count,
        # not derivable from board state — the single-participant fast
        # path above and the real force-comparison path both funnel
        # through here with `winner_id` already set.
        find_player(state, progress.winner_id).brawls_won_count += 1

    resume_player_id = progress.resume_player_id
    remaining_moves = progress.remaining_moves
    state.pending_brawl = None
    state.current_player_id = resume_player_id
    player = find_player(state, resume_player_id)
    _queue_winner_card_followups(state, player, progress, hood)

    if remaining_moves:
        from dope_engine.rules import movement

        return movement.process_move_queue(
            state, resume_player_id, player, remaining_moves, events, resuming=True
        )

    player.pending_action_type = None
    from dope_engine.rules import move_followups

    if not move_followups.begin(state, player, events):
        turn_flow.finish_action_or_extra(state, player, events)
    state.event_log_cursor += len(events)
    return CommandSuccess(state=state, events=tuple(events))


reveal_covered_hood = _reveal_covered_hood
