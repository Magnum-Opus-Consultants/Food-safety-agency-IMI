// The web app manifest (served by Next.js at /manifest.webmanifest). With it, Chrome on Android offers "Install app" / "Add to
// Home screen" for the inspector's phone page: the page then opens full screen from its own icon, like an app. The page's
// helper (public/sw.js) already keeps /phone on the phone, so the installed app opens with NO signal too.
// Needs https (or 127.0.0.1): on a plain http address the browser offers no install and the phone page cannot work anyway.
export default function manifest() {
  return {
    // The test site (imi.fsa-pty.co.za, 27 Nov 2026) serves only the office website: "Add to Home screen" opens it, with the IMI Inspector logo.
    id: '/manager',
    name: 'IMI Manager',
    short_name: 'IMI',
    description: 'FSA Independent Meat Inspection: the office website for regional managers, vets and head office.',
    start_url: '/manager',
    scope: '/',
    display: 'standalone',
    background_color: '#ffffff',
    theme_color: '#007890',
    lang: 'en-ZA',
    icons: [
      { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
      { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
      { src: '/icons/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
  };
}
