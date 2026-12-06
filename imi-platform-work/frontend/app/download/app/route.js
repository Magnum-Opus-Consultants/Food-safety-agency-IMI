// The Android app download. On the live site nginx answers /download/app itself (it checks the person's sign-in with the server and hands
// out the file), so this handler is never reached there. It runs on a developer's PC (next dev) only.
// 30 Nov 2026 (Ethan: "even though I am logged in, when I download the app I have to log in all over again"): it used to send the person
// to the LIVE site's download, a different server with its own sign-in. Now it checks the sign-in of THIS site (the session cookie, asked
// of the Django server this site talks to) and hands out the app file from this PC; not signed in: the office sign-in, then the download.
import { readFile } from 'node:fs/promises';
import path from 'node:path';

export const dynamic = 'force-dynamic';

const DJANGO = process.env.IMI_DJANGO_URL || 'http://127.0.0.1:3470';
// the published app (the same file as on the live site), from the app's own build folder next to this project
const APK = process.env.IMI_APK_FILE || path.resolve(process.cwd(), '..', '..', 'imi-flutter', 'build', 'dist', 'imi-inspector-0.2.4.apk');

export async function GET(request) {
  let signedIn = false;
  try {
    const r = await fetch(`${DJANGO}/api/v1/auth/me`, { headers: { cookie: request.headers.get('cookie') || '' }, cache: 'no-store' });
    signedIn = r.status === 200;
  } catch {
    signedIn = false;
  }
  // a relative address: the browser stays on the same host name (127.0.0.1 or the real site), so its sign-in cookie still applies
  if (!signedIn) return new Response(null, { status: 302, headers: { Location: '/office?download=1', 'Cache-Control': 'no-store' } });
  try {
    const file = await readFile(APK);
    return new Response(file, {
      headers: {
        'Content-Type': 'application/vnd.android.package-archive',
        'Content-Disposition': 'attachment; filename="IMI-Inspector.apk"',
        'Content-Length': String(file.length),
        'Cache-Control': 'no-store',
      },
    });
  } catch {
    return new Response('The app file is not on this PC. Build it (imi-flutter/build_release.ps1) or set IMI_APK_FILE.', {
      status: 404, headers: { 'Content-Type': 'text/plain; charset=utf-8' },
    });
  }
}
