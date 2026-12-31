#!/usr/bin/env bash
# Rebuild src/bau/ui/world3d/three.js: the parts of three.js (MIT) the 3D headquarters uses, in one
# file, so Jarvis loads nothing from the internet. Needs npm; run it only to move to a new version.
set -euo pipefail
THREE=0.188.0
ESBUILD=0.28.2
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
npm init -y >/dev/null
npm install --silent --ignore-scripts "three@$THREE" "esbuild@$ESBUILD"
grep -oh 'T\.[A-Z][A-Za-z0-9]*' "$root"/src/bau/ui/world3d/{people,scene}.js | sort -u | cut -c3- > names
declare -A addon=([RoundedBoxGeometry]=geometries/RoundedBoxGeometry [RoomEnvironment]=environments/RoomEnvironment
  [OrbitControls]=controls/OrbitControls [EffectComposer]=postprocessing/EffectComposer
  [RenderPass]=postprocessing/RenderPass [UnrealBloomPass]=postprocessing/UnrealBloomPass
  [OutputPass]=postprocessing/OutputPass)
echo 'export { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";' > entry.js
while read -r n; do
  if [ -n "${addon[$n]:-}" ]; then echo "export { $n } from \"three/addons/${addon[$n]}.js\";"
  else echo "export { $n } from \"three\";"; fi
done < names >> entry.js
node node_modules/esbuild/install.js
{ echo "/* three.js $THREE, MIT License"; sed 's/^/ * /' node_modules/three/LICENSE; echo " * Built by scripts/world3d_three.sh */"
  npx esbuild entry.js --bundle --format=esm --minify --target=es2020 --legal-comments=none; } > three.js
cp three.js "$root/src/bau/ui/world3d/three.js"
ls -l "$root/src/bau/ui/world3d/three.js"
