// src/GameRoot.tsx
/**
 * 画面全体の“司令塔”。
 * - ルーティングから sessionId / playerName を確定
 * - ソケット購読（SSOT）→ UI派生（useDerived）
 * - ボード段階公開 / ショーダウンFSM / 飛翔アニメの調停
 * - Fold決済の“ゆらぎ”を吸収（凍結・ラッチ・表示マスク）
 * - アクション可否のゲーティングと Raise パネル連携
 */

import { useEffect, useMemo, useRef, useState, useCallback } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';

// ==== API / Hooks / Components ====
import { useSocketGame } from './api/socketGame';
import { useDerived } from './hooks/useDerived';
import { useBoardReveal } from './hooks/useBoardReveal';
import { useRevealLock } from './hooks/useRevealLock';
import { useVillainShowdownReveal } from './hooks/useVillainShowdownReveal';
import { useShowdownFlyFSM } from './hooks/useShowdownFlyFSM';
import { useRaisePanel } from './hooks/useRaisePanel';

import { TopBar } from './components/layout/TopBar';
import { Felt } from './components/layout/Felt';
import { ChipOverlay } from './components/overlays/ChipOverlay';
import { ResultSheet } from './components/overlays/ResultSheet';
import { ActionBar } from './components/actions/ActionBar';
import { RaiseSheet } from './components/actions/RaiseSheet';

import { toLocalSeat } from './components/utils/seat';
import { posOnEllipse, seatAngles } from './components/utils/pos';

import type {
  Snapshot,
  Seat,
  Card,
  ShowdownPhase,
} from './types/game';
import './Game.css';
import { createPortal } from 'react-dom';

// ==== 追加: アニメオーケストレーター ====
import { AnimOrchestrator } from './animations/orchestrator';
import type { AnimFlags } from './animations/types';

// ==== 定数（UIタイミング） ====
const UI_SPEED = { showdownHoldMs: 1000 } as const;

const CHIP_FLY_MOVE_MS = 500;
const CHIP_FLY_LINGER_MS = 1400;
const CHIP_FLY_MS_DEFAULT = CHIP_FLY_MOVE_MS + CHIP_FLY_LINGER_MS;
const FLY_MS_FAST = 900;
const PADDING_AFTER_FLY_MS = 60;
const ALLIN_PRE_FLY_MS = 900; // ★ ALL-INで“必ず”入れる前置ウェイト
const MIN_OVERLAY_VISIBLE_MS = 400;

const SHOWDOWN_PRE_FLY_HOLD = {
  normal: 1400,   // 通常ショーダウン：勝敗を見せる間
  allin: 1000,    // ALL-IN：めくり演出が長いので少し短め（明示遅延と合わせて使う）
} as const;

const NEXT_HAND_WAIT = {
  fold: 500,      // Fold後はサクサク次へ
  showdown: 1400, // 通常ショーダウン後：余韻あり
  allin: 1600,    // ALL-IN後：もう少し長め
} as const;

const POT_FLY_MS = {
  showdown: 1100, // 見え方の好みに合わせて調整可
  allin: 1300,
} as const;

const FOLD_INTRO_HOLD_MS = 120;
const CHIP_FLY_MS_FOLD = CHIP_FLY_MS_DEFAULT;
const FOLD_PADDING_MS = PADDING_AFTER_FLY_MS;

// === ルーターのクエリから sid を取り出す小道具 ===
function useSidFromQuery() {
  const loc = useLocation();
  return useMemo(() => {
    const q = new URLSearchParams(loc.search);
    return q.get('sid') || undefined;
  }, [loc.search]);
}

// === ブレークポイントを超えたら is-mobile を切り替える ===
function useIsMobile(bp = 768) {
  const [isMobile, setIsMobile] = useState(() => window.matchMedia?.(`(max-width:${bp}px)`).matches ?? false);
  useEffect(() => {
    const m = window.matchMedia?.(`(max-width:${bp}px)`);
    if (!m) return;
    const on = (e: MediaQueryListEvent) => setIsMobile(e.matches);
    m.addEventListener?.('change', on);
    setIsMobile(m.matches);
    return () => m.removeEventListener?.('change', on);
  }, [bp]);
  return isMobile;
}

