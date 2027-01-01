// Single source of truth mapping the game's own IDs (card_id, DopeType,
// PlayerId) to the actual asset filenames on disk — component code should
// import from here, never reference a raw filename directly, so a future
// re-export/rename only touches this file.

import { getLang, t, tDyn } from '../i18n';
import board from './board/BOARD_v16_GODOPE_4.webp';
import boardSimple from './board/BOARD_v16_GODOPE_4_LIGHT_verde.webp';
import boardEasyPrice from './board/BOARD_v17_D.webp';
import officerArrest from './officers/arresta.png';
import officerConfiscate from './officers/requisisci.png';
import officerMove from './officers/sposta.png';
import grit1 from './grit/g1.png';
import grit2 from './grit/g2.png';
import grit3 from './grit/g3.png';

import cop from './officers/cop.png';
import fed from './officers/fed.png';

import chipCamaleonte from './dope/CHIP_RET.png';
import chipGufo from './dope/CHIP_GUF.png';
import chipPolpo from './dope/CHIP_POL.png';
import chipRana from './dope/CHIP_RAN.png';
import iconCamaleonte from './dope/cama_white.png';
import iconGufo from './dope/gufo_white.png';
import iconPolpo from './dope/polpo_white.png';
import iconRana from './dope/rana_white.png';

import pawnRed from './pawns/red.png';
import pawnBlu from './pawns/blu.png';
import pawnGreen from './pawns/green.png';
import pawnYellow from './pawns/yellow.png';

import repBlu from './tokens/REP_BLU.png';
import repGialla from './tokens/REP_GIALLA.png';
import repRossa from './tokens/REP_ROSSA.png';
import repVerde from './tokens/REP_VERDE.png';
import repBluMacchiata from './tokens/REP_BLU_MACCHIATA.png';
import repGiallaMacchiata from './tokens/REP_GIALLA_MACCHIATA.png';
import repRossaMacchiata from './tokens/REP_ROSSA_MACCHIATA.png';
import repVerdeMacchiata from './tokens/REP_VERDE_MACCHIATA.png';

import chipBlu from './poker_chips/2$ blu.png';
import chipGiallo from './poker_chips/2$ giallo.png';
import chipRosso from './poker_chips/2$ rosso.png';
import chipVerde from './poker_chips/2$ verde.png';

import priceCamaleonte from './price/price_CAMA.png';
import priceGufo from './price/price_GUFO.png';
import pricePolpo from './price/price_POLPO.png';
import priceRana from './price/price_RANA.png';

import cashR from './cash/R.png';
import cashB from './cash/B.png';
import cashG from './cash/G.png';
import cashY from './cash/Y.png';
import cashR30 from './cash/R30.png';
import cashB30 from './cash/B30.png';
import cashG30 from './cash/G30.png';
import cashY30 from './cash/Y30.png';

import turnToken from './turn/turn_token.png';

export const BOARD_BACKGROUND = board;
// "Facile" mode plays on its own board art (ruleset "simple").
// "Easy Price" (third mode) plays on the board with four-level price dials.
export function boardBackgroundFor(ruleset: 'standard' | 'simple' | 'easy_price' | undefined): string {
  if (ruleset === 'easy_price') return boardEasyPrice;
  return ruleset === 'simple' ? boardSimple : board;
}

// The three orders a maneuvered Cop/Fed can be given. Each file is a black rounded
// tile with a white symbol on a white margin (no transparency), so `crop` says
// where the tile sits (percent of the image, measured on the files) and the icon
// is cut to exactly that tile — see components/OfficerActionIcon.tsx.
export type OfficerActionKind = 'move' | 'arrest' | 'confiscate';
export const OFFICER_ACTION_ICON: Record<
  OfficerActionKind,
  { src: string; crop: { left: number; right: number; top: number; bottom: number } }
