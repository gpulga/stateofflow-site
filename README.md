# state_of_flow_

A Blender-rendered film loop and the latest set, on one static page.

## Architecture

- `index.html`: the page. Film full screen, live grain, SoundCloud player
- `blender/`: Python that builds the scene and renders the frames (`build_b2b.py`: the b2b takas version); `post.sh` (ffmpeg) makes the seamless loop and the analog look
- `assets/`: film, logo, icons
- GitHub Pages serves `main`, or `b2b-takas` while the b2b version is up
