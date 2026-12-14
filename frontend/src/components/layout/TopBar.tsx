import React from 'react';
import './TopBar.css';

type Props = {
  bb: number;
  blindUpEveryHands: number;
  handCount: number;
  stage: string; // 'preflop' | 'flop' | 'turn' | 'river' | 'showdown' など
};

export const TopBar: React.FC<Props> = ({ bb, blindUpEveryHands, handCount, stage }) => {
  return (
    <div className="topbar">
      <div className="stat">
        <span className="label">BB</span>
        <span className="val">{bb}</span>
      </div>
      <div className="stat">
        <span className="label">Blind Up</span>
        <span className="val">{blindUpEveryHands} hands</span>
      </div>
      <div className="stat">
        <span className="label">Hand / Stage</span>
        <span className="val">{handCount} / {stage}</span>
      </div>
    </div>
  );
};
