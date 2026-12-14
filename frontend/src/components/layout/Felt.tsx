import React from 'react';
import type { Card, Seat } from '../../types/game';
import './Felt.css';

import { PotBadge } from '../table/PotBadge';
import { BetBadge } from '../table/BetBadge';
import { PlayingCardImage } from '../table/PlayingCardImage';
import { DealerBadge } from '../table/DealerBadge';
import { CommunityFlipCard } from '../table/CommunityFlipCard';
import { VillainFlipSlot } from '../table/VillainFlipSlot';

// ★ 追加：アニメフラグ型
import type { AnimFlags } from '../../animations/types';

type PlayerView = {
  id: string;
  name: string;
  stack: number;
  bet: number;
  hand: Card[];
  isHero: boolean;
};

type VillainShow = {
  gateOpen: boolean;
  latched: (Card | null)[];
  revealed: [boolean, boolean, boolean];
};

type Props = {
  players: PlayerView[];
  angles: number[];
  dealerIdx: number;
  handCount: number;

  // Pot
  potValue: number;
  potMasked: boolean;

  // Fold 中、ベット表示のマスク
  foldMaskHand: number | null;
  currentHc: number;

  // Board
  shownBoard: Card[];

  // Villain の公開演出
  villainShow: VillainShow;

  // ★ 追加：アニメーションフラグ（任意）
  animFlags?: AnimFlags;
};

/** ★ 変更：フロップの data-属性は常に付けない（= アニメ無効） */
const toDataAttrs = (flags?: AnimFlags) => ({
  'data-hand-dealing': flags?.handDealing ? '1' : undefined,
  'data-flop-revealing': undefined, // <-- ここでフロップのアニメトリガを完全無効化
  'data-turn-revealing': flags?.boardTurnRevealing ? '1' : undefined,
  'data-river-revealing': flags?.boardRiverRevealing ? '1' : undefined,
  'data-showdown-revealing': flags?.showdownRevealing ? '1' : undefined,
  'data-dealer-moving': flags?.dealerMoving ? '1' : undefined,
});

const posOnEllipse = (angleDeg: number, a = 45, b = 38) => {
  const rad = (angleDeg * Math.PI) / 180;
  const x = 50 + a * Math.cos(rad);
  const y = 50 + b * Math.sin(rad);
  return { left: `${x}%`, top: `${y}%` };
};

