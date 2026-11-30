#!/usr/bin/env bash
# Copies the data shared with the garden App into the companion's resources, so both
# give the same answers (MOUL-63). Run before every build; the copy is not committed.
#   - shared/confirmation/thresholds.json  (bands, Perch agreement, 2-of-4 rule)
#   - app/crosscheck/                      (Belgian GBIF weekly table, Perch aliases)
#   - app/library/                         (engravings and catalogue; songs when present,
#                                           only those under a store-compatible licence)
#   - app/fonts/                           (OFL fonts and their licences)
# Pass the full library built by the "Bird illustrations" workflow as $1 to bundle
# it instead of the small demo library committed in app/library.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
library="${1:-$root/app/library}"
out="$root/ios/MouflonCompanion/Resources/Shared"

rm -rf "$out"
mkdir -p "$out/crosscheck" "$out/fonts"
cp "$root/shared/confirmation/thresholds.json" "$out/thresholds.json"
cp "$root/app/crosscheck/belgium-weekly.json" "$root/app/crosscheck/perch-aliases.json" \
   "$root/app/crosscheck/manifest.json" "$out/crosscheck/"
cp -R "$library" "$out/library"
python3 "$here/store_licences.py" "$out/library"
cp "$root"/app/fonts/*.ttf "$root"/app/fonts/OFL-*.txt "$out/fonts/"
echo "Shared data copied to ${out#"$root"/}"
