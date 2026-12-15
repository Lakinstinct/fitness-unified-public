#!/usr/bin/env node
// Stage an openly licensed exercise picture set beside the catalogue's own.
//
// Why this exists (docs/media/README.md has the long version):
//
//   openGym's stills and animations are Gym visual's, licensed to openGym alone.
//   NOTICE.md there allows a non-commercial fork to keep the unmodified 180 px
//   set, which is what the build does today by fetching them at build time and
//   never committing them. That is fine for his own phone and no use to anyone
//   else, so the merged product also ships a set that may be redistributed.
//
//   The set used is Everkinetic's (https://github.com/everkinetic/data), which is
//   CC BY-SA 4.0: two drawings per exercise, 293 exercises, named in plain
//   English. It is the only openly licensed illustration set with a real
//   exercise vocabulary that we could find; the alternatives and why each was
//   refused are in docs/media/README.md.
//
// What this writes: one WebP per matched catalogue exercise, into the same
// folder and under the same file name the app already asks for
// (`exercise-media/still/<img>.webp`), so a catalogue exercise whose own file is
// not shipped still shows a picture. Nothing is overwritten: a file that is
// already there belongs to the fetched set and wins.
//
// Usage:
//   node scripts/catalogue/stage-open-media.mjs [--out web/public/exercise-media/still]
//                                               [--limit N] [--dry-run]

import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, writeFileSync, mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..')
const args = process.argv.slice(2)
const argOf = (name, fallback) => {
  const at = args.indexOf(name)
  return at >= 0 && args[at + 1] ? args[at + 1] : fallback
}
const OUT = join(ROOT, argOf('--out', 'web/public/exercise-media/still'))
const LIMIT = Number(argOf('--limit', '0')) || 0
const DRY = args.includes('--dry-run')

const EVERKINETIC = 'https://raw.githubusercontent.com/everkinetic/data/master'
const WIDTH = 480 // a phone screen is 390-430 px wide; 480 keeps it sharp when zoomed

/** A name reduced to what two catalogues can agree on. */
const norm = (value) =>
  String(value || '')
    .toLowerCase()
    .replace(/\(.*?\)/g, ' ')
    .replace(/[^a-z0-9]+/g, ' ')
    .replace(/\b(the|a|with|on|to|and)\b/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()

/** Singular of one word, roughly: enough to match "press" to "presses" and "curl" to "curls". */
const singular = (word) =>
  word.endsWith('ies') ? word.slice(0, -3) + 'y'
    : word.endsWith('ses') ? word.slice(0, -2)
    : word.endsWith('s') && !word.endsWith('ss') ? word.slice(0, -1)
    : word

const bag = (name) => norm(name).split(' ').filter(Boolean).map(singular).sort().join(' ')

/** The catalogue's own list, read from the module the app uses. */
async function catalogue() {
  const module = await import(join(ROOT, 'web/src/lib/exercises-data.js'))
  const rows = module.EXDB || []
  return rows
    .filter((ex) => ex && ex.img)
    .map((ex) => ({ id: String(ex.id), name: ex.n || ex.name || '', img: String(ex.img).replace(/\.webp$/i, '') }))
}

async function everkinetic() {
  const response = await fetch(`${EVERKINETIC}/exercises.json`)
  if (!response.ok) throw new Error(`everkinetic exercises.json: HTTP ${response.status}`)
  return response.json()
}

async function png(slug) {
  const number = String(slug.id_num || '').padStart(4, '0')
  const url = `${EVERKINETIC}/dist/png/${number}-relaxation.png`
  const response = await fetch(url)
  if (!response.ok) return null
  return Buffer.from(await response.arrayBuffer())
}

function toWebp(buffer, into) {
  // ImageMagick: strip metadata, flatten to white (the drawings are line art on
  // transparency), and write WebP at the catalogue's own picture width.
  execFileSync('magick', [
    'png:-', '-background', 'white', '-alpha', 'remove', '-alpha', 'off',
    '-resize', `${WIDTH}x${WIDTH}>`, '-quality', '82', `webp:${into}`,
  ], { input: buffer })
}

async function main() {
  const [cat, ek] = await Promise.all([catalogue(), everkinetic()])
  const byBag = new Map()
  const byTitle = new Map()
  for (const row of ek) {
    byBag.set(bag(row.title), row)
    byTitle.set(norm(row.title), row)
  }

  const matches = []
  for (const ex of cat) {
    const hit = byTitle.get(norm(ex.name)) || byBag.get(bag(ex.name))
    if (hit) matches.push({ ...ex, slug: hit.name, title: hit.title, everkinetic: hit })
  }

  const unique = new Map()
  for (const match of matches) if (!unique.has(match.img)) unique.set(match.img, match)
  const chosen = [...unique.values()].slice(0, LIMIT || undefined)

  const report = {
    catalogue: cat.length,
    everkinetic: ek.length,
    matched: chosen.length,
    licence: 'CC BY-SA 4.0 (Everkinetic)',
    source: 'https://github.com/everkinetic/data',
    written: [],
    skippedExisting: [],
    failed: [],
  }

  if (!DRY) mkdirSync(OUT, { recursive: true })
  const scratch = mkdtempSync(join(tmpdir(), 'open-media-'))

  for (const match of chosen) {
    const target = join(OUT, `${match.img}.webp`)
    if (existsSync(target)) {
      report.skippedExisting.push(match.img)
      continue
    }
    const bytes = await png(match.everkinetic)
    if (!bytes) {
      report.failed.push(match.slug)
      continue
    }
    if (DRY) {
      report.written.push(`${match.img}.webp <- ${match.slug}`)
      continue
    }
    const staged = join(scratch, `${match.img}.webp`)
    try {
      toWebp(bytes, staged)
      writeFileSync(target, readFileSync(staged))
      report.written.push(`${match.img}.webp <- ${match.slug}`)
    } catch (problem) {
      report.failed.push(`${match.slug}: ${problem.message}`)
    }
  }

  // A mapping, so a later run (or a reader) can see what came from where without
  // downloading anything.
  if (!DRY) {
    const mapPath = join(ROOT, 'docs/media/open-media-map.json')
    mkdirSync(dirname(mapPath), { recursive: true })
    const existing = existsSync(mapPath) ? JSON.parse(readFileSync(mapPath, 'utf8')) : {}
    for (const match of chosen) {
      existing[match.img] = {
        exercise: match.name,
        catalogueId: match.id,
        everkinetic: match.slug,
        title: match.title,
        licence: 'CC BY-SA 4.0',
        source: 'https://github.com/everkinetic/data',
      }
    }
    writeFileSync(mapPath, JSON.stringify(existing, null, 2) + '\n')
  }

  console.log(JSON.stringify({
    catalogue: report.catalogue,
    everkinetic: report.everkinetic,
    matched: report.matched,
    written: report.written.length,
    skippedExisting: report.skippedExisting.length,
    failed: report.failed.length,
    failures: report.failed.slice(0, 5),
    sample: report.written.slice(0, 5),
  }, null, 2))
}

main().catch((problem) => {
  console.error(problem.message)
  process.exit(1)
})
