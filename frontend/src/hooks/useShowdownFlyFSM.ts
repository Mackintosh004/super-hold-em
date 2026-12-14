// src/hooks/useShowdownFlyFSM.ts
import { useCallback, useEffect, useRef, useState } from 'react';
import type { Seat, Snapshot, ShowdownPhase } from '../types/game';
import { toLocalSeat } from '../components/utils/seat';

type Args = {
  snapshot: Snapshot | null;
  bothAllIn: boolean;
  boardFullyShown: boolean;   // UI基準の公開完了
  mySeat: Seat;
  potFlyMs?: number;
  holdAfterOppRevealMs?: number;
  showdownHoldMs?: number;
  /**
   * 直近の非ゼロ pot。number でも {hc, amount} でも受け取れるように互換対応。
   * GameRoot から useRef(0) または useRef({hc, amount}) を渡してOK。
   */
  lastNonZeroPotRef: React.MutableRefObject<number | { hc: number; amount: number }>;
  onFireFly: (p: { to: 'hero'|'villain'|'split'; pot: number; ms: number }) => void;
  onAfterFly?: () => void;
};

/** 相手公開→ショーダウン→飛翔→完了 の段階を管理（Fold は GameRoot 側で処理） */
export function useShowdownFlyFSM({
  snapshot, bothAllIn, boardFullyShown, mySeat,
  potFlyMs = 900,
  holdAfterOppRevealMs = 1600,
  showdownHoldMs = 1600,
  lastNonZeroPotRef,
  onFireFly, onAfterFly,
}: Args) {
  const [phase, setPhase] = useState<ShowdownPhase>('idle');
  const timersRef = useRef<number[]>([]);
  const firedHandRef = useRef<number | null>(null); // このハンドで一度だけ飛翔
  const handRef = useRef<number>(0);

  const clearTimers = () => {
    timersRef.current.forEach(clearTimeout);
    timersRef.current = [];
  };

  // handCount 追跡
  useEffect(() => {
    const hc = snapshot?.streetState?.handCount ?? 0;
    handRef.current = hc;
  }, [snapshot?.streetState?.handCount]);

  // ===== 勝敗確定かを厳密判定（Fold は別ルートなので除外） =====
  const hasFinalWinnerThisHand = (() => {
    if (!snapshot) return false;
    const hc = snapshot.streetState?.handCount ?? 0;
    // winners が存在し、かつ「fold 以外の理由」で確定している（=ショーダウン終了）
    const winners = Array.isArray(snapshot.winners) ? snapshot.winners : [];
    const nonFoldWin = winners.some(w => w && w.reason !== 'fold');
    return nonFoldWin && winners.length > 0 && hc > 0;
  })();

  // ===== 初期化：stage が preflop 以外なら awaitBoard へ =====
  useEffect(() => {
    if (!snapshot) return;
    if (phase === 'idle' && snapshot.streetState?.stage !== 'preflop') {
      setPhase('awaitBoard');
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot?.streetState?.stage]);

  // ===== awaitBoard → awaitOppReveal / animating（ただし勝敗未確定なら進めない） =====
  useEffect(() => {
    if (phase !== 'awaitBoard') return;

    // 両者オールイン以外：ボードが見切れてから相手公開待ち
    if (!bothAllIn && boardFullyShown) {
      setPhase('awaitOppReveal');
      return;
    }

    // 両者オールイン：相手公開や handScores シグナルが来ても、
    // 勝敗が確定（non-fold winners）するまでは animating に入れない
    if (bothAllIn) {
      const oppRevealed = (snapshot?.villainHand?.length ?? 0) > 0;
      const hasScores = Boolean(snapshot?.handScores?.hero || snapshot?.handScores?.villain);
      const showdownSignals = oppRevealed || hasScores;

      if (showdownSignals && hasFinalWinnerThisHand) {
        setPhase('animating');
      } else {
        // サーバ静的時の保険タイマーでも、勝敗未確定なら進めない
        const wd = window.setTimeout(() => {
          if (hasFinalWinnerThisHand) setPhase('animating');
        }, 1200);
        timersRef.current.push(wd);
      }
    }
  }, [
    phase, bothAllIn, boardFullyShown,
    snapshot?.villainHand?.length, snapshot?.handScores,
    hasFinalWinnerThisHand
  ]);

  // ===== awaitOppReveal：相手公開などを待ってから hold→animating（勝敗確定が前提） =====
  useEffect(() => {
    if (phase !== 'awaitOppReveal') return;

    const oppRowLen = snapshot?.players?.find(p => p.seat !== mySeat)?.hand?.length ?? 0;
    const oppRevealed = (snapshot?.villainHand?.length ?? 0) > 0 || oppRowLen > 0;
    const hasScores = Boolean(snapshot?.handScores?.hero || snapshot?.handScores?.villain);
    const showdownSignals = oppRevealed || hasScores;

    // 勝敗未確定なら待つ
    if (!hasFinalWinnerThisHand) return;

    if (showdownSignals) {
      const t = window.setTimeout(() => setPhase('animating'), Math.max(0, holdAfterOppRevealMs));
      timersRef.current.push(t);
    }
    // サーバ静的でも勝敗が確定しているなら進行
    const WD_MS = Math.max(holdAfterOppRevealMs, 1200);
    const wd = window.setTimeout(() => setPhase('animating'), WD_MS);
    timersRef.current.push(wd);
  }, [
    phase, snapshot?.villainHand?.length, snapshot?.players,
    snapshot?.handScores, holdAfterOppRevealMs, mySeat,
    hasFinalWinnerThisHand
  ]);

  // ===== animating → readyToFly（オールイン時は boardFullyShown を待ってから hold） =====
  useEffect(() => {
    if (phase !== 'animating') return;

    // 勝敗未確定なら踏みとどまる（保険）
    if (!hasFinalWinnerThisHand) return;

    if (bothAllIn) {
      const tick = () => {
        if (boardFullyShown) {
          const t2 = window.setTimeout(() => setPhase('readyToFly'), showdownHoldMs);
          timersRef.current.push(t2);
        } else {
          const t1 = window.setTimeout(tick, 60);
          timersRef.current.push(t1);
        }
      };
      tick();
    } else {
      const t = window.setTimeout(() => setPhase('readyToFly'), showdownHoldMs);
      timersRef.current.push(t);
    }
  }, [phase, bothAllIn, boardFullyShown, showdownHoldMs, hasFinalWinnerThisHand]);

  // ===== lastNonZeroPotRef の互換吸収 =====
  const readLastNonZeroPot = () => {
    const v = lastNonZeroPotRef?.current as any;
    if (typeof v === 'number') return v || 0;
    if (v && typeof v.amount === 'number') return v.amount || 0;
    return 0;
  };

  const computeFlyTarget = useCallback((): { flyTo: 'hero' | 'villain' | 'split'; potBefore: number } => {
    if (!snapshot) return { flyTo: 'split', potBefore: 0 };

    const winners = Array.isArray(snapshot.winners) ? snapshot.winners : [];
    const potNow = Number(snapshot?.streetState?.potTotal ?? 0);
    const safeLast = readLastNonZeroPot();
    const potBefore = Math.max(potNow, safeLast);

    const seats = new Set(
      winners
        .map(w => w?.seat)
        .filter((s): s is Seat => s === 'hero' || s === 'villain')
    );
    const serverWinner: 'hero' | 'villain' | 'split' =
      seats.has('hero') && seats.has('villain')
        ? 'split'
        : seats.has('hero')
        ? 'hero'
        : seats.has('villain')
        ? 'villain'
        : 'split';

    const flyTo: 'hero' | 'villain' | 'split' =
      serverWinner === 'split' ? 'split' : toLocalSeat(serverWinner as Seat, mySeat);

    return { flyTo, potBefore };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot, mySeat, lastNonZeroPotRef?.current]);

  // ===== readyToFly → flying / done =====
  useEffect(() => {
    if (phase !== 'readyToFly') return;

    // 同一ハンドで二重発火しない
    const hc = handRef.current;
    if (firedHandRef.current === hc) {
      setPhase('done');
      onAfterFly?.();
      return;
    }

    const { flyTo, potBefore } = computeFlyTarget();

    if (potBefore > 0) {
      firedHandRef.current = hc;
      onFireFly({ to: flyTo, pot: potBefore, ms: potFlyMs });
      setPhase('flying');
      const t = window.setTimeout(() => { setPhase('done'); onAfterFly?.(); }, potFlyMs + 60);
      timersRef.current.push(t);
    } else {
      // pot が 0 の場合でも、状態は終端へ
      setPhase('done');
      onAfterFly?.();
    }
  }, [phase, computeFlyTarget, onFireFly, onAfterFly, potFlyMs]);

  // ===== ハンドが進んだら FSM をリセット =====
  useEffect(() => {
    const hc = snapshot?.streetState?.handCount ?? 0;
    if (hc === 0) return;
    if (firedHandRef.current !== null && firedHandRef.current !== hc) {
      // 次ハンドへ
      setPhase('idle');
    }
  }, [snapshot?.streetState?.handCount]);

  useEffect(() => () => clearTimers(), []);

  return { phase };
}
