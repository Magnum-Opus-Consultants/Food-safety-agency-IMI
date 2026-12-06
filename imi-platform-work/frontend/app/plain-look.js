// Louis Visagie's look (28 Nov 2026, after his website mock-up) for the two small pages outside the office website: the server check at /
// and the "page not found" page. The kicker line and the title on the light grey page, one clean white card. Its own few styles, scoped
// to .imi-plain (app/not-found.js goes with every page, so it must not bring the office page's stylesheet to the inspector page).
// No hooks: usable from a server component (not-found.js) and a client one (page.js).
export const PLAIN_CSS = `
@font-face { font-family: 'IBM Plex Sans'; src: url('/office/fonts/IBMPlexSans-Regular.woff2') format('woff2'); font-weight: 400; font-display: swap; }
@font-face { font-family: 'IBM Plex Sans'; src: url('/office/fonts/IBMPlexSans-Medium.woff2') format('woff2'); font-weight: 500; font-display: swap; }
@font-face { font-family: 'IBM Plex Sans'; src: url('/office/fonts/IBMPlexSans-SemiBold.woff2') format('woff2'); font-weight: 600; font-display: swap; }
@font-face { font-family: 'IBM Plex Sans'; src: url('/office/fonts/IBMPlexSans-Bold.woff2') format('woff2'); font-weight: 700 900; font-display: swap; }
body:has(.imi-plain) { margin: 0 !important; background: #f3f4f1; overflow-x: hidden; }
.imi-plain {
  --bg: #f3f4f1; --card: #ffffff; --ink: #1d2420; --muted: #5b6660; --line: #d6dad4; --brand: #086430; --brand-ink: #ffffff;
  --yes: #1f7a45; --yes-soft: #d9eee2; --no: #b3261e; --no-soft: #f9dcd9; --chip: #eceee9;
  box-sizing: border-box; min-height: 100vh; min-height: 100dvh; display: flex; align-items: center; justify-content: center;
  padding: 24px 16px 48px; background: var(--bg); color: var(--ink); color-scheme: light;
  font: 15px/1.5 'IBM Plex Sans', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif; -webkit-font-smoothing: antialiased;
}
.imi-plain *, .imi-plain *::before, .imi-plain *::after { box-sizing: border-box; }
.imi-plain-wrap { width: 100%; max-width: 440px; }
.imi-plain-kicker { margin: 0 0 2px; font-size: 12px; font-weight: 500; color: var(--muted); letter-spacing: .08em; text-transform: uppercase; line-height: 1.4; }
.imi-plain-title { margin: 0 0 18px; font-size: 22px; font-weight: 600; letter-spacing: -.01em; line-height: 1.25; }
.imi-plain-card { background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 18px 20px 20px; }
.imi-plain-card h1 { margin: 0 0 8px; font-size: 19px; font-weight: 600; line-height: 1.3; }
.imi-plain-card p { margin: 8px 0 0; }
.imi-plain-muted { color: var(--muted); }
.imi-plain-state { padding: 10px 12px; border-radius: 6px; background: var(--chip); color: var(--ink); font-weight: 600; }
.imi-plain-state.ok { background: var(--yes-soft); color: var(--yes); }
.imi-plain-state.bad { background: var(--no-soft); color: var(--no); }
.imi-plain-btn { display: inline-flex; align-items: center; justify-content: center; min-height: 44px; margin-top: 16px; padding: 0 18px; border-radius: 6px;
  border: 2px solid var(--brand); background: var(--brand); color: var(--brand-ink); font-weight: 700; text-decoration: none; }
.imi-plain-btn:hover { background: #054d24; border-color: #054d24; }
.imi-plain-btn:focus-visible { outline: 3px solid var(--brand); outline-offset: 2px; }
@media (max-width: 380px) { .imi-plain-title { font-size: 20px; } .imi-plain-card { padding: 16px; } .imi-plain-btn { width: 100%; } }
`;

export function PlainPage({ kicker = 'Food Safety Agency · IMI', children }) {
  return (
    <main className="imi-plain">
      <style>{PLAIN_CSS}</style>
      <div className="imi-plain-wrap">
        <p className="imi-plain-kicker">{kicker}</p>
        <p className="imi-plain-title">Independent Meat Inspection (IMI)</p>
        <div className="imi-plain-card">{children}</div>
      </div>
    </main>
  );
}
