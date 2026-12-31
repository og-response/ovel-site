#!/bin/sh
# Builds the site into dist with Blood alone: the island in app goes to
# WebAssembly, and the builder in builder writes every page.
# Needs blood, wasm-ld from LLVM, and git. It fetches two things at pinned
# revs: the blood-web runtime files (keep WEB equal to the rev of blood-web
# in */package.blood) and Ovel (keep OVEL equal to the rev of ovel in
# */package.blood): its README gives the compare and guide pages, and the
# home page counts its tests.
set -e
cd "$(dirname "$0")"
WEB=84b98590412bd3a321cf437b4eb7f6838eec04ff
OVEL=41befef18504414b0e90a013f6c7c297b82ed28a
fetch() {
  if [ "$(git -C "$1" rev-parse HEAD 2>/dev/null)" != "$3" ]; then
    rm -rf "$1"
    git init -q "$1"
    git -C "$1" remote add origin "$2"
    git -C "$1" fetch -q --depth 1 origin "$3"
    git -C "$1" checkout -q FETCH_HEAD
  fi
}
fetch .blood-web https://github.com/anomalyco/blood-web.git "$WEB"
fetch .ovel https://github.com/og-response/Ovel.git "$OVEL"
mkdir -p .build
blood build app --release --target wasm32-unknown-unknown --emit cdylib --opt z -o .build/ovel.wasm
rm -rf dist
blood run ovel_site.main --release
