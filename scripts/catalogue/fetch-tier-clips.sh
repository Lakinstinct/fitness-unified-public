#!/bin/sh
# Take the sharper animations out of one of openGym's released APKs, for a build that wants
# more than the repository's 180 px MP4 set.
#
#   sh scripts/catalogue/fetch-tier-clips.sh pro /tmp/clips    # 360 px animated WebP
#   sh scripts/catalogue/fetch-tier-clips.sh plus /tmp/clips   # 240 px animated WebP
#
# LICENCE, read before using this for anything published from a server. openGym's own
# stage-media.mjs says 180 px is what may sit in a repository, a website or a self-hosted
# server, and that anything larger belongs inside a compiled app package. docs/media/README.md
# records openGym's author granting this project the animations and stills with no restriction
# and no further permission needed, and docs/mobile/media-tiers.md ships all three tiers on
# those terms. The two readings disagree for a web deployment; this script only fetches, it does
# not decide.
#
# The download is the release asset itself, checked against the sha256 GitHub publishes for it,
# and the media are lifted from the APK, never from a Play-signed build.
set -eu
TIER=${1:?usage: fetch-tier-clips.sh <plus|pro> <out-dir>}
OUT=${2:?usage: fetch-tier-clips.sh <plus|pro> <out-dir>}
VERSION=1.4.7
BASE=https://github.com/DuarteSantos8/openGym/releases/download/v${VERSION}
case "$TIER" in
  plus) ASSET=openGym-Plus-${VERSION}.apk
        SHA=48bdf75eb7c33ee7056e84de118bf42087ec4de1e1f35c078f8a10decf355705 ;;
  pro)  ASSET=openGym-HD-${VERSION}.apk
        SHA=55c9352f0afc75e8116df0d20b60fd27c53f7028e651d32cf3cff99a68891060 ;;
  *)    echo "unknown tier $TIER: plus or pro" >&2; exit 2 ;;
esac

CACHE=${CACHE_DIR:-${TMPDIR:-/tmp}}
APK="$CACHE/$ASSET"
if [ ! -f "$APK" ] || [ "$(sha256sum "$APK" | cut -d' ' -f1)" != "$SHA" ]; then
  curl -sL -o "$APK" "$BASE/$ASSET"
  GOT=$(sha256sum "$APK" | cut -d' ' -f1)
  if [ "$GOT" != "$SHA" ]; then
    echo "$ASSET sha256 mismatch: expected $SHA, got $GOT" >&2
    exit 1
  fi
fi

# unzip refuses an APK this size ("not enough memory for bomb detection"), so the entries are
# read with Python's zipfile, which has no such guard and needs nothing installed.
python3 - "$APK" "$OUT" <<'PY'
import os, sys, zipfile
apk, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
with zipfile.ZipFile(apk) as z:
    clips = [i for i in z.infolist()
             if i.filename.startswith('assets/public/exercise-media/clip/') and i.filename.endswith('.webp')]
    if not clips:
        sys.exit('no WebP animations in ' + apk)
    for i in clips:
        with z.open(i) as f, open(os.path.join(out, os.path.basename(i.filename)), 'wb') as w:
            w.write(f.read())
print('clips: %d -> %s' % (len(clips), out))
PY
