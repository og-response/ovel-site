#!/bin/sh
# Builds the site into site/dist with Blood alone: the island in site/app
# goes to WebAssembly, and the builder in site/builder writes every page.
# Needs blood, wasm-ld from LLVM, and git to fetch the blood-web runtime
# files (keep REV equal to the rev of blood-web in site/*/package.blood).
set -e
cd "$(dirname "$0")/.."
REV=84b98590412bd3a321cf437b4eb7f6838eec04ff
if [ "$(git -C site/.blood-web rev-parse HEAD 2>/dev/null)" != "$REV" ]; then
  rm -rf site/.blood-web
  git init -q site/.blood-web
  git -C site/.blood-web remote add origin https://github.com/anomalyco/blood-web.git
  git -C site/.blood-web fetch -q --depth 1 origin "$REV"
  git -C site/.blood-web checkout -q FETCH_HEAD
fi
mkdir -p site/.build
blood build site/app --release --target wasm32-unknown-unknown --emit cdylib --opt z -o site/.build/ovel.wasm
rm -rf site/dist
blood run ovel_site.main --release
