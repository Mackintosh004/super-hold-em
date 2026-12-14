// src/components/actions/ActionBar.tsx
import React from 'react';
import './ActionBar.css';

type Props = {
  /** これだけで表示/非表示を決める */
  canShowButtons: boolean;
  canActBasic: boolean;
  canActRaise: boolean;
  toCall?: number;
  onFold: () => void;
  onCheckCall: () => void;
  onOpenRaise: () => void;
  isPotFlying?: boolean;
};

export const ActionBar: React.FC<Props> = ({
  canShowButtons,
  canActBasic,
  canActRaise,
  toCall = 0,
  onFold,
  onCheckCall,
  onOpenRaise,
  isPotFlying,
}) => {
  if (!canShowButtons) return null;

  const isBetSpot = toCall === 0;
  const titleMain = isBetSpot ? 'Bet' : 'Raise';

  // ★ 追加：自分の手番かどうか（行動可能＝白い明りON）
  const isMyTurn = canActBasic || canActRaise;

  return (
    <div
      className={`actions-row is-active ${isMyTurn ? 'is-myturn' : ''}`}
      aria-hidden={!canShowButtons}
    >
      {/* Fold（赤アウトラインのまま） */}
      <button className="btn ghost danger" disabled={!canActBasic} onClick={onFold}>
        Fold
      </button>

      {/* Check / Call → 青枠 */}
      <button className="btn outline primary" disabled={!canActBasic} onClick={onCheckCall}>
        {toCall > 0 ? 'Call' : 'Check'}
      </button>

      {/* Bet / Raise → 緑枠 */}
      <div className="raise-wrap">
        <button
          className="btn outline success"
          onClick={onOpenRaise}
          disabled={!canActRaise}
          aria-expanded={false}
          title={isPotFlying ? 'Chips are moving…' : undefined}
        >
          {titleMain}
        </button>
      </div>
    </div>
  );
};
