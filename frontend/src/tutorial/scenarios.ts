import { CONTACT_HEADER_RECT, CONTACT_LINK_SLOT_POSITION, DEN_POSITION, HOOD_POSITION, HOOD_PETAL_POSITION, JAIL_CENTER, JOB_BOARD_CELL_POSITION, SPOT_POSITION, TURN_TRACK_POSITION, moneyTrackPosition, officerBadgePoint, type Point } from '../board-layout';

export interface TutorialMarker extends Point { label: string; area?: 'board' | 'sidebar' | 'toolbar'; target?: string;
  /** Caption side; by default it flips to the left on the right third of the area. */
  labelSide?: 'left' | 'right'; }
/** A temporary info card laid over the board; keep rows short, the type stays large. */
export interface TutorialSheet {
  title: string;
  /** `action` = an action_type whose icon (drawn white) leads the label. */
  items?: { label: string; text: string; action?: string }[];
  /** A grid instead of a list; an empty first column header is the row-label column. */
  table?: { columns?: string[]; rows: string[][] };
  /** Rows set apart below the main list (a different kind of information). */
  footer?: { label: string; text: string }[];
}
export interface TutorialScenario {
  /** Unique per card. The whole tutorial is ONE running game: a card only
   *  changes the board when it names a `stage`, and that stage is patched
   *  on top of the game as the previous cards left it. */
  id: string;
  stage?: string;
  title: string;
  instruction: string;
  outcome: string;
  /** The action (an `action_type`) the lesson teaches: its symbol leads the lesson text. */
  action?: string;
  observeOnly?: boolean;
  followUps?: string[];
  advanceBots?: boolean;
  markers?: TutorialMarker[];
  /** Shown instead of `markers` once the lesson's move is done (its outcome text). */
  outcomeMarkers?: TutorialMarker[];
  sheet?: TutorialSheet;
  decisionInstructions?: Record<string, string>;
}
const arrow = (point: Point, label: string): TutorialMarker => ({ ...point, label });
const covo: TutorialMarker = { area: 'sidebar', xPct: 55, yPct: 49, label: 'Il tuo Covo', target: '[data-player-id="player_0"] .player-card__inventory' };
const retata: TutorialMarker = { area: 'sidebar', xPct: 45, yPct: 15, label: 'Retata', target: '.raid-banner__intro' };
// Link markers sit a little above the Link slot so the box doesn't cover the pawn.
const LINK_MARKER_RISE = 4;
const linkMarker = (point: Point, label: string): TutorialMarker =>
  arrow({ xPct: point.xPct, yPct: point.yPct - LINK_MARKER_RISE }, label);
const mano: TutorialMarker = { area: 'toolbar', xPct: 25, yPct: 50, label: 'Mano', target: '.top-strip__primary-buttons .hand-drawer__toggle' };
// The Poker's shared Gamble slot (top-left): its 3 common symbols stay on show until the match ends.
const banco: TutorialMarker = { xPct: 12.7, yPct: 14, label: 'Banco' };
const prezzi: TutorialMarker = { xPct: 94, yPct: 54, label: 'Prezzi' };
// The Hood the lessons play in, and the other Hood of the same Contact: in Easy Price (the mode the
// tutorial is played in) hood_q2 starts revealed with Dope and hood_q1 starts covered. Keep in step
// with `_HOME_HOOD_BY_RULESET` in backend/src/dope_engine/application/tutorial.py.
const HOME_HOOD = 'hood_q2';
const HIDDEN_HOOD = 'hood_q1';

