import React, { useMemo } from 'react';
import type { Card } from '../types/game';
import { PlayingCardImage } from '../components/table/PlayingCardImage';
import './FlopSpread.css';

// ※ パスはあなたの構成に合わせて調整してください
//   - CRA/Vite の一般的な構成なら src/assets 配下など
import backCard from '../../public/cards/back_navy_nomark.png';

type Props = {
  /** 左→中央→右 の順で3枚 */
  cards: [Card, Card, Card];
  /** アニメ全体の長さ（ms） */
  durationMs?: number;
  /** 左・中央・右の間隔（px） */
  gapPx?: number;
  /** 1枚ごとのディレイ（ms） */
  staggerMs?: number;
  /** 横幅px（カードの幅）: PlayingCardImage に合わせて調整 */
  cardWidthPx?: number;
  /** 高さpx（カードの高さ） */
  cardHeightPx?: number;
};

export const FlopSpread: React.FC<Props> = ({
  cards,
  durationMs = 700,
  gapPx = 110,
  staggerMs = 90,
  cardWidthPx = 58,
  cardHeightPx = 84,
}) => {
  const targets = useMemo(() => [-gapPx, 0, gapPx], [gapPx]);

  return (
    <div
      className="flop-spread"
      style={{
        perspective: 800,
        width: cardWidthPx + gapPx * 2,
        height: cardHeightPx,
      }}
      aria-label="flop-spread"
    >
      {cards.map((c, i) => {
        const delay = i * staggerMs;
        const tx = targets[i];

        return (
          <div
            key={`${c.rank}${c.suit}`}
            className="flop-card3d anim-spread-flip"
            style={
              {
                transformStyle: 'preserve-3d',
                '--tx': `${tx}px`,
                '--animDur': `${durationMs}ms`,
                '--animDelay': `${delay}ms`,
                width: `${cardWidthPx}px`,
                height: `${cardHeightPx}px`,
              } as React.CSSProperties
            }
          >
            {/* 裏面（開始時に見える面） */}
            <div className="face back">
              {/* 画像のにじみ・ズレ防止のため 100% フィット & block、ドラッグ無効 */}
              <img
                src={backCard}
                alt=""
                className="card-back-img"
                draggable={false}
              />
            </div>

            {/* 表面（回転で現れる面） */}
            <div className="face front">
              {/* 表も枠いっぱいにフィット（CSS側で size:100% 指定） */}
              <PlayingCardImage rank={c.rank} suit={c.suit as any} back={false} />
            </div>
          </div>
        );
      })}
    </div>
  );
};
