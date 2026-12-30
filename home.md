---
kicker: A UI framework written in Blood
title: Interfaces that repaint *only what changed*
about: Ovel keeps the tree of your interface between frames. When one thing changes, it rewrites that part of the draw list and repaints those pixels, and nothing else.
note: This panel is Ovel itself, built to WebAssembly. Press a control, type a name, or scroll the list. The outline shows the pixels it painted again.
---
## One change, one small cost

These numbers come from the [benchmarks](compare.html), measured on one Windows PC. A frame in which nothing changed does no work at all.

{{numbers}}

## Stream a reply into a thousand rows

Each word patches the glyphs of one row, and only that row's pixels are painted again. A scroll inside the encoded band writes no instances: Ovel moves the layer and paints the rows that came into view.

{{feed}}

## Fade a card as one

A card made a group draws its children into a layer of its own first, so they do not show through each other. Fading it rewrites one instance, not one for each child.

{{groups}}

## Next to Blood's own pkg/ui

The same window in both: a header, a sidebar and a feed of 1,000 text rows, 800 by 600 pixels. Ovel rewrites the run of the row that changed. pkg/ui walks its scene again.

pkg/ui does more in a frame, and it leaves text shaping to the GPU, so this is not the whole story. [The comparison](compare.html) has every number and what it leaves out.

{{race}}

## Small from the first frame

A node takes 44 bytes, and all text lives in one byte arena. The draw list keeps 40 bytes for each instance.

{{memory}}

## Every control, live

Checkboxes, switches, radio groups, sliders, progress bars, tabs, text fields, a virtual list, tooltips and cards. Each one on the [components page](components.html) runs, with the code that builds it beside it.

{{quilt}}

## Before you choose it

Ovel is young, and so is Blood. What you would miss today:

- Nothing reaches a GPU yet. The draw list is ready for one, but the only host draws with the CPU, as this page does.
- The font is a 5×7 bitmap for ASCII, Cyrillic and a few symbols. Other scripts draw a box for each character.
- It is built on Blood 0.0.26, and Blood still changes from one version to the next.
- The benchmarks ran on one Windows PC.

The [guide](guide.html) says how to build it and run the tests.
