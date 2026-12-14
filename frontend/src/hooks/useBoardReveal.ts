// src/hooks/useBoardReveal.ts
import { useEffect, useMemo, useRef, useState } from 'react';
import type { Card } from '../types/game';

/**
 * サーバは 0→5 枚を一気に送ることがあるので、
 * UI では 1→2→3（フロップ）、→4（ターン）、→5（リバー）と段階公開。
 * bothAllIn の場合は introDelayMs を使って「見せ場」を作る。
 */
export function useBoardReveal(
  board: Card[],
  bothAllIn = false,
  gateOpen = true,
  introDelayMs?: number,
) {
  const [shownBoard, setShownBoard] = useState<Card[]>([]);
  const runTokenRef = useRef(0);
  const shownLenRef = useRef(0);

  const digest = useMemo(() => board.map(c => `${c.rank}${c.suit}`).join('|'), [board]);

  useEffect(() => {
    if (!gateOpen) { return () => { runTokenRef.current++; }; }
    const myRun = ++runTokenRef.current;
    const alive = () => myRun === runTokenRef.current;
    const wait = (ms: number) => new Promise<void>(r => setTimeout(() => { if (alive()) r(); }, ms));

    // 時間設計（必要に応じて微調整可）
    const STEP = 900;
    const GAP  = 560;
    const HEAD_FLOP  = bothAllIn ? (typeof introDelayMs === 'number' ? introDelayMs : 800) : 240;
    const HEAD_TURN  = bothAllIn ? 600 : 180;
    const HEAD_RIVER = bothAllIn ? 600 : 180;

    const revealUpTo = (k: number) => {
      if (!alive()) return;
      setShownBoard(prev => {
        const prevLen = prev.length;
        if (k <= prevLen) return prev;
        const next = board.slice(0, Math.min(k, board.length));
        shownLenRef.current = next.length;
        return next;
      });
    };

    const startLen = shownLenRef.current;
    const targetLen = board.length;

    (async () => {
      if (targetLen >= 1 && startLen < 1) { await wait(HEAD_FLOP); revealUpTo(1); }
      if (!alive()) return;
      if (targetLen >= 2 && shownLenRef.current < 2) { await wait(STEP); revealUpTo(2); }
      if (!alive()) return;
      if (targetLen >= 3 && shownLenRef.current < 3) { await wait(STEP); revealUpTo(3); }

      if (!alive()) return;
      if (targetLen >= 4 && shownLenRef.current < 4) { await wait(GAP); await wait(HEAD_TURN); revealUpTo(4); }

      if (!alive()) return;
      if (targetLen >= 5 && shownLenRef.current < 5) { await wait(GAP); await wait(HEAD_RIVER); revealUpTo(5); }

      if (!alive()) return;
      if (targetLen < shownLenRef.current) {
        setShownBoard(board.slice(0, targetLen));
        shownLenRef.current = targetLen;
      }
    })();

    return () => { runTokenRef.current++; };
  }, [digest, bothAllIn, board.length, gateOpen]);

  return shownBoard;
}
