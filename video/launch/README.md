# Launch video

`pacecrest-launch.mp4`: 20 seconds, 1080x1920, 60 fps. Made with [HyperFrames](https://github.com/heygen-com/hyperframes).

The interface in it is drawn by the app's own code. The songs, files, names, the AI answer and the browser window are examples.

To make it again, from this folder:

1. `film.py` records the real interface: `python film.py ../.. assets/take.mp4`. It needs `requirements.txt` and ffmpeg.
2. `music.py` makes the soundtrack: `python music.py assets/music.wav`. It needs numpy and scipy.
3. Put these in `assets/`: `docs/logo-dark.png` as `logo.png`, `gsap.min.js`, Inter (variable, latin, woff2) as
   `fonts/Inter.woff2`, and `click`, `pop`, `key-press`, `whoosh`, `whoosh-short` and `impact-bass-1` (mp3) from the
   HyperFrames `media-use` skill. Those sounds are from Pixabay, under its Content License.
4. `compose.py` holds the headlines, camera moves and timing, and writes `index.html`.
5. `npx hyperframes render --fps 60 -o pacecrest-launch.mp4`
