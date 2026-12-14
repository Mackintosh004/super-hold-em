import React from 'react';
import type { Seat } from '../../types/game';
import './ResultSheet.css';


type Props = {
  winnerLocal: Seat | 'split';
  heroName: string;
  villainName: string;
  onBackLobby: () => void;
};

export const ResultSheet: React.FC<Props> = ({ winnerLocal, heroName, villainName, onBackLobby }) => {
  const isHeroWin = winnerLocal === 'hero';
  const title =
    winnerLocal === 'split'
      ? 'Split Pot'
      : `Winner: ${isHeroWin ? heroName : villainName}`;

  return (
    <>
      <div className="result-backdrop" aria-hidden="true" />
      <div className="raise-sheet result" role="dialog" aria-modal="true" aria-label="Result">
        <div className="sheet sheet-result" onClick={(e) => e.stopPropagation()}>
          <div className="result-body">
            <h2 className={`title ${winnerLocal === 'split' ? '' : isHeroWin ? 'hero-win' : 'villain-win'}`}>
              {title}
            </h2>
            <div className="result-spacer" />
            <button className="btn cta result-back" onClick={onBackLobby}>
              ロビーに戻る
            </button>
          </div>
        </div>
      </div>
    </>
  );
};
