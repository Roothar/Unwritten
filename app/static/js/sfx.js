"use strict";

// Short synthesised effects for the sounds the server reports, so no audio files are needed.
const Sfx = (() => {
  // name: [kind, start Hz, end Hz, seconds, volume]
  const SOUNDS = {
    hit: ["noise", 900, 300, 0.12, 0.5], crit: ["noise", 2500, 500, 0.25, 0.7],
    miss: ["noise", 3000, 5000, 0.1, 0.15], shot: ["noise", 1800, 100, 0.3, 0.8],
    bang: ["noise", 4000, 200, 0.4, 0.9], smoke: ["noise", 500, 250, 0.6, 0.3],
    stagger: ["square", 220, 90, 0.25, 0.2], fall: ["sine", 120, 40, 0.45, 0.6],
    heal: ["sine", 440, 880, 0.3, 0.25],
  };
  const toggle = document.getElementById("effects");
  let on = localStorage.getItem("unwritten.effects") !== "off";
  let context = null;

  function sound([kind, from, to, seconds, volume], at) {
    const gain = context.createGain();
    gain.gain.setValueAtTime(volume, at);
    gain.gain.exponentialRampToValueAtTime(0.001, at + seconds);
    gain.connect(context.destination);
    let source;
    let pitch;
    if (kind === "noise") {
      const buffer = context.createBuffer(1, Math.ceil(context.sampleRate * seconds), context.sampleRate);
      const data = buffer.getChannelData(0);
      for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;  // cosmetic only
      source = context.createBufferSource();
      source.buffer = buffer;
      const filter = context.createBiquadFilter();
      filter.type = "bandpass";
      pitch = filter.frequency;
      source.connect(filter).connect(gain);
    } else {
      source = context.createOscillator();
      source.type = kind;
      pitch = source.frequency;
      source.connect(gain);
    }
    pitch.setValueAtTime(from, at);
    pitch.exponentialRampToValueAtTime(to, at + seconds);
    source.start(at);
    source.stop(at + seconds);
  }

  // Called from the tap that sent the action, which is what lets a tablet make sound.
  function wake() {
    if (!on) return;
    context ??= new AudioContext();
    context.resume();
  }

  function play(names) {
    if (!on || !context) return;
    names.forEach((name, i) => SOUNDS[name] && sound(SOUNDS[name], context.currentTime + i * 0.18));
  }

  function show() {
    toggle.setAttribute("aria-pressed", on);
  }

  toggle.addEventListener("click", () => {
    on = !on;
    localStorage.setItem("unwritten.effects", on ? "on" : "off");
    show();
  });
  document.addEventListener("pointerdown", wake);
  show();

  return { play };
})();
