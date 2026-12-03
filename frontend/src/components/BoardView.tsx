import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import type { BoardHighlights } from '../board-highlights';
import { dopeName, t, tDyn } from '../i18n';
import { DOPE_TRANSFER_DURATION_MS, type DopeTransfer } from '../dope-transfers';
import { OFFICER_ENTRY_DURATION_MS, type OfficerEntry, type OfficerPurchase } from '../officer-entries';
import {
  boardBackgroundFor,
  DOPE_ASSET,
  OFFICER_ASSET,
  PRICE_TOKEN_ASSET,
  TURN_TOKEN_ASSET,
  cardAssetUrl,
  moneyMarkerAssetForPlayer,
  pawnAssetForColor,
  pawnAssetForPlayer,
  playerColorForId,
  repAssetForPlayer,
  repStainedAssetForPlayer,
  type PlayerColor,
} from '../assets';
import {
  BOARD_METRICS,
  CONTACT_HEADER_RECT,
  CONTACT_LINK_SLOT_POSITION,
  DEN_POSITION,
  DEN_SLOT_POSITION,
  GAMBLE_SLOT_POSITION,
  HOOD_PETAL_POSITION,
  HOOD_POSITION,
  JAIL_CENTER,
  JAIL_SLOT_POSITION,
  JOB_BOARD_CELL_POSITION,
  MONEY_CELL_HEIGHT,
  MONEY_CELL_TOP,
  MONEY_CELL_WIDTH,
  PLAYER_BASE_POINT,
  PRICE_TOKEN_POSITION,
  SPOT_POSITION,
  TURN_TRACK_POSITION,
  supplyColumnX,
  moneyTrackLap,
  moneyTrackPosition,
  officerBadgePoint,
  type Point,
} from '../board-layout';
import { followupTarget, isBoardFollowup, type FollowupTargetKind } from '../move-followups';
import type {
  DecisionOptionResponse,
  GameViewResponse,
  PendingDecisionResponse,
  PublicPawnResponse,
} from '../types';

interface BoardViewProps {
  view: GameViewResponse;
  dopeTransfers?: DopeTransfer[];
  officerEntries?: OfficerEntry[];
  officerPurchases?: OfficerPurchase[];
  /** Price tokens / Poker card that flash for a moment after a step's result is revealed. */
  highlights?: BoardHighlights;
  decision?: PendingDecisionResponse | null;
  selected?: string[];
  onToggle?: (optionId: string) => void;
  onSubmit?: (selectedOptionIds: string[]) => void;
  stagedManeuverAction?: string | null;
  /** The officer taken out of a Covo whose destination the player is choosing (a Rat can put it
   *  in any Hood/Spot): its possible destinations glow instead of the usual targets. */
  stagedCorruptOfficerId?: string | null;
  /** `view.active_brawl_hood_id`/`active_brawl_participant_ids` verbatim
   *  — non-null/non-empty from the 5th Criminal's own trigger (game
   *  designer, 2026-09-26: "il lampeggiare... inizi appena il quinto
   *  pawn entra") until the Rissa's own reward/Link-evolution/relocation
   *  steps finish, well past the point the flash should actually stop
   *  (see `activeBrawlResolved`). That Rissa's own participant pawns
   *  flash through each other's colours in place while `activeBrawlHoodId`
   *  is set *and* `activeBrawlResolved` is false. */
  activeBrawlHoodId?: string | null;
  activeBrawlParticipantIds?: string[];
  /** `view.active_brawl_resolved` verbatim — true once Force has been
   *  compared and the recap popup is showing (or about to), well before
   *  `activeBrawlHoodId` itself clears. Turns the flash back off (game
   *  designer, 2026-09-27: "dovrebbe smettere nel momento in cui esce il
   *  pop up con il risultato" — the first version kept flashing through
   *  reward/Link-evolution/relocation too). */
  activeBrawlResolved?: boolean;
  /** Extra content drawn in the board's own coordinate space (children
   *  can position themselves in % of the board) — the tutorial's "come si
   *  fanno punti" markers use it. */
  overlay?: ReactNode;
}

const NO_DOPE_TRANSFERS: DopeTransfer[] = [];
const NO_OFFICER_ENTRIES: OfficerEntry[] = [];
const NO_OFFICER_PURCHASES: OfficerPurchase[] = [];

function useTravellingTokens<T>(transfers: T[], durationMs: number): T[] {
  const [completed, setCompleted] = useState<T[] | null>(null);
  useEffect(() => {
    if (transfers.length === 0) return;
    const timer = setTimeout(() => setCompleted(transfers), durationMs);
    return () => clearTimeout(timer);
  }, [transfers, durationMs]);
  return transfers === completed ? [] : transfers;
}

// One shared tick for every flashing Brawl pawn, advancing while (and only
// while) a Rissa is active — a single interval instead of one per pawn.
// Each pawn then reads its own colour as flashColors[(tick + its own
// order) % flashColors.length], so the tick advancing rotates the colours
// across the group instead of blinking them all in unison.
function useFlashTick(active: boolean, intervalMs: number): number {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setTick((n) => n + 1), intervalMs);
    return () => clearInterval(timer);
  }, [active, intervalMs]);
  return tick;
}

function Token({
  point,
  src,
  alt,
  size = 5.5,
  className = '',
}: {
  point: Point;
  src: string;
  alt: string;
  size?: number;
  className?: string;
}) {
  return (
    <img
      src={src}
      alt={alt}
      className={className ? `board-token ${className}` : 'board-token'}
      style={{
        left: `${point.xPct}%`,
        top: `${point.yPct}%`,
        width: `${size}%`,
      }}
    />
  );
}

// A price token. While a step's result is being revealed (`from` set): one flash on the old
// price, a slow slide to the new one with no flashing, then one flash on arrival.
const PRICE_FLASH_MS = 800;
const PRICE_SLIDE_MS = 1700;

function PriceToken({
  dopeType,
  price,
  from,
  highlights,
}: {
  dopeType: string;
  price: number;
  from: number | undefined;
  highlights: BoardHighlights | undefined;
}) {
  type Phase = 'flash-start' | 'slide' | 'flash-end' | 'idle';
  const moving = from !== undefined && from !== price;
  const [progress, setProgress] = useState<{ for: BoardHighlights | undefined; phase: Phase }>({
    for: undefined,
    phase: 'idle',
  });
  useEffect(() => {
    if (!moving) return;
    const timers = [
      setTimeout(() => setProgress({ for: highlights, phase: 'slide' }), PRICE_FLASH_MS),
      setTimeout(() => setProgress({ for: highlights, phase: 'flash-end' }), PRICE_FLASH_MS + PRICE_SLIDE_MS),
      setTimeout(
        () => setProgress({ for: highlights, phase: 'idle' }),
        2 * PRICE_FLASH_MS + PRICE_SLIDE_MS,
      ),
    ];
    return () => timers.forEach(clearTimeout);
  }, [highlights, moving]);
  // Until the timers of this very reveal have run, the token is in its first phase (drawn on
  // the old price) — never a frame on the new price first.
  const phase: Phase = !moving ? 'idle' : progress.for === highlights ? progress.phase : 'flash-start';
  const track = PRICE_TOKEN_POSITION[dopeType];
  const shown = phase === 'flash-start' ? from : price;
  const point = (shown !== undefined ? track?.[shown] : undefined) ?? track?.[price];
  if (!point) return null;
  const className =
    phase === 'flash-start' || phase === 'flash-end'
      ? 'board-token--flash-once'
      : phase === 'slide'
        ? 'board-token--slide'
        : moving
          ? 'board-token--slide'
          : '';
  return (
    <Token
      point={point}
      src={PRICE_TOKEN_ASSET[dopeType]}
      alt={`${dopeName(dopeType)}: $${price}`}
      size={2.2}
      className={className}
    />
  );
}

function CountBadge({ point, count }: { point: Point; count: number }) {
  return (
    <div
      className="board-count-badge"
      style={{ left: `${point.xPct}%`, top: `${point.yPct}%` }}
    >
      {count}
    </div>
  );
}

const PAWN_SIZE = 2.8;
// Each Jail slot's own small inner circle (~2.1% of board width, measured
// against the raw board art — noticeably smaller than a normal pawn slot,
// designer's request 2026-08-16) is where a Rat renders, concentric with
// the slot's big circle (its confiscated Dope, at the normal DOPE_PILE_SIZE).
const JAIL_PAWN_SIZE = 2.1;
// Measured against the game designer's own calibration overlay
// (board_calibration_2.png, 2026-08-14): a dope pile — at a Hood's
// center or on a Spot, same visual treatment — should render at ~4.9%
// of board width, not the earlier 5.8%.
const DOPE_PILE_SIZE = 4.9;
// A hidden Hood's central circle (where its Dope will go once revealed) measures
// ~5.25% of the board width on the art (BOARD_v16); the cover is a hair larger.
const HIDDEN_HOOD_COVER_SIZE = 5.4;
const DOPE_PILE_BADGE_OFFSET = 1.9;
// A Cop/Fed badge sits on the dope pile's own bottom-left edge, i.e. a
// point at 45° from the pile's center, at its radius — per the game
// designer (2026-08-14): "un cerchietto che va dal centro del cerchio
// merci, fino al suo bordo in basso a sinistra a 45 gradi".
const OFFICER_BADGE_SIZE = 2.4;

// A small count badge on a Cop/Fed badge's own bottom-right edge (mirrors
// DopePile's own badge placement relative to its icon) — only rendered
// when 2+ officers share a Hood/Spot (designer's request, 2026-08-17:
// "se in un quartiere ci sono 2+ cops, metti un numerino"), since a
// single officer is already unambiguous from the icon alone.
const OFFICER_BADGE_COUNT_OFFSET = OFFICER_BADGE_SIZE / 2;

function officerCountBadgePoint(pilePoint: Point): Point {
  const badge = officerBadgePoint(pilePoint);
  return {
    xPct: badge.xPct + OFFICER_BADGE_COUNT_OFFSET,
    yPct: badge.yPct + OFFICER_BADGE_COUNT_OFFSET,
  };
}

// Each of the 4 cash markers (assets/cash/{R,B,G,Y}.png, or its "+30"
// variant once a player loops past $30 — see moneyTrackLap) renders as a
// small colored dot inside its money-track cell, one per corner
// (designer's request, 2026-08-16: "metti sul cash 4 pallini colorati
// dentro il quadrato cash ma ai 4 angoli"), so all 4 stay visible
// whenever they share a cell.
// Bank-supply counter (designer's request, 2026-08-23): how far right of
// its Dope type's own fixed icon anchor the badge sits, toward the
// board's own right edge (anchors run ~93-95%, board edge is 100%) — a
// plain CSS `transform` offset (relative to the badge's own tiny size)
// wasn't enough separation, so this shifts the underlying board-relative
// point itself instead, same units as every other position on this
// board (a percentage of the board image's own width/height).
// The column x comes from board-layout.ts's `supplyColumnX()` (rightmost dial
// token plus the offset, shared by every counter, for whichever board is active).
const SUPPLY_COUNT_MAX_X = 98.6;
const MONEY_DOT_SIZE = 1.1;
const MONEY_DOT_INSET_X = 0.6;
const MONEY_DOT_INSET_Y = 1.1;
const MONEY_DOT_CORNER_BY_COLOR: Record<PlayerColor, 'tl' | 'tr' | 'bl' | 'br'> = {
  red: 'tl',
  blu: 'tr',
  green: 'bl',
  yellow: 'br',
};