> = {
  move: { src: officerMove, crop: { left: 5.5, right: 94.4, top: 6.9, bottom: 93.3 } },
  arrest: { src: officerArrest, crop: { left: 7.4, right: 92.4, top: 7.8, bottom: 92.5 } },
  confiscate: { src: officerConfiscate, crop: { left: 4.8, right: 95.1, top: 4.8, bottom: 95.1 } },
};

// One icon per Grit value (1-3), shown instead of the plain number on the Grit
// choice and on the player boards.
export const GRIT_ICON: Record<number, string> = { 1: grit1, 2: grit2, 3: grit3 };

export const TURN_TOKEN_ASSET = turnToken;

export const OFFICER_ASSET: Record<'cop' | 'fed', string> = {
  cop,
  fed,
};

// Matches DopeType values in data/dope_types.json exactly.
export const DOPE_ASSET: Record<string, string> = {
  camaleonte: chipCamaleonte,
  gufo: chipGufo,
  polpo: chipPolpo,
  rana: chipRana,
};

// The Dope icons of the player boards (game designer, 2026-12-31): white silhouettes on a transparent
// background, in place of the round chips above, which every other place (board, Jail, log, decision
// panel, tutorial) keeps using.
export const DOPE_BOARD_ICON: Record<string, string> = {
  camaleonte: iconCamaleonte,
  gufo: iconGufo,
  polpo: iconPolpo,
  rana: iconRana,
};

// The market-price track's own physical token, one per Dope type — moved
// along PRICE_TOKEN_POSITION (board-layout.ts) instead of a price table.
export const PRICE_TOKEN_ASSET: Record<string, string> = {
  camaleonte: priceCamaleonte,
  gufo: priceGufo,
  polpo: pricePolpo,
  rana: priceRana,
};

// player_0..3 -> color, per the game designer's confirmed mapping
// (2026-08-02): 0=red, 1=blu, 2=green, 3=yellow. No "color" concept exists
// in the engine itself — this is a frontend-only display convention.
const PLAYER_COLOR_BY_SEAT = ['red', 'blu', 'green', 'yellow'] as const;
export type PlayerColor = (typeof PLAYER_COLOR_BY_SEAT)[number];

const PAWN_ASSET_BY_COLOR: Record<(typeof PLAYER_COLOR_BY_SEAT)[number], string> = {
  red: pawnRed,
  blu: pawnBlu,
  green: pawnGreen,
  yellow: pawnYellow,
};

const REP_ASSET_BY_COLOR: Record<(typeof PLAYER_COLOR_BY_SEAT)[number], string> = {
  red: repRossa,
  blu: repBlu,
  green: repVerde,
  yellow: repGialla,
};

const REP_STAINED_ASSET_BY_COLOR: Record<(typeof PLAYER_COLOR_BY_SEAT)[number], string> = {
  red: repRossaMacchiata,
  blu: repBluMacchiata,
  green: repVerdeMacchiata,
  yellow: repGiallaMacchiata,
};

const POKER_CHIP_ASSET_BY_COLOR: Record<(typeof PLAYER_COLOR_BY_SEAT)[number], string> = {
  red: chipRosso,
  blu: chipBlu,
  green: chipVerde,
  yellow: chipGiallo,
};

function seatFromPlayerId(playerId: string): number {
  const match = playerId.match(/(\d+)$/);
  return match ? Number(match[1]) : 0;
}

// Exposed so the board can order/size the money-track markers by seat
// without re-deriving the seat index itself.
export function seatIndexForPlayer(playerId: string): number {
  return seatFromPlayerId(playerId);
}

export function pawnAssetForPlayer(playerId: string): string {
  const color = PLAYER_COLOR_BY_SEAT[seatFromPlayerId(playerId)];
  return PAWN_ASSET_BY_COLOR[color];
}

