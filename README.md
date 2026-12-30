# The Ovel site

`sh site/build.sh` writes the site to `site/dist`. Serve the folder, for example with `python -m http.server -d site/dist`, and open it: a browser loads WebAssembly only over HTTP, so a page opened from the disk shows the still frames.

The site is Blood from end to end, on blood-web. The pages carry no script of their own: only the blood-web runtime and the island.

- **`site/app`** is the island: a blood-web part whose state is an Ovel scene. `demos.blood` builds one scene per component, `scene.blood` routes presses, keys, text, slider values, drags and ticks to the right widget, and `island.blood` draws the stage. The stage is a canvas with one real element over each part a press can reach: a button, a text field or a range input. So the keyboard, touch and screen readers work, and only the rects a frame repainted go to the canvas. `build.sh` builds it with `blood build site/app --target wasm32-unknown-unknown --emit cdylib --opt z`. One module serves every page.
- **`site/builder`** is a Blood program that writes the pages with blood-web's `web_build`. It renders each scene's first frame with Ovel and encodes it to a PNG, which shows until the island starts. It highlights the code on each page, and draws the logo and the 404 in Ovel's 5×7 font as SVG. The compare and guide pages are sections of the README, so the site and the README cannot disagree.
- **A new component:** add its builder to `demos()` in `site/app/demos.blood`, and put the code to show between `// sample: NAME` and `// end`. The builder makes its page, its card and its still.
- **blood-web** is pinned by rev in both `package.blood` files and in `build.sh`, which fetches that rev into `site/.blood-web` for the runtime scripts. Keep the three equal.