function moneyDotPoint(cellCenter: Point, color: PlayerColor): Point {
  const cellLeft = cellCenter.xPct - MONEY_CELL_WIDTH / 2;
  const cellRight = cellCenter.xPct + MONEY_CELL_WIDTH / 2;
  const cellTop = MONEY_CELL_TOP;
  const cellBottom = MONEY_CELL_TOP + MONEY_CELL_HEIGHT;
  const corner = MONEY_DOT_CORNER_BY_COLOR[color];
  return {
    xPct: corner === 'tl' || corner === 'bl' ? cellLeft + MONEY_DOT_INSET_X : cellRight - MONEY_DOT_INSET_X,
    yPct: corner === 'tl' || corner === 'tr' ? cellTop + MONEY_DOT_INSET_Y : cellBottom - MONEY_DOT_INSET_Y,
  };
}

function DopePile({
  point,
  dopeType,
  count,
  scale = 1,
}: {
  point: Point;
  dopeType: string;
  count: number;
  scale?: number;
}) {
  const badgeOffset = DOPE_PILE_BADGE_OFFSET * scale;
  return (
    <>
      <Token point={point} src={DOPE_ASSET[dopeType]} alt={`${count}x ${dopeName(dopeType)}`} size={DOPE_PILE_SIZE * scale} />
      <CountBadge
        point={{ xPct: point.xPct + badgeOffset, yPct: point.yPct + badgeOffset }}
        count={count}
      />
    </>
  );
}

// Only these decision types have every option resolvable to a spot on the
// board (place a Hood, target an on-map officer, or — 2026-08-16 — a
// pawn already standing where a Buy is legal, always exactly 1 candidate
// dope type per pawn since a Hood has one top-of-stack good) — the
// designer asked that these be clicked directly on the board instead of
// picked from the text list. "move_criminal"/"sell_dope" get their own
// two-stage components below (pick the pawn, then disambiguate if it has
// more than one legal option) instead of this single-stage one. Others
// (which card to use, hand discards, Poker, ...) keep the plain list
// only, for now — being tackled one at a time.
function boardPointForOption(
  decisionType: string,
  option: DecisionOptionResponse,
  officerLocation: Map<string, Point>,
  marketingTargetPoint: (dopeType: string, delta: number) => Point | null,
): Point | null {
  const payload = option.payload;
  switch (decisionType) {
    case 'place_criminal': {
      // Cards 048/055/042/057 ("GO GAMBLE"/"NO GAMBLE") and 043/045/054/059
      // ("RAT"/"BIG RAT") let a placement target the Den/Jail directly —
      // `hood_id` carries the backend's `DEN_ID`/`JAIL_ID` sentinel
      // ("den"/"jail") instead of a real Hood id then, which never has an
      // entry in `HOOD_POSITION` (fixed 2026-09-02: these options had no
      // board point at all, so they never rendered as clickable).
      const hoodId = payload.hood_id as string;
      if (hoodId === 'den') return DEN_POSITION;
      if (hoodId === 'jail') return JAIL_CENTER;
      return HOOD_POSITION[hoodId] ?? null;
    }
    case 'maneuver_officer':
    case 'corrupt_officer':
      return officerLocation.get(payload.officer_id as string) ?? null;
    case 'play_marketing_card':
      return marketingTargetPoint(payload.dope_type as string, payload.delta as number);
    default:
      return null;
  }
}

// Place Criminal glows the whole Hood; Maneuver/Corrupt Officer glows the much
// smaller officer badge; Marketing glows the price track's own small
// token — each gets a ring sized to hug that specific target instead of
// one size for all (designer's request, 2026-08-16: hoods should halo
// the flower's own white outline, officers/goods a tight halo around the
// object itself, "un po più piccoli di adesso").
// Place/move targets that are a whole location get a halo shaped like its
// art (App.css): a 5-petal flower for a Hood, a hexagon for the Den, the
// 4-slot cluster outline for the Jail. Each has its own width (the box's
// aspect-ratio is set in CSS); anything else keeps the plain round ring.
function locationHighlight(point: Point): { className: string; width: number } {
  if (point === DEN_POSITION) return { className: ' board-highlight--den', width: DEN_HIGHLIGHT_SIZE };
  if (point === JAIL_CENTER) return { className: ' board-highlight--jail', width: JAIL_HIGHLIGHT_SIZE };
  if (Object.values(HOOD_POSITION).includes(point)) {
    return { className: ' board-highlight--hood', width: HOOD_HIGHLIGHT_SIZE };
  }
  return { className: '', width: HOOD_HIGHLIGHT_SIZE };
}

function highlightSizeFor(decisionType: string): number {
  if (decisionType === 'play_marketing_card') return PRICE_HIGHLIGHT_SIZE;
  if (decisionType === 'maneuver_officer' || decisionType === 'corrupt_officer') {
    return OFFICER_HIGHLIGHT_SIZE;
  }
  return HOOD_HIGHLIGHT_SIZE;
}

// A Hood's own 5-petal flower art is ~15% of board width across its outer
// white border (measured directly against the board art, 2026-08-16) —
// sized so the ring traces just outside that border instead of sitting
// well inside it on the flower's central hub.
const HOOD_HIGHLIGHT_SIZE = 16;
// Box widths (% of board width) of the Den hexagon and Jail cluster halos,
// measured against BOARD_v15_GODOPE_4.webp; their aspect ratios live in CSS.
const DEN_HIGHLIGHT_SIZE = 9.91;
const JAIL_HIGHLIGHT_SIZE = 11.03;
// Just outside a Cop/Fed badge (OFFICER_BADGE_SIZE 2.4) — a tight halo
// around the object itself, not a big ring swallowing its whole Hood.
const OFFICER_HIGHLIGHT_SIZE = 3.2;
// Much smaller than a Hood-sized ring (designer's request, 2026-08-16) —
// these sit right on top of the price track's own small token
// (PRICE_TOKEN_ASSET, rendered at 2.2%), so a full-size ring would
// swallow several of a track's neighboring steps at once.
const PRICE_HIGHLIGHT_SIZE = 2;

function BoardHighlights({
  decision,
  selected,
  onToggle,
  officerLocation,
  marketingTargetPoint,
}: {
  decision: PendingDecisionResponse;
  selected: string[];
  onToggle: (optionId: string) => void;
  officerLocation: Map<string, Point>;
  marketingTargetPoint: (dopeType: string, delta: number) => Point | null;
}) {
  const optionsByPointKey = new Map<string, { point: Point; options: DecisionOptionResponse[] }>();
  for (const option of decision.options) {
    const point = boardPointForOption(
      decision.decision_type,
      option,
      officerLocation,
      marketingTargetPoint,
    );
    if (!point) continue;
    const key = `${point.xPct},${point.yPct}`;
    const entry = optionsByPointKey.get(key) ?? { point, options: [] };
    entry.options.push(option);
    optionsByPointKey.set(key, entry);
  }
  if (optionsByPointKey.size === 0) return null;

  const size = highlightSizeFor(decision.decision_type);

  return (
    <>
      {Array.from(optionsByPointKey.entries()).map(([key, { point, options }]) => {
        const selectedHere = options.filter((o) => selected.includes(o.option_id));
        const unselectedHere = options.filter((o) => !selected.includes(o.option_id));
        function handleClick() {
          // Several duplicate options can share one point (e.g. stacking
          // multiple Stonks on the same Dope type/direction) — each click
          // adds one more, up to this point's own duplicates and the
          // decision's overall budget; once maxed, clicking again removes
          // the last one added instead, so repeated clicks step the count
          // up and back down rather than just toggling a single option.
          if (unselectedHere.length > 0 && selected.length < decision.max_selections) {
            onToggle(unselectedHere[0].option_id);
          } else if (selectedHere.length > 0) {
            onToggle(selectedHere[selectedHere.length - 1].option_id);
          }
        }
        const delta = options[0].payload.delta as number | undefined;
        const isMarketing = decision.decision_type === 'play_marketing_card';
        const location = decision.decision_type === 'place_criminal' ? locationHighlight(point) : null;
        return (
          <div
            key={key}
            className={
              'board-highlight' +
              (location?.className ?? '') +
              (selectedHere.length > 0 ? ' board-highlight--selected' : '')
            }
            style={{
              left: `${point.xPct}%`,
              top: `${point.yPct}%`,
              width: `${location ? location.width : size}%`,
            }}
            onClick={handleClick}
            title={options[0].label_key}
          >
            {isMarketing && (
              <span className="board-highlight__symbol">{delta === 1 ? '+' : '−'}</span>
            )}
            {selectedHere.length > 0 && <span className="board-highlight__count">{selectedHere.length}</span>}
          </div>
        );
      })}
    </>
  );
}

// Corrupt Officer, officer taken out of a Covo with a Rat (game designer, 2026-11-25): the Rat
// is present nowhere and everywhere, so the player chooses where the officer goes. One glow per
// legal destination the backend offered — a whole Hood for a Cop, a Sales Spot for a Fed —
// clicking one selects that option (the usual confirm button then submits it).
function CorruptDestinationHighlights({
  options,
  selected,
  onToggle,
}: {
  options: DecisionOptionResponse[];
  selected: string[];
  onToggle: (optionId: string) => void;
}) {
  return (
    <>
      {options.map((option) => {
        const destination = String(option.payload.destination);
        const isHood = destination in HOOD_POSITION;
        const point = isHood ? HOOD_POSITION[destination] : SPOT_POSITION[destination];
        if (!point) return null;
        const isSelected = selected.includes(option.option_id);
        return (
          <div
            key={option.option_id}
            className={
              'board-highlight' +
              (isHood ? ' board-highlight--hood' : '') +
              (isSelected ? ' board-highlight--selected' : '')
            }
            style={{
              left: `${point.xPct}%`,
              top: `${point.yPct}%`,
              width: `${isHood ? HOOD_HIGHLIGHT_SIZE : OFFICER_HIGHLIGHT_SIZE}%`,
            }}
            onClick={() => onToggle(option.option_id)}
            title={destination}
          />
        );
      })}
    </>
  );
}

// Marketing: instead of glowing circles on the price tracks, a "−" and a "+"
// button over each Dope's picture on its price dial (game designer, 2026-10-08)
// and ONE running counter above the pair: "+" raises it, "−" lowers it ("+2",
// "−1"; hidden at 0). Each step beyond zero spends one Stonk (one of the
// decision's duplicated options for that Dope and direction); a click against
// the current sign gives one back instead. The top message shows the Stonks
// used ("1/4") and clicking the counter clears that Dope.
// Centre of each dial's Dope picture, as a percentage of the board width.

