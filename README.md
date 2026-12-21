# state_of_flow_

A Blender-rendered film loop and the latest set, on one static page.

## Architecture

- `index.html`: the page. Film full screen, live grain, SoundCloud player with a genre picker
- `sets.json`: newest set per genre, written by `scripts/sets.py` from the SoundCloud feed; a scheduled workflow refreshes it
- `blender/`: Python that builds the scene and renders the frames (`build_film.py`: the current film, a 24-bar story at 122 bpm, `--look sunset|night|peak`); `post.sh` (ffmpeg) makes the seamless loop and the analog look
- `assets/`: films (one per hour), logo, icons
