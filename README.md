# The Ovel site

The site of [Ovel](https://github.com/og-response/Ovel), a retained UI framework in Blood. Every frame in its live scenes is drawn by Ovel, in WebAssembly, in the browser, and the pages are written by a Blood program with blood-web. The pages carry no script of their own: only the blood-web runtime and the island.

## Build

`sh build.sh` writes the site to `dist`. It needs Blood 0.0.30, `wasm-ld` from LLVM for the WebAssembly, and git. Serve the folder, for example with `python -m http.server -d dist`, and open it: a browser loads WebAssembly only over HTTP, so a page opened from the disk shows the still frames.

Set `SITE_BASE` to the path the site is served under, for example `SITE_BASE=/ovel-site sh build.sh`; leave it out at the root of a domain. Write a link to a page of this site with `Ctx.url`, which puts that path in front.

GitHub Actions builds every push and publishes `main` to https://og-response.github.io/ovel-site/ (`.github/workflows/build.yml`).

`blood test` runs the tests of the scenes: each one builds, lays out its targets and takes a press on each.

## How it is put together

- **`app`** is the island: a blood-web part whose state is an Ovel scene. `demos.blood`, `alive.blood`, `helper.blood`, `trip.blood` and `room.blood` build one scene per component, `scene.blood` routes presses, keys, text, slider values, drags and ticks to the right widget, and `island.blood` draws the stage. The stage is a canvas with one real element over each part a press can reach: a button, a text field or a range input. So the keyboard, touch and screen readers work, and only the rects a frame repainted go to the canvas. A press reaches the scene in window coordinates, without the place of its element, so the color panel's area, the cards in depth and the parts that follow the pointer hold a grid of cells that say where in them it is. The code editor lies under a real text field that holds the line up to the caret: the page tells no island where the caret of a field is, so it is always at the end, and what is typed, pasted or erased there goes to the editor. Of its keys the island takes those that `code_keys` lists. blood-web has no event for the wheel, for copy and for cut: `builder/hands.js` hands them to the island. A drag counts in scene units: blood-web measures the canvas, so the drag follows the finger at any width of the page. A scene shows itself in use until the visitor takes it: `acts.blood` holds a short script for each, `act.blood` plays it with a drawn pointer, and `builder/hands.js` starts it in view and stops it when a mouse, a tap or the keyboard comes. A new component needs a script there; a test checks that every step finds its part. Under a scene is a row of colors, `looks.blood`: this site's own and the twelve themes of `ovel.ledger.look`. A theme is what a part is made with, so another color makes the scene again. The pictures in the scenes, mountains and cloth, are worked out in `pictures.blood` when a scene is made. Small parts stand in a `near()` scene, whose text reads well on a phone. `build.sh` builds it with `blood build app --target wasm32-unknown-unknown --emit cdylib --opt z`. One module serves every page.
- **The font** of the scenes is Inter, the same way Ovel draws any TrueType font. A page has no files to read, so `python fonts/embed.py` cuts `fonts/Inter-Regular.ttf` to the letters listed in it and writes them to `app/inter.blood`; the headings are Inter SemiBold, in `app/strong.blood`. The pages use the same two files as their font. It does the same with JetBrains Mono for the scenes with code, and with Noto Sans JP, the fallback font of the text scene. That one is 9.6 MB, so only a cut of it is in `fonts`: to use other Japanese characters, add them to `fonts/japanese.py` and run it on the whole font first. Scenes are laid out in units and drawn at 4 pixels a unit, which the page shows as 2 CSS pixels, so text stays sharp on a dense screen; a still frame is that frame at half size. The scenes with cards in depth take 2 pixels a unit: the processor lays every pixel of a turned card on the page here, and four times fewer of them keep the cards moving. The logo is Inter too: `python fonts/mark.py` writes its outlines to `builder/mark.blood`.
- **`builder`** is a Blood program that writes the pages with blood-web's `web_build`. It renders each scene's first frame with Ovel and encodes it to a PNG, which shows until the island starts. It highlights the code on each page, and draws the logo and the 404 in Ovel's 5×7 font as SVG. The guide and compare pages are Ovel's `docs/guide.md` and `docs/benchmarks.md`, with the pictures of the guide, so the site and the repository cannot disagree. `film.blood` plays the same scripts and writes the moving pictures of the lists as animated PNG. `blood run ovel_site.films.main --release -- button switch` writes some of them to `.build/films`, to look at without a build of the site.
- **A new component:** add its builder to `demos()` in `app/demos.blood`, and put the code to show between `// sample: NAME` and `// end`. It takes its theme as `look` and its colors from that theme, so that it can be read in light and in dark; only what lies on a picture has colors of its own. The builder makes its page, its card, its still and its film.
- **Pins:** Ovel and blood-web are pinned by commit in both `package.blood` files and in `build.sh`, and `film/recorder/package.blood` and `film/ovel_fast/package.blood` pin the same Ovel. `build.sh` fetches blood-web's runtime scripts into `.blood-web` and Ovel into `.ovel` at those commits: Ovel's docs give the guide and compare pages, and the home page counts its tests. Keep them equal. To move to a newer Ovel, change its commit in all five places and run `blood pkg lock`.

## The film

`film` is a 17 second film of one night with an app made in Ovel. `film/room/path.py` holds its times and its camera; everything else follows that file.

- **`film/recorder`** runs the app without a window and writes its frames as video: the whole monitor, and each close view at a higher zoom.
- **`film/room`** is the room, made in Blender. GitHub's runners have no GPU, so the room is rendered on a PC with one and kept as `film/room/room.mp4`, with an empty monitor. `comp.py` lays the recorded app on the glass.
- **`film/ovel_night`** is the cut, the close views, the pointer, the light on the lens and the sound, in [Bloodshot](https://github.com/anomalyco/bloodshot).

`.github/workflows/film.yml` records the app, builds the film, checks every frame and the sound, and leaves `ovel-night.mp4` as an artifact. It runs by hand, or when a pull request touches `film`. The home page shows `film/web`, a smaller film and its poster, which the same run leaves as the artifact `web`: after a change to the film, put them there. After a change to `room.py` or `path.py`, render the room again first:

```sh
blender -b --factory-startup -P film/room/room.py -- FRAMES all --samples 128
blender -b --factory-startup -P film/room/plate.py -- FRAMES film/room/room.mp4
```

### The film about speed

`film/ovel_fast` is a 28 second film in which a microsecond lasts a second: the bar of pkg/ui fills all through it. It is one Blood program, and every frame is a frame of Ovel, drawn on the CPU. `ring.blood` works out the letter in 3D as a picture, `wall.blood` runs this site's scenes and lights up the rects they repaint, `shots.blood` holds the shots and their times, and `main.blood` takes the mean of several moments in a frame, which blurs what moves.

The numbers in `shots.blood` are those of Ovel's `docs/benchmarks.md`. After they change, or after any change to the film, `sh film/fast.sh` draws it again into `film/web/ovel-fast.mp4` and its poster `film/web/fast.jpg`; it needs Blood and ffmpeg, and takes a few minutes. The sound stays the one in the film. To put another one under it, name the file: `sh film/fast.sh sound.m4a`. The music and the sounds were made with ElevenLabs.
