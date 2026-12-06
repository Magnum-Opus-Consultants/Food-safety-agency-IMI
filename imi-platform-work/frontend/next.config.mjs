// The front end never talks to the database. Everything under /api goes to the Django program on this Mac.
const DJANGO = process.env.IMI_DJANGO_URL || 'http://127.0.0.1:3470';

// A strict content policy (design section 6): nothing from outside this server. Next.js puts small inline scripts in
// its pages, so inline scripts are allowed; no eval, no outside scripts, fonts, images or connections.
const CSP = [
  "default-src 'self'", "script-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline'", "img-src 'self' data:",
  "font-src 'self'", "connect-src 'self'", "worker-src 'self'", "manifest-src 'self'", "frame-ancestors 'none'",
  "base-uri 'self'", "form-action 'self'", "object-src 'none'",
].join('; ');

export default {
  // The practice copy (scripts/practice-start.sh) builds into its own folder, so a test build never replaces it (and the other way round).
  distDir: process.env.IMI_NEXT_DIST || '.next',
  poweredByHeader: false,
  // the development-only "N" badge sat on top of the signed-in name in the side navigation's bottom-left corner (30 Nov 2026)
  devIndicators: { position: 'bottom-right' },
  async rewrites() {
    return [{ source: '/api/:path*', destination: `${DJANGO}/api/:path*` }];
  },
  async headers() {
    if (process.env.NODE_ENV !== 'production') return [];   // the dev server needs eval for its live reload
    return [{ source: '/:path*', headers: [
      { key: 'Content-Security-Policy', value: CSP },
      { key: 'X-Content-Type-Options', value: 'nosniff' },
      { key: 'Referrer-Policy', value: 'same-origin' },
    ] }];
  },
};
