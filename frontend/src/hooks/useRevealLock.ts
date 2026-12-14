// src/hooks/useRevealLock.ts
import { useEffect, useRef, useState } from 'react';
import type { DealingStage, Stage } from '../types/game';

const UNLOCK_GRACE_MS = 300;
const MAX_RUNOUT_MS = 3000;
const FLIP_FLOP_MS  = 520;
const FLIP_TURN_MS  = 640;
const FLIP_RIVER_MS = 720;

const STREET_HEAD = {
  flop:  { normal: 240, allin: 600 },
  turn:  { normal: 180, allin: 600 },
  river: { normal: 180, allin: 600 },
} as const;

const isDealingStage = (s: Stage): s is DealingStage =>
  s === 'flop' || s === 'turn' || s === 'river';

const expectedBoardCount = (s: Stage) =>
  s === 'flop' ? 3 : s === 'turn' ? 4 : s === 'river' ? 5 : 0;

/** 配り演出中に短時間ロックし、誤操作を防ぐ */
export function useRevealLock(args: {
  stage: Stage;
  serverBoardLen: number;
  shownBoardLen: number;
  handCount: number;
  bothAllIn?: boolean;
}) {
  const { stage, serverBoardLen, shownBoardLen, handCount, bothAllIn } = args;
  const [isFlipLocked, setIsFlipLocked] = useState(false);

  const timerRef = useRef<number | null>(null);
  const unlockTimerRef = useRef<number | null>(null);
  const prevServerLenRef = useRef(0);
  const prevStageRef = useRef<Stage>('preflop');
  const prevHandRef = useRef<number>(handCount);

  const STEP = 900;
  const HEAD_FLOP  = bothAllIn ? STREET_HEAD.flop.allin  : STREET_HEAD.flop.normal;
  const HEAD_TURN  = bothAllIn ? STREET_HEAD.turn.allin  : STREET_HEAD.turn.normal;
  const HEAD_RIVER = bothAllIn ? STREET_HEAD.river.allin : STREET_HEAD.river.normal;

  const exp = isDealingStage(stage) ? expectedBoardCount(stage) : 0;
  const dealingInProgress = isDealingStage(stage)
    && shownBoardLen < Math.min(serverBoardLen, exp);

  const clearTimer = () => { if (timerRef.current) { clearTimeout(timerRef.current); timerRef.current = null; } };
  const clearUnlockTimer = () => { if (unlockTimerRef.current) { clearTimeout(unlockTimerRef.current); unlockTimerRef.current = null; } };

  // 進捗/ステージ/ハンド進行での解除
  useEffect(() => {
    const handAdvanced = handCount !== prevHandRef.current;
    const leftDealingStage = !isDealingStage(stage);

    if (handAdvanced || leftDealingStage) {
      clearTimer(); clearUnlockTimer();
      setIsFlipLocked(false);
    } else if (!dealingInProgress) {
      clearUnlockTimer();
      unlockTimerRef.current = window.setTimeout(() => {
        setIsFlipLocked(false);
        unlockTimerRef.current = null;
      }, UNLOCK_GRACE_MS);
    }
    prevHandRef.current = handCount;
  }, [handCount, stage, dealingInProgress]);

  // ステージ進行 or サーバのボード増加で「時間ロック」
  useEffect(() => {
    const prevStage = prevStageRef.current;
    const prevLen   = prevServerLenRef.current;
    const currLen   = serverBoardLen;

    const stageAdvanced = stage !== prevStage;
    const boardGrew     = currLen > prevLen;

    if ((stageAdvanced || boardGrew) && isDealingStage(stage)) {
      const remaining = Math.max(0, Math.min(exp, currLen) - shownBoardLen);
      if (remaining > 0) {
        let lockMs = 0;
        if (stage === 'flop')  lockMs = HEAD_FLOP + Math.max(0, remaining - 1) * STEP + FLIP_FLOP_MS;
        if (stage === 'turn')  lockMs = HEAD_TURN + FLIP_TURN_MS;
        if (stage === 'river') lockMs = HEAD_RIVER + FLIP_RIVER_MS;
        setIsFlipLocked(true);
        clearTimer(); clearUnlockTimer();
        timerRef.current = window.setTimeout(() => {
          setIsFlipLocked(false);
          timerRef.current = null;
        }, Math.min(lockMs + 120, MAX_RUNOUT_MS));
      }
    }

    prevStageRef.current = stage;
    prevServerLenRef.current = serverBoardLen;
    return () => { clearTimer(); };
  }, [stage, serverBoardLen, shownBoardLen, exp, bothAllIn]);

  // UI進捗が先に満了した場合の保険
  useEffect(() => {
    if (!dealingInProgress && isFlipLocked && !unlockTimerRef.current) {
      unlockTimerRef.current = window.setTimeout(() => {
        setIsFlipLocked(false);
        unlockTimerRef.current = null;
      }, UNLOCK_GRACE_MS);
    }
  }, [dealingInProgress, isFlipLocked]);

  // 掃除
  useEffect(() => () => { clearTimer(); clearUnlockTimer(); }, []);

  return { isFlipLocked };
}