// Positions come from the board layout, which is switched in place when the tutorial opens: the
// markers are built on first use, never when this module loads (they would hold the old board's).
function buildScenarios(): TutorialScenario[] {
  const artisti = arrow(CONTACT_HEADER_RECT.artisti, 'Cliente');
  const gancio = linkMarker(CONTACT_LINK_SLOT_POSITION.artisti[0], 'Gancio');
  const quartiere = arrow(HOOD_POSITION[HOME_HOOD], 'Merci');
  // Cops and Feds are small badges: the asterisk sits well clear of them (below
  // and to the side) instead of on top, where it would hide them completely.
  const copBadge = officerBadgePoint(HOOD_POSITION[HOME_HOOD]);
  const copCaption = arrow({ xPct: copBadge.xPct - 4.5, yPct: copBadge.yPct + 3.5 }, 'Cops');
  const fedBadge = officerBadgePoint(SPOT_POSITION.spot_artisti_1);
  const fedCaption = arrow({ xPct: fedBadge.xPct, yPct: fedBadge.yPct + 5 }, 'Feds');

  return [
  // ── 1-10 · Il tabellone e le regole base (guarda) ────────────────────────
  {
    id: 'welcome', stage: 'intro', title: 'Benvenuti a DOPE', observeOnly: true,
    instruction: 'Quattro gang si contendono la città.', outcome: '',
  },
  {
    id: 'goal', title: 'Vince chi fa più punti', observeOnly: true,
    instruction: 'I punti arrivano da sei fonti diverse.', outcome: '',
    markers: [
      // JOBS on the Job names right of the grid, REP inside the grid itself.
      arrow({ xPct: 14, yPct: 63.94 }, 'JOBS'), arrow(JOB_BOARD_CELL_POSITION.job_05[1], 'REP'), { ...retata, label: 'RETATE' },
      arrow(moneyTrackPosition(15), 'SOLDI'), { ...covo, label: 'COVO' }, { ...artisti, label: 'CLIENTI' },
      { area: 'toolbar', xPct: 75, yPct: 50, label: 'SKILL', target: '.skills-drawer .hand-drawer__toggle', labelSide: 'right' },
    ],
    sheet: {
      title: 'Da dove vengono i punti', items: [
        { label: 'Jobs', text: 'fino a 18 punti (ciascun Job completato dà una REP che vale 2 punti)' },
        { label: 'Retate', text: 'fino a −6 punti (perdere una Retata fa macchiare le REP, e le REP macchiate valgono 1 solo punto)' },
        { label: 'Soldi', text: 'fino a 4 punti (La Gang con più soldi 4 punti, la seconda 3, ecc)' },
        { label: 'Covo', text: 'fino a 6 punti (1 punto ogni 3 Chip, tra Merci, Chip e Cops)' },
        { label: 'Clienti', text: 'fino a 5 punti (1 per ogni maggioranza presso un Cliente)' },
        { label: 'Skill', text: 'fino a 3 punti (1 per carta Skill)' },
      ],
    },
  },
  {
    id: 'turns', title: '3 Turni, 3 Round', observeOnly: true,
    instruction: 'Una partita dura 3 Turni. Ogni Turno ha 3 Round.', outcome: '',
    markers: [arrow(TURN_TRACK_POSITION[2], 'Segna Turno')],
  },
  {
    id: 'hoods', title: 'Quartieri e Merci', observeOnly: true,
    instruction: 'Al centro dei Quartieri trovi le Merci da comprare. Attorno i Criminali.', outcome: '',
    markers: [quartiere, arrow({ xPct: HOOD_PETAL_POSITION[HOME_HOOD][1].xPct, yPct: HOOD_PETAL_POSITION[HOME_HOOD][1].yPct - 5 }, 'Quartiere')],
  },
  {
    id: 'hidden-hoods', title: 'Quartieri nascosti', observeOnly: true,
    instruction: 'In gioco ci sono 5 Quartieri, uno per Cliente. Altri 5 sono nascosti: si scoprono quando una Rissa vi scaccia i perdenti, se nel suo Quartiere non c’è già un Cop.', outcome: '',
    // The home Hood starts revealed, its Contact's other Hood starts hidden (data_packs/easy_price/board.json).
    markers: [arrow(HOOD_POSITION[HOME_HOOD], 'In gioco'), arrow(HOOD_POSITION[HIDDEN_HOOD], 'Nascosto')],
  },
  {
    id: 'prices', title: 'I prezzi delle Merci', observeOnly: true,
    instruction: 'Ogni Merce ha quattro prezzi possibili, a destra del tabellone: il segnalino mostra quello di adesso. Comprare e vendere non lo cambia.', outcome: '',
    markers: [prezzi],
  },
  {
    id: 'covo', title: 'Il tuo Covo', observeOnly: true,
    instruction: 'Qui tieni Merci, Poliziotti corrotti e Chip Poker, al massimo 3 per tipo. Vedi i Job attivi.', outcome: '', markers: [covo],
  },
  {
    id: 'customers', title: 'I Clienti', observeOnly: true,
    instruction: 'Ogni Cliente controlla 2 Quartieri e compra solo certe Merci.', outcome: '', markers: [artisti],
    sheet: {
      title: 'I 5 Clienti',
      table: {
        columns: ['', 'Merci che compra', 'Azioni extra', 'Carte'],
        rows: [
          ['Artisti', 'Camaleonte, Polpo', 'Acquistare, Vendere', 'Acquistare, Vendere'],
          ['Studenti', 'Camaleonte, Rana', 'Muovere', 'Muovere (fare Rissa)'],
          ['Manager', 'Gufo, Camaleonte', 'Piazzare', 'Piazzare'],
          ['Preti', 'Rana, Polpo', 'Piazzare, Acquistare, Vendere, Manovrare', 'Poker'],
          ['Politici', 'Rana, Gufo', 'Manovrare, Corrompere Cops e Feds', 'Manovrare, Corrompere Cops e Feds'],
        ],
      },
    },
  },
  {
    id: 'spots', title: 'Punti vendita', observeOnly: true,
    instruction: 'Vendi le Merci nei Punti Vendita (PV) del Cliente giusto. Max 3 Merci per PV.', outcome: '',
    markers: [arrow(SPOT_POSITION.spot_artisti_1, 'Punto Vendita')],
  },
  {
    id: 'grit', title: 'La Grinta', observeOnly: true,
    instruction: 'Ogni Round scegli quanta Grinta usare: 1, 2 o 3. Ogni Grinta attiva 1 Criminale.', outcome: '',
  },
  {
    id: 'actions', title: 'Le sei azioni', observeOnly: true,
    instruction: 'Con la Grinta scegli una di queste sei azioni. Ora le proviamo una per una.', outcome: '',
    sheet: {
      title: 'Le sei azioni', items: [
        { label: '1 · Piazza', action: 'place_criminal', text: 'dal Covo al Quartiere, 2$ e pesca una carta' },
        { label: '2 · Sposta', action: 'move_criminal', text: 'in un Quartiere vicino o nel Den, e pesca una carta. Se riempi il Quartiere fai Rissa.' },
        { label: '3 · Acquista', action: 'buy_dope', text: 'Merci dove hai Criminali' },
        { label: '4 · Vendi', action: 'sell_dope', text: 'Merci a un PdV da un Quartiere dello stesso colore dove hai Criminali' },
        { label: '5 · Manovra', action: 'maneuver_officer', text: 'Dai fino a 3 ordini a un Poliziotto, 1$ ciascuno. (Sposta, Arresta, Requisisci)' },
        { label: '6 · Corrompi Poliziotti', action: 'corrupt_officer', text: '7$, e finisce nel tuo Covo. Oppure 7$ e rimetti in gioco da un Covo avversario.' },
      ],
    },
  },

  // ── 11-22 · Si gioca: le azioni sul tabellone ────────────────────────────
  {
    id: 'pick-grit', stage: 'grit', title: 'Tocca a te: scegli la Grinta',
    instruction: 'Scegli una Grinta, poi un’azione. Qualunque tu scelga, poi le proviamo tutte.',
    outcome: 'Ottimo. Ora proviamo le sei azioni sul tabellone.', followUps: ['choose_action_type'],
  },
  {
    id: 'place', stage: 'place_criminal', title: '1 · Piazza',
    action: 'place_criminal',
    instruction: 'Costa 2$ e peschi una carta del Cliente. Scegli un Quartiere illuminato e conferma.',
    outcome: 'Il Criminale è nel Quartiere: 2$ pagati, una carta pescata.',
    // The stage gives 20$, the placement costs 2$.
    outcomeMarkers: [mano, arrow(moneyTrackPosition(18), 'Soldi')],
  },
  {
    id: 'drawn-card', title: 'La carta pescata', observeOnly: true,
    instruction: 'Ogni Quartiere dà carte del suo Cliente. Le trovi nella tua Mano, in alto.', outcome: '',
    markers: [mano],
  },
  {
    id: 'move', stage: 'move_criminal', title: '2 · Sposta',
    action: 'move_criminal',
    instruction: 'Scegli la pedina, poi un luogo vicino illuminato e conferma. Pescherai ancora.',
    outcome: 'La pedina ha raggiunto la destinazione, e hai pescato una carta.', markers: [arrow(HOOD_PETAL_POSITION[HOME_HOOD][0], 'Criminale')],
    outcomeMarkers: [mano],
  },
  {
    id: 'buy', stage: 'buy_dope', title: '3 · Acquista Merci',
    action: 'buy_dope',
    instruction: 'Acquista una Merce in un Quartiere dove hai un Criminale. Con Grinta 3 scegli fino a 3 Criminali diversi e conferma.',
    outcome: 'Le Merci sono nel Covo, pagate al prezzo di adesso.', markers: [quartiere],
    outcomeMarkers: [{ ...covo, label: 'Merci acquistate' }, prezzi],
  },
  {
    id: 'price-up', title: 'Quando cambiano i prezzi', observeOnly: true,
    instruction: 'Il prezzo cambia solo in pochi momenti: guarda il bordo destro.', outcome: '',
    markers: [prezzi],
    sheet: {
      title: 'Quando cambia un prezzo', items: [
        { label: 'Quartiere svuotato', text: 'quella Merce va al prezzo più alto' },
        { label: 'PdV pieno', text: 'quella Merce va al prezzo più basso' },
        { label: 'Marketing', text: 'ogni Stonk sposta un prezzo di un livello' },
        { label: 'Crollo', text: 'se tutte e 4 le Merci sono al massimo, tornano tutte al minimo' },
      ],
    },
  },
  {
    id: 'sell', stage: 'sell_dope', title: '4 · Vendi',
    action: 'sell_dope',
    instruction: 'Scegli un Criminale in un Quartiere, vendi una Merce dal Covo a un PdV compatibile, poi conferma. Incassi il prezzo di adesso.',
    outcome: 'Incassato. Se hai evoluto il Criminale, ora è un Gancio.', followUps: ['evolve_sale_link'],
    markers: [arrow(SPOT_POSITION.spot_artisti_1, 'PdV')],
    outcomeMarkers: [gancio],
    decisionInstructions: { evolve_sale_link: 'Vendita riuscita: il Criminale può diventare Gancio del Cliente. Vuoi?' },
  },
  {
    id: 'marketing', title: 'Marketing', observeOnly: true,
    instruction: 'Prima di Acquistare o Vendere puoi scartare una carta per cambiare i prezzi con gli Stonk.', outcome: '',
    markers: [prezzi, mano],
    sheet: {
      title: 'Il Marketing', items: [
        { label: 'Quando', text: 'prima di Acquista o Vendita' },
        { label: 'Come', text: 'scarti una carta che ha degli Stonk' },
        { label: 'Effetto', text: 'ogni Stonk sposta di un livello il prezzo di una Merce, in su o in giù' },
        { label: 'Più Stonk', text: 'puoi dividerli come vuoi tra Merci diverse, o sulla stessa' },
      ],
    },
  },
  {
    id: 'officers', stage: 'maneuver_officer', title: 'Cops e Feds', observeOnly: true,
    instruction: 'I Cops bloccano gli acquisti nel Quartiere, i Feds le vendite nel PdV. Si possono manovrare.', outcome: '',
    markers: [copCaption, fedCaption],
  },
  {
    id: 'maneuver', title: '5 · Manovra',
    action: 'maneuver_officer',
    instruction: 'Scegli il Poliziotto e conferma. Poi dai ordini diversi: Sposta, Arresta o Requisisci.',
    outcome: 'Il Poliziotto ha obbedito: guarda cosa è cambiato.', followUps: ['maneuver_action'], markers: [copCaption],
    // The Cop has moved or arrested someone by now: no pointer at its old spot.
    outcomeMarkers: [],
  },
  {
    id: 'jobs', stage: 'job_reward', title: 'I Jobs', observeOnly: true,
    instruction: 'Hai Jobs attivi nella plancia. Le tue mosse servono anche a completarli.', outcome: '',
    markers: [arrow(JOB_BOARD_CELL_POSITION.job_02[1], 'Job')],
    sheet: {
      title: 'I 9 Jobs',
      table: {
        rows: [
          ['Liv. 1', 'Vinci 1 Rissa', 'Hai 1 Cop o Fed', 'Criminali in 6 Quartieri'],
          ['Liv. 2', 'Hai 2 Rats', '4 Merci nel Covo, una per tipo', 'Hai 4 Ganci'],
          ['Liv. 3', 'Hai 2 Chip Poker', 'Tutti i 10 Criminali in gioco', 'Hai 30 dollari o più'],
        ],
      },
    },
  },
  {
    id: 'job-rewards', title: 'I premi dei Jobs', observeOnly: true,
    instruction: 'Completi un Job: ottieni 1 REP e scegli un premio. Poi se ne rivela un altro.', outcome: '',
    markers: [covo, arrow(JOB_BOARD_CELL_POSITION.job_02[1], 'Premi')],
    sheet: {
      title: 'Premi dei Jobs', items: [
        { label: 'Skill', text: 'Abilità permanente del Cliente del Job, +1 punto vittoria' },
        { label: 'Gancio', text: 'Presso il Cliente del Job' },
        { label: '2 Carte', text: 'Pescate dal mazzo del Cliente del Job' },
        { label: '3 Dollari', text: 'Subito in cassa' },
      ],
    },
  },
  {
    id: 'corrupt-officer', title: '6 · Corrompi Poliziotti',
    action: 'corrupt_officer',
    instruction: 'Scegli il Poliziotto e conferma: 7$ e va nel Covo. Poi, forse, un Job si completa.',
    outcome: 'Il Poliziotto è nel tuo Covo.', markers: [copCaption],
    outcomeMarkers: [covo],
    followUps: ['choose_job_reward', 'choose_job_bonus_alternative', 'choose_skill_to_discard'],
    decisionInstructions: { choose_job_reward: 'Job completato! Scegli una colonna: premio e REP insieme.' },
  },

  // ── 23-29 · Retate, Primo Giocatore, Ganci ───────────────────────────────
  {
    id: 'raids', stage: 'first_player_raid', title: 'Le Retate', observeOnly: true,
    instruction: 'A inizio Turno si rivela una Retata, a fine Turno si risolve. Chi perde macchia delle REP.', outcome: '',
    markers: [retata],
    sheet: {
      title: 'Sfugge alla Retata la squadra che ha…', items: [
        { label: 'Retata dei Palazzi', text: '+ LINKS: più Ganci con i Clienti' },
        { label: 'Retata dalla Prigione', text: '- RATS: meno Criminali in prigione' },
        { label: 'Retata nei Covi', text: '- DOPE: meno valore di Merci' },
        { label: 'Retata dell’Azzardo', text: '+ POKER: più Chip Poker nel Covo' },
        { label: 'Retata dei Corrotti', text: '+ COPS: più Cops corrotti' },
        { label: 'Retata Finanziaria', text: '- CASH: meno dollari' },
        { label: 'Retata in Strada', text: '- CRIMES: meno Criminali nei Quartieri' },
      ],
      footer: [
        { label: 'Primo Turno', text: 'chi cade macchia 1 REP' },
        { label: 'Secondo Turno', text: 'chi cade macchia 2 REP' },
        { label: 'Terzo Turno', text: 'chi cade macchia 3 REP' },
      ],
    },
  },
  {
    id: 'first-player', title: 'Il Primo Giocatore',
    instruction: 'Il tuo Gancio dai Preti è il più alto: scegli tu chi gioca per primo in questo Turno.',
    outcome: 'Scelto. Le squadre della Retata seguono quest’ordine: 1°+4° contro 2°+3°.',
    // The stage gives the human a level-2 Link at the Preti.
    markers: [arrow({ ...CONTACT_LINK_SLOT_POSITION.preti[1], yPct: CONTACT_LINK_SLOT_POSITION.preti[1].yPct + 6 }, 'Gancio Preti più alto')],
    outcomeMarkers: [retata, { area: 'sidebar', xPct: 45, yPct: 29, label: 'Squadre' }],
  },
  {
    id: 'roles', stage: 'criminal_states', title: 'I tuoi Criminali', observeOnly: true,
    instruction: 'Una pedina cambia ruolo secondo dove si trova: Quartiere, Cliente, Den o Jail.', outcome: '',
    markers: [arrow(HOOD_POSITION[HOME_HOOD], 'Criminale'), gancio, arrow(DEN_POSITION, 'Gambler'), arrow(JAIL_CENTER, 'Rat')],
    sheet: {
      title: 'I 4 ruoli di una pedina', items: [
        { label: 'Criminale', text: 'in un Quartiere: conta 1' },
        { label: 'Gancio', text: 'presso un Cliente: conta 1 in ogni Quartiere del Cliente. Puoi consumarlo per 1 azione extra' },
        { label: 'Gambler', text: 'nel Den: gioca a Poker' },
        { label: 'Rat', text: 'in Jail (4 posti): vale ovunque per Manovrare e Corrompere Cops e Feds' },
      ],
    },
  },
  {
    id: 'links', title: 'Ganci: presenza e punti', observeOnly: true,
    instruction: 'Un Gancio vale come un Criminale in ogni Quartiere scoperto del Cliente. E conta 2 nel calcolo delle maggioranze a fine partita.', outcome: '',
    markers: [gancio, arrow(HOOD_POSITION[HOME_HOOD], 'Quartiere')],
  },
  {
    id: 'links-how', title: 'Come si ottiene un Gancio', observeOnly: true,
    instruction: 'Entra sempre al livello 1 e spinge in avanti gli altri.', outcome: '',
    // Poker's label points left: its slot is next to Politici's, and the two labels would overlap.
    markers: [gancio, { ...linkMarker(CONTACT_LINK_SLOT_POSITION.preti[0], 'Poker'), labelSide: 'left' }, linkMarker(CONTACT_LINK_SLOT_POSITION.politici[0], 'Evasione')],
    sheet: {
      title: 'Come ottenere Ganci', items: [
        { label: 'Vendita', text: 'Cliente del Quartiere' },
        { label: 'Vittoria in Rissa', text: 'Cliente del Quartiere' },
        { label: 'Poker vinto', text: 'sempre dai Preti' },
        { label: 'Evasione (4° Rat)', text: 'sempre dai Politici' },
        { label: 'Premio Job', text: 'Cliente del Job' },
      ],
    },
  },
  {
    id: 'extra', stage: 'spend_link', title: 'Azione extra',
    instruction: 'Clicca il Gancio per spenderlo: 1 azione extra per Round. Oppure passa.',
    outcome: 'Il Gancio è tornato al Covo e hai fatto l’azione extra.',
    followUps: ['choose_action_type', 'buy_dope', 'sell_dope', 'evolve_sale_link'], markers: [gancio],
    outcomeMarkers: [covo],
  },
  {
    id: 'links-actions', title: 'Cosa fa ogni Cliente', observeOnly: true,
    instruction: 'Il livello del Gancio è la Grinta; il Cliente decide quali azioni extra puoi fare.', outcome: '',
    markers: Object.entries(CONTACT_LINK_SLOT_POSITION).map(([contact, positions]) => linkMarker(positions[1], contact.charAt(0).toUpperCase() + contact.slice(1))),
    sheet: {
      title: 'Azione extra per Cliente',
      table: {
        rows: [
          ['Artisti', 'Acquista, Vendi'],
          ['Studenti', 'Sposta'],
          ['Manager', 'Piazza'],
          ['Politici', 'Manovra, Corrompi Poliziotti'],
          ['Preti', 'Piazza, Acquista, Vendi, Manovra'],
        ],
      },
    },
  },

  // ── 30-40 · Rissa, Jail, Poker e fine del Round ──────────────────────────
  {
    id: 'brawl-start', stage: 'brawl_trigger', title: 'Scoppia una Rissa', observeOnly: true,
    instruction: 'Il 5° Criminale spostato in un Quartiere scatena la Rissa. Conta la forza di ogni gang presente.', outcome: '',
    markers: [arrow(HOOD_POSITION[HOME_HOOD], 'Rissa')],
  },
  {
    id: 'brawl-card', title: 'Gioca una carta',
    instruction: 'Forza = Criminali + Ganci + Pistole della carta. Gioca la carta dalla Mano, o passa.',
    outcome: 'Rissa conclusa: guarda il risultato e gli spostamenti sul tabellone.', advanceBots: true,
    followUps: ['choose_brawl_loser_reward', 'choose_brawl_link_evolution', 'choose_brawl_relocation_destination'],
    markers: [arrow(HOOD_POSITION[HOME_HOOD], 'Rissa')],
    outcomeMarkers: [],
    decisionInstructions: {
      choose_brawl_loser_reward: 'Hai vinto: da ogni sconfitto rubi 1 carta a caso.',
      choose_brawl_link_evolution: 'Puoi trasformare un tuo Criminale in Gancio. Scegli, o passa.',
      choose_brawl_relocation_destination: 'Scegli dove mandare gli sconfitti. Poi entra un Cop.',
    },
  },
  {
    id: 'brawl-after', title: 'Dopo la Rissa', observeOnly: true,
    instruction: 'Chi vince incassa, può creare un Gancio e manda via gli sconfitti.', outcome: '',
    sheet: {
      title: 'Il vincitore della Rissa', items: [
        { label: '1 · Ricompensa', text: '1 carta a caso da ogni sconfitto' },
        { label: '2 · Gancio', text: 'un suo Criminale può evolvere' },
        { label: '3 · Scaccia', text: 'manda gli sconfitti in un Quartiere nascosto, che si scopre; se non ce ne sono più, tornano nel Covo. Se nel Quartiere c’è già un Cop, vanno invece in Jail.' },
        { label: '4 · Cop', text: 'entra nel Quartiere' },
      ],
    },
  },
  {
    id: 'jail', stage: 'jail_near_full', title: 'La Jail ha 4 posti', observeOnly: true,
    instruction: 'Gli arrestati diventano Rat. Ci sono già 3 prigionieri: ne manca uno.', outcome: '',
    markers: [arrow(JAIL_CENTER, '3 posti occupati')],
  },
  {
    id: 'escape', stage: 'jail_evasion', title: '4° prigioniero = Evasione', observeOnly: true,
    instruction: 'Scatta subito: tutti tornano ai Covi con la loro Merce. Il 4° diventa Gancio dei Politici.', outcome: '',
    markers: [arrow(JAIL_CENTER, 'Jail vuota'), linkMarker(CONTACT_LINK_SLOT_POSITION.politici[0], 'Nuovo Gancio')],
  },
  {
    id: 'den', title: 'Il Den', observeOnly: true,
    instruction: 'Chi entra nel Den diventa Gambler. I Gambler giocano a Poker.', outcome: '',
    markers: [arrow(DEN_POSITION, 'Den')],
  },
  {
    id: 'poker-rules', stage: 'poker', title: 'Il Poker', observeOnly: true,
    instruction: 'Una carta Gamble apre il Poker. Se ne gioca uno per Round, risolto a fine Round.', outcome: '',
    markers: [arrow(DEN_POSITION, 'Gambler'), banco],
    sheet: {
      title: 'Come funziona il Poker', items: [
        { label: 'Banco', text: '3 simboli comuni' },
        { label: 'Tu', text: 'giochi una carta: 2 simboli' },
        { label: 'Vince', text: 'incassa 2$ per ogni giocatore in partita, mette una Chip nel Covo, un suo Gambler diventa Gancio dei Preti' },
        { label: 'Perde', text: 'i Gambler sconfitti sono arrestati' },
      ],
    },
  },
  {
    id: 'poker-play', title: 'Punta e gioca',
    instruction: 'Hai un Gambler nel Den: punta, poi gioca una carta per unire i suoi simboli al banco.',
    outcome: 'Poker concluso: guarda chi ha vinto e cosa è successo ai Gambler.',
    advanceBots: true, followUps: ['play_poker_card', 'choose_poker_symbols'],
    markers: [arrow(DEN_POSITION, 'Gambler'), banco],
    outcomeMarkers: [],
    decisionInstructions: { play_poker_card: 'Hai puntato: scegli una carta dalla Mano per unirla al banco.' },
  },
  {
    id: 'card-uses', title: 'A cosa servono le carte', observeOnly: true,
    instruction: 'Ogni carta ha un solo uso per volta: scegli quello giusto al momento giusto.', outcome: '',
    sheet: {
      title: 'Gli usi di una carta', items: [
        { label: 'Pistole', text: 'forza extra in una Rissa' },
        { label: 'Simboli', text: 'per il Poker' },
        { label: 'Stonk', text: 'cambiano i prezzi (Marketing)' },
        { label: 'Potenziamento', text: 'l’effetto scritto in basso, per un’azione dello stesso tipo' },
      ],
    },
  },
  {
    id: 'hand-limit', stage: 'hand_discard', title: 'Fine Round: massimo 5 carte',
    instruction: 'Hai troppe carte. Scegli quali scartare e conferma.',
    outcome: 'Mano a posto: restano al massimo 5 carte.',
    outcomeMarkers: [mano],
  },
  {
    id: 'finish', title: 'Ora tocca a te', observeOnly: true,
    instruction: 'Hai visto tutto il necessario. Il resto lo scopri giocando.', outcome: '',
    sheet: {
      title: 'Riepilogo di un Round', items: [
        { label: '1', text: 'Scegli Grinta e azione' },
        { label: '2', text: 'Usa carte e Gancio' },
        { label: '3', text: 'A fine Round: max 5 carte, poi si risolve il Poker' },
        { label: '4', text: 'A fine Turno: la Retata' },
        { label: '5', text: 'Dopo 3 Turni: vince chi ha più punti' },
      ],
    },
  },
  ];
}

let built: TutorialScenario[] | null = null;
/** The lessons, built the first time they are asked for (after the board layout is in place). */
export function tutorialScenarios(): TutorialScenario[] {
  return (built ??= buildScenarios());
}
