"use strict";

// Spending level-up points in the character sheet. Uses element(), words(), run(),
// call(), draw() and ATTRIBUTES from app.js, which loads after this file.
const LevelUp = (() => {
  function spend(kind, name) {
    run(async () => {
      const view = await call(`api/games/${current.id}/train`, { turn: current.turn, kind, name });
      // The turn moved on, so lines still queued for the old one can no longer be fetched.
      Narrator.stop();
      draw(view, true);
    });
  }

  function nodes(levelUp) {
    return Object.entries(levelUp).flatMap(([kind, choice]) => {
      const list = element("ul");
      list.append(...choice.options.map((option) => {
        const name = kind === "attribute" ? ATTRIBUTES[option.id] : words(option.id);
        const button = element("button", "+");
        button.type = "button";
        button.setAttribute("aria-label", `Raise ${name}`);
        button.addEventListener("click", () => spend(kind, option.id));
        const item = element("li");
        item.append(element("span", `${name} ${option.value}`), button);
        return item;
      }));
      const left = `${choice.points} ${kind} point${choice.points > 1 ? "s" : ""} to spend`;
      return [element("h3", left), list];
    });
  }

  function announce(levelUp) {
    const summary = document.querySelector("#character summary");
    summary.textContent = Object.keys(levelUp).length ? "Character: level up" : "Character";
  }

  return { nodes, announce };
})();
