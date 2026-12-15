#!/usr/bin/env node
// Copies the merged web app's static build into the shell's www/ folder.
// The shell never holds a copy of the app's source: it wraps whatever dist the
// web build produces. Falls back to the placeholder page when no build exists.
import { existsSync, rmSync, cpSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const shellRoot = resolve(here, '..');
const repoRoot = resolve(shellRoot, '..');
const www = join(shellRoot, 'www');
const placeholder = join(shellRoot, 'placeholder');

const candidates = [
  process.env.WEB_DIST,
  join(repoRoot, 'web', 'dist'),
  join(repoRoot, 'frontend', 'dist'),
].filter(Boolean);

const found = candidates.find((p) => existsSync(join(p, 'index.html')));

if (!found) {
  console.log('copy-web: no web build found, keeping the placeholder page');
  console.log('copy-web: looked in', candidates.join(', '));
  if (!existsSync(join(www, 'index.html')) && existsSync(placeholder)) {
    cpSync(placeholder, www, { recursive: true });
    console.log('copy-web: restored the placeholder into www/');
  }
  process.exit(0);
}

console.log('copy-web: using', found);
rmSync(www, { recursive: true, force: true });
cpSync(found, www, { recursive: true });

const index = readFileSync(join(www, 'index.html'), 'utf8');
if (/<script[^>]+src="\//.test(index) || /<link[^>]+href="\//.test(index)) {
  console.warn('copy-web: WARNING the build references absolute /assets paths;');
  console.warn('copy-web: the SPA needs a relative base (Vite base: "./") to run inside the app.');
}
console.log('copy-web: done, www/ now holds the merged app build');
