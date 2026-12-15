// Regenerates backend/tests/fixtures/projection-parity.json from openGym's own projections.js,
// so the Python port is checked against the source rather than against itself.
//
//   node scripts/sharing/projection-parity.mjs ../src-upstream/openGym > backend/tests/fixtures/projection-parity.json
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const root = path.resolve(process.argv[2] || '../src-upstream/openGym');
const mod = await import(pathToFileURL(path.join(root, 'api/trainers/projections.js')).href);

const today = '2026-12-16';

const profile = {
  unit: 'kg',
  weekStart: 'mon',
  workouts: [
    { d: '2026-12-15', start: 1000, end: 3601000, name: 'Squat day', entries: [{ id: '0003', sets: [{ w: 100, r: 5, done: true }, { w: 60, r: 8, warmup: true, done: true }] }], prs: ['0003'] },
    { d: '2026-12-13', start: 1000, end: 2401000, name: 'Bench day', entries: [{ id: '0001', sets: [{ w: 80, r: 5, done: true }], note: 'slow' }], note: 'felt heavy' },
    { d: '2026-12-08', start: 1000, end: 3001000, name: 'Pull day', entries: [{ id: '0004', sets: [{ w: 0, r: 8, done: true }] }] },
    { d: '2026-11-30', start: 1000, end: 2400000, name: 'Legs', entries: [{ id: '0003', sets: [{ w: 110, r: 3, done: true }] }] },
  ],
  bodyweight: [{ d: '2026-11-20', w: 80 }, { d: '2026-12-14', w: 78.5 }],
  measurements: [{ d: '2026-12-01', chest: 102, note: 'morning' }],
  customMeasurements: [{ id: 'm1', name: 'Waist', unit: 'cm' }],
  dayNotes: { '2026-12-14': { tag: 'sleep', text: 'slept badly' } },
  routines: [{ id: 'r1', name: 'Full body', ex: [{ id: '0003', sets: 3 }], photo: 'x' }],
  customEx: [{ id: '0003', name: 'Back Squat', muscles: ['quads'] }],
  dayPlan: { '2026-12-17': 'r1', '2026-10-01': 'r1' },
  targetW: 75,
};

const levelSets = [
  { metrics: 'view', workouts: 'view', bodyweight: 'view', measurements: 'view', plans: 'view', notes: 'view', photos: 'view' },
  { workouts: 'view' },
  { metrics: 'view', workouts: 'view' },
  { metrics: 'view' },
  { notes: 'view' },
  {},
];

const out = { today, cases: [] };
for (const levels of levelSets) {
  out.cases.push({
    levels,
    summary: mod.summarize(profile, levels, { today }),
    project: mod.project(profile, levels, { today, limit: 2 }),
  });
}
out.empty = { summary: mod.summarize(null, levelSets[0], { today }), project: mod.project(null, levelSets[0], { today }) };
process.stdout.write(JSON.stringify(out, null, 2) + '\n');
