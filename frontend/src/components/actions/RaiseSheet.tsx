import React from 'react';
import { createPortal } from 'react-dom';
import './RaiseSheet.css';

type QuickOps = {
  betFrac: (frac: number, potBase: number, commit?: boolean) => void;
  raiseMul: (mul: number, commit?: boolean) => void;
  allin: () => void;
};

type Props = {
  open: boolean;
  toCall: number;
  canConfirm: boolean;
  commitValue: number;
  setOpen: (b: boolean) => void;
  setCustomRaise: (v: string) => void;
  quickOps: QuickOps;
  onConfirm: () => void;
  minAbs: number;
  maxAbs: number;
  bb: number;
  heroBet: number;
  heroStack: number;
  potBase: number;
  potNow: number;
};

export const RaiseSheet: React.FC<Props> = ({
  open,
  toCall,
  canConfirm,
  commitValue,
  setOpen,
  setCustomRaise,
  quickOps,
  onConfirm,
  minAbs,
  maxAbs,
  bb,
  heroBet,
  heroStack,
  potBase,
  potNow,
}) => {
  if (!open) return null;

  const sliderMin = 0;
  const sliderMax = Math.max(0, Math.max(0, maxAbs) - Math.max(0, minAbs));
  const sliderVal = Math.max(0, Math.min(sliderMax, Math.round(commitValue - minAbs)));
  const step = Math.max(1, Math.floor(bb / 2));

  const onSlider = (e: React.ChangeEvent<HTMLInputElement>) => {
    const delta = Number(e.target.value) || 0;
    const abs = Math.min(Math.max(minAbs + delta, minAbs), maxAbs);
    setCustomRaise(String(abs));
  };

  const close = () => setOpen(false);

  const body = (
    // ← バックドロップ要素は廃止。コンテナ全体で外側クリックを受ける
    <div
      className="raise-sheet"
      role="dialog"
      aria-modal="true"
      aria-label={`${toCall === 0 ? 'Bet' : 'Raise'} Panel`}
      onClick={close}
      style={{ zIndex: 1001 }}
    >
      <div className="sheet" onClick={(e) => e.stopPropagation()}>
        <div className="raise-panel">
          {/* 右カラム：クイック */}
          <div className="col col-right">
            <div className="quick">
              {toCall === 0 ? (
                <>
                  <button className="btn" onClick={() => quickOps.betFrac(1 / 3, Math.max(0, potNow))}>1/3</button>
                  <button className="btn" onClick={() => quickOps.betFrac(1 / 2, Math.max(0, potNow))}>1/2</button>
                  <button className="btn" onClick={() => quickOps.betFrac(2 / 3, Math.max(0, potNow))}>2/3</button>
                  <button className="btn" onClick={quickOps.allin} title="スタックをすべて投入（All-in）">ALLIN</button>
                </>
              ) : (
                <>
                  <button className="btn" onClick={() => quickOps.raiseMul(2)}>x2</button>
                  <button className="btn" onClick={() => quickOps.raiseMul(3)}>x3</button>
                  <button className="btn" onClick={() => quickOps.raiseMul(4)}>x4</button>
                  <button className="btn" onClick={quickOps.allin} title="スタックをすべて投入（All-in）">ALLIN</button>
                </>
              )}
            </div>

            <div className="row-actions">
              <button className="btn ghost" onClick={close}>Cancel</button>
              <button className="btn cta" disabled={!canConfirm} onClick={onConfirm}>
                {toCall === 0 ? 'Bet' : 'Raise'}
              </button>
            </div>
          </div>

          {/* 左カラム：金額 + スライダー */}
          <div className="col col-slider">
            <div className="amount">{Number(commitValue).toString()}</div>
            <div className="slider-wrap">
              <input
                type="range"
                min={sliderMin}
                max={sliderMax}
                step={step}
                value={sliderVal}
                onChange={onSlider}
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );

  return createPortal(body, document.body);
};
