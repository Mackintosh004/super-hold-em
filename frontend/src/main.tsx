// src/main.tsx
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider, useRouteError, isRouteErrorResponse } from 'react-router-dom'
import App from './App'
import Game from './Game'
import './index.css'

/* ★★★ notranslate 対策（index.htmlを触れない版）ここから ★★★ */
(function ensureNotTranslate() {
  // ページ言語を明示
  document.documentElement.setAttribute('lang', 'ja')
  // ブラウザ翻訳の対象外ヒント
  document.documentElement.setAttribute('translate', 'no')
  document.documentElement.classList.add('notranslate')
  document.body?.classList.add('notranslate')

  // <meta name="google" content="notranslate"> を動的に挿入（重複挿入は回避）
  const exists = document.head.querySelector('meta[name="google"][content="notranslate"]')
  if (!exists) {
    const meta = document.createElement('meta')
    meta.setAttribute('name', 'google')
    meta.setAttribute('content', 'notranslate')
    document.head.appendChild(meta)
  }
})();
/* ★★★ notranslate 対策ここまで ★★★ */

// シンプルな ErrorBoundary（どのルートでも再利用）
function RouteError() {
  const err = useRouteError()
  if (isRouteErrorResponse(err)) {
    return (
      <div style={{ padding: 24 }}>
        <h2>Oops… {err.status} {err.statusText}</h2>
        <p>{err.data || 'Something went wrong.'}</p>
        <a href="/" style={{ textDecoration:'underline' }}>Back to Home</a>
      </div>
    )
  }
  return (
    <div style={{ padding: 24 }}>
      <h2>Unexpected Error</h2>
      <pre style={{ whiteSpace:'pre-wrap' }}>{String((err as any)?.message ?? err)}</pre>
      <a href="/" style={{ textDecoration:'underline' }}>Back to Home</a>
    </div>
  )
}

const router = createBrowserRouter([
  { path: '/', element: <App /> },
  { path: '/game/:playerName', element: <Game /> },
])

createRoot(document.getElementById('root')!).render(<RouterProvider router={router} />)