function MarketingControls({
  decision,
  selected,
  onToggle,
}: {
  decision: PendingDecisionResponse;
  selected: string[];
  onToggle: (optionId: string) => void;
}) {
  return (
    <>
      {Object.entries(PRICE_TOKEN_POSITION).map(([dopeType, track]) => {
        const ys = Object.values(track).map((point) => point.yPct);
        const y = ys.reduce((sum, value) => sum + value, 0) / ys.length;
        const optionsFor = (delta: number) =>
          decision.options.filter((o) => o.payload.dope_type === dopeType && o.payload.delta === delta);
        const ups = optionsFor(1);
        const downs = optionsFor(-1);
        const selectedUps = ups.filter((o) => selected.includes(o.option_id));
        const selectedDowns = downs.filter((o) => selected.includes(o.option_id));
        const net = selectedUps.length - selectedDowns.length;
        const hasRoom = selected.length < decision.max_selections;

        // "+" cancels a spent "−" first; otherwise it spends one more Stonk.
        const raise = () => {
          if (selectedDowns.length > 0) return onToggle(selectedDowns[selectedDowns.length - 1].option_id);
          const next = ups.find((o) => !selected.includes(o.option_id));
          if (next && hasRoom) onToggle(next.option_id);
        };
        const lower = () => {
          if (selectedUps.length > 0) return onToggle(selectedUps[selectedUps.length - 1].option_id);
          const next = downs.find((o) => !selected.includes(o.option_id));
          if (next && hasRoom) onToggle(next.option_id);
        };
        const canRaise = selectedDowns.length > 0 || (hasRoom && selectedUps.length < ups.length);
        const canLower = selectedUps.length > 0 || (hasRoom && selectedDowns.length < downs.length);
        const clear = () => [...selectedUps, ...selectedDowns].forEach((o) => onToggle(o.option_id));

        return (
          <div
            key={dopeType}
            className="marketing-control"
            style={{ left: `${BOARD_METRICS.marketingControlX}%`, top: `${y}%` }}
          >
            {net !== 0 && (
              <button type="button" className="marketing-control__count" title={t('board.resetMarketing')} onClick={clear}>
                {net > 0 ? '+' : '−'}{Math.abs(net)}
              </button>
            )}
            <button
              type="button"
              className="marketing-control__button"
              disabled={!canLower}
              aria-label={t('board.lowerPrice', { dope: dopeName(dopeType) })}
              onClick={lower}
            >
              −
            </button>
            <button
              type="button"
              className="marketing-control__button"
              disabled={!canRaise}
              aria-label={t('board.raisePrice', { dope: dopeName(dopeType) })}
              onClick={raise}
            >
              +
            </button>
          </div>
        );
      })}
    </>
  );
}

// Where a Marketing Stonk allocation would land: one track step up/down
// from the type's current price token, per PRICE_TOKEN_POSITION's own
// discrete (price -> point) map. Clamped exactly like the backend's own
// step_price (steps beyond either end are legal no-ops, not errors), so
// an already-maxed/minned track just re-highlights the current token.
function marketingTargetPoint(
  dopeType: string,
  delta: number,
  currentPriceByDopeType: Record<string, number>,
): Point | null {
  const track = PRICE_TOKEN_POSITION[dopeType];
  if (!track) return null;
  const prices = Object.keys(track)
    .map(Number)
    .sort((a, b) => a - b);
  const index = prices.indexOf(currentPriceByDopeType[dopeType]);
  if (index < 0) return null;
  const targetIndex = Math.max(0, Math.min(prices.length - 1, index + delta));
  return track[prices[targetIndex]] ?? null;
}

// A tight halo around a pawn/Dope pile's own edge, not a big ring
// swallowing the whole petal (designer's request, 2026-08-16 — "un po
// più piccoli di adesso").
const PAWN_HIGHLIGHT_SIZE = 3.4;

// Where a specific pawn's own token currently sits on the board — the
// same slot logic BoardView's own rendering below uses for Criminal
// petals / Den slots, reused here so a highlight lands exactly on top of
// the pawn it refers to. `petalSlotByPawnId` is the *stable* per-pawn
// slot assignment (see `assignPetalSlots`), not a freshly-recomputed
// array index — using an index instead would make a highlight jump to a
// different petal whenever an unrelated pawn entered/left the same Hood.
// Shared default for pawnBoardPoint's optional last param — most call
// sites only ever ask about a Criminal/Gambler/Link target (never a Rat),
// so they don't need to build/pass a jail-slot lookup; one stable empty
// Map avoids allocating a fresh one on every such call.
const EMPTY_JAIL_SLOT_MAP = new Map<string, number>();

function pawnBoardPoint(
  pawnId: string,
  petalSlotByPawnId: Map<string, number>,
  denGamblerPawnIds: string[],
  pawnById: Map<string, PublicPawnResponse>,
  jailSlotByPawnId: Map<string, number> = EMPTY_JAIL_SLOT_MAP,
): Point | null {
  const pawn = pawnById.get(pawnId);
  if (!pawn) return null;
  if (pawn.role === 'criminal' && pawn.hood_id) {
    const petals = HOOD_PETAL_POSITION[pawn.hood_id];
    const slot = petalSlotByPawnId.get(pawnId);
    return petals && slot !== undefined ? (petals[slot] ?? null) : null;
  }
  if (pawn.role === 'gambler') {
    const index = denGamblerPawnIds.indexOf(pawnId);
    return index >= 0 ? (DEN_SLOT_POSITION[index] ?? null) : null;
  }
  if (pawn.role === 'link' && pawn.contact_id && pawn.link_level) {
    const slots = CONTACT_LINK_SLOT_POSITION[pawn.contact_id];
    return slots ? (slots[pawn.link_level - 1] ?? null) : null;
  }
  if (pawn.role === 'rat') {
    const slot = jailSlotByPawnId.get(pawnId);
    return slot !== undefined ? (JAIL_SLOT_POSITION[slot] ?? null) : null;
  }
  return null;
}

interface AnimatedPawnToken {
  pawn: PublicPawnResponse;
  point: Point;
  fading: boolean;
  // Only meaningful while `fading` — the pawn's own role as of its last
  // real (board-visible) render, since `pawn.role` itself has already
  // moved on to whatever it became (e.g. 'in_base') by the time it's
  // rendered fading out. Lets the render loop tell a Jail Evasion
  // departure (was 'rat') apart from a spent Link's own fade (was
  // 'link') — see .board-token--pawn-jail-pulse's own use below.
  lastRole?: string;
}

// How long a departed pawn (e.g. a spent Link back at the Covo) stays
// visible, fading out, before it's actually removed — game designer,
// 2026-09-27: "quando un gancio viene speso vorrei che scomparisse con
// una animazione semplice ma che duri 1 sec".
const FADE_OUT_MS = 1000;

