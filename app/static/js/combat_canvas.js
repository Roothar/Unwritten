"use strict";

// Draws the board the server sends and turns taps into actions. No rules live here.
const Combat = (() => {
  const CELL = 64;
  const COLORS = {
    floor: "#24212a", line: "#3a3642", hero: "#8fae7a", enemy: "#c4675a", ink: "#17151a",
    text: "#e8dfca", muted: "#8b919a", move: "rgba(143,174,122,0.22)", target: "#e8c15a",
    half_cover: "#6b5a44", full_cover: "#8b919a", tall_grass: "#3f5a35", smoke: "#565260",
  };
  const ATTACKS = { quick: "Quick Strike", heavy: "Heavy Strike", shot: "Shoot" };
  const TERRAIN = { half_cover: "low", full_cover: "wall", tall_grass: "grass", smoke: "smoke" };
  let mode = "quick";

  function paint(canvas, combat) {
    const ratio = window.devicePixelRatio || 1;
    canvas.width = combat.width * CELL * ratio;
    canvas.height = combat.height * CELL * ratio;
    const g = canvas.getContext("2d");
    g.scale(ratio, ratio);
    g.textAlign = "center";
    g.textBaseline = "middle";

    for (let x = 0; x < combat.width; x++) {
      for (let y = 0; y < combat.height; y++) {
        g.fillStyle = COLORS.floor;
        g.fillRect(x * CELL, y * CELL, CELL, CELL);
        g.strokeStyle = COLORS.line;
        g.strokeRect(x * CELL + 0.5, y * CELL + 0.5, CELL - 1, CELL - 1);
      }
    }
    for (const t of combat.terrain) {
      g.fillStyle = COLORS[t.type];
      const inset = t.type === "half_cover" ? 14 : 2;
      g.fillRect(t.x * CELL + inset, t.y * CELL + inset, CELL - 2 * inset, CELL - 2 * inset);
      g.fillStyle = COLORS.text;
      g.font = "11px Georgia, serif";
      g.fillText(TERRAIN[t.type], t.x * CELL + CELL / 2, t.y * CELL + CELL / 2);
    }
    for (const t of combat.smoke) {
      g.fillStyle = "rgba(139,145,154,0.45)";
      g.fillRect(t.x * CELL + 1, t.y * CELL + 1, CELL - 2, CELL - 2);
    }
    const thrown = combat.items.find((i) => `item:${i.id}` === mode);
    for (const t of thrown?.tiles ?? []) {
      g.strokeStyle = COLORS.target;
      g.strokeRect(t.x * CELL + 5.5, t.y * CELL + 5.5, CELL - 11, CELL - 11);
    }
    for (const m of thrown ? [] : combat.moves) {
      g.fillStyle = COLORS.move;
      g.fillRect(m.x * CELL + 3, m.y * CELL + 3, CELL - 6, CELL - 6);
      g.fillStyle = COLORS.muted;
      g.font = "11px Georgia, serif";
      g.fillText(`${m.cost} AP`, m.x * CELL + CELL / 2, m.y * CELL + CELL - 12);
    }
    for (const u of combat.units) {
      const left = u.x * CELL, top = u.y * CELL;
      g.fillStyle = COLORS[u.side];
      g.beginPath();
      g.arc(left + CELL / 2, top + CELL / 2 - 4, 19, 0, 2 * Math.PI);
      g.fill();
      if (u.id === combat.active) {
        g.strokeStyle = COLORS.text;
        g.lineWidth = 3;
        g.stroke();
        g.lineWidth = 1;
      }
      g.fillStyle = COLORS.ink;
      g.font = "bold 15px Georgia, serif";
      g.fillText(initials(u.name), left + CELL / 2, top + CELL / 2 - 4);
      bar(g, left + 8, top + CELL - 14, u.hp / u.max_hp, COLORS.enemy);
      bar(g, left + 8, top + CELL - 7, u.poise / u.max_poise, COLORS.muted);
      g.fillStyle = COLORS.text;
      g.font = "10px Georgia, serif";
      g.fillText(u.staggered ? "STAGGER" : u.stance.toUpperCase(), left + CELL / 2, top + 7);
    }
    for (const t of combat.targets[mode] ?? []) {
      const u = combat.units.find((unit) => unit.id === t.id);
      g.strokeStyle = COLORS.target;
      g.lineWidth = 3;
      g.strokeRect(u.x * CELL + 3, u.y * CELL + 3, CELL - 6, CELL - 6);
      g.lineWidth = 1;
      g.fillStyle = COLORS.target;
      g.fillRect(u.x * CELL + CELL - 30, u.y * CELL + 14, 28, 15);
      g.fillStyle = COLORS.ink;
      g.font = "bold 12px Georgia, serif";
      g.fillText(`${t.hit}%`, u.x * CELL + CELL - 16, u.y * CELL + 22);
    }
  }

  function initials(name) {
    const parts = name.split(" ");
    const last = parts.at(-1);
    if (/^\d+$/.test(last)) return parts[0][0] + last;
    return parts.length > 1 ? parts[0][0] + last[0] : name.slice(0, 2);
  }

  function bar(g, x, y, share, color) {
    g.fillStyle = COLORS.ink;
    g.fillRect(x, y, CELL - 16, 5);
    g.fillStyle = color;
    g.fillRect(x, y, (CELL - 16) * share, 5);
  }

  function button(label, onClick, pressed) {
    const node = element("button", label);
    node.type = "button";
    if (pressed !== undefined) node.setAttribute("aria-pressed", pressed);
    node.addEventListener("click", onClick);
    return node;
  }

  // `send(body)` posts one combat action and redraws the page with the answer.
  function draw(box, combat, send) {
    const hero = combat.units.find((u) => u.id === combat.active);
    const canvas = element("canvas");
    canvas.style.maxWidth = `${combat.width * CELL * 1.5}px`;
    canvas.setAttribute("aria-label", "Battle board");
    const controls = element("div", undefined, "controls");
    const redraw = () => draw(box, combat, send);

    canvas.addEventListener("click", (event) => {
      const rect = canvas.getBoundingClientRect();
      const x = Math.floor(((event.clientX - rect.left) / rect.width) * combat.width);
      const y = Math.floor(((event.clientY - rect.top) / rect.height) * combat.height);
      const unit = combat.units.find((u) => u.x === x && u.y === y);
      const thrown = combat.items.find((i) => `item:${i.id}` === mode);
      if (thrown) {
        if (thrown.tiles.some((t) => t.x === x && t.y === y)) send({ type: "item", item: thrown.id, x, y });
      } else if (unit && (combat.targets[mode] ?? []).some((t) => t.id === unit.id)) send({ type: mode, target: unit.id });
      else if (!unit && combat.moves.some((m) => m.x === x && m.y === y)) send({ type: "move", x, y });
    });

    const modes = Object.keys(ATTACKS).filter((kind) => (kind === "shot" ? hero?.ranged : hero?.melee));
    const armed = combat.items.filter((i) => i.tiles.length).map((i) => `item:${i.id}`);
    if (!modes.includes(mode) && !armed.includes(mode)) mode = modes[0] ?? "quick";
    for (const kind of modes) {
      const warning = kind === "shot" && combat.shot_cheats ? ", cheating: -20 Honor" : "";
      controls.append(button(`${ATTACKS[kind]} (${combat.costs[kind]} AP${warning})`, () => { mode = kind; redraw(); }, kind === mode));
    }
    for (const stance of combat.stances) {
      controls.append(button(`${words(stance)} stance (${combat.costs.stance} AP)`, () => send({ type: "stance", stance })));
    }
    if (combat.can_brace) controls.append(button(`Brace (${combat.costs.brace} AP)`, () => send({ type: "brace" })));
    if (combat.can_reload) controls.append(button(`Reload (${combat.costs.reload} AP)`, () => send({ type: "reload" })));
    for (const item of combat.items) {
      const note = `(${combat.costs.item} AP, ${item.count} left${item.cheat ? ", cheating: -20 Honor" : ""})`;
      if (item.tiles.length) {
        const key = `item:${item.id}`;
        controls.append(button(`Throw ${item.name} ${note}`, () => { mode = mode === key ? "quick" : key; redraw(); }, mode === key));
      }
      for (const id of item.units) {
        const name = combat.units.find((u) => u.id === id).name;
        controls.append(button(`${item.name} on ${name} ${note}`, () => send({ type: "item", item: item.id, target: id })));
      }
    }
    controls.append(button(hero ? "End turn" : "Continue", () => send({ type: "end" })));
    if (combat.can_flee) controls.append(button("Flee", () => send({ type: "flee" })));

    const roster = element("ul", undefined, "roster");
    for (const u of combat.units) {
      const flags = [u.staggered && "staggered", u.braced && "braced", u.steadied && "steadied"].filter(Boolean);
      const line = element("li", `${initials(u.name)}  ${u.name}: ${u.hp}/${u.max_hp} HP, ${u.poise}/${u.max_poise} Poise, `
        + `${u.stance} stance${flags.length ? `, ${flags.join(", ")}` : ""}`, u.side);
      roster.append(line);
    }
    const log = element("div", undefined, "log");
    log.setAttribute("aria-live", "polite");
    log.append(...combat.log.slice().reverse().map((entry) => element("p", entry)));

    const turn = element("p", hero ? `Round ${combat.round}. ${hero.name}'s turn: ${combat.ap} AP.` : "The fight is over.", "turn");
    const hint = element("p", "Tap a green tile to move, or a framed enemy to attack. The number is your chance to hit.", "muted");
    box.replaceChildren(turn, canvas, hint, controls, roster, log);
    paint(canvas, combat);
  }

  return { draw };
})();