// Same pawn art as pawnAssetForPlayer, keyed directly by color instead of
// player id — the Brawl recap's colour-swap flash (BoardView.tsx) shows a
// participant's pawn cycling through *other* participants' colours, not
// just its own owner's.
export function pawnAssetForColor(color: PlayerColor): string {
  return PAWN_ASSET_BY_COLOR[color];
}

export function repAssetForPlayer(playerId: string): string {
  const color = PLAYER_COLOR_BY_SEAT[seatFromPlayerId(playerId)];
  return REP_ASSET_BY_COLOR[color];
}

// Dedicated stained-REP art (game designer, 2026-09-26: "ho aggiunto 4
// copie di token REP da usare per le rep macchiate, invece di scurire
// quelle di prima") — replaces the earlier CSS-filter darken/desaturate
// approach (App.css's .rep-token--stained, now removed) that stood in
// for a real asset until one existed.
export function repStainedAssetForPlayer(playerId: string): string {
  const color = PLAYER_COLOR_BY_SEAT[seatFromPlayerId(playerId)];
  return REP_STAINED_ASSET_BY_COLOR[color];
}

export function pokerChipAssetForPlayer(playerId: string): string {
  const color = PLAYER_COLOR_BY_SEAT[seatFromPlayerId(playerId)];
  return POKER_CHIP_ASSET_BY_COLOR[color];
}

// Same red/blu/green/yellow convention as the pawn/REP/chip assets above,
// exposed as a plain string so the sidebar player cards can tint
// themselves (designer's request, 2026-08-16 — "un po' più colorati")
// without duplicating the seat->color mapping.
export function playerColorForId(playerId: string): (typeof PLAYER_COLOR_BY_SEAT)[number] {
  return PLAYER_COLOR_BY_SEAT[seatFromPlayerId(playerId)];
}

// The user-facing color name in the interface language (designer's request, 2026-08-16 —
// bot-turn narration: "Turno giocatore Rosso"), same seat->color mapping as playerColorForId above.
export function playerColorLabelForId(playerId: string): string {
  return t(`color.${playerColorForId(playerId)}`);
}

// Themed team names replacing the backend's generic "Player 1"/"Player 2"
// display_name (designer's request, 2026-08-23) — frontend-only, same
// seat->color mapping as playerColorForId above; the backend's own
// display_name field is left untouched (not a rule/domain concern).
// Only bots are called by them since 2026-10-25: a human is called by their
// nickname, see `player-names.ts::playerNameForId` — use that to name a
// player on screen, not this.
const PLAYER_TEAM_NAME_BY_COLOR: Record<(typeof PLAYER_COLOR_BY_SEAT)[number], string> = {
  red: 'Red Rascals',
  blu: 'Blue Bandits',
  green: 'Green Goons',
  yellow: 'Yellow Yobs',
};

export function playerTeamNameForId(playerId: string): string {
  return PLAYER_TEAM_NAME_BY_COLOR[playerColorForId(playerId)];
}

// The 5 Poker symbol colors (RULES_CANONICAL.md §A9: "rosa scuro,
// arancione, verde, grigio, azzurro") — no standalone symbol art exists
// (the 5-petal flower icon only ever appears printed on a customer
// card), so both §A10 Preti-1's "choose 2 of the 4 revealed symbols"
// step (DecisionPanel.tsx) and the Poker result modal (OutcomeModal.tsx)
// render each as a plain colored dot instead. Shared here rather than
// duplicated in both components.
export const POKER_SYMBOL_COLOR: Record<string, string> = {
  rosa: '#d6336c',
  arancione: '#e8590c',
  verde: '#2f9e44',
  grigio: '#868e96',
  azzurro: '#1c7ed6',
};

export function pokerSymbolLabel(symbol: string): string | undefined {
  return tDyn(`poker.color.${symbol}`);
}

// rules/poker.py::_hand_score's own shape strings (LastPokerMatchOutcome
// .top_hand_shape) — for the result modal's "vince con un Full" line.
export function pokerHandShapeLabel(shape: string): string | undefined {
  return tDyn(`poker.shape.${shape}`);
}