// Every board-visible pawn (Criminal/Link/Rat/Gambler) used to render
// via 3 separate, unrelated `.map()` calls — one per role — each its own
// position in the JSX tree. A pawn moving *within* one of those blocks
// (Criminal Hood-to-Hood) kept the same DOM node across renders (React
// matches by `key={pawn.pawn_id}`) and so animated smoothly via
// .board-token--pawn's own CSS transition, but a pawn changing *role*
// (placed from the Covo, evolving into a Link, arrested into a Rat, a
// spent Link returning to the Covo) jumped to a different block entirely
// — an unmount in one spot and a fresh mount in another, popping straight
// to the final spot with nothing to animate (game designer, 2026-09-27:
// "vorrei lo stesso effetto quando piazzo... e quando i criminali
// diventano ganci o rats").
//
// Fixed by rendering every board-visible pawn from *one* shared list
// (BoardView's own render below), so every one of those transitions is
// now just the *same* DOM node's left/top (and width, Rat tokens being
// smaller) changing — no different from the Hood-to-Hood case the CSS
// transition already handled. Two cases still need real state here,
// since a CSS transition can only animate between two states of an
// *already-mounted* element:
// - A pawn with no point *last* render that has one now (freshly placed,
//   or evolved from Gambler/etc into something board-visible for the
//   first time) — mounted for one frame at PLAYER_BASE_POINT (its
//   owner's own symbolic Covo anchor), then moved to the real point on
//   the very next render once the effect below confirms it, giving the
//   transition two distinct positions to interpolate between instead of
//   an un-animated first paint at the final spot.
// - A pawn with a point *last* render that has none now (a spent Link,
//   a Jail Evasion) — kept rendered at its last known point, fading out
//   over FADE_OUT_MS instead of vanishing the instant it leaves.
function usePawnTokens(
  pawns: PublicPawnResponse[],
  pointFor: (pawnId: string) => Point | null,
): AnimatedPawnToken[] {
  // Pawn ids that have already painted at their *real* point at least
  // once (as opposed to this render's own entering-from-Covo placeholder).
  // A ref, not state: read during render (synchronously, reflecting
  // whatever the *previous* commit's effect left it as), only ever
  // written inside the effect below — never during render itself.
  const confirmedRef = useRef<Set<string>>(new Set());
  // The last point every currently-tracked pawn (visible or still
  // fading out) was actually painted at. Same read-during-render,
  // write-after-commit discipline as `confirmedRef`.
  const lastPointRef = useRef<Map<string, Point>>(new Map());
  // Same read-during-render, write-after-commit discipline as
  // `lastPointRef` — the pawn's own role as of its last board-visible
  // render, read back only while `fading` (see AnimatedPawnToken).
  const lastRoleRef = useRef<Map<string, string>>(new Map());
  const fadeTimersRef = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());
  const [, forceRerender] = useState(0);

  const currentPoints = new Map<string, Point>();
  for (const pawn of pawns) {
    const point = pointFor(pawn.pawn_id);
    if (point) currentPoints.set(pawn.pawn_id, point);
  }

  // Reads only `confirmedRef`/`lastPointRef` as they stood after the
  // *previous* commit — computed synchronously, during render,
  // specifically so a pawn that just lost its board point is still part
  // of `tokens` on this very same render (at its last known point,
  // already flagged `fading`). Deferring that to an effect (as an earlier
  // version of this hook did) leaves a one-render gap where the pawn is
  // briefly absent from the tree entirely — React then unmounts it, and
  // re-adding it moments later on a *different* render is a fresh mount
  // with nothing to transition from, so the fade-out never actually
  // animated (found live, 2026-09-27: opacity was already 0 on the very
  // first frame it appeared in, instead of easing there over FADE_OUT_MS).
  //
  // A single pass over `pawns`, in its own (stable) order, rather than
  // "every current pawn, then every leaving pawn appended after" — a
  // departing pawn keeps the exact array position it already had instead
  // of jumping to the end of the list on the very render its class flips
  // to `fading`. That reorder-plus-class-change in one commit was itself
  // the bug (found live, 2026-09-27, via `getAnimations()`: Chromium
  // reports 0 running animations on a `fading` token from its very first
  // painted frame — a node also being moved via insertBefore in the same
  // style recalc isn't treated as continuously rendered, so the implicit
  // transition never starts at all, not even one that finishes early).
  const tokens: AnimatedPawnToken[] = [];
  for (const pawn of pawns) {
    const pawnId = pawn.pawn_id;
    const point = currentPoints.get(pawnId);
    if (point) {
      const isConfirmed = confirmedRef.current.has(pawnId);
      const renderPoint = isConfirmed ? point : (PLAYER_BASE_POINT[pawn.owner_player_id] ?? point);
      tokens.push({ pawn, point: renderPoint, fading: false });
      continue;
    }
    const lastPoint = lastPointRef.current.get(pawnId);
    if (lastPoint) {
      tokens.push({ pawn, point: lastPoint, fading: true, lastRole: lastRoleRef.current.get(pawnId) });
    }
  }

  useEffect(() => {
    // This render's real points always win (a moving/newly-visible pawn
    // updates its own remembered point) — a still-fading pawn (already
    // absent from `currentPoints`) is left untouched here; only its own
    // timer below ever removes it.
    for (const [id, point] of currentPoints) lastPointRef.current.set(id, point);
    for (const pawn of pawns) {
      if (currentPoints.has(pawn.pawn_id)) lastRoleRef.current.set(pawn.pawn_id, pawn.role);
    }

    const newlyConfirmed: string[] = [];
    for (const id of currentPoints.keys()) {
      if (!confirmedRef.current.has(id)) {
        confirmedRef.current.add(id);
        newlyConfirmed.push(id);
      }
    }
    if (newlyConfirmed.length > 0) {
      // One more frame so a freshly-entering pawn — painted *this*
      // render at PLAYER_BASE_POINT, since it wasn't confirmed yet —
      // repaints at its real point next, giving the CSS transition two
      // distinct painted positions to interpolate between.
      requestAnimationFrame(() => forceRerender((n) => n + 1));
    }

    for (const id of lastPointRef.current.keys()) {
      if (currentPoints.has(id) || fadeTimersRef.current.has(id)) continue;
      const timer = setTimeout(() => {
        lastPointRef.current.delete(id);
        lastRoleRef.current.delete(id);
        confirmedRef.current.delete(id);
        fadeTimersRef.current.delete(id);
        forceRerender((n) => n + 1);
      }, FADE_OUT_MS);
      fadeTimersRef.current.set(id, timer);
    }
    // Deliberately every render, not just when some memoized dep changes
    // — `currentPoints` is a plain local recomputed fresh each time (no
    // stable reference to depend on); every write above is
    // either idempotent (re-setting the same point/confirmed flag) or
    // guarded by its own "already tracked" check, so this doesn't loop
    // or do real work on an unrelated re-render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  });

  return tokens;
}

// Why a pawn of the player's own isn't offered by a Move decision (the backend's
// `context.unavailable_pawns`, pawn id -> reason): marked on the board instead of being left
// unlit without a word (designer, 2026-10-23: "non venivano illuminate").
function unavailablePawnMark(reason: string): { symbol: string; title: string } | undefined {
  if (reason === 'moved_this_action') return { symbol: '✓', title: t('board.mark.moved') };
  if (reason === 'no_destination') return { symbol: '✕', title: t('board.mark.noDestination') };
  return undefined;
}

// Move Criminal gets a two-stage click flow instead of the single-stage
// highlight above (designer's request, 2026-08-16): first the movable
// pawns themselves glow (skipping any already queued in this package),
// clicking one then glows *its* legal destinations, clicking one of
// those queues the move and returns to picking the next pawn — repeating
// once per remaining Grit, exactly like building the package from the
// text list would, just via the board instead.
function MoveCriminalHighlights({
  decision,
  selected,
  onToggle,
  petalSlotByPawnId,
  pawnById,
  denGamblerPawnIds,
}: {
  decision: PendingDecisionResponse;
  selected: string[];
  onToggle: (optionId: string) => void;
  petalSlotByPawnId: Map<string, number>;
  pawnById: Map<string, PublicPawnResponse>;
  denGamblerPawnIds: string[];
}) {
  const [stagedPawnId, setStagedPawnId] = useState<string | null>(null);

  useEffect(() => {
    setStagedPawnId(null);
  }, [decision.decision_id]);

  const committedPawnIds = new Set(
    decision.options
      .filter((o) => selected.includes(o.option_id))
      .map((o) => o.payload.pawn_id as string),
  );

  if (stagedPawnId && !committedPawnIds.has(stagedPawnId)) {
    const stagedPoint = pawnBoardPoint(stagedPawnId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
    const destinationsByPointKey = new Map<
      string,
      { point: Point; options: DecisionOptionResponse[] }
    >();
    for (const option of decision.options) {
      if (option.payload.pawn_id !== stagedPawnId) continue;
      const dest = option.payload.destination_hood_id as string;
      // Card 033 ("move_to_jail" boost) can send a MoveCriminal destination
      // straight to the Jail sentinel, same as 'den' just above.
      const point = dest === 'den' ? DEN_POSITION : dest === 'jail' ? JAIL_CENTER : HOOD_POSITION[dest];
      if (!point) continue;
      const key = `${point.xPct},${point.yPct}`;
      const entry = destinationsByPointKey.get(key) ?? { point, options: [] };
      entry.options.push(option);
      destinationsByPointKey.set(key, entry);
    }

    return (
      <>
        {stagedPoint && (
          <div
            className="board-highlight board-highlight--selected"
            style={{
              left: `${stagedPoint.xPct}%`,
              top: `${stagedPoint.yPct}%`,
              width: `${PAWN_HIGHLIGHT_SIZE}%`,
            }}
            onClick={() => setStagedPawnId(null)}
            title={t('board.cancelSelection')}
          />
        )}
        {Array.from(destinationsByPointKey.entries()).map(([key, { point, options }]) => (
          <div
            key={key}
            className={'board-highlight' + locationHighlight(point).className}
            style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${locationHighlight(point).width}%` }}
            onClick={() => {
              onToggle(options[0].option_id);
              setStagedPawnId(null);
            }}
            title={options[0].label_key}
          />
        ))}
      </>
    );
  }

  const candidatePawnIds = Array.from(
    new Set(
      decision.options
        .map((o) => o.payload.pawn_id as string)
        .filter((pid) => !committedPawnIds.has(pid)),
    ),
  );
  const unavailablePawns = (decision.context?.unavailable_pawns ?? {}) as Record<string, string>;

  return (
    <>
      {candidatePawnIds.map((pawnId) => {
        const point = pawnBoardPoint(pawnId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
        if (!point) return null;
        return (
          <div
            key={pawnId}
            className="board-highlight"
            style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${PAWN_HIGHLIGHT_SIZE}%` }}
            onClick={() => setStagedPawnId(pawnId)}
            title={t('board.moveThisCriminal')}
          />
        );
      })}
      {Object.entries(unavailablePawns).map(([pawnId, reason]) => {
        const mark = unavailablePawnMark(reason);
        const point = pawnBoardPoint(pawnId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
        if (!mark || !point) return null;
        return (
          <div
            key={`unavailable-${pawnId}`}
            className="board-pawn-unavailable"
            style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${PAWN_HIGHLIGHT_SIZE}%` }}
            title={mark.title}
          >
            {mark.symbol}
          </div>
        );
      })}
    </>
  );
}

// Sell Dope: clicking a pawn sells immediately *unless* it has more than
// one legal (dope_type, Spot) option — which happens when the player
// holds both goods a Contact's 2 Spots accept and stands a Criminal in
// that Contact's Hood — in which case a second click on the Spot itself
// disambiguates which one (designer's request, 2026-08-16).
function SellDopeHighlights({
  decision,
  selected,
  onToggle,
  petalSlotByPawnId,
  pawnById,
  denGamblerPawnIds,
}: {
  decision: PendingDecisionResponse;
  selected: string[];
  onToggle: (optionId: string) => void;
  petalSlotByPawnId: Map<string, number>;
  pawnById: Map<string, PublicPawnResponse>;
  denGamblerPawnIds: string[];
}) {
  const [stagedPawnId, setStagedPawnId] = useState<string | null>(null);

  useEffect(() => {
    setStagedPawnId(null);
  }, [decision.decision_id]);

  const selectedOptions = decision.options.filter((o) => selected.includes(o.option_id));
  const committedPawnIds = new Set(selectedOptions.map((o) => o.payload.pawn_id as string));

  // Sales already picked use up Covo units and Spot slots, so options that
  // no longer fit them (or the whole package once it's full) stop glowing.
  // The backend sends each option's own `dope_units_available` /
  // `spot_slots_free` as of the decision; this only subtracts the picks.
  const usedDope = new Map<string, number>();
  const usedSpot = new Map<string, number>();
  for (const o of selectedOptions) {
    const dope = o.payload.dope_type as string;
    const spot = o.payload.spot_id as string;
    usedDope.set(dope, (usedDope.get(dope) ?? 0) + 1);
    usedSpot.set(spot, (usedSpot.get(spot) ?? 0) + 1);
  }
  const packageFull = selected.length >= decision.max_selections;
  const stillFits = (o: DecisionOptionResponse) => {
    const units = o.payload.dope_units_available as number | undefined;
    const slots = o.payload.spot_slots_free as number | undefined;
    if (units !== undefined && units - (usedDope.get(o.payload.dope_type as string) ?? 0) < 1) return false;
    if (slots !== undefined && slots - (usedSpot.get(o.payload.spot_id as string) ?? 0) < 1) return false;
    return true;
  };

  const optionsByPawn = new Map<string, DecisionOptionResponse[]>();
  for (const option of decision.options) {
    const pawnId = option.payload.pawn_id as string;
    if (committedPawnIds.has(pawnId)) continue;
    if (packageFull || !stillFits(option)) continue;
    const list = optionsByPawn.get(pawnId) ?? [];
    list.push(option);
    optionsByPawn.set(pawnId, list);
  }

  if (stagedPawnId && optionsByPawn.has(stagedPawnId)) {
    const stagedPoint = pawnBoardPoint(stagedPawnId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
    const spotOptions = optionsByPawn.get(stagedPawnId) ?? [];
    return (
      <>
        {stagedPoint && (
          <div
            className="board-highlight board-highlight--selected"
            style={{
              left: `${stagedPoint.xPct}%`,
              top: `${stagedPoint.yPct}%`,
              width: `${PAWN_HIGHLIGHT_SIZE}%`,
            }}
            onClick={() => setStagedPawnId(null)}
            title={t('board.cancelSelection')}
          />
        )}
        {spotOptions.map((option) => {
          const point = SPOT_POSITION[option.payload.spot_id as string];
          if (!point) return null;
          return (
            <div
              key={option.option_id}
              className="board-highlight"
              style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${PAWN_HIGHLIGHT_SIZE}%` }}
              onClick={() => {
                onToggle(option.option_id);
                setStagedPawnId(null);
              }}
              title={option.label_key}
            />
          );
        })}
      </>
    );
  }

  return (
    <>
      {Array.from(optionsByPawn.entries()).map(([pawnId, options]) => {
        const point = pawnBoardPoint(pawnId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
        if (!point) return null;
        return (
          <div
            key={pawnId}
            className="board-highlight"
            style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${PAWN_HIGHLIGHT_SIZE}%` }}
            onClick={() => {
              if (options.length === 1) {
                onToggle(options[0].option_id);
              } else {
                setStagedPawnId(pawnId);
              }
            }}
            title={t('board.sellFromCriminal')}
          />
        );
      })}
    </>
  );
}

// Buy Dope gets the same two-stage-conditional flow as Sell Dope above,
// but disambiguating by *Hood* instead of Spot: a Link counts as
// presence in both of its Contact's Hoods (game designer, 2026-08-15),
// and — unlike Sell Dope's Spots, which are Contact- not Hood-scoped —
// each Hood has its own independent stock/price, so a Link with legal
// stock at both needs a real choice. A Criminal always has exactly 1
// candidate Hood (its own location), so it still submits on the first
// click, same as before this existed.
function BuyDopeHighlights({
  decision,
  selected,
  onToggle,
  petalSlotByPawnId,
  pawnById,
  denGamblerPawnIds,
  money,
}: {
  decision: PendingDecisionResponse;
  selected: string[];
  onToggle: (optionId: string) => void;
  petalSlotByPawnId: Map<string, number>;
  pawnById: Map<string, PublicPawnResponse>;
  denGamblerPawnIds: string[];
  /** The buyer's money now, before this package. */
  money: number;
}) {
  const [stagedPawnId, setStagedPawnId] = useState<string | null>(null);

  useEffect(() => {
    setStagedPawnId(null);
  }, [decision.decision_id]);

  const committedPawnIds = new Set(
    decision.options
      .filter((o) => selected.includes(o.option_id))
      .map((o) => o.payload.pawn_id as string),
  );

  // Once some purchases are picked, only offer what the rest of the money still
  // pays for (each option carries the price it would cost); a pawn with nothing
  // affordable left stops glowing. Display only — the backend validates the
  // package as before.
  const spent = decision.options
    .filter((o) => selected.includes(o.option_id))
    .reduce((sum, o) => sum + Number(o.payload.price ?? 0), 0);
  const remainingMoney = money - spent;

  // The Covo holds at most 3 of each Dope type: purchases already picked use up room, so options
  // of a type with none left stop glowing. The backend sends each option's `dope_room` as of the
  // decision (already without the types that are full); this only subtracts the picks.
  const pickedByDope = new Map<string, number>();
  for (const o of decision.options) {
    if (!selected.includes(o.option_id)) continue;
    const dope = o.payload.dope_type as string;
    pickedByDope.set(dope, (pickedByDope.get(dope) ?? 0) + 1);
  }

  const optionsByPawn = new Map<string, DecisionOptionResponse[]>();
  for (const option of decision.options) {
    const pawnId = option.payload.pawn_id as string;
    if (committedPawnIds.has(pawnId)) continue;
    if (Number(option.payload.price ?? 0) > remainingMoney) continue;
    const room = option.payload.dope_room as number | undefined;
    if (room !== undefined && room - (pickedByDope.get(option.payload.dope_type as string) ?? 0) < 1) continue;
    const list = optionsByPawn.get(pawnId) ?? [];
    list.push(option);
    optionsByPawn.set(pawnId, list);
  }

  if (stagedPawnId && optionsByPawn.has(stagedPawnId)) {
    const stagedPoint = pawnBoardPoint(stagedPawnId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
    const hoodOptions = optionsByPawn.get(stagedPawnId) ?? [];
    return (
      <>
        {stagedPoint && (
          <div
            className="board-highlight board-highlight--selected"
            style={{
              left: `${stagedPoint.xPct}%`,
              top: `${stagedPoint.yPct}%`,
              width: `${PAWN_HIGHLIGHT_SIZE}%`,
            }}
            onClick={() => setStagedPawnId(null)}
            title={t('board.cancelSelection')}
          />
        )}
        {hoodOptions.map((option) => {
          const point = HOOD_POSITION[option.payload.hood_id as string];
          if (!point) return null;
          return (
            <div
              key={option.option_id}
              className="board-highlight board-highlight--hood"
              style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${HOOD_HIGHLIGHT_SIZE}%` }}
              onClick={() => {
                onToggle(option.option_id);
                setStagedPawnId(null);
              }}
              title={option.label_key}
            />
          );
        })}
      </>
    );
  }

  return (
    <>
      {Array.from(optionsByPawn.entries()).map(([pawnId, options]) => {
        const point = pawnBoardPoint(pawnId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
        if (!point) return null;
        return (
          <div
            key={pawnId}
            className="board-highlight"
            style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${PAWN_HIGHLIGHT_SIZE}%` }}
            onClick={() => {
              if (options.length === 1) {
                onToggle(options[0].option_id);
              } else {
                setStagedPawnId(pawnId);
              }
            }}
            title={t('board.bribeFromPawn')}
          />
        );
      })}
    </>
  );
}

// Maneuver sub-actions (designer's request, 2026-08-16): DecisionPanel
// renders the "Sposta / Arresta / Requisisci / Fine" button row (stage
// 1); once one of those with more than 1 candidate is staged, this glows
// its board targets — an adjacent Hood/Spot for "move", an arrestable
// pawn for "arrest" — clicking one submits the ChooseManeuverAction
// immediately (this decision is always single-select, one action per
// command, unlike the multi-select packages the other highlights build
// up before a separate Confirm).
function ManeuverActionHighlights({
  decision,
  stagedAction,
  onSubmit,
  petalSlotByPawnId,
  pawnById,
  denGamblerPawnIds,
}: {
  decision: PendingDecisionResponse;
  stagedAction: string;
  onSubmit: (selectedOptionIds: string[]) => void;
  petalSlotByPawnId: Map<string, number>;
  pawnById: Map<string, PublicPawnResponse>;
  denGamblerPawnIds: string[];
}) {
  const options = decision.options.filter((o) => o.payload.action === stagedAction);
  return (
    <>
      {options.map((option) => {
        const targetId = option.payload.target_id as string | null;
        if (!targetId) return null;
        // A Cop's "move" targets a Hood (big ring); a Fed's targets a
        // Spot, which is a small icon like a pawn — same distinction
        // BuyDope/SellDope already draw between the two location types.
        const isHoodTarget = stagedAction === 'move' && HOOD_POSITION[targetId] !== undefined;
        const point = isHoodTarget
          ? HOOD_POSITION[targetId]
          : stagedAction === 'move'
            ? (SPOT_POSITION[targetId] ?? null)
            : pawnBoardPoint(targetId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
        if (!point) return null;
        const size = isHoodTarget ? HOOD_HIGHLIGHT_SIZE : PAWN_HIGHLIGHT_SIZE;
        return (
          <div
            key={option.option_id}
            className={'board-highlight' + (isHoodTarget ? ' board-highlight--hood' : '')}
            style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${size}%` }}
            onClick={() => onSubmit([option.option_id])}
            title={option.label_key}
          />
        );
      })}
    </>
  );
}

