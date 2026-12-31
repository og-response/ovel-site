"""Packs the rendered frames of the room into one 10-bit video, in the film's order.

blender -b --factory-startup -P film/room/plate.py -- FRAMES OUT
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import path


def main():
    folder, out = (os.path.abspath(a) for a in sys.argv[sys.argv.index("--") + 1:])
    frames = list(path.frames())
    sc = bpy.context.scene
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage, r.fps = 1920, 1080, 100, path.FPS
    sc.frame_start, sc.frame_end = 1, len(frames)
    sc.view_settings.view_transform = "Standard"
    sc.sequencer_colorspace_settings.name = "sRGB"
    strips = sc.sequence_editor_create().strips
    for i, f in enumerate(frames):
        file = os.path.join(folder, f"{f:04d}.png")
        if not os.path.exists(file):
            raise SystemExit(f"no frame {file}")
        strips.new_image(f"{f:04d}", file, 1, i + 1, fit_method="FIT").colorspace_settings.name = "sRGB"
    r.image_settings.media_type = "VIDEO"
    r.image_settings.file_format = "FFMPEG"
    r.image_settings.color_depth = "10"
    v = r.ffmpeg
    v.format, v.codec, v.constant_rate_factor, v.ffmpeg_preset, v.gopsize, v.audio_codec = "MPEG4", "H265", "PERC_LOSSLESS", "BEST", 24, "NONE"
    r.filepath, r.use_file_extension, r.use_sequencer = out, False, True
    bpy.ops.render.render(animation=True)


main()
