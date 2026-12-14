import React from 'react';
import './DealerBadge.css';

type Props = {
  className?: string;
  style?: React.CSSProperties;
  /** hero 側なら 'pos-left'、villain 側なら 'pos-right' など、配置用の補助クラス */
  posClass?: string;
};

export const DealerBadge: React.FC<Props> = ({ className, style, posClass }) => {
  return (
    <div
      className={`dealer-layer pos-badges ${posClass ?? ''} ${className ?? ''}`}
      aria-hidden="true"
      style={{ position: 'absolute', inset: 0, ...style, pointerEvents: 'none' }}
    >
      <span className="badge badge-d">D</span>
    </div>
  );
};
