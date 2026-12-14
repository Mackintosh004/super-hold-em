import { useEffect, useMemo, useRef, useState } from 'react';
import type { Card, Snapshot } from '../types/game';

/** ========== 1) live 配列を “null 埋め + 安全コピー” ========== */
export function useSticky(live: Card[] | undefined, handCount: number) {
  // 3 枚に正規化（undefined は null に）
  const normalized = useMemo<(Card | null)[]>(
    () => [0, 1, 2].map(i => (live?.[i] ?? null)),
    [live?.[0], live?.[1], live?.[2]]
  );

  // ハンドをまたいだ “粘着” はここでは行わず、常に配列を返すだけにする
  // （iOS の読み込み遅延は FlipSlot 側で吸収）
  return normalized;
}

/** ========== 2) 公開ゲート判定（常に Hook として呼ばれる） ========== */
type GateArgs = {
  d: {
    stage: string;
    handCount: number;
    bothAllIn: boolean;
  };
  uiSnap: Snapshot | null | undefined;
  oppLatchedSticky: (Card | null)[]; // useSticky の戻り値
  boardFullyShownUI: boolean;
};
export function useGate({ d, uiSnap, boardFullyShownUI }: GateArgs) {
  // ルール：
  // - Fold は GameRoot 側で処理するので、ここでは基本 true に寄せる
  // - 両者オールイン時は、ショーダウン開始合図（boardFullyShownUI まで）待ち
  const open = useMemo(() => {
    if (!uiSnap) return false;
    if (d.bothAllIn) {
      return true;           // ← ここを即 true に（以前は boardFullyShownUI を待っていた）
    }
    return true;
  }, [uiSnap, d.bothAllIn /* boardFullyShownUI は参照しない */]);

  return open;
}

/** ========== 3) スロット単位の reveal フラグ管理 ========== */
type RevealArgs = {
  live: (Card | null)[];
  handCount: number;
  gateOpen: boolean;
  bothAllIn: boolean;
};
export function useReveal({ live, handCount, gateOpen }: RevealArgs) {
  // [c1, c2, c3] の公開状態
  const [revealed, setRevealed] = useState<[boolean, boolean, boolean]>([false, false, false]);

  // ハンドが変わったらリセット（固定の Hook 順）
  useEffect(() => {
    setRevealed([false, false, false]);
  }, [handCount]);

  // ゲートが開いたら順次公開（遅延は軽く）
  useEffect(() => {
    if (!gateOpen) return;

    const tids: number[] = [];
    const revealOne = (idx: 0 | 1 | 2, delay: number) => {
      const t = window.setTimeout(() => {
        setRevealed(prev => {
          if (prev[idx]) return prev;
          // カードがある/または null でも “裏から表” の状態遷移は行う（画像は Flip 側で調整）
          const next: [boolean, boolean, boolean] = [...prev] as any;
          next[idx] = true;
          return next;
        });
      }, delay);
      tids.push(t);
    };

    revealOne(0, 60);
    revealOne(1, 140);
    revealOne(2, 220);

    return () => tids.forEach(clearTimeout);
  }, [gateOpen, handCount]);

  // 表示用：live そのままを返す（Flip 側で “gate が閉じている間は裏” を描画）
  const latched = live;

  return { latched, revealed };
}

/** 互換：オブジェクト名前空間でも利用できるようにまとめてエクスポート */
export const useVillainShowdownReveal = {
  useSticky,
  useGate,
  useReveal,
};
