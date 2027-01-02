/* Sound for the music demo. The tune is generated in the browser: no audio files, no licensed music. */
(() => {
  let ctx, out, timer, step = 0, next = 0, song = '';
  const ROOTS = [57, 52, 55, 60, 50];
  const hz = note => 440 * 2 ** ((note - 69) / 12);

  /* The player buttons of the demo, found by the "Next track" button beside them. */
  const toggles = () => [...document.querySelectorAll('button[aria-label="Next track"]')]
    .map(b => b.parentElement.querySelector('button[aria-label="Play"],button[aria-label="Pause"]'))
    .filter(Boolean);
  const playing = () => toggles().some(b => b.ariaLabel === 'Pause');

  function tone(note, at, length, level, type) {
    const osc = ctx.createOscillator(), gain = ctx.createGain();
    osc.type = type;
    osc.frequency.value = hz(note);
    gain.gain.setValueAtTime(0, at);
    gain.gain.linearRampToValueAtTime(level, at + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.001, at + length);
    osc.connect(gain).connect(out);
    osc.start(at);
    osc.stop(at + length);
  }

  function schedule() {
    const title = document.querySelector('#top h3, #top strong, #top b')?.textContent || '';
    if (title !== song) { song = title; step = 0; }
    const seed = [...song].reduce((sum, c) => sum + c.charCodeAt(0), 0);
    const beat = 0.24 + (seed % 3) * 0.03;
    while (next < ctx.currentTime + 0.3) {
      const root = ROOTS[seed % ROOTS.length] + [0, -4, -9, -2][Math.floor(step / 8) % 4];
      if (step % 8 === 0) [0, 7, 12, 16].forEach(i => tone(root + i, next, beat * 8, 0.05, 'sine'));
      if (step % 4 === 0) tone(root - 24, next, beat * 2, 0.16, 'sine');
      tone(root + [12, 16, 19, 23, 24, 19, 16, 14][(step * (1 + seed % 3)) % 8], next, beat * 1.6, 0.06, 'triangle');
      next += beat;
      step++;
    }
  }

  function sync() {
    const video = [...document.querySelectorAll('video')].some(v => !v.paused && !v.muted);
    const on = ctx && playing() && !document.hidden && !video;
    if (on && !timer) {
      ctx.resume();
      next = ctx.currentTime + 0.05;
      schedule();
      timer = setInterval(schedule, 100);
    } else if (!on && timer) {
      clearInterval(timer);
      timer = 0;
      ctx.suspend();
    }
    if (on) {
      const volume = document.querySelector('input[aria-label="Volume"]');
      out.gain.value = (volume ? volume.value / 100 : 0.6) * 0.9;
    }
  }

  /* Browsers only allow audio after a click, so it is created on the first Play. */
  document.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!ctx && button && /^(Play|Pause|Next track|Previous track)$/.test(button.ariaLabel || '')) {
      ctx = new AudioContext();
      out = ctx.createGain();
      out.connect(ctx.destination);
    }
    setTimeout(sync, 60);
  }, true);
  setInterval(sync, 400);
  document.addEventListener('visibilitychange', sync);
})();
