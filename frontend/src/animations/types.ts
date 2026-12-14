export type AnimLane = 'hand' | 'board' | 'showdown' | 'dealer';

export type AnimEvent =
  | { type: 'DEAL_HAND_START'; seats: ('hero'|'villain')[]; }
  | { type: 'DEAL_HAND_REVEAL'; seat: 'hero'|'villain'; }            // 自分ハンドのパラパラ
  | { type: 'REVEAL_BOARD'; stage: 'flop'|'turn'|'river'; count: number } // 3/1/1 枚
  | { type: 'SHOWDOWN_REVEAL'; who: 'hero'|'villain'|'both' }
  | { type: 'POT_FLY'; to: 'hero'|'villain'|'split'; pot: number }
  | { type: 'DEALER_MOVE'; fromSeat: 'hero'|'villain'; toSeat: 'hero'|'villain' }
  | { type: 'ALLIN_PREFLY_HOLD' };

export type AnimOptions = {
  // フリーズと連動する時は外から渡す
  freezeFor?: (ms: number) => void;
  // 速度やディレイ（デフォルトは内部定数）
  ms?: number;
  delay?: number;
};

// “視覚的な状態”をつけ外しするために、コンポーネントに渡すフラグ
export type AnimFlags = {
  handDealing?: boolean;          // DEAL_HAND_START
  handRevealHero?: boolean;       // DEAL_HAND_REVEAL seat: 'hero'
  boardFlopRevealing?: boolean;   // REVEAL_BOARD stage: 'flop'
  boardTurnRevealing?: boolean;   // REVEAL_BOARD stage: 'turn'
  boardRiverRevealing?: boolean;  // REVEAL_BOARD stage: 'river'
  showdownRevealing?: boolean;    // SHOWDOWN_REVEAL
  dealerMoving?: boolean;         // DEALER_MOVE
  allinPreFlyHolding?: boolean;
};
