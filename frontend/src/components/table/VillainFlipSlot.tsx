import React, { useEffect, useRef, useState } from 'react';
import type { Card, Suit } from '../../types/game';
import './VillainFlipSlot.css';

const suitToName = (s: Suit | undefined) =>
  s === '♠' ? 'spade' : s === '♥' ? 'heart' : s === '♦' ? 'diamond' : s === '♣' ? 'club' : '';

/** rank の命名が "10" か "T" かで切り替えたい場合に調整 */
const rankToName = (r?: string) => {
  if (!r) return '';
  // return r === '10' ? 'T' : r;   // アセットが "T_spade.png" 形式ならこちら
  return r;                          // "10_spade.png" 形式ならこのまま
};

type Props = {
  card?: Card | null;   // ゲート閉鎖中は null を渡す
  revealed: boolean;    // “公開OK”かつスロット単位で reveal されたら true
  handKey: number;      // ハンドごとにキーを変える（同ハンド中は sticky）
  className?: string;
};

export const VillainFlipSlot: React.FC<Props> = ({ card, revealed, handKey, className }) => {
  const BACK_SRC = "/cards/back_navy_nomark.png";

  // 初期は透明 face を使い、裏→表の反転直後に“裏絵が表に見える”問題を避ける
  const [faceSrc, setFaceSrc] = useState<string>('');
  const [loaded, setLoaded] = useState(false);

  const latchedKey = `${rankToName(card?.rank)}_${suitToName(card?.suit)}`;

  // 一度公開したかを保持（ハンドが変わったらリセット）
  const shownOnceRef = useRef<{ key: number; shown: boolean }>({ key: handKey, shown: false });
  useEffect(() => {
    if (shownOnceRef.current.key !== handKey) {
      shownOnceRef.current = { key: handKey, shown: false };
      setFaceSrc('');
      setLoaded(false);
    }
  }, [handKey]);

  // カード切替時の初期化
  useEffect(() => {
    if (shownOnceRef.current.shown) return;
    setFaceSrc('');
    setLoaded(false);
  }, [latchedKey]);

  // reveal されたら即 faceSrc を目的の src に設定 → 読み込み完了で loaded を立てる
  useEffect(() => {
    if (shownOnceRef.current.shown) return;
    if (!revealed || !card) return;

    const src = `/cards/${rankToName(card.rank)}_${suitToName(card.suit)}.png`;

    setFaceSrc(src);

    const img = new Image();
    img.onload = () => setLoaded(true);
    img.onerror = () => setLoaded(true);
    img.src = src;

    // iOS で onload が遅延/無視される保険
    const tid = window.setTimeout(() => setLoaded(true), 120);
    return () => { window.clearTimeout(tid); img.onload = null; img.onerror = null; };
  }, [revealed, latchedKey, card]);

  // “flip 完了扱い”は loaded が立ってから
  if (revealed && loaded && !shownOnceRef.current.shown) {
    shownOnceRef.current.shown = true;
  }

  const isRevealedNow = shownOnceRef.current.shown;

  return (
    <div className={`flipwrap seat-card ${className ?? ''}`}>
      <div
        className={`flipcard ${isRevealedNow ? 'is-revealed' : ''}`}
        data-revealed={isRevealedNow ? 1 : 0}
        data-sticky-revealed={shownOnceRef.current.shown ? 1 : 0}
        style={{ ['--ry' as any]: isRevealedNow ? '180deg' : '0deg' } as React.CSSProperties}
      >
        <img
          className="face card-img"
          src={faceSrc || "/cards/transparent.png"}
          alt=""
          draggable={false}
          style={{ opacity: isRevealedNow ? 1 : 0, transition: 'opacity 280ms ease' }}
        />
        <img
          className="back card-img"
          src={BACK_SRC}
          alt=""
          draggable={false}
          style={{ opacity: isRevealedNow ? 0 : 1, transition: 'opacity 280ms ease' }}
        />
      </div>
    </div>
  );
};