// data/game_config.json's own "poker_rank_order" (index 0 = best) — this
// game's own house rule, the opposite of real-world poker: "5 Diversi" (no
// repeated colour at all) beats every other shape, "Coppia" is the worst.
// Display-only sort order for the result modal (2026-09-24: "mettendo in
// ordine di punteggio") — the winner/tied/loser split itself always comes
// from the backend's own winner_id/tied_ids/loser_ids, never decided here.
export const POKER_HAND_SHAPE_RANK: Record<string, number> = {
  five_different: 0,
  poker: 1,
  full: 2,
  tris: 3,
  two_pair: 4,
  pair: 5,
};

// What a Raid criterion counts, shared by OutcomeModal.tsx (Raid recap) and log-narration.ts (action log).
export function raidCriterionLabel(criterion: string): string | undefined {
  return tDyn(`raid.criterion.${criterion}`);
}

// OutcomeModal.tsx's Raid recap title (designer's request, 2026-09-05:
// "È arrivata la retata *" with a themed suffix per criterion, in place
// of the bare criterion name).
export function raidTitleSuffix(criterion: string): string | undefined {
  return tDyn(`raid.suffix.${criterion}`);
}

// OutcomeModal.tsx's per-team score line (same request): a compact unit
// word next to each team's own count — "3 poker", "2 cops" — instead of
// the long label above.
export function raidScoreUnit(criterion: string): string | undefined {
  return tDyn(`raid.unit.${criterion}`);
}

const CASH_ASSET_BY_COLOR: Record<(typeof PLAYER_COLOR_BY_SEAT)[number], string> = {
  red: cashR,
  blu: cashB,
  green: cashG,
  yellow: cashY,
};

// The board's money track only prints $0-30; once a player passes $30
// their marker restarts at 0 and switches to this "+30" variant (designer's
// request, 2026-08-16) so the real amount is track-position + 30.
const CASH_ASSET_LAP_BY_COLOR: Record<(typeof PLAYER_COLOR_BY_SEAT)[number], string> = {
  red: cashR30,
  blu: cashB30,
  green: cashG30,
  yellow: cashY30,
};

export function moneyMarkerAssetForPlayer(playerId: string, hasLooped: boolean): string {
  const color = PLAYER_COLOR_BY_SEAT[seatFromPlayerId(playerId)];
  return hasLooped ? CASH_ASSET_LAP_BY_COLOR[color] : CASH_ASSET_BY_COLOR[color];
}

