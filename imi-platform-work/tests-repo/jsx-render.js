// Shared by the screen tests (phone-production-screens, phone-eod-screens): the front end's own JSX files (frontend/app/**.js) are compiled
// with the front end's own compiler (Next's SWC, from frontend/node_modules) and rendered with React's server renderer. A missing compiler
// is a FAILURE, not a skip (run `npm install` in frontend/ first).
import { createRequire, registerHooks } from 'node:module';
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const FRONT = fileURLToPath(new URL('../frontend/', import.meta.url));
const APP = path.join(FRONT, 'app') + path.sep;
const req = createRequire(path.join(FRONT, 'package.json'));
let ready = null;

export function loadJsx() {
  if (ready) return ready;
  ready = (async () => {
    const swc = req('next/dist/build/swc/index.js');
    await swc.loadBindings();
    const opts = { jsc: { parser: { syntax: 'ecmascript', jsx: true }, transform: { react: { runtime: 'automatic' } }, target: 'es2022' }, module: { type: 'es6' } };
    registerHooks({
      resolve(spec, ctx, next) {
        // the front end imports its own .js files without the extension ('./screens', './staffpick'), as Next.js allows
        if (spec.startsWith('.') && !path.extname(spec) && ctx.parentURL && fileURLToPath(ctx.parentURL).startsWith(APP)) {
          const f = path.resolve(path.dirname(fileURLToPath(ctx.parentURL)), `${spec}.js`);
          if (existsSync(f)) return { url: pathToFileURL(f).href, shortCircuit: true };
        }
        return next(spec, ctx);
      },
      load(url, ctx, next) {
        if (url.startsWith('file:') && url.endsWith('.js') && fileURLToPath(url).startsWith(APP)) {
          return { format: 'module', source: swc.transformSync(readFileSync(fileURLToPath(url), 'utf8'), opts).code, shortCircuit: true };
        }
        return next(url, ctx);
      },
    });
    const React = req('react');
    const render = req('react-dom/server').renderToStaticMarkup;
    const load = (rel) => import(pathToFileURL(path.join(APP, ...rel.split('/'))).href);
    return { React, render, load };
  })();
  return ready;
}

// Helpers on rendered HTML: the text as a person reads it, the opening tag of an element by its data-testid, and whether it is disabled.
export const text = (html) => html.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, '&').replace(/\s+/g, ' ');
export const tag = (html, id) => (html.match(new RegExp(`<[a-z]+[^>]*data-testid="${id.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}"[^>]*>`)) || [null])[0];
export const disabled = (html, id) => / disabled=""/.test(tag(html, id) || '');
