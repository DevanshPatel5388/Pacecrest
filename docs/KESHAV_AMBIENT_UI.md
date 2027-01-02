# Keshav appearance

Open Ask → Keshav → Appearance. Minimal is the default. Ambient adds a compact activity
indicator and optional Windows edge strips. Persona uses abstract eyes. Choose a violet,
blue or teal accent, edge brightness, speed, reduced motion, microphone levels, and the
pointer display or all displays. The dialog previews the indicator without opening audio.

## Implementation and limits

- ui/keshav.py:220 and ui/keshav_ambient.py:11 select a single display label from
  current backend state. The controller serial rejects stale worker results. This is
  a priority selector, not a complete lifecycle state machine.
- ui/keshav_ambient.py:40–180 uses four 6-DIP input-transparent tool windows per
  screen, a 33 ms timer during active Windows operation and 250 ms checks in reduced
  motion. Idle stops the timer. A 12-sample history uses Voice.level during listening.
  No output PCM is available from the current speech backend. Speaking uses a status
  indicator. The live app retains its existing notch expansion and does not implement
  the demo's full spring, traveling perimeter or completion transition.
- Screen removal hides strips. Lock, notification state and display-affinity checks
  suppress rendering when detected or unavailable. Windows behavior, GPU use, active
  FPS and screen sharing require native tests. Use Minimal for confidential sessions.
  No reliable detection of every screen sharing application is claimed.

## Controlled design demonstration

Run python tools/demo_keshav.py Keshav-Demo.mp4 with PySide6 and FFmpeg built with
flite and libx264. On headless Linux set QT_QPA_PLATFORM=offscreen. This standalone
fixture draws a sample desktop, chart and concept notch. Its waveform samples the
synthetic speech track. It never starts the real microphone or invokes a provider.
Verified with ffprobe, 1280 × 720 H.264, 300 frames at 30 fps and ten seconds of AAC.
This is a rendering of the intended interaction, not a recording of Windows or live AI.
