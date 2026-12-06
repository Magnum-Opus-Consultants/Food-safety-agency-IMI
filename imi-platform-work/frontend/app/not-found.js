// The "page not found" page in Louis's look (28 Nov 2026; before: Next.js's own black-and-white 404). A server component with no stylesheet
// import (this file goes with every page): its few styles come with it (plain-look.js).
import Link from 'next/link';
import { PlainPage } from './plain-look';

export const metadata = { title: 'Page not found · IMI' };

export default function NotFound() {
  return (
    <PlainPage kicker="Food Safety Agency · IMI Manager">
      <h1>Page not found</h1>
      <p className="imi-plain-muted">There is no page at this address. The office website is at /manager.</p>
      <Link className="imi-plain-btn" href="/manager">Go to the office website</Link>
    </PlainPage>
  );
}