export const Felt: React.FC<Props> = ({
  players,
  angles,
  dealerIdx,
  handCount,
  potValue,
  potMasked,
  foldMaskHand,
  currentHc,
  shownBoard,
  villainShow,
  animFlags,
}) => {
  const heroIndex = 0;

  const betShift = (isHero: boolean) => ({ x: -23, y: isHero ? -15 : 0 });
  const dealerShift = (isVillainSide: boolean) => ({ x: isVillainSide ? 90 : -90, y: isVillainSide ? 0 : -20 });

  const heroSlots = (arr: Card[], need = 3) => {
    const a = (arr ?? []).slice(0, need);
    while (a.length < need) a.push(undefined as any);
    return a as (Card | undefined)[];
  };
  const villainSlots = (arr: (Card | null)[], need = 3) => {
    const a = (arr ?? []).slice(0, need);
    while (a.length < need) a.push(null);
    return a as (Card | null)[];
  };

  return (
    <div className="mid">
      {/* ★ ルート .felt に data-属性を付与 */}
      <div className="felt" style={{ position: 'relative' }} {...toDataAttrs(animFlags)}>
        <div className="felt-clip">
          {/* Pot */}
          <div className="abs center">
            <div
              className={`pot-badge ${potMasked ? 'is-transparent' : ''}`}
              aria-hidden={false}
              style={{ transform: 'translate(0px, 50px)' }}
            >
              <PotBadge amount={potMasked ? 0 : potValue} />
            </div>
          </div>

          {/* BetBadge + DealerBadge */}
          {players.map((p, i) => {
            const a = angles[i];
            const r = posOnEllipse(a, 28, 22);
            const isDealerSeat = i === dealerIdx;
            const isHeroSeat = i === heroIndex;
            const isVillainSeat = !isHeroSeat;

            const bshift = betShift(isHeroSeat);
            const dshift = dealerShift(isVillainSeat);

            const isMaskedThisHand =
              foldMaskHand !== null && currentHc === foldMaskHand;

            return (
              <div key={`bet-anchor-${i}`} className="abs bet-anchor" style={{ ...r, zIndex: isVillainSeat ? 16 : 14 }}>
                <div
                  className="bet-layer"
                  style={{ position: 'absolute', inset: 0, transform: `translate(${bshift.x}px, ${bshift.y}px)` }}
                >
                  <div className={`bet-mask-wrap ${isMaskedThisHand ? 'is-transparent' : ''}`}>
                    <BetBadge amount={p.bet} />
                  </div>
                </div>

                {isDealerSeat && (
                  <div
                    className={`dealer-layer pos-badges ${isHeroSeat ? 'pos-left' : 'pos-right'}`}
                    aria-hidden="true"
                    style={{
                      position: 'absolute',
                      inset: 0,
                      transform: `translate(${dshift.x}px, ${dshift.y}px)`,
                      zIndex: isVillainSeat ? 17 : 10,
                      pointerEvents: 'none',
                    }}
                  >
                    <DealerBadge />
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Rim: 座席（手札 / 名前 / スタック） */}
        <div className="rim-layer">
          {players.map((p, i) => {
            const a = angles[i];
            const pos = posOnEllipse(a, 46, 39);
            const isHero = !!p.isHero;

            const nameShift = isHero ? { x: -27, y: 0 } : { x: -27, y: 0 };
            const stackShift = isHero ? { x: 24, y: 0 } : { x: 27, y: 0 };

            return (
              <div key={p.id} className={`seat ${isHero ? 'hero' : 'villain'}`} style={{ left: pos.left, top: pos.top }}>
                <div className="seat-body">
                  <div className="seat-hand">
                    {isHero
                      ? heroSlots(p.hand).map((c, idx) => (
                          <PlayingCardImage
                            key={`${p.id}-slot-${idx}`}
                            rank={c?.rank}
                            suit={c?.suit as any}
                            back={!c}
                          />
                        ))
                      : villainSlots(villainShow.latched).map((_, idx) => {
                          const allow = villainShow.gateOpen && !(foldMaskHand !== null && currentHc === foldMaskHand);
                          return (
                            <VillainFlipSlot
                              key={`${p.id}-slot-${idx}-h${handCount}`}
                              card={allow ? (villainShow.latched[idx] || null) : null}
                              revealed={allow && Boolean(villainShow.revealed[idx])}
                              handKey={handCount}
                            />
                          );
                        })}
                  </div>

                  <div className="seat-meta">
                    <div className="seat-name" style={{ transform: `translate(${nameShift.x}px, ${nameShift.y}px)` }}>
                      {p.name}
                    </div>
                    <div className="seat-stack" style={{ transform: `translate(${stackShift.x}px, ${stackShift.y}px)` }}>
                      {p.stack}
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Community cards */}
        <div className="abs community">
          <div className="board">
            {shownBoard.map((c, idx) => {
              const isFlop = idx < 3;
              const variant: 'flop' | 'turn' | 'river' = isFlop ? 'flop' : idx === 3 ? 'turn' : 'river';
              const k = `${c.rank}${c.suit}`;
              return (
                <div key={k} className="card">
                  <div className="cc-frame">
                    {/* ★ 変更：フロップは静止表示（アニメ無し） */}
                    {isFlop ? (
                      <PlayingCardImage rank={c.rank} suit={c.suit as any} back={false} />
                    ) : (
                      <CommunityFlipCard card={c} variant={variant} />
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
