import React from 'react';
import { createPortal } from 'react-dom';
import type { Seat } from '../../types/game';
import './ChipOverlay.css';

type Fly = { to: 'hero' | 'villain' | 'split'; pot: number; key: number; ms?: number };

type Props = {
  fly: Fly;
  /** seat への到達座標を style 変数で返す（GameRoot 側から注入） */
  toCenter: (seat: Seat, ms?: number) => React.CSSProperties;
};

export const ChipOverlay: React.FC<Props> = ({ fly, toCenter }) => {
  if (!fly) return null;

  // ★ マウント先を `.felt-clip` → `.felt` に変更（seat-hand より前面に出す）
  const felt = document.querySelector('.felt');
  if (!felt) return null;

  const half = Math.floor(fly.pot / 2);
  const rest = fly.pot - half;

  const body = (
    <div
      className="chip-overlay"
      style={
        {
          // 出発＝ポット位置：フェルト中心(50%,50%) + POTバッジの translateY(=50px)
          ['--from-left' as any]: '50%',
          ['--from-top'  as any]: '50%',
          ['--from-dy'   as any]: '50px',
        } as React.CSSProperties
      }
    >
      {fly.to === 'split' ? (
        <>
          <div className="chip-fly" style={toCenter('hero', fly.ms)}>
            <div className="chip-stack">+{half}</div>
          </div>
          <div className="chip-fly" style={toCenter('villain', fly.ms)}>
            <div className="chip-stack">+{rest}</div>
          </div>
        </>
      ) : (
        <div className="chip-fly" style={toCenter(fly.to, fly.ms)}>
          <div className="chip-stack">+{fly.pot}</div>
        </div>
      )}
    </div>
  );

  return createPortal(body, felt);
};
