import React from 'react';
import './Seat.css';

type Props = {
  id: 'hero' | 'villain';
  name: string;
  stack: number;
  /** 座標: left/top を % で指定（posOnEllipse の結果を渡す） */
  pos: { left: string; top: string };
  /** hand エリアの中身（Hero: PlayingCardImage×3、Villain: VillainFlipSlot×3 など） */
  children: React.ReactNode;
  /** 名前やスタックの微調整（旧実装互換） */
  nameShift?: { x?: number; y?: number };
  stackShift?: { x?: number; y?: number };
  className?: string;
};

export const Seat: React.FC<Props> = ({
  id, name, stack, pos, children, nameShift, stackShift, className,
}) => {
  const isHero = id === 'hero';
  const nameX = nameShift?.x ?? -27;
  const nameY = nameShift?.y ?? 0;
  const stackX = stackShift?.x ?? (isHero ? 24 : 27);
  const stackY = stackShift?.y ?? 0;

  return (
    <div className={`seat ${isHero ? 'hero' : 'villain'} ${className ?? ''}`} style={{ left: pos.left, top: pos.top }}>
      <div className="seat-body">
        <div className="seat-hand">{children}</div>
        <div className="seat-meta">
          <div className="seat-name" style={{ transform: `translate(${nameX}px, ${nameY}px)` }}>{name}</div>
          <div className="seat-stack" style={{ transform: `translate(${stackX}px, ${stackY}px)` }}>{stack}</div>
        </div>
      </div>
    </div>
  );
};