export default function GameRoot() {
  type ActedGate = { hc: number; acted: boolean };

  // --- 一度だけ：自動翻訳による UI ラベル変化を抑止 ---
  useEffect(() => {
    document.documentElement.setAttribute('lang', 'ja');
    document.documentElement.setAttribute('translate', 'no');
    document.documentElement.classList.add('notranslate');
    document.body?.classList.add('notranslate');
    const exists = document.head.querySelector('meta[name="google"][content="notranslate"]');
    if (!exists) {
      const meta = document.createElement('meta');
      meta.setAttribute('name', 'google');
      meta.setAttribute('content', 'notranslate');
      document.head.appendChild(meta);
    }
  }, []);

  // --- ルーティング由来のセッション/プレイヤー識別 ---
  const nav = useNavigate();
  const { name } = useParams();
  const location = useLocation() as { state?: { sessionId?: string; playerName?: string } };
  const sidFromQuery = useSidFromQuery();

  useEffect(() => { if (sidFromQuery) sessionStorage.setItem('sid', sidFromQuery); }, [sidFromQuery]);

  const sessionId = useMemo(() => {
    return sidFromQuery || location.state?.sessionId || sessionStorage.getItem('sid') || undefined;
  }, [sidFromQuery, location.state]);

  const playerName = useMemo(() => {
    const nm = location.state?.playerName || sessionStorage.getItem('playerName') || (name ? decodeURIComponent(name) : 'You');
    sessionStorage.setItem('playerName', nm);
    return nm;
  }, [location.state, name]);

  // === ソケット接続（SSOT：Single Source of Truth を受信） ===
  const {
    snapshot,
    pending,
    emitAction,
    emitReadyNext,
    emitPayoutDone,
  } = useSocketGame(sessionId);

  // ====== Freeze/Queue 管理 ======
  const [renderSnap, setRenderSnap] = useState<Snapshot | null>(null);
  const freezeUntilRef = useRef(0);
  const queuedSnapRef = useRef<Snapshot | null>(null);
  const now = () => Date.now();

  const freezeFor = (ms: number) => {
    freezeUntilRef.current = Math.max(freezeUntilRef.current, now() + Math.max(0, ms));
  };

  const releaseFreezeAndApplyQueued = () => {
    if (now() < freezeUntilRef.current) return;
    freezeUntilRef.current = 0;
    if (queuedSnapRef.current) {
      setRenderSnap(queuedSnapRef.current);
      queuedSnapRef.current = null;
    }
  };

  // snapshot の適用（凍結中はキューへ）
  const prevSnapForFoldRef = useRef<Snapshot | null>(null);
  useEffect(() => {
    if (!snapshot) { setRenderSnap(snapshot); return; }
    if (now() < freezeUntilRef.current) {
      queuedSnapRef.current = snapshot;
      const remain = Math.max(0, freezeUntilRef.current - now());
      window.setTimeout(releaseFreezeAndApplyQueued, remain + 4);
      return;
    }
    prevSnapForFoldRef.current = renderSnap ?? snapshot;
    setRenderSnap(snapshot);
  }, [snapshot?.serverSeq]); // ★ serverSeq

  // === SSOT -> UI 派生 ===
  const uiSnap = renderSnap ?? snapshot;
  const d = useDerived(uiSnap, playerName);

  // ==== 追加: アニメ orchestrator（flags は Felt に渡す） ====
  const [animFlags, setAnimFlags] = useState<AnimFlags>({});
  const animRef = useRef<AnimOrchestrator | null>(null);
  if (!animRef.current) animRef.current = new AnimOrchestrator(setAnimFlags);

  // ===== 送信直後ローカル抑止（serverSeq が進むまでボタンを再点灯させない） =====
  const [actedAtSeq, setActedAtSeq] = useState<number | null>(null);
  useEffect(() => {
    if (actedAtSeq !== null && (uiSnap?.serverSeq ?? 0) > actedAtSeq) setActedAtSeq(null);
  }, [uiSnap?.serverSeq, actedAtSeq]); // ★ serverSeq

  // === Board 段階公開 ===
  const [gateOpenBoardState, setGateOpenBoardState] = useState<boolean>(() => !d.bothAllIn);
  const shownBoard = useBoardReveal(uiSnap?.board ?? [], d.bothAllIn, gateOpenBoardState, d.bothAllIn ? 1500 : undefined);
  const boardFullyShownUI = (uiSnap?.board?.length ?? 0) ? (shownBoard.length === (uiSnap?.board?.length ?? 0)) : true;

  // === Showdown/Fly FSM ===
  const [fly, setFly] = useState<{ to: 'hero' | 'villain' | 'split'; pot: number; key: number; ms?: number } | null>(null);
  const [hidePotUntilHand, setHidePotUntilHand] = useState<number | null>(null);
  const [potMaskHand, setPotMaskHand] = useState<number | null>(null);
  const [foldMaskHand, setFoldMaskHand] = useState<number | null>(null);
  const lastNonZeroPotRef = useRef<{ amount: number; hc: number }>({ amount: 0, hc: -1 });
  const prevPotRef = useRef(0);
  const showdownFlySentRef = useRef<{ hc: number | null; sent: boolean }>({ hc: null, sent: false });
  const nextHandArmedRef = useRef<{ hc: number; fired: boolean }>({ hc: -1, fired: false });
  const armNextHand = (hc: number) => {
    if (nextHandArmedRef.current.hc !== hc) nextHandArmedRef.current = { hc, fired: false };
  };
  const fireNextHandOnce = (hc: number, fn: () => void) => {
    if (nextHandArmedRef.current.hc !== hc) nextHandArmedRef.current = { hc, fired: false };
    if (nextHandArmedRef.current.fired) return;
    nextHandArmedRef.current.fired = true;
    fn();
  };

  // pot の追跡（ゼロ化前の値を退避）
  useEffect(() => {
    if (!snapshot) return;
    const pot = Number(snapshot.streetState?.potTotal ?? 0);
    prevPotRef.current = pot;
    if (pot > 0) {
      const hcNow = snapshot.streetState?.handCount ?? 0;
      lastNonZeroPotRef.current = { amount: pot, hc: hcNow };
    }
  }, [snapshot?.serverSeq]); // ★ serverSeq

  // チップ飛翔を“1回だけ”実行し、演出中は UI を凍結
  const firePotFlyOnce = useCallback((p: { to: 'hero'|'villain'|'split'; pot: number; ms?: number; handCount: number; nextWaitMs?: number; }) => {
    // 同一 hand で 1 回だけ
    if (showdownFlySentRef.current.hc !== p.handCount) showdownFlySentRef.current = { hc: p.handCount, sent: false };
    if (showdownFlySentRef.current.sent) return;
    showdownFlySentRef.current.sent = true;
    const flyMs = p.ms ?? FLY_MS_FAST;
    const postWait = p.nextWaitMs ?? NEXT_HAND_WAIT.showdown; // デフォはショーダウン相当
    const total = Math.max(flyMs, MIN_OVERLAY_VISIBLE_MS) + PADDING_AFTER_FLY_MS;

    // ★ 追加ウェイト分も凍結に含める
    freezeFor(total + postWait + 100);

    setFly({ to: p.to, pot: p.pot, key: Date.now(), ms: flyMs });
    setHidePotUntilHand(p.handCount);
    setPotMaskHand(p.handCount);

    armNextHand(p.handCount);
    window.setTimeout(() => {
      emitPayoutDone();
      // ★ 次ハンド要求を遅らせる
      window.setTimeout(() => {
        fireNextHandOnce(p.handCount, () => emitReadyNext({ attempts: 6, delayMs: 250 }));
        setFly(null);
        releaseFreezeAndApplyQueued();
      }, postWait);
    }, total);
  }, [emitPayoutDone, emitReadyNext]);

  // ★ ALL-INの遅延発火タイマー管理（1ハンド1回 & ハンド跨ぎキャンセル）
  const allinPreFlyRef = useRef<{ hc: number; tid: number | null }>({ hc: -1, tid: null });

  // ハンドが変わったら未発火の遅延をキャンセル
  useEffect(() => {
    const hc = uiSnap?.streetState?.handCount ?? -1;
    if (allinPreFlyRef.current.hc !== hc && allinPreFlyRef.current.tid) {
      clearTimeout(allinPreFlyRef.current.tid);
      allinPreFlyRef.current = { hc, tid: null };
    } else if (allinPreFlyRef.current.hc !== hc) {
      allinPreFlyRef.current = { hc, tid: null };
    }
  }, [uiSnap?.streetState?.handCount]);

  // FSM ドライブ
  const { phase: showdownPhase } = useShowdownFlyFSM({
    snapshot: uiSnap,
    bothAllIn: d.bothAllIn,
    boardFullyShown: boardFullyShownUI,
    mySeat: d.mySeat,
    potFlyMs: FLY_MS_FAST,
    // ← ここは残してもOKですが、ALL-IN即発火対策は onFireFly で“確実に”入れます
    holdAfterOppRevealMs: d.bothAllIn
      ? SHOWDOWN_PRE_FLY_HOLD.allin
      : SHOWDOWN_PRE_FLY_HOLD.normal,
    onFireFly: ({ to, pot, ms }) => {
      const hc = uiSnap?.streetState?.handCount ?? 1;
      const potNow = Number(uiSnap?.streetState?.potTotal ?? 0);
      const potPrev = Number(prevPotRef.current || 0);
      const lastNonZero = Number(lastNonZeroPotRef.current?.amount || 0);
      const potSafe = Math.max(pot ?? 0, potNow, potPrev, lastNonZero);
      if (potSafe <= 0) return;

      const fire = () => {
        const flyMs = d.bothAllIn ? (POT_FLY_MS.allin ?? ms) : (POT_FLY_MS.showdown ?? ms);
        const nextWait = d.bothAllIn ? NEXT_HAND_WAIT.allin : NEXT_HAND_WAIT.showdown;
        firePotFlyOnce({ to, pot: potSafe, ms: flyMs, handCount: hc, nextWaitMs: nextWait });
      };

      if (d.bothAllIn) {
        // ★ ALL-IN：必ず“明示遅延”。二重発火＆ハンド跨ぎを防止
        if (allinPreFlyRef.current.hc !== hc && allinPreFlyRef.current.tid) {
          clearTimeout(allinPreFlyRef.current.tid);
        }
        allinPreFlyRef.current.hc = hc;
        allinPreFlyRef.current.tid = window.setTimeout(() => {
          // ハンドが変わっていないか最終確認
          if ((uiSnap?.streetState?.handCount ?? -1) === hc) fire();
          allinPreFlyRef.current.tid = null;
        }, ALLIN_PRE_FLY_MS) as unknown as number;
      } else {
        // 通常ショーダウンは即時（または holdAfterOppRevealMs に従って呼ばれる）
        fire();
      }
    },
    onAfterFly: () => {
      // ここでは何もしない（firePotFlyOnce 側のタイマーが責務を持つ）
    },
    showdownHoldMs: UI_SPEED.showdownHoldMs,
    lastNonZeroPotRef,
  });

  // ==== Villain のハンド公開制御 ====
  const oppRow = uiSnap?.players?.find(p => p.seat !== d.mySeat);
  const oppLive: Card[] = (uiSnap?.villainHand?.length ? uiSnap.villainHand : (oppRow?.hand ?? [])) as Card[];
  const oppLatchedSticky = useVillainShowdownReveal.useSticky(oppLive, d.handCount);
  const gateOpenForVillain = useVillainShowdownReveal.useGate({
    d,
    uiSnap,
    oppLatchedSticky,
    boardFullyShownUI,
  });
  const { latched: villLatched, revealed: villRev } = useVillainShowdownReveal.useReveal({
    live: oppLatchedSticky,
    handCount: d.handCount,
    gateOpen: gateOpenForVillain,
    bothAllIn: d.bothAllIn,
  });

  // === All-in 時の公開順序を「ハンド →（少し待つ）→ ボード」に変更 ===
  useEffect(() => {
    // All-in でない時は常にボードを開く（従来通り）
    if (!d.bothAllIn) { setGateOpenBoardState(true); return; }

    // ALL-IN：Villainのハンド公開までフロップをめくらない
    const shouldOpen =
      villRev && (
        showdownPhase === 'animating' ||
        showdownPhase === 'readyToFly' ||
        showdownPhase === 'flying' ||
        showdownPhase === 'done'
      );

    if (shouldOpen && !gateOpenBoardState) {
      const tid = window.setTimeout(() => setGateOpenBoardState(true), 250); // 小休止
      return () => window.clearTimeout(tid);
    }
    if (!shouldOpen && gateOpenBoardState) {
      setGateOpenBoardState(false);
    }
  }, [d.bothAllIn, villRev, showdownPhase, gateOpenBoardState, uiSnap?.serverSeq]); // ★ serverSeq

  // ==== 配り演出中の操作ロック ====
  const { isFlipLocked } = useRevealLock({
    stage: d.stage,
    serverBoardLen: uiSnap?.board?.length ?? 0,
    shownBoardLen: shownBoard.length,
    handCount: d.handCount,
    bothAllIn: d.bothAllIn,
  });

  // ==== Fold 決済（stack ラッチ＋マスク＋凍結） ====
  const stackFreezeRef = useRef<{ hc: number; hero: number; villain: number } | null>(null);
  const foldFlySentRef = useRef<{ hc: number | null; sent: boolean }>({ hc: null, sent: false });

  const startFoldSettlement = useCallback(({ snapshotNow, mySeat }: { snapshotNow: Snapshot; mySeat: Seat }) => {
    const hc = snapshotNow.streetState?.handCount ?? 1;

    // 1) 表示 stack をラッチ
    const heroNow = snapshotNow.players.find(p => p.seat === 'hero')?.stack ?? 0;
    const villNow = snapshotNow.players.find(p => p.seat === 'villain')?.stack ?? 0;
    stackFreezeRef.current = { hc, hero: heroNow, villain: villNow };

    // 2) pot の“安全値”を算出（ゼロ化競合に勝つ）
    const potNow = Number(snapshotNow.streetState?.potTotal ?? 0);
    const potPrev = Number(prevPotRef.current || 0);
    const lastNonZero = Number(lastNonZeroPotRef.current?.amount || 0);
    const potSafe = Math.max(potNow, potPrev, lastNonZero);

    // 3) 勝者決定（Fold は片方勝者が確実）
    const winnersArr = Array.isArray(snapshotNow.winners) ? snapshotNow.winners : [];
    const folder = snapshotNow.lastAction?.by as Seat | null;
    let winnerServer: 'hero' | 'villain' = 'hero';
    if (winnersArr.some(w => w?.reason === 'fold')) {
      const seats = new Set(winnersArr.map(w => w?.seat).filter((s): s is Seat => s === 'hero' || s === 'villain'));
      winnerServer = seats.has('villain') ? 'villain' : 'hero';
    } else if (folder) {
      winnerServer = folder === 'hero' ? 'villain' : 'hero';
    }
    const flyTo = toLocalSeat(winnerServer, mySeat);

    // 4) 同一 hand で 1 回だけ飛翔
    if (foldFlySentRef.current.hc !== hc) foldFlySentRef.current = { hc, sent: false };
    if (foldFlySentRef.current.sent) return;
    foldFlySentRef.current.sent = true;

    // 5) 固定ウェイトで凍結
    const total = FOLD_INTRO_HOLD_MS + CHIP_FLY_MS_FOLD + FOLD_PADDING_MS;
    const postWait = NEXT_HAND_WAIT.fold; // ★ Fold専用の短い待ち
    freezeFor(total + postWait + 120);

    // 6) 飛翔 + マスク
    if (potSafe > 0) setFly({ to: flyTo, pot: potSafe, key: Date.now(), ms: CHIP_FLY_MS_FOLD });
    setHidePotUntilHand(hc);
    setPotMaskHand(hc);
    setFoldMaskHand(hc);

    // 7) 決済通知 → 次ハンド要求 → 凍結解除
    armNextHand(hc);
    window.setTimeout(() => {
      emitPayoutDone();
      // ★ 次ハンド要求を遅らせる
      window.setTimeout(() => {
        fireNextHandOnce(hc, () => emitReadyNext({ attempts: 6, delayMs: 250 }));
        setFly(null);
      }, postWait);
    }, total);

    // 凍結解除も追加ウェイト後に
    window.setTimeout(() => {
      releaseFreezeAndApplyQueued();
    }, total + postWait + 120);
  }, [emitPayoutDone, emitReadyNext]);

  // Fold 遷移のエッジ検知
  useEffect(() => {
    if (!uiSnap) return;
    const nowIsFold =
      uiSnap.lastAction?.type === 'fold' ||
      (Array.isArray(uiSnap.winners) && uiSnap.winners.some(w => w?.reason === 'fold'));
    const prev = prevSnapForFoldRef.current;
    const prevWasFold =
      prev?.lastAction?.type === 'fold' ||
      (Array.isArray(prev?.winners) && prev!.winners!.some(w => w?.reason === 'fold'));
    if (nowIsFold && !prevWasFold) {
      startFoldSettlement({ snapshotNow: uiSnap, mySeat: d.mySeat });
    }
    prevSnapForFoldRef.current = uiSnap;
  }, [uiSnap?.serverSeq, startFoldSettlement, d.mySeat]); // ★ serverSeq

  // hand 進行で各ラッチ/マスクを解除
  useEffect(() => {
    const hc = uiSnap?.streetState?.handCount;
    if (typeof hc === 'number') {
      if (stackFreezeRef.current && stackFreezeRef.current.hc !== hc) stackFreezeRef.current = null;
      if (hidePotUntilHand !== null && hidePotUntilHand !== hc) setHidePotUntilHand(null);
      if (potMaskHand !== null && potMaskHand !== hc) setPotMaskHand(null);
      if (foldMaskHand !== null && foldMaskHand !== hc) setFoldMaskHand(null);
    }
  }, [uiSnap?.streetState?.handCount, hidePotUntilHand, potMaskHand, foldMaskHand, uiSnap?.serverSeq]); // ★ serverSeq

  // === 表示用 players（stack はラッチ優先） ===
  const myP = uiSnap?.players.find(p => p.seat === d.mySeat);
  const oppP = uiSnap?.players.find(p => p.seat !== d.mySeat);
  const heroName = myP?.name ?? uiSnap?.player?.name ?? playerName ?? 'You';
  const villainName = oppP?.name ?? 'Villain';

  const playersView = useMemo(() => {
    const fr = stackFreezeRef.current;
    const heroLive = uiSnap?.players.find(p => p.seat === 'hero')?.stack ?? 0;
    const villLive = uiSnap?.players.find(p => p.seat === 'villain')?.stack ?? 0;
    const heroDisp = fr ? fr.hero : heroLive;
    const villDisp = fr ? fr.villain : villLive;

    return [
      {
        id: 'hero',
        name: heroName,
        stack: heroDisp,
        bet: myP?.bet ?? 0,
        hand: (uiSnap?.heroHand ?? myP?.hand ?? []) as Card[],
        isHero: true,
      },
      {
        id: 'villain',
        name: villainName,
        stack: villDisp,
        bet: oppP?.bet ?? 0,
        hand: [] as Card[],
        isHero: false,
      },
    ];
  }, [
    heroName, villainName,
    myP?.bet, myP?.hand, oppP?.bet,
    uiSnap?.heroHand, uiSnap?.players,
    uiSnap?.serverSeq, // ★ serverSeq
  ]);

  // === レイアウト補助 / チップ飛翔の到達点座標 ===
  const isMobile = useIsMobile(768);
  const heroIndex = 0;
  const angles = seatAngles(playersView.length, heroIndex);
  const seatHandCenter = (seat: 'hero'|'villain') => {
    const idx = seat === 'hero' ? heroIndex : (1 - heroIndex);
    return posOnEllipse(angles[idx], 46, 39);
  };
  const toCenter = (seat: 'hero'|'villain', ms?: number) => {
    const target = seatHandCenter(seat);
    return {
      ['--to-left' as any]: target.left,
      ['--to-top' as any]: target.top,
      ['--chip-fly-ms' as any]: `${ms ?? CHIP_FLY_MS_DEFAULT}ms`,
    } as React.CSSProperties;
  };

  // === pot 表示マスク ===
  const isPotFlying = Boolean(fly);
  const isInUiFreeze = Date.now() < freezeUntilRef.current;
  const isInFoldSettlement =
    foldMaskHand !== null && (uiSnap?.streetState?.handCount ?? 0) === foldMaskHand;

  const isPotMasked = (() => {
    const hc = uiSnap?.streetState?.handCount ?? null;
    if (hidePotUntilHand !== null && hc === hidePotUntilHand) return true;
    if (isPotFlying) return true;
    if (showdownPhase === 'flying') return true;
    if (foldMaskHand !== null && hc === foldMaskHand) return true;
    return false;
  })();
  const displayPot = isPotMasked ? 0 : (uiSnap?.streetState?.potTotal ?? 0);

  // === 進行ロック/アクション可能判定（押せる時のみ表示：二値表示 & 安定化） ===
  const serverBoardLen = uiSnap?.board?.length ?? 0;
  const targetLen = d.stage === 'flop' ? 3 : d.stage === 'turn' ? 4 : d.stage === 'river' ? 5 : 0;
  /** フロップ公開“が始まっていて”、まだアニメが残っているときだけブロック */
  const dealingNow =
    (d.stage === 'flop' || d.stage === 'turn' || d.stage === 'river') &&
    gateOpenBoardState &&                             // ← 公開ゲートが開いてから
    serverBoardLen > 0 &&                             // ← サーバが実カードを載せてから
    shownBoard.length < Math.min(serverBoardLen, targetLen);

  // サーバ legal 到着の“瞬断”を吸収するラッチ（ハンド単位）
  const legalObj = myP?.legal ?? null;
  const legalReadyRaw =
    !!legalObj || d.isMyTurn;
  const legalGateRef = useRef<{ hc: number; ok: boolean }>({ hc: d.handCount, ok: false });

  if (legalGateRef.current.hc !== d.handCount) {
    legalGateRef.current = { hc: d.handCount, ok: false };
  }
  if (legalReadyRaw && legalGateRef.current.hc === d.handCount) {
    legalGateRef.current.ok = true; // 一度 true になったらこのハンド中は維持
  }
  const legalReady = Boolean(legalReadyRaw) || (legalGateRef.current.ok && legalGateRef.current.hc === d.handCount);
  const actionGateOpen = legalReady;

  // 次ハンド導入のわずかな“ゆらぎ”ロック（短時間）
  const handIntroLockRef = useRef<{ hc: number; until: number }>({ hc: d.handCount, until: 0 });
  if (handIntroLockRef.current.hc !== d.handCount) {
    handIntroLockRef.current = { hc: d.handCount, until: Date.now() + 260 };
  }
  const handIntroLocked = Date.now() < handIntroLockRef.current.until;

  const HAND_WARMUP_MS = 300; // 好みで 200–400ms
  const handStartRef = useRef<{ hc: number; ts: number }>({ hc: d.handCount, ts: Date.now() });
  if (handStartRef.current.hc !== d.handCount) {
    handStartRef.current = { hc: d.handCount, ts: Date.now() };
  }

  const amBBPreflop =
    d.stage === 'preflop' &&
    (uiSnap?.streetState?.dealer === ('hero' as Seat) || uiSnap?.streetState?.dealer === ('villain' as Seat)) &&
    uiSnap?.streetState?.dealer !== d.mySeat;

  const preflopWarmupLocal =
    d.stage === 'preflop' &&
    d.isMyTurn &&                                 // ← “本来の手番”なら許可
    (Date.now() - handStartRef.current.ts) < HAND_WARMUP_MS &&
    !amBBPreflop;  

  // ★ サーバ handCount ベースの強制ウォームアップ窓（凍結中でも点灯トリガに）
  const srvHandWarmRef = useRef<{ hc: number; until: number }>({ hc: uiSnap?.streetState?.handCount ?? 0, until: 0 });
  useEffect(() => {
    const srvHc = snapshot?.streetState?.handCount;
    if (typeof srvHc === 'number' && srvHc !== srvHandWarmRef.current.hc) {
      srvHandWarmRef.current = { hc: srvHc, until: Date.now() + HAND_WARMUP_MS };
      // 新ハンド導入時は押下後抑止やクールダウンを安全側で解除
      actedHoldRef.current = { hc: srvHc, holding: false };
      actedGateRef.current = { hc: srvHc, acted: false };
      setActedAtSeq(null);
    }
  }, [snapshot?.streetState?.handCount]);

  const preflopWarmupServer =
    (uiSnap?.streetState?.stage ?? 'preflop') === 'preflop' &&
    Date.now() < srvHandWarmRef.current.until &&
    !amBBPreflop;    

  // —— ローカル“押下後抑止”フラグ：自分が操作したら相手ターンへ移るまで非表示 ——
  const actedHoldRef = useRef<{ hc: number; holding: boolean }>({ hc: d.handCount, holding: false });
  const beginActHold = () => { actedHoldRef.current = { hc: d.handCount, holding: true }; };
  // 相手ターンに移ったら解除
  useEffect(() => {
    if (actedHoldRef.current.holding && !d.isMyTurn) {
      actedHoldRef.current.holding = false;
    }
  }, [d.isMyTurn, uiSnap?.serverSeq]); // ★ serverSeq
  // ハンド切替でリセット
  useEffect(() => {
    if (actedHoldRef.current.hc !== d.handCount) {
      actedHoldRef.current = { hc: d.handCount, holding: false };
    }
  }, [d.handCount, uiSnap?.serverSeq]); // ★ serverSeq

  // ===== アクション後クールダウン（自分の手番が戻るまで ActionBar を出さない） =====
  const actedGateRef = useRef<ActedGate>({ hc: d.handCount, acted: false });

  // ハンドが進んだらクールダウンは必ず解除
  useEffect(() => {
    if (actedGateRef.current.hc !== d.handCount) {
      actedGateRef.current = { hc: d.handCount, acted: false };
    }
  }, [d.handCount, uiSnap?.serverSeq]); // ★ serverSeq

  // 「相手→自分」に手番が戻った瞬間にクールダウン解除
  const prevMyTurnRef = useRef<boolean>(d.isMyTurn);
  useEffect(() => {
    const prev = prevMyTurnRef.current;
    if (!prev && d.isMyTurn) {
      if (actedGateRef.current.hc === d.handCount) {
        actedGateRef.current.acted = false;
      }
      setActedAtSeq(null);
    }
    prevMyTurnRef.current = d.isMyTurn;
  }, [d.isMyTurn, d.handCount, uiSnap?.serverSeq]); // ★ serverSeq

  const actedSeqGate =
    actedAtSeq === null ||
    (uiSnap?.serverSeq ?? 0) > actedAtSeq ||
    // ★ 新ハンド導入：preflop のウォームアップ中は強制的に pass
    preflopWarmupLocal;

  // 見える＝押せる（半輝度は廃止）
  const baseCanActNow =
    d.isMyTurn &&
    actionGateOpen &&
    actedSeqGate &&
    !pending &&
    !isPotFlying &&
    !isInUiFreeze &&
    !isInFoldSettlement &&
    !dealingNow &&
    !isFlipLocked &&
    !handIntroLocked;

  // ★ “押せるか”の判定は従来のまま（ローカル温めは視覚だけ）
  const canActNow = baseCanActNow || preflopWarmupLocal;

  const wantVisible = canActNow && !actedHoldRef.current.holding;
  const prevStageRef = useRef(d.stage);

  // ★ サーバ由来の“強制プレ点灯”フラグ（可視判定用）
  const wantImmediateWarm = (preflopWarmupLocal || preflopWarmupServer);

  // 二値表示のヒステリシス：出るのは早く(80ms)、消えるのは遅く(200ms)
  const [showActionsBar, setShowActionsBar] = useState(false);
  const hideTidRef = useRef<number | null>(null);
  useEffect(() => {
    // 既存の消灯予約を必ずキャンセル
    if (hideTidRef.current) {
      clearTimeout(hideTidRef.current);
      hideTidRef.current = null;
    }
    if (wantVisible || wantImmediateWarm) {             // ★ preflopWarmup → wantImmediateWarm
      setShowActionsBar(true); // 即点灯
    } else {
      hideTidRef.current = window.setTimeout(() => {
        setShowActionsBar(false);
        hideTidRef.current = null;
      }, 200) as unknown as number;
    }
    return () => {
      if (hideTidRef.current) {
        clearTimeout(hideTidRef.current);
        hideTidRef.current = null;
      }
    };
  }, [wantVisible, wantImmediateWarm, d.handCount, snapshot?.streetState?.handCount]); // ★ 依存に snapshot handCount

  useEffect(() => {
    if (prevStageRef.current !== d.stage) {
      // ストリート遷移で押下後抑止を解除
      actedHoldRef.current = { hc: d.handCount, holding: false };
      // “自分→相手→自分”のクールダウンも念のため解除
      actedGateRef.current = { hc: d.handCount, acted: false };
      // 送信直後抑止も解除（保守的）
      setActedAtSeq(null);
      prevStageRef.current = d.stage;
    }
  }, [d.stage, d.handCount]);

  useEffect(() => {
    actedHoldRef.current = { hc: d.handCount, holding: false };
    actedGateRef.current = { hc: d.handCount, acted: false };
    setActedAtSeq(null);
  }, [d.handCount]);

  // ==== 追加: アニメ発火（貼り付けるだけでOK） ====

  // 例1) 新ハンド開始時：配り＆プライベートカードの“めくり”
  // ★ d.handCount 依存をやめ、凍結の影響を受けない snapshot handCount をトリガに
  useEffect(() => {
    const hc = snapshot?.streetState?.handCount;
    if (d.stage === 'preflop' && typeof hc === 'number') {
      animRef.current!.enqueue({ type: 'DEAL_HAND_START', seats: ['hero','villain'] });
      animRef.current!.enqueue({ type: 'DEAL_HAND_REVEAL', seat: 'hero' }, { delay: 100 });
    }
  }, [snapshot?.streetState?.handCount]);

  // 例2) ボード公開（既存 useBoardReveal のゲートに合わせて）
  useEffect(() => {
    if (!gateOpenBoardState) return;
    if (d.stage === 'flop') {
      animRef.current!.enqueue({ type: 'REVEAL_BOARD', stage: 'flop', count: 3 });
    } else if (d.stage === 'turn') {
      animRef.current!.enqueue({ type: 'REVEAL_BOARD', stage: 'turn', count: 1 });
    } else if (d.stage === 'river') {
      animRef.current!.enqueue({ type: 'REVEAL_BOARD', stage: 'river', count: 1 });
    }
  }, [d.stage, gateOpenBoardState]);

  // 例3) ショーダウン公開
  useEffect(() => {
    if (villRev) {
      animRef.current!.enqueue({ type: 'SHOWDOWN_REVEAL', who: 'both' });
    }
  }, [villRev]);

  // 例4) ディーラー移動（dealer 変更検知）
  const prevDealerRef = useRef(uiSnap?.streetState?.dealer);
  useEffect(() => {
    const cur = uiSnap?.streetState?.dealer;
    const prev = prevDealerRef.current;
    if (prev && cur && prev !== cur) {
      animRef.current!.enqueue({ type: 'DEALER_MOVE', fromSeat: prev, toSeat: cur });
    }
    prevDealerRef.current = cur;
  }, [uiSnap?.streetState?.dealer]);

  // ★ 表示（canShowButtons）は強制ウォームアップでも点灯可
  const canShowButtons = showActionsBar || wantImmediateWarm;

  // ★ 押せるかどうかは従来ロジック（= showActionsBar 側に連動）
  const canActBasic = showActionsBar;
  const hasRaiseNumbers = (d.minRaise ?? 0) > 0 || (d.maxAbs ?? 0) > 0 || (d.toCall ?? 0) > 0;
  const canActRaise = canActBasic && hasRaiseNumbers; // Check/Call/Fold は先に出す

  // ---- Raise パネル（Hook は無条件に呼ぶ） ----
  const handClosed =
    Boolean(uiSnap?.streetState?.settlementCommitted) &&
    Number(uiSnap?.streetState?.potTotal ?? 0) === 0;

  const emitWithCooldown = useCallback((payload: any) => {
    beginActHold();
    actedGateRef.current = { hc: d.handCount, acted: true };
    setActedAtSeq(uiSnap?.serverSeq ?? 0);
    emitAction(payload);
  }, [emitAction, d.handCount, uiSnap?.serverSeq]); // ★ serverSeq

  const raise = useRaisePanel(
    d,
    pending,
    handClosed,
    isPotFlying,
    emitWithCooldown,
    canShowButtons // ← 同一ゲートを渡す（可視はウォームアップでもOK）
  );

  const hardLocksActive =
    pending || isPotFlying || isFlipLocked || dealingNow || isInUiFreeze || isInFoldSettlement || handIntroLocked;

  // シートを開いている間は “外側ゲート(canActRaise)” を見ずに、致命的ロック + 入力妥当性のみで判定
  const canConfirmRaise =
    raise.isRaiseOpen
      ? (raise.canConfirm && !hardLocksActive)
      : (raise.canConfirm && canActRaise);

  // ボタンクリック（押下直後に抑止を開始）
  const onFold = () => {
    if (canActBasic) {
      beginActHold();
      actedGateRef.current = { hc: d.handCount, acted: true };
      setActedAtSeq(uiSnap?.serverSeq ?? 0);
      emitAction({ type: 'fold' });
    }
  };

  const onCheckCall = () => {
    if (!canActBasic) return;
    beginActHold();
    actedGateRef.current = { hc: d.handCount, acted: true };
    setActedAtSeq(uiSnap?.serverSeq ?? 0);
    if ((d.toCall ?? 0) > 0) emitAction({ type: 'call' });
    else emitAction({ type: 'check' });
  };

  // Dマークの座標解決
  const resolvedDealerIdx = (uiSnap?.streetState?.dealer === d.mySeat) ? 0 : 1;

  // === 終局（破産）リザルト ===
  const serverKO = uiSnap?.gameOver;
  const settlementCommitted = Boolean(uiSnap?.streetState?.settlementCommitted);
  const potTotal = Number(uiSnap?.streetState?.potTotal ?? 0);
  const heroStackNow = uiSnap?.players.find(p => p.seat === 'hero')?.stack ?? 0;
  const villStackNow = uiSnap?.players.find(p => p.seat === 'villain')?.stack ?? 0;
  const isBankruptEnd = (serverKO?.reason === 'bankrupt') || heroStackNow <= 0 || villStackNow <= 0;
  const wantShowResult = Boolean(serverKO?.winner) && settlementCommitted && potTotal === 0 && !isPotFlying;

  // リザルト出たら Raise を即閉じる（残像/幕の重なり防止）
  useEffect(() => {
    if (wantShowResult && raise.isRaiseOpen) {
      raise.setIsRaiseOpen(false);
    }
  }, [wantShowResult, raise.isRaiseOpen]);

  const goLobby = () => {
    sessionStorage.removeItem('sid');
    sessionStorage.removeItem('playerName');
    sessionStorage.removeItem('mySeat');
    nav('/');
  };

  return (
    <div className={`game-layout ${useIsMobile(768) ? 'is-mobile' : 'is-desktop'} notranslate phase-${showdownPhase as ShowdownPhase} ${wantShowResult ? 'is-result-open' : ''}`} translate="no">
      {/* 背景は CSS 側 .bg-blur を利用 */}
      <div className="bg-blur" aria-hidden="true" />

      {/* 上段: 情報バー */}
      <TopBar
        bb={d.bb}
        blindUpEveryHands={d.blindUpEveryHands}
        handCount={d.handCount}
        stage={uiSnap?.streetState?.stage ?? 'preflop'}
      />

      {/* 中段: フェルト */}
      <Felt
        players={playersView}
        angles={angles}
        dealerIdx={resolvedDealerIdx}
        handCount={d.handCount}
        potValue={displayPot}
        potMasked={isPotMasked}
        foldMaskHand={foldMaskHand}
        currentHc={uiSnap?.streetState?.handCount ?? 0}
        shownBoard={shownBoard}
        villainShow={{
          gateOpen: gateOpenForVillain,
          latched: villLatched,
          revealed: villRev,
        }}
        /* 追加: アニメ用 data-属性を出すためのフラグ */
        animFlags={animFlags}
      />

      {/* 飛翔オーバーレイ */}
      {fly && (
        <ChipOverlay
          fly={fly}
          toCenter={toCenter}
        />
      )}

      {/* 下段: アクションバー */}
      <ActionBar
        canShowButtons={canShowButtons}
        canActBasic={canActBasic}
        canActRaise={canActRaise}
        toCall={d.toCall}
        onFold={onFold}
        onCheckCall={onCheckCall}
        onOpenRaise={raise.onClickRaiseMain}
        isPotFlying={isPotFlying}
      />

      {/* レイズ/ベット（ボトムシート） */}
      <RaiseSheet
        open={raise.isRaiseOpen && !wantShowResult}
        toCall={d.toCall}
        canConfirm={canConfirmRaise}
        commitValue={raise.commitValue}
        setOpen={raise.setIsRaiseOpen}
        setCustomRaise={raise.setCustomRaise}
        quickOps={{
          betFrac: raise.quickBetFrac,
          raiseMul: raise.quickRaiseMul,
          allin: () => {
            // 先にシートを閉じて UI のぶり返しを防止
            raise.setIsRaiseOpen(false);
            beginActHold();
            actedGateRef.current = { hc: d.handCount, acted: true };
            setActedAtSeq(uiSnap?.serverSeq ?? 0);
            raise.commitRaise('ALLIN');
          },
        }}
        onConfirm={() => {
          // 先に閉じる（ActionBar のゲートと競合させない）
          raise.setIsRaiseOpen(false);
          beginActHold();
          actedGateRef.current = { hc: d.handCount, acted: true };
          setActedAtSeq(uiSnap?.serverSeq ?? 0);
          raise.commitRaise(raise.commitValue);
        }}
        minAbs={d.toCall === 0 ? Math.max(d.bb, d.minRaise) : d.minRaise}
        maxAbs={Math.min(d.maxAbs, (d.heroBet ?? 0) + (d.heroStack ?? 0))}
        bb={d.bb}
        heroBet={d.heroBet}
        heroStack={d.heroStack}
        potBase={Math.max(d.heroBet ?? 0, d.villainBet ?? 0)}
        potNow={Math.max(0, uiSnap?.streetState?.potTotal ?? 0)}
      />

      {/* 終局リザルト（破産時） */}
      {wantShowResult && createPortal(
        <ResultSheet
          winnerLocal={serverKO?.winner ? toLocalSeat(serverKO.winner, d.mySeat) : 'split'}
          heroName={heroName}
          villainName={villainName}
          onBackLobby={goLobby}
        />,
        document.body
      )}
    </div>
  );
}
