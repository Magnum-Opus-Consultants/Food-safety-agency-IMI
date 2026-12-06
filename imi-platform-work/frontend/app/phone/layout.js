// The web inspector page's own tab title (28 Nov 2026: an inspector at a computer opens it in a browser tab, next to the office website).
export const metadata = { title: 'IMI Inspector' };
// Louis's phone design (28 Nov 2026): the phone's status bar takes the page's dark green top bar.
export const viewport = { width: 'device-width', initialScale: 1, themeColor: '#0f5c4a' };

export default function PhoneLayout({ children }) {
  return children;
}
