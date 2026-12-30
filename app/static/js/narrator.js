"use strict";

// Plays the server's audio for the lines on screen, one after another.
const Narrator = (() => {
  const SILENCE = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=";
  const toggle = document.getElementById("voice");
  // One element for everything: tablets only let an element play after it was started by a tap.
  const player = new Audio();
  let on = localStorage.getItem("unwritten.voice") === "on";
  let shown = null;

  const url = (view, line) => `api/games/${view.id}/audio/${line}?turn=${view.turn}`;

  function play(view, line) {
    if (!on || view !== shown || line >= view.narration) return;
    player.onended = () => play(view, line + 1);
    player.src = url(view, line);
    player.play().catch(() => {});
  }

  // Ask for the rest one by one, so later lines are made while the first one plays.
  async function prepare(view) {
    for (let line = 1; on && view === shown && line < view.narration; line++) {
      await fetch(url(view, line)).then((r) => r.blob()).catch(() => {});
    }
  }

  function stop() {
    shown = null;
    player.onended = null;
    player.pause();
  }

  function read(view) {
    stop();
    shown = view;
    play(view, 0);
    prepare(view);
  }

  function show() {
    toggle.setAttribute("aria-pressed", on);
  }

  toggle.addEventListener("click", () => {
    on = !on;
    localStorage.setItem("unwritten.voice", on ? "on" : "off");
    show();
    player.pause();
    if (!on) return;
    player.onended = null;
    player.src = SILENCE;
    player.play().catch(() => {});
    if (shown) play(shown, 0);
  });

  // After a reload the browser needs one tap before it will make a sound.
  document.addEventListener("click", (event) => {
    if (on && shown && event.target !== toggle && player.paused && !player.ended) play(shown, 0);
  }, { once: true });

  fetch("api/narrator").then((r) => r.json()).then((status) => { toggle.hidden = !status.available; }).catch(() => {});
  show();

  return { read, stop };
})();
