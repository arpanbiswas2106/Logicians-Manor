const SFX = (() => {
  let ctx = null, master = null, crackleTimer = null, muted = false;
  try { muted = localStorage.getItem("logicians-manor-muted") === "1"; } catch (e) { }
  function init() {
    if (ctx) { if (ctx.state === "suspended") ctx.resume(); return; }
    const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
    ctx = new AC(); master = ctx.createGain(); master.gain.value = muted ? 0 : 0.55;
    const comp = ctx.createDynamicsCompressor(); master.connect(comp); comp.connect(ctx.destination);
  }
  const t0 = () => ctx.currentTime;
  function env(g, t, a, peak, d) { g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(peak, t + a); g.gain.exponentialRampToValueAtTime(0.0001, t + a + d); }
  function tone(freq, { type = "sine", t = 0, a = 0.005, d = 0.2, vol = 0.3, slide = 0, filter = 0 } = {}) {
    if (!ctx || muted) return;
    const o = ctx.createOscillator(), g = ctx.createGain(), when = t0() + t;
    o.type = type; o.frequency.setValueAtTime(freq, when);
    if (slide) o.frequency.exponentialRampToValueAtTime(Math.max(20, freq * slide), when + a + d);
    let out = o;
    if (filter) { const f = ctx.createBiquadFilter(); f.type = "lowpass"; f.frequency.value = filter; o.connect(f); out = f; }
    out.connect(g); g.connect(master); env(g, when, a, vol, d); o.start(when); o.stop(when + a + d + 0.05);
  }
  let noiseBuf = null;
  function noise({ t = 0, a = 0.002, d = 0.1, vol = 0.2, freq = 1200, q = 1, type = "bandpass", sweep = 0 } = {}) {
    if (!ctx || muted) return;
    if (!noiseBuf) { noiseBuf = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate); const ch = noiseBuf.getChannelData(0); for (let i = 0; i < ch.length; i++) ch[i] = Math.random() * 2 - 1; }
    const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain(), when = t0() + t;
    s.buffer = noiseBuf; f.type = type; f.frequency.setValueAtTime(freq, when); f.Q.value = q;
    if (sweep) f.frequency.exponentialRampToValueAtTime(freq * sweep, when + a + d);
    s.connect(f); f.connect(g); g.connect(master); env(g, when, a, vol, d);
    s.start(when, Math.random() * 0.5); s.stop(when + a + d + 0.05);
  }
  const api = {
    init, get muted() { return muted; },
    toggleMute() { init(); muted = !muted; try { localStorage.setItem("logicians-manor-muted", muted ? "1" : "0"); } catch (e) { } if (master) master.gain.value = muted ? 0 : 0.55; if (!muted) api.click(); },
    click() { tone(1800, { type: "triangle", d: 0.04, vol: 0.12 }); noise({ d: 0.03, vol: 0.08, freq: 3000 }); },
    open() { noise({ d: 0.25, vol: 0.12, freq: 700, sweep: 2.5, q: 0.8 }); tone(220, { type: "sine", d: 0.18, vol: 0.08, slide: 1.5 }); },
    close() { noise({ d: 0.22, vol: 0.1, freq: 1400, sweep: 0.4, q: 0.8 }); },
    paint() { tone(520 + Math.random() * 180, { type: "sine", d: 0.12, vol: 0.18, slide: 1.6 }); noise({ d: 0.08, vol: 0.06, freq: 2500 }); },
    place() { tone(180, { type: "triangle", d: 0.09, vol: 0.35, slide: 0.6 }); noise({ d: 0.05, vol: 0.18, freq: 900, q: 2 }); },
    lift() { tone(300, { type: "triangle", d: 0.07, vol: 0.18, slide: 1.3 }); },
    swap() { noise({ d: 0.18, vol: 0.14, freq: 1800, sweep: 0.5, q: 0.7 }); tone(140, { type: "triangle", t: 0.12, d: 0.08, vol: 0.25 }); },
    key() { tone(1320, { type: "square", d: 0.06, vol: 0.05, filter: 3000 }); tone(90, { type: "triangle", d: 0.04, vol: 0.2 }); },
    wrong() { tone(110, { type: "sawtooth", d: 0.35, vol: 0.18, filter: 900 }); tone(116, { type: "sawtooth", d: 0.35, vol: 0.15, filter: 900 }); },
    found() { [784, 988, 1175, 1568].forEach((f, i) => tone(f, { type: "sine", t: i * 0.08, d: 0.5, vol: 0.2 })); [2349, 3136].forEach((f, i) => tone(f, { type: "sine", t: 0.34 + i * 0.05, d: 0.35, vol: 0.06 })); },
    land() { tone(1568, { type: "sine", d: 0.4, vol: 0.15 }); tone(2093, { type: "sine", t: 0.03, d: 0.4, vol: 0.08 }); },
    hint() { tone(880, { type: "sine", d: 0.9, vol: 0.18 }); tone(1320, { type: "sine", t: 0.02, d: 0.9, vol: 0.07 }); },
    tick(urgent) { tone(urgent ? 1900 : 1500, { type: "square", d: 0.025, vol: urgent ? 0.07 : 0.04, filter: 4000 }); },
    heartbeat() { tone(62, { type: "sine", d: 0.16, vol: 0.5, slide: 0.7 }); tone(58, { type: "sine", t: 0.2, d: 0.2, vol: 0.35, slide: 0.7 }); },
    unlock() {
      tone(160, { type: "triangle", d: 0.08, vol: 0.4 }); noise({ d: 0.06, vol: 0.25, freq: 600, q: 3 });
      noise({ t: 0.25, a: 0.3, d: 1.1, vol: 0.09, freq: 420, q: 12, sweep: 1.6 });
      tone(95, { type: "sawtooth", t: 0.25, a: 0.2, d: 1.0, vol: 0.05, slide: 1.5, filter: 600 });
      [523, 659, 784, 1047].forEach((f, i) => tone(f, { type: "triangle", t: 1.0 + i * 0.12, d: 0.9, vol: 0.14 }));
      tone(1047, { type: "sine", t: 1.5, a: 0.05, d: 1.4, vol: 0.12 });
    },
    victory() { [[523, 0], [659, 0.15], [784, 0.3], [1047, 0.45], [784, 0.65], [1047, 0.8]].forEach(([f, t]) => tone(f, { type: "triangle", t, d: 0.5, vol: 0.18 })); [523, 659, 784].forEach(f => tone(f, { type: "sine", t: 1.0, a: 0.05, d: 1.8, vol: 0.12 })); },
    gameover() {
      [[392, 0], [370, 0.45], [349, 0.9]].forEach(([f, t]) => tone(f, { type: "sawtooth", t, a: 0.03, d: 0.38, vol: 0.14, filter: 1200 }));
      tone(330, { type: "sawtooth", t: 1.35, a: 0.05, d: 1.4, vol: 0.16, slide: 0.85, filter: 1000 });
      tone(55, { type: "sine", t: 0.02, a: 0.01, d: 1.6, vol: 0.5, slide: 0.5 }); noise({ d: 0.9, vol: 0.2, freq: 180, type: "lowpass" });
    },
    thunder() { noise({ a: 0.05, d: 2.2, vol: 0.28, freq: 160, type: "lowpass", sweep: 0.5 }); },
    fire(on) {
      if (on && !crackleTimer) {
        crackleTimer = setInterval(() => { if (Math.random() < 0.55) noise({ d: 0.015 + Math.random() * 0.03, vol: 0.02 + Math.random() * 0.05, freq: 1500 + Math.random() * 3500, q: 1.5 }); }, 90);
      } else if (!on && crackleTimer) { clearInterval(crackleTimer); crackleTimer = null; }
    },
  };
  return api;
})();
