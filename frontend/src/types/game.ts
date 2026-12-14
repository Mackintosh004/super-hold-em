// src/types/game.ts
export type Seat = 'hero' | 'villain';
export type Winner = Seat | 'split';
export type Suit = '♠' | '♥' | '♦' | '♣';
export type Stage = 'preflop' | 'flop' | 'turn' | 'river' | 'showdown';
export type DealingStage = 'flop' | 'turn' | 'river';
export type ShowdownPhase = 'idle' | 'awaitBoard' | 'awaitOppReveal' | 'animating' | 'readyToFly' | 'flying' | 'done';

export type GameOver = {
  winner?: Seat | null;
  loser?: Seat | null;
  reason?: 'bankrupt' | 'fold' | 'showdown';
  at?: number;
};

export type Card = { rank: string; suit: Suit };

export type ServerWinner = { seat: Seat; amount: number; reason: 'showdown' | 'fold' };

export type Snapshot = {
  gameId: string;
  serverSeq: number;
  gameOver?: GameOver;

  player: { id: string; name: string; seat: Seat };

  streetState: {
    stage: Stage;
    handCount: number;
    blinds: { sb: number; bb: number };
    dealer: Seat;
    sb: Seat;
    bb: Seat;
    potTotal: number;
    boardCount: number;
    isAllinRunout?: boolean;
    optionHolder?: Seat | null;
    anyAllin?: boolean;
    bothAllin?: boolean;
    settlementCommitted?: boolean;
  };

  board: Card[];
  heroHand?: Card[];
  villainHand?: Card[];

  lastAction?: {
    type: 'fold' | 'check' | 'call' | 'raise' | 'showdown' | 'allin';
    by: Seat | null;
    street: Stage;
    amount?: number;
    ts?: number;
  };
  winners?: ServerWinner[] | null;
  serverWinner?: Seat | null;
  handScores?: {
    hero?: { rank: number; kickers: number[]; best5?: Card[] | null };
    villain?: { rank: number; kickers: number[]; best5?: Card[] | null };
  } | null;

  players: Array<{
    seat: Seat;
    name?: string;
    stack: number;
    bet: number;
    committed?: number;
    turn: boolean;
    isAllin?: boolean;
    legal: {
      toCall: number;
      canCheck: boolean;
      canCall: boolean;
      canFold: boolean;
      minRaiseAbs: number;
      maxRaiseAbs: number;
      canAllin: boolean;
      optionHolder?: boolean;
    };
    hand?: Card[] | null;
    lastAction?: Snapshot['lastAction'];
  }>;
};

export type ActionAck = { ok: boolean; error?: string; snapshot?: Snapshot };

// View 用
export type PlayerView = {
  id: 'hero' | 'villain';
  name: string;
  stack: number;
  bet: number;
  hand: Card[];
  isHero: boolean;
};
