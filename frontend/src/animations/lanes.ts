export const LANE_DEFAULT_MS = {
  DEAL_HAND_START: 450,
  DEAL_HAND_REVEAL: 300,
  REVEAL_BOARD_FLOP: 700,   // 3枚連続 or まとまり
  REVEAL_BOARD_TURN: 450,
  REVEAL_BOARD_RIVER: 450,
  SHOWDOWN_REVEAL: 600,
  DEALER_MOVE: 400,
  POT_FLY: 900,
  ALLIN_PREFLY_HOLD: 900,
} as const;

// 直列化したい粒度でレーンを分離：
// - ハンド配りは hand レーン
// - ボードは board レーン
// - ショーダウンは showdown レーン
// - ディーラーチップは dealer レーン（他と並行でもOK）
// - POT_FLY は showdown レーンに乗せて直列制御すると安全
export function laneOf(type: string) {
  switch (type) {
    case 'POT_FLY':
    case 'ALLIN_PREFLY_HOLD':
      return 'pot';
    case 'REVEAL_BOARD':
      return 'board';
    case 'DEAL_HAND_START':
    case 'DEAL_HAND_REVEAL':
      return 'deal';
    case 'SHOWDOWN_REVEAL':
      return 'showdown';
    case 'DEALER_MOVE':
      return 'dealer';
    default:
      return 'misc';
  }
}
