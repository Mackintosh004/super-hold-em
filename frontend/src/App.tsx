// src/App.tsx
import { useEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import './App.css'
import { API_BASE } from './config'

type MatchQuickQueued = { status: 'queued'; ticket: string }
type MatchQuickPaired = { status: 'paired'; sessionId: string }
type MatchQuickErr = { status?: string; error?: string }

const MAX_NAME = 10;
const toGraphemes = (s: string) => Array.from(s ?? '');
const clampName = (s: string) => toGraphemes((s ?? '').trim()).slice(0, MAX_NAME).join('');

export default function App() {
  const nav = useNavigate()

  // ブラウザ翻訳を抑止
  useEffect(() => {
    document.documentElement.setAttribute('lang', 'ja')
    document.documentElement.setAttribute('translate', 'no')
    document.documentElement.classList.add('notranslate')
    document.body?.classList.add('notranslate')
    const exists = document.head.querySelector('meta[name="google"][content="notranslate"]')
    if (!exists) {
      const meta = document.createElement('meta')
      meta.setAttribute('name', 'google')
      meta.setAttribute('content', 'notranslate')
      document.head.appendChild(meta)
    }
  }, [])
  
  // タブ毎のプレイヤー名保存キー
  const TAB_ID_KEY = 'tabId';
  function ensureTabId(): string {
    const ex = sessionStorage.getItem(TAB_ID_KEY);
    if (ex) return ex;
    const id = (globalThis.crypto?.randomUUID?.() ?? Math.random().toString(36).slice(2));
    sessionStorage.setItem(TAB_ID_KEY, id);
    return id;
  }
  const TAB_ID = ensureTabId();
  const nameKey = (tabId = TAB_ID) => `playerName:${tabId}`;

  const [name, setName] = useState(() => {
    const fromTab = sessionStorage.getItem(nameKey());
    if (fromTab != null) return fromTab;
    const legacy = sessionStorage.getItem('playerName') ?? localStorage.getItem('playerName');
    return legacy ?? '';
  });

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const [queuedTicket, setQueuedTicket] = useState<string | null>(null)
  const [waitingSec, setWaitingSec] = useState(0)
  const pollTimerRef = useRef<number | null>(null)
  const secTimerRef = useRef<number | null>(null)

  const nameGraphemes = useMemo(() => toGraphemes(name), [name]);
  const nameLen = nameGraphemes.length;
  const isOver = nameLen > MAX_NAME;
  const trimmed = clampName(name);

  // ボタン活性条件
  const canStart = nameLen > 0 && !isOver && !loading && !queuedTicket;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e as any).key === 'Escape') {
        abortRef.current?.abort()
        abortRef.current = null
        setLoading(false)
      }
    }
    window.addEventListener('keydown', onKey as any)
    return () => window.removeEventListener('keydown', onKey as any)
  }, [])

  const cancelLocalTimers = () => {
    if (pollTimerRef.current) { window.clearInterval(pollTimerRef.current); pollTimerRef.current = null }
    if (secTimerRef.current) { window.clearInterval(secTimerRef.current); secTimerRef.current = null }
  }

  useEffect(() => {
    return () => {
      if (queuedTicket) {
        fetch(`${API_BASE}/api/match/cancel`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ ticket: queuedTicket })
        }).catch(() => {})
      }
      cancelLocalTimers()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ——— ここからは PvP クイックマッチのみ ———
  const startPVP = async () => {
    setError(null); setLoading(true)
    cancelLocalTimers()

    try {
      const res = await fetch(`${API_BASE}/api/match/quick`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ playerName: trimmed }),
        cache: 'no-store',
      })
      const j = (await res.json()) as MatchQuickQueued | MatchQuickPaired | MatchQuickErr

      if ((j as MatchQuickPaired).status === 'paired' && (j as MatchQuickPaired).sessionId) {
        const sid = (j as MatchQuickPaired).sessionId
        sessionStorage.setItem('sid', sid)
        sessionStorage.setItem(nameKey(), trimmed)
        nav(`/game/${encodeURIComponent(trimmed)}`, { state: { sessionId: sid, playerName: trimmed } })
        return
      }

      if ((j as MatchQuickQueued).status === 'queued' && (j as MatchQuickQueued).ticket) {
        const t = (j as MatchQuickQueued).ticket
        setQueuedTicket(t)
        setWaitingSec(0)

        secTimerRef.current = window.setInterval(() => setWaitingSec(s => s + 1), 1000)

        pollTimerRef.current = window.setInterval(async () => {
          try {
            const q = await fetch(`${API_BASE}/api/match/poll?ticket=${encodeURIComponent(t)}`, { method: 'GET', cache: 'no-store' })
            const r = await q.json() as MatchQuickPaired | { status: 'waiting' | 'expired' }
            if (r.status === 'paired' && r.sessionId) {
              cancelLocalTimers()
              setQueuedTicket(null)
              sessionStorage.setItem('sid', r.sessionId)
              sessionStorage.setItem(nameKey(), trimmed)
              nav(`/game/${encodeURIComponent(trimmed)}`, { state: { sessionId: r.sessionId, playerName: trimmed } })
            } else if (r.status === 'expired') {
              cancelLocalTimers()
              setQueuedTicket(null)
              setLoading(false)
              setError('Queue expired. Please try again.')
            }
          } catch {
            // リトライ継続
          }
        }, 2000)
        return
      }

      setError((j as MatchQuickErr).error || 'Matchmaking failed')
      setLoading(false)
    } catch (e: any) {
      setError(e?.message || 'Connection failed')
      setLoading(false)
    }
  }

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => { if (e.key === 'Enter') void go() }
  const go = async () => {
    if (!canStart || loading || queuedTicket) return
    return startPVP()
  }

  const cancelQueue = async () => {
    if (!queuedTicket) return
    try {
      await fetch(`${API_BASE}/api/match/cancel`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticket: queuedTicket })
      })
    } catch {}
    cancelLocalTimers()
    setQueuedTicket(null)
    setLoading(false)
  }

  return (
    <div className="frame notranslate" translate="no">
      <div className="card" role="main" aria-labelledby="title">
        <h1 id="title" className="title">Super Hold’em</h1>
        <p className="subtitle">Super Hold’em / v1.0.0</p>

        <label htmlFor="playerName" className="label">Player Name</label>
        <div className="row" style={{ alignItems: 'flex-start', gap: 8, flexWrap: 'wrap' }}>
          <div style={{ flex: '1 1 260px' }}>
            <input
              id="playerName"
              className="input"
              value={name}
              onChange={(e) => {
                const v = e.target.value;
                setName(v);
                sessionStorage.setItem(nameKey(), v);
              }}
              onKeyDown={onKeyDown}
              placeholder="Up to 10 characters"
              aria-describedby="nameHelp"
              aria-invalid={isOver ? 'true' : 'false'}
              autoComplete="off"
              maxLength={20}
            />
            <small
              id="nameHelp"
              style={{ display: 'block', marginTop: 4, fontSize: 12, color: isOver ? '#d00' : 'rgba(255, 255, 255, 0.6)' }}
              aria-live="polite"
            >
              {nameLen}/{MAX_NAME} characters{isOver ? ' – Please shorten your name.' : ''}
            </small>
          </div>

          <button
            className="cta"
            onClick={go}
            disabled={!canStart}
            aria-busy={loading}
          >
            {queuedTicket ? 'Searching...' : (loading ? 'Starting…' : 'Game Start')}
          </button>
        </div>

        {queuedTicket && (
          <div className="row" style={{ marginTop: 8, justifyContent: 'space-between' }}>
            <div aria-live="polite">Searching for opponent… {waitingSec}s</div>
            <button className="settings" onClick={cancelQueue}>Cancel</button>
          </div>
        )}
        {error && <p className="error" role="alert" aria-live="assertive">{error}</p>}
      </div>
    </div>
  )
}
