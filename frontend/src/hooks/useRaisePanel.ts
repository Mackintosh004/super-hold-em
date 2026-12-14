// src/hooks/useRaisePanel.ts
import { useState } from 'react';

export function useRaisePanel(
  d: {
    isMyTurn: boolean;
    toCall: number;
    minRaise: number;
    maxAbs: number;
    bb: number;
    heroBet: number;
    heroStack: number;
    villainBet: number;
  },
  // ↓ 互換のため残すが“判定には使わない”（GameRoot が一本化）
  pending: boolean,
  bankrupt: boolean,
  isFlying: boolean,
  emitAction: (p: any) => void,
  /** ★ ActionBar と同一の可視ゲート（唯一の外部ゲート） */
  canShowButtons: boolean = true,
) {
  const [isRaiseOpen, setIsRaiseOpen] = useState(false);
  const [customRaise, setCustomRaise] = useState<string>('');

  // ── ✅ 判定は canShowButtons のみ。独自の再判定はしない ──
  // （GameRoot 側で d.isMyTurn / pending / locks まで織り込み済み）
  const canInteract = Boolean(canShowButtons);

  const myMaxTotalAbs = Math.max(0, (d.heroBet ?? 0) + (d.heroStack ?? 0));
  const effectiveMaxAbs = Math.min(d.maxAbs, myMaxTotalAbs);

  const isBetSpot = d.toCall === 0;
  const heroBet = Number(d.heroBet ?? 0);
  const villainBet = Number(d.villainBet ?? 0);
  const tableTop = Math.max(heroBet, villainBet);       // “〜に上げる”の基準
  const baseBet  = Math.min(heroBet, villainBet);       // 前回ベット
  const lastRaiseInc = Math.max(tableTop - baseBet, d.bb || 0);
  const serverMinAbs = Number(d.minRaise || 0);

  // ベット/レイズの下限
  const minBetAbs = Math.max(d.bb, serverMinAbs);                     // ベットスポット
  const minReraiseToAbs = Math.max(serverMinAbs, tableTop + lastRaiseInc); // リレイズスポット
  const lowerBoundAbs = isBetSpot ? minBetAbs : minReraiseToAbs;

  const parsed = Number(customRaise);
  const commitValue = Number.isFinite(parsed)
    ? Math.min(Math.max(parsed, lowerBoundAbs), effectiveMaxAbs)
    : NaN;

  // 確定ボタン活性：開いていて数値OK＆下限OK＆canInteract
  const canConfirm =
    isRaiseOpen && canInteract && Number.isFinite(parsed) && commitValue >= d.minRaise;

  const commitRaise = (rawAmount: number | 'ALLIN') => {
    if (!canInteract) return;

    if (rawAmount === 'ALLIN') {
      if (d.toCall > 0 && d.heroStack <= d.toCall) {
        emitAction({ type: 'call' });
      } else {
        const abs = d.maxAbs;
        if (!Number.isFinite(abs) || abs <= 0) return;
        emitAction({ type: 'raise', amount: abs });
      }
      setIsRaiseOpen(false);
      setCustomRaise('');
      return;
    }

    const abs = rawAmount;
    if (!Number.isFinite(abs) || abs < lowerBoundAbs) return;
    emitAction({ type: 'raise', amount: abs });
    setIsRaiseOpen(false);
    setCustomRaise('');
  };

  const onClickRaiseMain = () => {
    if (!canInteract) return;
    if (!isRaiseOpen) {
      setIsRaiseOpen(true);
      setCustomRaise(String(Math.min(lowerBoundAbs, effectiveMaxAbs)));
    } else if (canConfirm) {
      commitRaise(commitValue);
    }
  };

  const quickRaiseMul = (mul: number, commit?: boolean) => {
    if (!canInteract) return;
    const oppBet = Number(d.villainBet ?? 0);
    const targetTo = Math.round(oppBet * mul);
    const clamped = Math.min(Math.max(targetTo, lowerBoundAbs), effectiveMaxAbs);
    setCustomRaise(String(clamped));
    if (commit) commitRaise(clamped);
  };

  const quickBetFrac = (frac: number, potBase: number, commit?: boolean) => {
    if (!canInteract) return;
    const target = Math.max(lowerBoundAbs, Math.round(potBase * frac));
    const clamped = Math.min(target, effectiveMaxAbs);
    setCustomRaise(String(clamped));
    if (commit) commitRaise(clamped);
  };

  return {
    isRaiseOpen, setIsRaiseOpen,
    customRaise, setCustomRaise,
    canConfirm, commitValue,
    commitRaise, onClickRaiseMain,
    quickRaiseMul, quickBetFrac,
  };
}
