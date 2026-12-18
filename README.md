# state_of_flow_

Website for state_of_flow_, a home DJ project. The page is one looping film: chrome letters
bouncing over a sunrise sea, gathering into `state_of_flow_`, melting into `sttfflw` and scattering
again, in time with 122 bpm. A SoundCloud player at the bottom always shows the latest set.

## Layout

| Path | What it is |
|---|---|
| `index.html` | The page: the film full screen, live film grain, the SoundCloud player |
| `assets/` | The film (`loop.mp4`), its poster, the logo, icons and link preview |
| `blender/build_scene.py` | Builds the scene in Blender and renders the frames |
| `blender/make_cloud_mask.py` | Turns the logo into the density map of the cloud in the sky |
| `blender/post.sh` | Makes the frames a seamless loop with an analog film look (ffmpeg) |

## Rebuilding the film

Needs Blender 4.5 and ffmpeg.

```sh
cd blender
# optional: redo the cloud from the logo
blender -b -P make_cloud_mask.py -- ../assets/dog.png cloud_mask.png
# check the motion for pops without rendering (prints the biggest frame-to-frame jumps)
blender -b -P build_scene.py -- --check
# render the 502 frames (about 40 minutes on an M3 at 1080p)
blender -b -P build_scene.py -- --res 1920x1080 --samples 24 --out /tmp/sof_frames
# frames -> seamless loop: 472 loop frames + 30 overlap at 30 fps
./post.sh /tmp/sof_frames 30 472 30 ../assets/loop.mp4 1920
```

The loop is 8 bars at 122 bpm. The letters are periodic, so only the water differs across the
seam; `post.sh` crossfades it over the 30 overlap frames.

## Licenses

Code is MIT (see `LICENSE`). The film, logo and other images in `assets/` are not covered by it.
The Neuton font is under the SIL Open Font License (`blender/fonts/OFL.txt`).
