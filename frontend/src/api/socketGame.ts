// src/api/socketGame.ts
/**
 * Socket.IO によるゲーム状態購読 + アクション送信のフック。
 * - “サーバのスナップショット（SSOT）”を継続購読して setSnapshot へ反映
 * - emitAction / emitReadyNext / emitPayoutDone を提供
 * - 再接続・seq 逆行時の防衛・ACK エラー取り扱いなどを一箇所に集約
 *
 * GameRoot 側では “凍結とキュー適用” を行うため、
 * ここは「新しい snapshot を可能な限り素直に流す」ことに専念する。
 */

import { useEffect, useRef, useState } from 'react';
import { io, type Socket } from 'socket.io-client';
import type { Snapshot, ActionAck } from '../types/game';
import { API_BASE } from '../config';

type UseSocketGameRet = {
  snapshot: Snapshot | null;
  pending: boolean;
  connecting: boolean;
  error: string | null;
  emitAction: (payload: any) => void;
  emitReadyNext: (opts?: { attempts?: number; delayMs?: number }) => void;
  emitPayoutDone: () => void;
};

export function useSocketGame(sessionId: string | undefined): UseSocketGameRet {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [pending, setPending] = useState(false);      // 直近アクションの ACK 待ち
  const [connecting, setConnecting] = useState(false);// ソケットライフサイクルの視覚化
  const [error, setError] = useState<string | null>(null);

  const socketRef = useRef<Socket | null>(null);
  const lastSeqRef = useRef<number>(-1);              // サーバ seq の逆行検知
  const prevSnapRef = useRef<Snapshot | null>(null);  // 進捗比較用

  useEffect(() => {
    // セッションなし：UI 上でガイドして抜ける
    if (!sessionId) {
      setError('セッションが見つかりません。最初からやり直してください。');
      setConnecting(false);
      return;
    }

    // 既存ソケットがあれば完全破棄（イベント残り/二重接続を避ける）
    if (socketRef.current) {
      try {
        socketRef.current.off();
        socketRef.current.disconnect();
      } catch {/* noop */}
      socketRef.current = null;
    }

    // 接続確立（プロキシ配下などでの安定性を優先して polling 固定）
    setConnecting(true);
    setError(null);

    const socket = io(API_BASE, {
      transports: ['polling'],
      upgrade: false,
      reconnection: true,
      reconnectionDelay: 500,
      reconnectionDelayMax: 4000,
      auth: { token: sessionId },
      autoConnect: true,
      withCredentials: false,
    });

    socketRef.current = socket;

    // --- ライフサイクルイベント ---
    socket.on('connect', () => { setConnecting(false); setPending(false); setError(null); });
    socket.on('reconnect', () => { setConnecting(false); setPending(false); });
    socket.on('reconnect_attempt', () => setConnecting(true));
    socket.on('disconnect', () => setConnecting(true));
    socket.on('connect_error', (err: any) => {
      setError(`接続に失敗しました: ${err?.message ?? String(err)}`);
      setConnecting(true);
      setPending(false);
    });

    // --- サーバスナップショットの受信 ---
    socket.on('snapshot', (snap: Snapshot) => {
      const seq = Number.isFinite((snap as any)?.serverSeq) ? (snap.serverSeq as number) : -1;

      // 進捗があるか（board/stage/pot/dealer/lastAction/handCount のどれかが変化）を判定
      const prev = prevSnapRef.current;
      const progressed = (() => {
        const prevBoardLen = prev?.board?.length ?? 0;
        const currBoardLen = snap?.board?.length ?? 0;

        const prevStage = prev?.streetState?.stage ?? '';
        const currStage = snap?.streetState?.stage ?? '';

        const prevPot = prev?.streetState?.potTotal ?? 0;
        const currPot = snap?.streetState?.potTotal ?? 0;

        const prevHC = prev?.streetState?.handCount ?? -1;
        const currHC = snap?.streetState?.handCount ?? -1;

        const prevDealer = prev?.streetState?.dealer ?? null;
        const currDealer = snap?.streetState?.dealer ?? null;

        const prevLA = prev?.lastAction?.type ?? '';
        const currLA = snap?.lastAction?.type ?? '';

        return (
          currHC !== prevHC ||
          currStage !== prevStage ||
          currBoardLen !== prevBoardLen ||
          currPot !== prevPot ||
          currDealer !== prevDealer ||
          currLA !== prevLA
        );
      })();

      // seq が逆行していて、かつ進捗もない場合は捨てる（過去の重複フレーム）
      if (seq <= lastSeqRef.current && !progressed) return;
      if (seq > lastSeqRef.current) lastSeqRef.current = seq;

      prevSnapRef.current = snap;
      setSnapshot(snap);
      setConnecting(false);
      setPending(false);
    });

    socket.on('error', (msg: any) => {
      setError(typeof msg === 'string' ? msg : msg?.message || 'サーバエラー');
      setPending(false);
    });

    // クリーンアップ（コンポーネントのアンマウント/セッション変更時）
    return () => {
      try {
        socket.off();
        socket.disconnect();
      } catch {/* noop */}
      socketRef.current = null;
    };
  }, [sessionId]);

  // --- 任意アクション送信（fold/call/check/raise など） ---
  const emitAction = (payload: any) => {
    const s = socketRef.current;
    if (!s || pending) return;     // 多重送信を防ぐ
    setPending(true);
    s.emit('action', payload, (ack?: ActionAck) => {
      if (!ack?.ok) {
        setError(ack?.error ?? 'action failed');
        setPending(false);
        return;
      }
      if (ack.snapshot) setSnapshot(ack.snapshot); // サーバの authoritative 状態で即時更新
      setPending(false);
    });
  };

  // --- 次ハンド要求（ready_next）。ショーダウン完了前に投げると失敗するため、保険付きで再試行。 ---
  const emitReadyNext = (opts?: { attempts?: number; delayMs?: number }) => {
    const s = socketRef.current;
    if (!s) return;
    const max = opts?.attempts ?? 6;
    const delay = opts?.delayMs ?? 220;

    const attempt = (n: number) => {
      s.emit('action', { type: 'ready_next' }, (ack?: ActionAck) => {
        if (ack?.snapshot) setSnapshot(ack.snapshot);
        if (ack?.ok) return;

        const msg = (ack?.error ?? '').toString();
        // サーバ側が「まだショーダウン中」を返す典型パターンにだけ素直にリトライ
        if (n < max && /cannot ready_next before showdown/i.test(msg)) {
          setTimeout(() => attempt(n + 1), delay);
          return;
        }
        if (n < max) {
          setTimeout(() => attempt(n + 1), delay);
        } else {
          setError(ack?.error ?? 'action failed');
        }
      });
    };

    attempt(1);
  };

  // --- 決済完了通知（payout_done）。サーバから pot=0 を返す前の合図として使用。 ---
  const emitPayoutDone = () => {
    const s = socketRef.current;
    if (!s) return;
    s.emit('payout_done', {});
  };

  return {
    snapshot,
    pending,
    connecting,
    error,
    emitAction,
    emitReadyNext,
    emitPayoutDone,
  };
}