// Spend Link for an extra action: always single-select (payload has no
// further sub-choice), so clicking a glowing Link pawn on its track
// submits immediately — "Salta" (skip) lives in DecisionPanel instead,
// since it has no board target of its own.
function SpendLinkHighlights({
  decision,
  onSubmit,
}: {
  decision: PendingDecisionResponse;
  onSubmit: (selectedOptionIds: string[]) => void;
}) {
  return (
    <>
      {decision.options.map((option) => {
        const contactId = option.payload.contact_id as string;
        const linkLevel = option.payload.link_level as number;
        const point = CONTACT_LINK_SLOT_POSITION[contactId]?.[linkLevel - 1];
        if (!point) return null;
        return (
          <div
            key={option.option_id}
            className="board-highlight"
            style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${PAWN_HIGHLIGHT_SIZE}%` }}
            onClick={() => onSubmit([option.option_id])}
            title={option.label_key}
          />
        );
      })}
    </>
  );
}

// Choose Brawl Link evolution: like Spend Link, always single-select —
// clicking a glowing own-pawn in the Brawl's Hood submits immediately;
// "Passa" (skip) lives in DecisionPanel.
function BrawlLinkEvolutionHighlights({
  decision,
  onSubmit,
  petalSlotByPawnId,
  pawnById,
  denGamblerPawnIds,
}: {
  decision: PendingDecisionResponse;
  onSubmit: (selectedOptionIds: string[]) => void;
  petalSlotByPawnId: Map<string, number>;
  pawnById: Map<string, PublicPawnResponse>;
  denGamblerPawnIds: string[];
}) {
  return (
    <>
      {decision.options.map((option) => {
        const pawnId = option.payload.pawn_id as string;
        const point = pawnBoardPoint(pawnId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
        if (!point) return null;
        return (
          <div
            key={option.option_id}
            className="board-highlight"
            style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${PAWN_HIGHLIGHT_SIZE}%` }}
            onClick={() => onSubmit([option.option_id])}
            title={option.label_key}
          />
        );
      })}
    </>
  );
}