// The game's card art: 800 px WebP made by tools/optimize_card_images.py from the
// designer's full-size exports (which stay out of Git).
const CARD_MODULES = import.meta.glob('./cards/web/*.webp', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

// The same 100 cards with the English text on them (game designer, 2026-11-03): same file names, in cards/web/en.
const CARD_MODULES_EN = import.meta.glob('./cards/web/en/*.webp', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

export function cardAssetUrl(cardId: string): string {
  // card_001 .. card_100 -> 01.webp .. 100.webp
  const num = cardId.replace('card_', '').replace(/^0+/, '') || '0';
  const padded = num.padStart(2, '0');
  const english = getLang() === 'en';
  const find = (modules: Record<string, string>) => {
    const key = Object.keys(modules).find((path) => path.endsWith(`/${padded}.webp`));
    return key ? modules[key] : '';
  };
  return (english && find(CARD_MODULES_EN)) || find(CARD_MODULES);
}

// data/skills.json's skill_id is exactly `skill_{contact_id}_{tier}` — the
// art files use the same contact prefix (art/stu/man/pre/pol) + tier, so
// the mapping is a straight lookup, no ordering assumptions needed.
const SKILL_MODULES = import.meta.glob('./skill/*.png', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

// English skill art (2026-11-03): skill/en/art1_eng.png, the Italian name plus `_eng`.
const SKILL_MODULES_EN = import.meta.glob('./skill/en/*.png', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

const SKILL_FILE_PREFIX_BY_CONTACT: Record<string, string> = {
  artisti: 'art',
  studenti: 'stu',
  manager: 'man',
  preti: 'pre',
  politici: 'pol',
};

export function skillAssetUrl(skillId: string): string {
  // skill_artisti_1 -> ["artisti", "1"]
  const match = skillId.match(/^skill_([a-z]+)_(\d+)$/);
  if (!match) return '';
  const [, contactId, tier] = match;
  const prefix = SKILL_FILE_PREFIX_BY_CONTACT[contactId];
  if (getLang() === 'en') {
    const english = Object.keys(SKILL_MODULES_EN).find((path) => path.endsWith(`/${prefix}${tier}_eng.png`));
    if (english) return SKILL_MODULES_EN[english];
  }
  const key = Object.keys(SKILL_MODULES).find((path) => path.endsWith(`/${prefix}${tier}.png`));
  return key ? SKILL_MODULES[key] : '';
}

// The 6 action-type icons for DecisionPanel.tsx's "Che azione fai?" quick
// buttons (designer's request, 2026-09-07) — filenames match
// ACTION_TYPE_LABEL's own Italian labels exactly, one per action_type.
const ACTION_MODULES = import.meta.glob('./actions/*.png', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

const ACTION_FILE_BY_TYPE: Record<string, string> = {
  place_criminal: 'place',
  move_criminal: 'move',
  // place/move/buy/sell: the newer white icons; the old PIAZZA/SPOSTA/ACQUISTA/
  // VENDI files stay on disk. On a light button they are drawn dark (see
  // `data-action` in App.css).
  buy_dope: 'buy+',
  sell_dope: 'sell-',
  maneuver_officer: 'CORROMPI_w',
  corrupt_officer: 'COMPRA_w',
};

export function actionTypeAssetUrl(actionType: string): string {
  const fileName = ACTION_FILE_BY_TYPE[actionType];
  if (!fileName) return '';
  const key = Object.keys(ACTION_MODULES).find((path) => path.endsWith(`/${fileName}.png`));
  return key ? ACTION_MODULES[key] : '';
}

// 3 criminal portraits per player color (designer's request, 2026-09-17:
// the bot-turn banner shows one, chosen at random, next to the acting
// bot's color — TurnPlayback.tsx only ever narrates bot segments, so
// that one caller never needs Red/seat 0, always the human). Red's own
// R_1/2/3.png were added later (2026-09-26) for FinishedScreen's winner
// announcement, which *can* be the human.
const CRIMINAL_MODULES = import.meta.glob('./criminals/*.png', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

const CRIMINAL_FILE_PREFIX_BY_COLOR: Partial<Record<(typeof PLAYER_COLOR_BY_SEAT)[number], string>> = {
  red: 'R',
  blu: 'B',
  green: 'G',
  yellow: 'Y',
};

export function criminalAssetsForPlayer(playerId: string): string[] {
  const color = playerColorForId(playerId);
  const prefix = CRIMINAL_FILE_PREFIX_BY_COLOR[color];
  if (!prefix) return [];
  return Object.keys(CRIMINAL_MODULES)
    .filter((path) => path.match(new RegExp(`/${prefix}_\\d+\\.png$`)))
    .sort()
    .map((path) => CRIMINAL_MODULES[path]);
}

// One icon per Contact (data/contacts.json's contact_id — a Hood's own
// identity for narration purposes, same as textForGroup's `hoodContact`/
// `spotContact` lookups in log-narration.ts) for the bot-turn banner's
// "sposta in un quartiere X" icons (designer's request, 2026-09-17).
const HOOD_CONTACT_MODULES = import.meta.glob('./icone_quartieri/*.png', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

export function hoodContactAssetUrl(contactId: string): string {
  const key = Object.keys(HOOD_CONTACT_MODULES).find((path) => path.endsWith(`/${contactId}.png`));
  return key ? HOOD_CONTACT_MODULES[key] : '';
}

// data/raids.json's 7 raid cards, in file order, matched to their
// escape_criterion by content (verified against each image, 2026-08-02;
// re-verified 2026-08-16 against the designer's wide-banner replacement
// set, same Job-icon naming convention — links/rats/dope/poker/cops/
// cash/crimes): raid_01 most_links_with_contacts, raid_02
// least_criminals_in_jail, raid_03 least_dope_value, raid_04
// most_poker_wins, raid_05 most_cops_bought, raid_06 least_money, raid_07
// least_criminals_in_hoods.
import raidLinks from './raid/links.webp';
import raidRats from './raid/rats.webp';
import raidDope from './raid/dope.webp';
import raidPoker from './raid/poker.webp';
import raidCops from './raid/cops.webp';
import raidCash from './raid/cash.webp';
import raidCrimes from './raid/crimes.webp';

import raidLinksEn from './raid/en/links.webp';
import raidRatsEn from './raid/en/rats.webp';
import raidDopeEn from './raid/en/dope.webp';
import raidPokerEn from './raid/en/poker.webp';
import raidCopsEn from './raid/en/cops.webp';
import raidCashEn from './raid/en/cash.webp';
import raidCrimesEn from './raid/en/crimes.webp';

const RAID_ASSET: Record<string, string> = {
  raid_01: raidLinks,
  raid_02: raidRats,
  raid_03: raidDope,
  raid_04: raidPoker,
  raid_05: raidCops,
  raid_06: raidCash,
  raid_07: raidCrimes,
};

// The same banners with the English text (2026-11-03), in raid/en.
const RAID_ASSET_EN: Record<string, string> = {
  raid_01: raidLinksEn,
  raid_02: raidRatsEn,
  raid_03: raidDopeEn,
  raid_04: raidPokerEn,
  raid_05: raidCopsEn,
  raid_06: raidCashEn,
  raid_07: raidCrimesEn,
};

/** The Retata banner of a raid card, in the interface language. */
export function raidBannerUrl(raidCardId: string): string | undefined {
  return (getLang() === 'en' ? RAID_ASSET_EN : RAID_ASSET)[raidCardId];
}

// data/jobs.json's job_01..job_09 in tier/definition order; the uploaded
// files are numbered 01,03,05..17 (the designer's own sheet numbering, not
// job_id) but sort into the same 9-item sequence — verified 01->job_01
// ("1 BRAWL") and 03->job_02 ("1 COPS") against jobs.json, 2026-08-02.
const JOB_MODULES = import.meta.glob(['./job/*.png', '!./job/*_light.png'], {
  eager: true,
  import: 'default',
}) as Record<string, string>;
// The simplified ("Facile") mode's own cards (NN_light.png replaces NN.png);
// a Job with no light file (e.g. 1 COPS) keeps its standard card.
const JOB_LIGHT_MODULES = import.meta.glob('./job/*_light.png', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

const JOB_IDS_IN_FILE_ORDER = Array.from({ length: 9 }, (_, i) => `job_0${i + 1}`);

export const JOB_ASSET: Record<string, string> = Object.fromEntries(
  Object.keys(JOB_MODULES)
    .sort()
    .map((path, i) => [JOB_IDS_IN_FILE_ORDER[i], JOB_MODULES[path]]),
);

export const JOB_ASSET_SIMPLE: Record<string, string> = Object.fromEntries(
  Object.keys(JOB_MODULES)
    .sort()
    .map((path, i) => [
      JOB_IDS_IN_FILE_ORDER[i],
      JOB_LIGHT_MODULES[path.replace('.png', '_light.png')] ?? JOB_MODULES[path],
    ]),
);

export function jobAssetFor(ruleset: 'standard' | 'simple' | 'easy_price' | undefined): Record<string, string> {
  return ruleset === 'simple' ? JOB_ASSET_SIMPLE : JOB_ASSET;
}

// The same cards without the Contact colours — only the white frame and lettering, on a transparent
// background — for the player boards, so the board's own colour shows through (designer's request,
// 2027-01-01). Generated from job/NN.png by tools/make_job_board_cards.py into job/board/ (a
// subfolder, so the JOB_MODULES glob above never picks them up); a card with no board file keeps
// its full version.
const JOB_BOARD_MODULES = import.meta.glob('./job/board/*.png', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

export const JOB_BOARD_ASSET: Record<string, string> = Object.fromEntries(
  Object.keys(JOB_MODULES)
    .sort()
    .map((path, i) => [
      JOB_IDS_IN_FILE_ORDER[i],
      JOB_BOARD_MODULES[path.replace('./job/', './job/board/')] ?? JOB_MODULES[path],
    ]),
);

// One short (<=2s) sound effect per Dope type, played whenever it's
// bought or sold (designer's request, 2026-08-16) — file names must
// match DopeType values exactly: rana.mp3, camaleonte.mp3, polpo.mp3,
// gufo.mp3, dropped into this folder. import.meta.glob (like
// CARD_MODULES/SKILL_MODULES above), not a static import, specifically
// so the app keeps building/working before all 4 files exist — a
// missing one just means no sound yet for that type, not a build error.
const AUDIO_MODULES = import.meta.glob('./audio/*.mp3', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

export function dopeSoundUrl(dopeType: string): string | null {
  const key = Object.keys(AUDIO_MODULES).find((path) => path.endsWith(`/${dopeType}.mp3`));
  return key ? AUDIO_MODULES[key] : null;
}

const EVENT_SOUND_MODULES = import.meta.glob('./sounds/**/*.mp3', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

export type EventSoundCategory = 'turn' | 'recruit' | 'police' | 'job';

export const SOUND_EFFECTS: Record<string, string> = {};

export const EVENT_SOUNDS: Record<EventSoundCategory, string[]> = {
  turn: [], recruit: [], police: [], job: [],
};
for (const path of Object.keys(EVENT_SOUND_MODULES).sort()) {
  const folder = path.split('/').at(-2);
  const category = folder === 'turn_start' ? 'turn' : folder;
  if (category === 'turn' || category === 'recruit' || category === 'police' || category === 'job') {
    EVENT_SOUNDS[category].push(EVENT_SOUND_MODULES[path]);
  } else if (folder === 'sounds') {
    const name = path.split('/').at(-1)!.replace(/\.mp3$/, '');
    SOUND_EFFECTS[name] = EVENT_SOUND_MODULES[path];
  }
}

// Background music (designer's request, 2026-09-27: "ho messo 4 mp3 in
// asset, si possono mettere come sottofondo del gioco?") — any number of
// tracks dropped into this folder, cycled by useBackgroundMusic.ts.
const MUSIC_MODULES = import.meta.glob('./music_dope/*.mp3', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

export const MUSIC_TRACKS: string[] = Object.keys(MUSIC_MODULES)
  .sort()
  .map((path) => MUSIC_MODULES[path]);

// The redesigned SetupScreen's own full-bleed background (designer's
// request, 2026-08-18) — whatever single image file gets dropped into
// this folder, any name/extension. Same "glob, not static import" reason
// as AUDIO_MODULES: the app keeps building before the file exists, it
// just renders without a background image until then.
const START_MODULES = import.meta.glob('./start/*.{png,jpg,jpeg,webp}', {
  eager: true,
  import: 'default',
}) as Record<string, string>;

export function startBackgroundUrl(): string | null {
  const key = Object.keys(START_MODULES)[0];
  return key ? START_MODULES[key] : null;
}
