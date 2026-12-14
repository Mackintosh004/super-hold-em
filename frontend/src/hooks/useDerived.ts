// src/hooks/useDerived.ts
import { useMemo, useRef } from 'react';
import type { Snapshot, Seat, Stage } from '../types/game';

export function useDerived(snapshot: Snapshot | null, fallbackPlayerName?: string) {
  const mySeatHoldRef = useRef<Seat>(
    (sessionStorage.getItem('mySeat') as Seat) || 'hero'
  );

  return useMemo(() => {
    // サーバ座席（なければ簡易ヒューリスティック）
    const seatFromServer =
      (snapshot as any)?.player?.seat ??
      (((snapshot?.player?.id ?? '').startsWith('villain')) ? 'villain' : 'hero');

    if (seatFromServer && seatFromServer !== mySeatHoldRef.current) {
      mySeatHoldRef.current = seatFromServer;
      sessionStorage.setItem('mySeat', seatFromServer);
    }

    const mySeat: Seat = mySeatHoldRef.current;
    const oppSeat: Seat = mySeat === 'hero' ? 'villain' : 'hero';

    const stage: Stage = (snapshot as any)?.streetState?.stage ?? 'preflop';
    const dealer = (snapshot as any)?.streetState?.dealer as Seat;
    const sbSeat = (snapshot as any)?.streetState?.sb as Seat;
    const bbSeat = (snapshot as any)?.streetState?.bb as Seat;

    const dealerIdxLocal = dealer === mySeat ? 0 : 1;
    const sbIdxNorm = (sbSeat === mySeat) ? 0 : 1;
    const bbIdxNorm = (bbSeat === mySeat) ? 0 : 1;

    // BB/SB（未着でもUIが暴れない既定値）
    const bb = Number((snapshot as any)?.streetState?.blinds?.bb ?? 100);
    const sb = Number((snapshot as any)?.streetState?.blinds?.sb ?? Math.max(1, Math.floor(bb / 2)));

    const meP = (snapshot as any)?.players?.find((p: any) => p.seat === mySeat) ?? { stack: 0, bet: 0, turn: false, legal: {} };
    const opP = (snapshot as any)?.players?.find((p: any) => p.seat !== mySeat) ?? { stack: 0, bet: 0 };

    const heroStack = Number(meP.stack ?? 0);
    const villainStack = Number(opP.stack ?? 0);
    const heroBet = Number(meP.bet ?? 0);
    const villainBet = Number(opP.bet ?? 0);

    const serverPot = Number((snapshot as any)?.streetState?.potTotal ?? 0);
    const potBase = Math.max(serverPot, heroBet + villainBet);

    const serverAllinRunout = Boolean((snapshot as any)?.streetState?.isAllinRunout);
    const serverSeq = Number((snapshot as any)?.serverSeq ?? 0);

    const heroAllinFlag    = Boolean(meP?.isAllin) || heroStack === 0;
    const villainAllinFlag = Boolean(opP?.isAllin) || villainStack === 0;

    // ★ 手番は players[].turn “だけ”を信じる（firstToActは見ない）
    const canActServer = Boolean(meP.turn);
    const isMyTurn = canActServer;

    // ★ legal は number に丸める（未到着は 0）
    const rawLegal = meP.legal ?? {};
    const toCall   = (typeof rawLegal.toCall      === 'number') ? rawLegal.toCall      : 0;
    const minRaise = (typeof rawLegal.minRaiseAbs === 'number') ? rawLegal.minRaiseAbs : 0;
    const maxAbs   = (typeof rawLegal.maxRaiseAbs === 'number') ? rawLegal.maxRaiseAbs : 0;

    const bothAllIn = serverAllinRunout || (heroAllinFlag && villainAllinFlag);

    const turnSeat: Seat | null =
      (snapshot as any)?.players?.find((p: any) => p.turn)?.seat ?? null;

    return {
      // サーバ定義
      stage,
      handCount: ((snapshot as any)?.streetState?.handCount ?? 1) as number,
      board: (snapshot?.board ?? []),
      heroHand: (snapshot?.heroHand ?? []),
      villainHand: (snapshot?.villainHand ?? []),

      // blind / dealer
      bb, sb,
      dealer,
      isHeroBTN: dealer === mySeat,

      // stacks / pot
      heroStack,
      villainStack,
      heroBet, villainBet,
      potBase,

      // 手番/レイズ制約
      turn: turnSeat,
      canActServer,
      isMyTurn,
      toCall,        // number（未到着は0）
      minRaise,      // number（未到着は0）
      maxAbs,        // number（未到着は0）
      serverSeq,

      // 座席
      mySeat, oppSeat,
      bothAllIn,

      // index
      dealerIdx: dealerIdxLocal,
      sbIdx: sbIdxNorm as number,
      bbIdx: bbIdxNorm as number,

      // utils
      isSB: (idx: 0|1) => idx === (sbIdxNorm as number),
      isBB: (idx: 0|1) => idx === (bbIdxNorm as number),
      isBTN: (idx: 0|1) => idx === dealerIdxLocal,

      // fallback
      blindUpEveryHands: (snapshot as any)?.blindUpEveryHands ?? 10,
      playerName: fallbackPlayerName ?? (snapshot?.player?.name ?? 'You'),
    };
  }, [snapshot, fallbackPlayerName]);
}
