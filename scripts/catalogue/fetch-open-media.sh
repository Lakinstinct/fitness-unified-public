#!/bin/sh
# Put openGym's 180 px exercise media in catalogue/media, from the pinned commit.
#
# Why this is a script and not a step in one workflow: two builds need the same media,
# the Android package and the demo web build, and when each carried its own copy of
# these lines they could drift apart - one pinning a different commit, one copying a
# different folder. This is the only place that fetches it.
#
# The media are never committed: about 220 MB of stills and clips would slow every
# clone for no gain (docs/media/README.md has the licensing history). A checkout that
# already carries catalogue/media costs nothing, so a cached workspace is unaffected.
#
#   sh scripts/catalogue/fetch-open-media.sh
#
# Environment, both optional:
#   UPSTREAM      the repository to fetch from
#   UPSTREAM_SHA  the commit to fetch, pinned so a build is repeatable
set -eu
UPSTREAM=${UPSTREAM:-https://github.com/DuarteSantos8/openGym.git}
UPSTREAM_SHA=${UPSTREAM_SHA:-1160bc003c7f568482331a089dcba18e6a472036}
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)

if [ -d "$ROOT/catalogue/media/still" ]; then
  echo "the repository carries the media already"
  exit 0
fi

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
git init -q "$WORK"
cd "$WORK"
git remote add origin "$UPSTREAM"
git fetch -q --depth 1 origin "$UPSTREAM_SHA"
git checkout -q FETCH_HEAD
mkdir -p "$ROOT/catalogue" "$ROOT/scripts/catalogue"
cp -r catalogue/media "$ROOT/catalogue/"
# The stager that copies media next to a built app lives upstream too; take it with the media
# so the two are always the same version.
cp scripts/catalogue/stage-media.mjs "$ROOT/scripts/catalogue/"
echo "media: $(ls "$ROOT/catalogue/media/still" | wc -l) stills, $(ls "$ROOT/catalogue/media/clip" | wc -l) animations"
