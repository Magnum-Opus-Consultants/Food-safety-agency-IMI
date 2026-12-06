// The manifest link comes from app/manifest.js (Next.js adds it). appleWebApp and the apple icon do the same for an iPhone's
// "Add to Home Screen". The theme colour paints the phone's status bar in the installed app.
export const metadata = {
  title: 'IMI platform',
  applicationName: 'IMI inspector',
  icons: { icon: [{ url: '/icons/favicon-48.png', sizes: '48x48' }, { url: '/icons/icon-192.png', sizes: '192x192' }], apple: '/icons/apple-touch-icon.png' },
  appleWebApp: { capable: true, title: 'IMI', statusBarStyle: 'default' },
};

export const viewport = { width: 'device-width', initialScale: 1, themeColor: '#007890' };

export default function RootLayout({ children }) {
  return (
    <html lang="en-ZA">
      {/* suppressHydrationWarning: browser extensions (Grammarly, ColorZilla, ...) add attributes to <body> before React starts;
          this ignores only those attribute differences on <body> itself, nothing inside the page. */}
      <body suppressHydrationWarning style={{ fontFamily: 'system-ui, sans-serif', margin: '2rem' }}>{children}</body>
    </html>
  );
}