// Choose Brawl relocation destination: an unrevealed Hood, so it has no
// art of its own on the board (BoardView's main render loop only draws
// revealed ones) — still glow a plain marker at its center so it's
// clickable, same immediate-submit single-select pattern as the other
// Brawl sub-decisions.
function BrawlRelocationHighlights({
  decision,
  onSubmit,
}: {
  decision: PendingDecisionResponse;
  onSubmit: (selectedOptionIds: string[]) => void;
}) {
  return (
    <>
      {decision.options.map((option) => {
        const point = HOOD_POSITION[option.payload.hood_id as string];
        if (!point) return null;
        return (
          <div
            key={option.option_id}
            className="board-highlight board-highlight--hood"
            style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${HOOD_HIGHLIGHT_SIZE}%` }}
            onClick={() => onSubmit([option.option_id])}
            title={option.label_key}
          />
        );
      })}
    </>
  );
}

// Card follow-ups (`move_followup` decisions): the choices that point at something on the board —
// a Hood, a pawn, a Cop/Fed — are made by clicking the lit-up target (designer's request,
// 2026-10-22: they were plain buttons), one click submitting the answer (always single-select).
// Several Cops of one Hood are interchangeable (BADGE HUNT), so a destination lights up once.
// EXPANSION is a pawn *and* a destination: when several just-placed pawns can move, the pawn
// is clicked first (click it again to take it back), then the Hood. The plain yes/no steps
// with nothing to point at stay buttons in DecisionPanel.
const FOLLOWUP_HIGHLIGHT_SIZE: Record<FollowupTargetKind, number> = {
  hood: HOOD_HIGHLIGHT_SIZE,
  pawn: PAWN_HIGHLIGHT_SIZE,
  officer: OFFICER_HIGHLIGHT_SIZE,
};

function MoveFollowupHighlights({
  decision,
  onSubmit,
  petalSlotByPawnId,
  pawnById,
  denGamblerPawnIds,
  officerLocation,
}: {
  decision: PendingDecisionResponse;
  onSubmit: (selectedOptionIds: string[]) => void;
  petalSlotByPawnId: Map<string, number>;
  pawnById: Map<string, PublicPawnResponse>;
  denGamblerPawnIds: string[];
  officerLocation: Map<string, Point>;
}) {
  const followup = String(decision.context?.followup);
  const [stagedPawnId, setStagedPawnId] = useState<string | null>(null);

  useEffect(() => {
    setStagedPawnId(null);
  }, [decision.decision_id]);

  if (!isBoardFollowup(followup)) return null;

  const pawnPoint = (pawnId: string) =>
    pawnBoardPoint(pawnId, petalSlotByPawnId, denGamblerPawnIds, pawnById);
  const isExpansion = followup === 'expansion';
  const pawnIds = isExpansion
    ? [...new Set(decision.options.map((option) => String(option.payload.pawn_id)))]
    : [];
  // Whose destinations are on offer: the clicked pawn, or the only one that can move.
  const movingPawnId = stagedPawnId ?? (pawnIds.length === 1 ? pawnIds[0] : null);

  const targets: {
    key: string;
    point: Point;
    kind: FollowupTargetKind;
    title: string;
    selected: boolean;
    onClick: () => void;
  }[] = [];
  const add = (
    key: string,
    point: Point | null | undefined,
    kind: FollowupTargetKind,
    title: string,
    onClick: () => void,
    selected = false,
  ) => {
    if (point && !targets.some((target) => target.key === key)) {
      targets.push({ key, point, kind, title, selected, onClick });
    }
  };

  if (isExpansion && movingPawnId === null) {
    for (const pawnId of pawnIds) {
      add(`pawn:${pawnId}`, pawnPoint(pawnId), 'pawn', 'Sposta questo Criminale', () => setStagedPawnId(pawnId));
    }
  } else {
    if (isExpansion && stagedPawnId !== null) {
      add(`staged:${stagedPawnId}`, pawnPoint(stagedPawnId), 'pawn', 'Annulla selezione', () => setStagedPawnId(null), true);
    }
    for (const option of decision.options) {
      if (isExpansion && option.payload.pawn_id !== movingPawnId) continue;
      const target = followupTarget(followup, option.payload);
      if (!target) continue;
      const point =
        target.kind === 'hood'
          ? HOOD_POSITION[target.id]
          : target.kind === 'officer'
            ? officerLocation.get(target.id)
            : pawnPoint(target.id);
      add(`${target.kind}:${target.id}`, point, target.kind, option.label_key, () => onSubmit([option.option_id]));
    }
  }

  return (
    <>
      {targets.map(({ key, point, kind, title, selected, onClick }) => (
        <div
          key={key}
          className={
            'board-highlight' +
            (kind === 'hood' ? ' board-highlight--hood' : '') +
            (selected ? ' board-highlight--selected' : '')
          }
          style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: `${FOLLOWUP_HIGHLIGHT_SIZE[kind]}%` }}
          onClick={onClick}
          title={title}
        />
      ))}
    </>
  );
}

const JOB_CELL_HIGHLIGHT_SIZE = 3;

// Choose Job reward: the open columns on that Job's own row of the
// board's Job grid glow — clicking one submits immediately (always
// single-select, never skippable: claiming a reward is mandatory once a
// Job completes).
// A "bi-color" Job (job_def.contact_ids has 2 entries — 4 of the 9 Jobs,
// e.g. job_04 politici+preti) offers one option per (column, contact)
// combination, so the same board cell can have 2 options stacked at the
// identical position — clicking straight through to onSubmit like a
// single-contact Job would silently always pick whichever happened to
// render last in the DOM, with no way to choose the other Contact
// (designer's request, 2026-08-16: this must be a real choice). Mirrors
// Move/Sell/Buy's own two-stage-conditional pattern: click the cell,
// then — only when it actually has more than one Contact candidate —
// disambiguate by clicking a candidate Contact's name/portrait panel.
function JobRewardHighlights({
  decision,
  onSubmit,
}: {
  decision: PendingDecisionResponse;
  onSubmit: (selectedOptionIds: string[]) => void;
}) {
  // Keyed by job_id + " " + column_index (not a plain "_" join —
  // job_id already contains underscores itself, e.g. "job_04", which
  // broke a naive split('_') into the wrong parts).
  const [stagedCellKey, setStagedCellKey] = useState<string | null>(null);

  useEffect(() => {
    setStagedCellKey(null);
  }, [decision.decision_id]);

  const cellKey = (jobId: string, columnIndex: number) => `${jobId} ${columnIndex}`;

  const optionsByCell = new Map<string, DecisionOptionResponse[]>();
  for (const option of decision.options) {
    const jobId = option.payload.job_id as string;
    const columnIndex = option.payload.column_index as number;
    const key = cellKey(jobId, columnIndex);
    const list = optionsByCell.get(key) ?? [];
    list.push(option);
    optionsByCell.set(key, list);
  }

  if (stagedCellKey && optionsByCell.has(stagedCellKey)) {
    const contactOptions = optionsByCell.get(stagedCellKey) ?? [];
    const [jobId, columnIndexStr] = stagedCellKey.split(' ');
    const stagedPoint = JOB_BOARD_CELL_POSITION[jobId]?.[Number(columnIndexStr)];
    return (
      <>
        {stagedPoint && (
          <div
            className="board-highlight board-highlight--selected"
            style={{
              left: `${stagedPoint.xPct}%`,
              top: `${stagedPoint.yPct}%`,
              width: `${JOB_CELL_HIGHLIGHT_SIZE}%`,
            }}
            onClick={() => setStagedCellKey(null)}
            title={t('board.cancelSelection')}
          />
        )}
        {contactOptions.map((option) => {
          const contactId = option.payload.contact_id as string;
          const rect = CONTACT_HEADER_RECT[contactId];
          if (!rect) return null;
          return (
            <button
              type="button"
              key={option.option_id}
              className="board-highlight board-highlight--contact"
              style={{
                left: `${rect.xPct}%`, top: `${rect.yPct}%`,
                width: `${rect.widthPct}%`, height: `${rect.heightPct}%`,
              }}
              onClick={() => onSubmit([option.option_id])}
              aria-label={t('board.chooseContact', { contact: tDyn(`contact.${contactId}`) ?? contactId })}
              title={option.label_key}
            />
          );
        })}
      </>
    );
  }

  return (
    <>
      {Array.from(optionsByCell.entries()).map(([key, options]) => {
        const jobId = options[0].payload.job_id as string;
        const columnIndex = options[0].payload.column_index as number;
        const point = JOB_BOARD_CELL_POSITION[jobId]?.[columnIndex];
        if (!point) return null;
        return (
          <div
            key={key}
            className="board-highlight"
            style={{
              left: `${point.xPct}%`,
              top: `${point.yPct}%`,
              width: `${JOB_CELL_HIGHLIGHT_SIZE}%`,
            }}
            onClick={() => {
              if (options.length === 1) {
                onSubmit([options[0].option_id]);
              } else {
                setStagedCellKey(key);
              }
            }}
            title={options[0].label_key}
          />
        );
      })}
    </>
  );
}

// Decision types with their own dedicated highlight component above,
// routed to explicitly further down — everything else falls back to the
// generic single-stage BoardHighlights (or, for decision types with no
// board-resolvable options at all, no highlight rendering whatsoever).
const DEDICATED_HIGHLIGHT_DECISION_TYPES = new Set([
  'play_marketing_card',
  'move_criminal',
  'buy_dope',
  'sell_dope',
  'maneuver_action',
  'spend_link_for_extra_action',
  'choose_brawl_link_evolution',
  'choose_brawl_relocation_destination',
  'choose_job_reward',
  'move_followup',
]);

// Which petal slot (0-4) each Criminal pawn renders at in its own Hood,
// kept stable across renders instead of recomputed from the pawn's
// current index among its Hood-mates (designer's request, 2026-08-17:
// "è possibile che un pawn non cambi posizione se ne entrano/escono
// altri?") — filtering `view.pawns` fresh every render and using the
// resulting array index as the petal slot meant a pawn with no move of
// its own could visually jump to a different petal whenever a *different*
// pawn arrived at or left the same Hood, since removing/adding an entry
// shifts every later index in the filtered list. A pawn now keeps
// whichever slot it was first assigned in that Hood for as long as it
// stays there; a newly-arriving pawn takes the lowest slot nobody
// currently in the Hood holds (which can reuse a slot just vacated by an
// unrelated pawn leaving, but never bumps an already-placed one).
function assignPetalSlots(
  slotsByHood: Map<string, Map<string, number>>,
  hoodId: string,
  pawns: PublicPawnResponse[],
): Map<string, number> {
  let slotByPawn = slotsByHood.get(hoodId);
  if (!slotByPawn) {
    slotByPawn = new Map();
    slotsByHood.set(hoodId, slotByPawn);
  }
  const currentPawnIds = new Set(pawns.map((p) => p.pawn_id));
  for (const pawnId of Array.from(slotByPawn.keys())) {
    if (!currentPawnIds.has(pawnId)) slotByPawn.delete(pawnId);
  }
  const usedSlots = new Set(slotByPawn.values());
  for (const pawn of pawns) {
    if (slotByPawn.has(pawn.pawn_id)) continue;
    let slot = 0;
    while (usedSlots.has(slot)) slot++;
    slotByPawn.set(pawn.pawn_id, slot);
    usedSlots.add(slot);
  }
  return slotByPawn;
}

export function BoardView({
  view,
  dopeTransfers = NO_DOPE_TRANSFERS,
  officerEntries = NO_OFFICER_ENTRIES,
  officerPurchases = NO_OFFICER_PURCHASES,
  highlights,
  decision,
  selected,
  onToggle,
  onSubmit,
  stagedManeuverAction,
  stagedCorruptOfficerId,
  activeBrawlHoodId,
  activeBrawlParticipantIds,
  activeBrawlResolved,
  overlay,
}: BoardViewProps) {
  const travellingDope = useTravellingTokens(dopeTransfers, DOPE_TRANSFER_DURATION_MS);
  const travellingOfficers = useTravellingTokens(officerEntries, OFFICER_ENTRY_DURATION_MS);
  const travellingPurchases = useTravellingTokens(officerPurchases, OFFICER_ENTRY_DURATION_MS);
  const arrivingOfficerIds = new Set([
    ...travellingOfficers.map((entry) => entry.officerId),
    ...travellingPurchases.filter((purchase) => purchase.to).map((purchase) => purchase.officerId),
  ]);
  const petalSlotsRef = useRef<Map<string, Map<string, number>>>(new Map());
  const pawnsByHood = new Map<string, PublicPawnResponse[]>();
  for (const pawn of view.pawns) {
    if (pawn.role !== 'criminal' || !pawn.hood_id) continue;
    const list = pawnsByHood.get(pawn.hood_id) ?? [];
    list.push(pawn);
    pawnsByHood.set(pawn.hood_id, list);
  }
  // Flat pawn_id -> stable petal slot (0-4), one Hood's worth at a time —
  // both the token render loop below and `pawnBoardPoint` (used by every
  // board-highlight component) key off this instead of an array index,
  // so a pawn keeps its own petal regardless of who else enters/leaves
  // the same Hood.
  const petalSlotByPawnId = new Map<string, number>();
  for (const [hoodId, criminals] of pawnsByHood) {
    const slotByPawn = assignPetalSlots(petalSlotsRef.current, hoodId, criminals);
    for (const [pawnId, slot] of slotByPawn) petalSlotByPawnId.set(pawnId, slot);
  }
  const pawnById = new Map(view.pawns.map((p) => [p.pawn_id, p]));

  // pawn_id -> its own Jail slot index (PublicPawnResponse itself has no
  // jail_slot field — only jail_slots' own rat_pawn_id points back).
  const jailSlotByPawnId = new Map<string, number>();
  for (const slot of view.jail_slots) {
    if (slot.rat_pawn_id) jailSlotByPawnId.set(slot.rat_pawn_id, slot.index);
  }

  const pawnTokens = usePawnTokens(view.pawns, (pawnId) =>
    pawnBoardPoint(pawnId, petalSlotByPawnId, view.den_gambler_pawn_ids, pawnById, jailSlotByPawnId),
  );

  // Active-Rissa colour-flash (game designer, 2026-09-26, refined
  // 2026-09-27): every participant's pawn in the Rissa's own Hood
  // (Criminals) or at its Contact's link track (Links) cycles through the
  // *other* participants' colours in place, starting the instant
  // `activeBrawlHoodId` first appears (the 5th Criminal's own trigger)
  // and stopping the instant `activeBrawlResolved` flips true — i.e.
  // exactly when the recap popup appears, not the later point
  // `activeBrawlHoodId` itself clears (reward/Link-evolution/relocation
  // still play out after that, un-flashing, per "dovrebbe smettere nel
  // momento in cui esce il pop up con il risultato"). Derived fresh from
  // these props + the current board on every render, not stored.
  const flashOrderByPawnId = new Map<string, number>();
  const flashColors: PlayerColor[] = [];
  if (activeBrawlHoodId && !activeBrawlResolved) {
    const hood = view.hoods.find((h) => h.hood_id === activeBrawlHoodId);
    if (hood) {
      const participantIds = [...(activeBrawlParticipantIds ?? [])].sort();
      for (const playerId of participantIds) flashColors.push(playerColorForId(playerId));
      const participantSet = new Set(participantIds);
      const flashingPawnIds: string[] = [];
      for (const pawnId of hood.criminal_pawn_ids) {
        const pawn = pawnById.get(pawnId);
        if (pawn && participantSet.has(pawn.owner_player_id)) flashingPawnIds.push(pawnId);
      }
      for (const pawn of view.pawns) {
        if (
          pawn.role === 'link' &&
          pawn.contact_id === hood.contact_id &&
          participantSet.has(pawn.owner_player_id)
        ) {
          flashingPawnIds.push(pawn.pawn_id);
        }
      }
      flashingPawnIds.sort();
      flashingPawnIds.forEach((pawnId, index) => flashOrderByPawnId.set(pawnId, index));
    }
  }
  // Slower than the first version's 260ms (game designer, 2026-09-26:
  // "farei il lampeggio un po piu lento").
  const flashTick = useFlashTick(flashColors.length > 1, 450);

  // Jail Evasion hold (game designer, 2026-09-26: "quando il quarto pawn
  // va in prigione, ci deve restare 2 secondi, intanto le 4 pedine
  // iniziano a gonfiarsi e sgonfiarsi") — every occupied Jail slot's own
  // Rat pulses whenever *all* of them are filled at once. Real gameplay
  // never actually reaches that state: arrest_pawn resolves the Evasion
  // synchronously the instant the last slot fills (rules/jail.py), so
  // this is otherwise unreachable — the frontend's own jail-evasion.ts
  // synthesizes exactly this snapshot and holds it on screen for 2s
  // before revealing the real (already-evacuated) view, which is what
  // this condition is really watching for, with no extra prop/plumbing
  // needed beyond the current view itself.
  const jailIsFull = view.jail_slots.every((slot) => slot.rat_pawn_id !== null);

  // The Hoods/Spots a staged officer (taken out of a Covo by a Rat) can be put in — one highlight per
  // place even when card 82 lists one option per way of paying. They are shown only when there is a
  // real choice to make; with a single place the decision panel goes on to ask how to pay.
  const corruptDestinationOptions: DecisionOptionResponse[] = [];
  if (decision?.decision_type === 'corrupt_officer' && stagedCorruptOfficerId) {
    const places = new Set<string>();
    for (const option of decision.options) {
      if (option.payload.officer_id !== stagedCorruptOfficerId || option.payload.destination == null) continue;
      const place = String(option.payload.destination);
      if (places.has(place)) continue;
      places.add(place);
      corruptDestinationOptions.push(option);
    }
  }
  const corruptDestinationStaged = corruptDestinationOptions.length > 1;

  const officerLocation = new Map<string, Point>();
  for (const officer of view.officers) {
    if (officer.hood_id && HOOD_POSITION[officer.hood_id]) {
      officerLocation.set(officer.officer_id, officerBadgePoint(HOOD_POSITION[officer.hood_id]));
    } else if (officer.spot_id && SPOT_POSITION[officer.spot_id]) {
      officerLocation.set(officer.officer_id, officerBadgePoint(SPOT_POSITION[officer.spot_id]));
    }
  }

  return (
    <div className="board-view">
      <img src={boardBackgroundFor(view.ruleset_id)} alt={t('board.background')} className="board-view__background" />

      {/* Every board-visible pawn (Criminal/Link/Rat/Gambler) renders as
          one flat, board-wide list (not nested inside each Hood/Contact/
          Jail/Den's own block below) so a pawn keeps the exact same DOM
          node across renders regardless of which one it logically
          belongs to now — React matches it by `key={pawn.pawn_id}` —
          letting .board-token--pawn's CSS transition animate the left/
          top/width change instead of the token just popping to its new
          spot. Originally just Hood-to-Hood moves (designer's request,
          2026-08-16); extended 2026-09-27 to placement (from
          PLAYER_BASE_POINT), evolving into a Link/Rat, and a departing
          pawn (a spent Link) fading out instead of vanishing — see
          `usePawnTokens`'s own docstring above for the full mechanism. */}
      {pawnTokens.map(({ pawn, point, fading, lastRole }) => {
        const isSaleEvolutionTarget = !fading && decision?.decision_type === 'evolve_sale_link'
          && decision.options.some((option) => option.payload.evolve === true && option.payload.pawn_id === pawn.pawn_id);
        const flashOrder = flashOrderByPawnId.get(pawn.pawn_id);
        const isFlashing = flashOrder !== undefined && !fading && flashColors.length > 1;
        // Pulses through the Jail-full hold (role is still 'rat', not yet
        // fading) *and* on through its own fade-out once the hold ends
        // and this specific pawn is one of the 3 returning to base
        // (`lastRole === 'rat'`, since `pawn.role` itself has already
        // moved on by the time it's fading — game designer, 2026-09-27:
        // "prima di scomparire le farei pulsare" — was a plain fade with
        // no pulse for that part). A spent Link's own fade (`lastRole
        // === 'link'`) stays a plain fade, unaffected.
        const isJailPulsing =
          (jailIsFull && pawn.role === 'rat' && !fading) || (fading && lastRole === 'rat');
        const src = isFlashing
          ? pawnAssetForColor(flashColors[(flashTick + flashOrder) % flashColors.length])
          : pawnAssetForPlayer(pawn.owner_player_id);
        return (
          <Token
            key={pawn.pawn_id}
            point={point}
            src={src}
            alt={pawn.pawn_id}
            size={
              (pawn.role === 'rat' ? JAIL_PAWN_SIZE : PAWN_SIZE) *
              // Criminals, Gamblers (Den) and Rats (Jail) grow with the light
              // board's bigger Hoods; Links on the Contact tracks do not.
              (pawn.role === 'link' ? 1 : BOARD_METRICS.hoodScale)
            }
            className={
              'board-token--pawn' +
              (fading ? ' board-token--pawn-leaving' : '') +
              (isFlashing ? ' board-token--pawn-brawl-flash' : '') +
              (isJailPulsing ? ' board-token--pawn-jail-pulse' : '') +
              (isSaleEvolutionTarget ? ' board-token--pawn-evolution' : '')
            }
          />
        );
      })}

      {view.hoods
        .filter((h) => h.revealed)
        .map((hood) => {
          const center = HOOD_POSITION[hood.hood_id];
          const petals = HOOD_PETAL_POSITION[hood.hood_id];
          if (!center || !petals) return null;
          const visibleCopCount = hood.cop_ids.filter((id) => !arrivingOfficerIds.has(id)).length;
          return (
            <div key={hood.hood_id}>
              {hood.dope_stack.length > 0 && (
                <DopePile
                  point={center}
                  dopeType={hood.dope_stack[0]}
                  count={hood.dope_stack.length}
                  scale={BOARD_METRICS.hoodScale}
                />
              )}
              {visibleCopCount > 0 && (
                <>
                  <Token
                    point={officerBadgePoint(center)}
                    src={OFFICER_ASSET.cop}
                    alt={`${visibleCopCount} cop(s)`}
                    size={OFFICER_BADGE_SIZE}
                  />
                  {visibleCopCount > 1 && (
                    <CountBadge point={officerCountBadgePoint(center)} count={visibleCopCount} />
                  )}
                </>
              )}
            </div>
          );
        })}

      {/* Hidden Hoods: a dark anthracite disc over the central circle until the
          Hood is revealed (the Dope appears there afterwards). */}
      {view.hoods
        .filter((h) => !h.revealed)
        .map((hood) => {
          const center = HOOD_POSITION[hood.hood_id];
          if (!center) return null;
          return (
            <div
              key={`hidden-${hood.hood_id}`}
              className="board-hidden-hood"
              aria-label={t('board.hiddenHood')}
              style={{ left: `${center.xPct}%`, top: `${center.yPct}%`, width: `${HIDDEN_HOOD_COVER_SIZE * BOARD_METRICS.hoodScale}%` }}
            />
          );
        })}

      {view.spots.map((spot) => {
        const point = SPOT_POSITION[spot.spot_id];
        if (!point) return null;
        const incomingCount = travellingDope
          .filter((t) => t.destination === 'spot' && t.destinationId === spot.spot_id)
          .reduce((sum, t) => sum + t.count, 0);
        const visibleCount = Math.max(0, spot.sold_dope_tokens.length - incomingCount);
        const visibleFedCount = spot.fed_ids.filter((id) => !arrivingOfficerIds.has(id)).length;
        return (
          <div key={spot.spot_id}>
            {visibleCount > 0 && (
              <DopePile
                point={point}
                dopeType={spot.accepted_dope_type}
                count={visibleCount}
              />
            )}
            {visibleFedCount > 0 && (
              <>
                <Token
                  point={officerBadgePoint(point)}
                  src={OFFICER_ASSET.fed}
                  alt={`${visibleFedCount} fed(s)`}
                  size={OFFICER_BADGE_SIZE}
                />
                {visibleFedCount > 1 && (
                  <CountBadge point={officerCountBadgePoint(point)} count={visibleFedCount} />
                )}
              </>
            )}
          </div>
        );
      })}

      {/* Gambler (Den) and Link (Contact track) pawns, and the Rat pawn
          in each Jail slot, all now come from the shared `pawnTokens`
          block above — only the confiscated Dope pile (not a pawn) is
          still rendered per slot here. .board-token--pawn's own
          z-index (App.css) keeps a Rat pawn sitting on top of its own
          slot's Dope pile regardless of DOM order between the two
          (designer's request, 2026-08-16). */}
      {view.jail_slots.map((slot) => {
        const point = JAIL_SLOT_POSITION[slot.index];
        if (!point || !slot.confiscated_dope_type) return null;
        if (travellingDope.some((t) => t.destination === 'jail'
          && t.destinationId === String(slot.index) && t.dopeType === slot.confiscated_dope_type)) return null;
        return (
          <Token
            key={slot.index}
            point={point}
            src={DOPE_ASSET[slot.confiscated_dope_type]}
            alt={dopeName(slot.confiscated_dope_type)}
            size={DOPE_PILE_SIZE}
          />
        );
      })}

      {travellingDope.filter((transfer) => !transfer.playerId).map((transfer) => (
        <div
          key={transfer.id}
          className="board-token board-dope-transfer"
          style={{
            left: `${transfer.to.xPct}%`,
            top: `${transfer.to.yPct}%`,
            width: `${DOPE_PILE_SIZE}%`,
            '--token-from-x': `${transfer.from.xPct}%`,
            '--token-from-y': `${transfer.from.yPct}%`,
            '--token-move-duration': `${DOPE_TRANSFER_DURATION_MS}ms`,
          } as CSSProperties}
        >
          <img src={DOPE_ASSET[transfer.dopeType]} alt={`${transfer.count}x ${dopeName(transfer.dopeType)}`} />
          {transfer.count > 1 && <span className="board-dope-transfer__count">{transfer.count}</span>}
        </div>
      ))}

      {travellingOfficers.map((entry) => {
        const point = officerBadgePoint(entry.destination);
        return (
          <img
            key={entry.id}
            className="board-token board-officer-entry"
            src={OFFICER_ASSET[entry.officerType]}
            alt={entry.officerType === 'cop' ? t('board.copFromJail') : t('board.fedFromJail')}
            style={{
              left: `${point.xPct}%`, top: `${point.yPct}%`,
              width: `${OFFICER_BADGE_SIZE}%`,
              '--token-from-x': `${JAIL_CENTER.xPct}%`,
              '--token-from-y': `${JAIL_CENTER.yPct}%`,
              '--token-move-duration': `${OFFICER_ENTRY_DURATION_MS}ms`,
            } as CSSProperties}
          />
        );
      })}

      {view.poker_launched_card_id != null && GAMBLE_SLOT_POSITION[0] && (
        <Token
          key={view.poker_launched_card_id}
          point={GAMBLE_SLOT_POSITION[0]}
          src={cardAssetUrl(view.poker_launched_card_id)}
          alt={view.poker_launched_card_id}
          size={8.5}
          className={highlights?.pokerCard ? 'board-token--flash-once' : ''}
        />
      )}

      {view.job_board
        .filter((cell) => cell.player_id)
        .map((cell) => {
          const point = JOB_BOARD_CELL_POSITION[cell.job_id]?.[cell.column_index];
          if (!point) return null;
          return (
            <img
              key={`${cell.job_id}-${cell.column_index}`}
              src={
                cell.stained
                  ? repStainedAssetForPlayer(cell.player_id as string)
                  : repAssetForPlayer(cell.player_id as string)
              }
              alt={`${cell.player_id}: ${cell.job_id}`}
              className="board-token"
              style={{ left: `${point.xPct}%`, top: `${point.yPct}%`, width: '1.9%' }}
            />
          );
        })}

      {Object.entries(view.current_price_by_dope_type).map(([dopeType, price]) => (
        <PriceToken
          key={dopeType}
          dopeType={dopeType}
          price={price}
          from={highlights?.priceFrom[dopeType]}
          highlights={highlights}
        />
      ))}

      {TURN_TRACK_POSITION[view.turn_index] && (
        <Token
          point={TURN_TRACK_POSITION[view.turn_index]}
          src={TURN_TOKEN_ASSET}
          alt={t('board.turnN', { n: view.turn_index })}
          size={3.3}
        />
      )}

      {/* Bank-supply counter, near the printed Dope icon at each price
          track's own fixed end (designer's requests, 2026-08-23, in
          order: "vicino ai prezzi"; then "indipendente dal movimento del
          segnalino, tutto a sinistra vicino al bordo bianco della
          merce"; then corrected again — "vanno spostati a destra vicino
          al bordo del tabellone, mantieni l'altezza attuale"). Anchored
          to the track's *highest* price cell — where the board's own
          printed icon sits, confirmed against BOARD_v14_b.png (e.g.
          rana's {0,1,3,5}, icon at 5) — not the live current price, so
          this never moves as prices change and keeps the same height
          (`anchor.yPct`, untouched) the "a sinistra" version already
          had; only the X shifts, now right toward the board's own edge
          instead of left. How many units of that Dope type are still
          unplaced in the shared bank (`rules/economy.py::
          _restock_hood`'s own `min(3, banca rimasta)`), not per-Hood/
          per-player state. */}
      {Object.keys(PRICE_TOKEN_POSITION).map((dopeType) => {
        const track = PRICE_TOKEN_POSITION[dopeType];
        const maxPriceKey = Math.max(...Object.keys(track).map(Number));
        const anchor = track[maxPriceKey];
        if (!anchor) return null;
        const remaining = view.supply_remaining_by_dope_type[dopeType] ?? 0;
        // One shared x for the four counters (each dial's own anchor x differs by
        // a couple of percent) so they line up as a vertical column; y stays on
        // each Dope's own row.
        const supplyX = Math.min(SUPPLY_COUNT_MAX_X, supplyColumnX());
        return (
          <span
            key={dopeType}
            className="board-token board-supply-count"
            style={{
              left: `${supplyX}%`,
              top: `${anchor.yPct}%`,
            }}
            title={t('board.inBank', { dope: dopeName(dopeType), n: remaining })}
          >
            {remaining}
          </span>
        );
      })}

      {view.players.map((player) => {
        const cellCenter = moneyTrackPosition(player.money);
        const lap = moneyTrackLap(player.money);
        const color = playerColorForId(player.player_id);
        const point = moneyDotPoint(cellCenter, color);
        return (
          <img
            key={player.player_id}
            src={moneyMarkerAssetForPlayer(player.player_id, lap >= 1)}
            alt={`${player.player_id}: $${player.money}`}
            className="board-token board-token--money-dot"
            style={{
              left: `${point.xPct}%`,
              top: `${point.yPct}%`,
              width: `${MONEY_DOT_SIZE}%`,
            }}
          />
        );
      })}

      {decision && selected && onToggle && decision.decision_type === 'move_criminal' && (
        <MoveCriminalHighlights
          decision={decision}
          selected={selected}
          onToggle={onToggle}
          petalSlotByPawnId={petalSlotByPawnId}
          pawnById={pawnById}
          denGamblerPawnIds={view.den_gambler_pawn_ids}
        />
      )}
      {decision && selected && onToggle && decision.decision_type === 'buy_dope' && (
        <BuyDopeHighlights
          decision={decision}
          selected={selected}
          onToggle={onToggle}
          petalSlotByPawnId={petalSlotByPawnId}
          pawnById={pawnById}
          denGamblerPawnIds={view.den_gambler_pawn_ids}
          money={view.players.find((p) => p.player_id === view.viewing_player_id)?.money ?? 0}
        />
      )}
      {decision && selected && onToggle && decision.decision_type === 'sell_dope' && (
        <SellDopeHighlights
          decision={decision}
          selected={selected}
          onToggle={onToggle}
          petalSlotByPawnId={petalSlotByPawnId}
          pawnById={pawnById}
          denGamblerPawnIds={view.den_gambler_pawn_ids}
        />
      )}
      {decision && onSubmit && stagedManeuverAction && decision.decision_type === 'maneuver_action' && (
        <ManeuverActionHighlights
          decision={decision}
          stagedAction={stagedManeuverAction}
          onSubmit={onSubmit}
          petalSlotByPawnId={petalSlotByPawnId}
          pawnById={pawnById}
          denGamblerPawnIds={view.den_gambler_pawn_ids}
        />
      )}
      {decision && onSubmit && decision.decision_type === 'spend_link_for_extra_action' && (
        <SpendLinkHighlights decision={decision} onSubmit={onSubmit} />
      )}
      {decision && onSubmit && decision.decision_type === 'choose_brawl_link_evolution' && (
        <BrawlLinkEvolutionHighlights
          decision={decision}
          onSubmit={onSubmit}
          petalSlotByPawnId={petalSlotByPawnId}
          pawnById={pawnById}
          denGamblerPawnIds={view.den_gambler_pawn_ids}
        />
      )}
      {decision && onSubmit && decision.decision_type === 'choose_brawl_relocation_destination' && (
        <BrawlRelocationHighlights decision={decision} onSubmit={onSubmit} />
      )}
      {decision && onSubmit && decision.decision_type === 'choose_job_reward' && (
        <JobRewardHighlights decision={decision} onSubmit={onSubmit} />
      )}
      {decision && onSubmit && decision.decision_type === 'move_followup' && (
        <MoveFollowupHighlights
          decision={decision}
          onSubmit={onSubmit}
          petalSlotByPawnId={petalSlotByPawnId}
          pawnById={pawnById}
          denGamblerPawnIds={view.den_gambler_pawn_ids}
          officerLocation={officerLocation}
        />
      )}
      {decision && selected && onToggle && decision.decision_type === 'play_marketing_card' && (
        <MarketingControls decision={decision} selected={selected} onToggle={onToggle} />
      )}
      {decision && selected && onToggle && corruptDestinationStaged && (
        <CorruptDestinationHighlights
          options={corruptDestinationOptions}
          selected={selected}
          onToggle={onToggle}
        />
      )}
      {decision &&
        selected &&
        onToggle &&
        !corruptDestinationStaged &&
        !DEDICATED_HIGHLIGHT_DECISION_TYPES.has(decision.decision_type) && (
          <BoardHighlights
            decision={decision}
            selected={selected}
            onToggle={onToggle}
            officerLocation={officerLocation}
            marketingTargetPoint={(dopeType, delta) =>
              marketingTargetPoint(dopeType, delta, view.current_price_by_dope_type)
            }
          />
        )}
      {overlay}
    </div>
  );
}
