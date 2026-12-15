// Regenerates backend/tests/fixtures/sharing-parity.json from openGym's own modules, so the
// Python port in app/modules/sharing is checked against the source rather than against itself.
//
//   node scripts/sharing/parity-fixture.mjs ../src-upstream/openGym > backend/tests/fixtures/sharing-parity.json
//
// Run it when the upstream moves. The fixture is committed because CI has no upstream checkout.
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const root = path.resolve(process.argv[2] || '../src-upstream/openGym');
const scopes = await import(pathToFileURL(path.join(root, 'api/trainers/scopes.js')).href);
const consent = await import(pathToFileURL(path.join(root, 'api/consent.js')).href);

const inputs = [
  null, {}, { workouts: 'view' }, { workouts: 'apply', metrics: 'apply' },
  { photos: 'apply', notes: 'suggest', nutrition: 'view' },
  { metrics: 'nonsense', workouts: 'off' }, { plans: 'suggest', bodyweight: 'view' },
  { measurements: 'apply', unknown: 'view' },
];

const out = {
  levels: scopes.LEVELS,
  categories: scopes.CATEGORIES,
  category_ids: scopes.CATEGORY_IDS,
  trainer_defaults: scopes.TRAINER_DEFAULTS,
  lead_modes: scopes.LEAD_MODES,
  clean: inputs.map(input => ({ input, apply: scopes.cleanScopes(input), view: scopes.cleanScopes(input, 'view') })),
  lead: [],
  shares_nothing: inputs.map(input => ({ input, value: scopes.sharesNothing(input) })),
  lead_mode: ['row', 'mirror', 'none', 'other', null].map(v => ({ input: v, value: scopes.leadModeOf(v) })),
  consent: consent.CONSENT_KINDS.map(kind => consent.currentConsent(kind)),
};

for (const mode of scopes.LEAD_MODES) {
  for (const trainer of [null, ...inputs.slice(1)]) {
    for (const picked of [null, { metrics: 'view', workouts: 'apply' }, { photos: 'view' }]) {
      out.lead.push({ mode, trainer, picked, scopes: scopes.leadScopes(mode, trainer, picked) });
    }
  }
}

process.stdout.write(JSON.stringify(out, null, 2) + '\n');
