# The Ovel site

`node site/build.mjs` writes the site to `site/dist`. It needs Node and Blood, and no packages. Serve the folder, for example with `python -m http.server -d site/dist`, and open it: a page opened from the disk shows still pictures, because a browser loads WebAssembly only over HTTP.

- **Live scenes** are Ovel itself. `site/build.mjs` builds the `web` package with `blood build web --target wasm32-unknown-unknown --emit cdylib`, which needs `wasm-ld` from LLVM. `site/live.js` gives each `figure.live` its own scene, sends it pointer, wheel and key events, and copies only the rects a frame repainted into the canvas.
- **Stills:** the build renders the first frame of each scene in both tones to `frames/`, so a page without scripts shows the same.
- **The first page** is `site/home.md`: a heading, a few words and `{{name}}` for the thing to touch. `toys` in `site/build.mjs` has what each name draws.
- **Components:** add `site/components/NAME.md`, a scene `NAME` in `web/main.blood` with its code between `// sample: NAME` and `// end`, and its number in `SCENES` in `site/build.mjs`. The code on the page is that sample.
- **Numbers** come from the README tables, so the site and the README cannot disagree. The guide is the README itself.
- **Big numbers and the logo** are set in Ovel's 5×7 font: the build asks the WebAssembly for each glyph.
