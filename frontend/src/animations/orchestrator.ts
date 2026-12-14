import type { AnimEvent, AnimOptions, AnimFlags } from './types';
import { laneOf, LANE_DEFAULT_MS } from './lanes';
import { addFlag, removeFlag } from './css';
import type { Dispatch, SetStateAction } from 'react';

// 単純な per-lane キュー
type Task = () => Promise<void>;

export class AnimOrchestrator {
  private queues = new Map<string, Task[]>();
  private running = new Set<string>();

  // ← パラメータプロパティをやめて、通常プロパティとして宣言
  private setFlags: Dispatch<SetStateAction<AnimFlags>>;

  // ← constructor は通常引数にして中で代入
  constructor(setFlags: Dispatch<SetStateAction<AnimFlags>>) {
    this.setFlags = setFlags;
  }

  enqueue(e: AnimEvent, opt: AnimOptions = {}) {
    const lane = laneOf(e.type);
    const q = this.queues.get(lane) ?? [];
    const task = () => this.runOne(e, opt);
    q.push(task);
    this.queues.set(lane, q);
    this.kick(lane);
  }

  private async kick(lane: string) {
    if (this.running.has(lane)) return;
    const q = this.queues.get(lane);
    if (!q || q.length === 0) return;
    this.running.add(lane);
    try {
      while (this.queues.get(lane)?.length) {
        const t = this.queues.get(lane)!.shift()!;
        await t();
      }
    } finally {
      this.running.delete(lane);
    }
  }

  private sleep(ms: number) { return new Promise(r => setTimeout(r, ms)); }

  private async runOne(e: AnimEvent, opt: AnimOptions) {
    const freeze = opt.freezeFor ?? (() => {});
    const ms = resolveMs(e, opt);
    const delay = opt.delay ?? 0;

    if (delay > 0) await this.sleep(delay);

    const onKey = flagKeyOn(e);
    if (onKey) addFlag(this.setFlags, onKey);

    freeze(ms + 60);
    await this.sleep(ms);

    if (onKey) removeFlag(this.setFlags, onKey);
  }
}

function resolveMs(e: AnimEvent, opt: AnimOptions) {
  if (typeof opt.ms === 'number') return opt.ms;
  switch (e.type) {
    case 'DEAL_HAND_START':  return LANE_DEFAULT_MS.DEAL_HAND_START;
    case 'DEAL_HAND_REVEAL': return LANE_DEFAULT_MS.DEAL_HAND_REVEAL;
    case 'REVEAL_BOARD':
      if (e.stage === 'flop') return LANE_DEFAULT_MS.REVEAL_BOARD_FLOP;
      if (e.stage === 'turn') return LANE_DEFAULT_MS.REVEAL_BOARD_TURN;
      return LANE_DEFAULT_MS.REVEAL_BOARD_RIVER;
    case 'SHOWDOWN_REVEAL':  return LANE_DEFAULT_MS.SHOWDOWN_REVEAL;
    case 'POT_FLY':          return LANE_DEFAULT_MS.POT_FLY;
    case 'DEALER_MOVE':      return LANE_DEFAULT_MS.DEALER_MOVE;
    case 'ALLIN_PREFLY_HOLD':return LANE_DEFAULT_MS.ALLIN_PREFLY_HOLD; // ★ 追加
    default:                 return 400;
  }
}

function flagKeyOn(e: AnimEvent): keyof AnimFlags | null {
  switch (e.type) {
    case 'DEAL_HAND_START':  return 'handDealing';
    case 'DEAL_HAND_REVEAL': return 'handDealing';
    case 'REVEAL_BOARD':
      if (e.stage === 'flop')  return 'boardFlopRevealing';
      if (e.stage === 'turn')  return 'boardTurnRevealing';
      return 'boardRiverRevealing';
    case 'SHOWDOWN_REVEAL':  return 'showdownRevealing';
    case 'DEALER_MOVE':      return 'dealerMoving';
    case 'ALLIN_PREFLY_HOLD':return 'allinPreFlyHolding'; // ★ 追加
    default:                 return null;
  }
}

