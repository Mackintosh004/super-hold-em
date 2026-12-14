import React from 'react';
import type { Card } from '../../types/game';
import './CommunityFlipCard.css';

type Props = {
  card: Card;
  variant?: 'flop' | 'turn' | 'river';
};

export const CommunityFlipCard: React.FC<Props> = ({ card, variant = 'flop' }) => {
  return (
    <div className={`flipwrap flip-${variant}`}>
      <div className="flipcard">
        <img
          className="face"
          src={`/cards/${card.rank}_${({
            '♠': 'spade', '♥': 'heart', '♦': 'diamond', '♣': 'club'
          } as const)[card.suit]}.png`}
          alt=""
          draggable={false}
        />
        <img className="back" src="/cards/back_navy_nomark.png" alt="" draggable={false} />
      </div>
    </div>
  );
};
