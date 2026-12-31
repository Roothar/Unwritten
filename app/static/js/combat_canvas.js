"use strict";

// Draws the board the server sends and turns taps into actions. No rules live here.
const Combat = (() => {
  const CELL = 64;
  const FONT = "Inter, system-ui, sans-serif";
  const COLORS = {
    floor: "#1a2130", floorAlt: "#1f2737", line: "#2b3447", hero: "#93c48c", enemy: "#e07a68", ink: "#0b0e14",
    text: "#ebe6da", move: "rgba(143,188,220,0.14)", moveEdge: "#8fbcdc",
    gold: "#f2d190", poise: "#8fbcdc",
  };
  const ATTACKS = { quick: "Quick Strike", heavy: "Heavy Strike", shot: "Shoot" };
  let mode = "quick";

  function box(g, x, y, w, h, fill, stroke, radius = 6) {
    g.beginPath();
    g.roundRect(x, y, w, h, radius);
    if (fill) { g.fillStyle = fill; g.fill(); }
    if (stroke) { g.strokeStyle = stroke; g.stroke(); }
  }

  function disc(g, x, y, radius, fill) {
    g.beginPath();
    g.arc(x, y, radius, 0, 2 * Math.PI);
    g.fillStyle = fill;
    g.fill();
  }

  function label(g, text, x, y, size, color) {
    g.font = `bold ${size}px ${FONT}`;
    g.fillStyle = color;
    g.fillText(text, x, y);
  }

  // Each kind of cover has its own shape, so it reads without a caption.
  const TERRAIN = {
    half_cover(g, x, y) {
      box(g, x + 8, y + 32, 24, 22, "#86694a", "#c49c6c", 3);
      box(g, x + 33, y + 32, 24, 22, "#86694a", "#c49c6c", 3);
      box(g, x + 20, y + 11, 24, 21, "#9a7a55", "#d3ab79", 3);
    },
    full_cover(g, x, y) {
      box(g, x + 2, y + 2, CELL - 4, CELL - 4, "#5b6479", "#8b95ad", 4);
      g.strokeStyle = "#3b4356";
      g.beginPath();
      for (let row = 1; row < 4; row++) {
        g.moveTo(x + 2, y + row * 16);
        g.lineTo(x + CELL - 2, y + row * 16);
      }
      for (let row = 0; row < 4; row++) {
        for (const at of row % 2 ? [16, 48] : [32]) {
          g.moveTo(x + at, y + row * 16 + 2);
          g.lineTo(x + at, y + row * 16 + 16);
        }
      }
      g.stroke();
    },
    tall_grass(g, x, y) {
      box(g, x + 2, y + 2, CELL - 4, CELL - 4, "#1f3129");
      g.strokeStyle = "#79a878";
      g.lineWidth = 2;
      g.beginPath();
      for (const [dx, dy] of [[14, 28], [36, 22], [52, 36], [22, 52], [44, 56]]) {
        for (const lean of [-6, 0, 6]) {
          g.moveTo(x + dx, y + dy);
          g.lineTo(x + dx + lean, y + dy - 14);
        }
      }
      g.stroke();
      g.lineWidth = 1;
    },
    smoke(g, x, y) {
      for (const [dx, dy, r] of [[20, 24, 16], [42, 20, 14], [34, 40, 19], [50, 44, 12], [16, 46, 12]]) {
        disc(g, x + dx, y + dy, r, "rgba(176,178,188,0.34)");
      }
    },
  };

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
        g.fillStyle = (x + y) % 2 ? COLORS.floorAlt : COLORS.floor;
        g.fillRect(x * CELL, y * CELL, CELL, CELL);
        g.strokeStyle = COLORS.line;
        g.strokeRect(x * CELL + 0.5, y * CELL + 0.5, CELL - 1, CELL - 1);
      }
    }
    for (const t of combat.terrain) TERRAIN[t.type](g, t.x * CELL, t.y * CELL);

    const thrown = combat.items.find((i) => `item:${i.id}` === mode);
    for (const m of thrown ? [] : combat.moves) {
      const left = m.x * CELL, top = m.y * CELL;
      box(g, left + 4, top + 4, CELL - 8, CELL - 8, COLORS.move, COLORS.moveEdge);
      disc(g, left + CELL / 2, top + CELL / 2, 14, COLORS.ink);
      label(g, m.cost, left + CELL / 2, top + CELL / 2 + 1, 17, COLORS.text);
      label(g, "AP", left + CELL / 2, top + CELL - 12, 10, COLORS.moveEdge);
    }
    for (const u of combat.units) paintUnit(g, u, u.id === combat.active);
    for (const t of combat.smoke) TERRAIN.smoke(g, t.x * CELL, t.y * CELL);

    g.lineWidth = 2;
    for (const t of thrown?.tiles ?? []) {
      box(g, t.x * CELL + 6, t.y * CELL + 6, CELL - 12, CELL - 12, "rgba(242,209,144,0.12)", COLORS.gold);
    }
    g.lineWidth = 3;
    for (const t of combat.targets[mode] ?? []) {
      const u = combat.units.find((unit) => unit.id === t.id);
      const left = u.x * CELL, top = u.y * CELL;
      box(g, left + 2, top + 2, CELL - 4, CELL - 4, null, COLORS.gold, 8);
      box(g, left + 13, top + 14, CELL - 26, 22, COLORS.gold, null, 5);
      label(g, `${t.hit}%`, left + CELL / 2, top + 26, 16, COLORS.ink);
    }
    g.lineWidth = 1;
  }

  function paintUnit(g, u, isActive) {
    const left = u.x * CELL, top = u.y * CELL, x = left + CELL / 2, y = top + 28;
    if (isActive) {
      disc(g, x, y, 27, "rgba(242,209,144,0.30)");
      disc(g, x, y, 23, COLORS.gold);
    }
    disc(g, x, y + 3, 20, "rgba(0,0,0,0.35)");
    disc(g, x, y, 20, COLORS.ink);
    disc(g, x, y, 17, COLORS[u.side]);
    disc(g, x, y, 14, "rgba(11,14,20,0.14)");
    label(g, initials(u.name), x, y + 1, 15, COLORS.ink);
    bar(g, left + 6, top + CELL - 17, u.hp / u.max_hp, COLORS[u.side], 9);
    label(g, u.hp, x, top + CELL - 12, 9, COLORS.text);
    bar(g, left + 6, top + CELL - 7, u.poise / u.max_poise, COLORS.poise, 4);
    const state = u.staggered ? "STAGGER" : u.stance === "flow" ? "" : u.stance.toUpperCase();
    if (state) {
      box(g, x - 25, top + 1, 50, 12, COLORS.ink, null, 3);
      label(g, state, x, top + 8, 9, u.staggered ? COLORS.gold : COLORS.text);
    }
  }

  function initials(name) {
    const parts = name.split(" ");
    const last = parts.at(-1);
    if (/^\d+$/.test(last)) return parts[0][0] + last;
    return parts.length > 1 ? parts[0][0] + last[0] : name.slice(0, 2);
  }

  function bar(g, x, y, share, color, height) {
    g.fillStyle = COLORS.ink;
    g.fillRect(x, y, CELL - 12, height);
    g.fillStyle = color;
    g.globalAlpha = height > 5 ? 0.75 : 1;  // the HP number sits on the thick bar
    g.fillRect(x, y, (CELL - 12) * share, height);
    g.globalAlpha = 1;
  }

  // Whose turn it is and how many action points are left, as big dots.
  function turnBar(combat, hero) {
    const bar = element("div", undefined, "turn");
    if (!hero) {
      bar.append(element("strong", "The fight is over."));
      return bar;
    }
    const pips = element("span", undefined, "pips");
    pips.setAttribute("aria-hidden", "true");
    for (let i = 0; i < Math.max(4, combat.ap); i++) pips.append(element("i", undefined, i < combat.ap ? "full" : ""));
    bar.append(element("span", `Round ${combat.round} · ${hero.name}'s turn`),
      element("strong", `${combat.ap} AP`), pips);
    return bar;
  }

  function meter(name, value, max, className) {
    const row = element("div", undefined, `meter ${className}`);
    const track = element("span");
    const fill = element("i");
    fill.style.width = `${(100 * value) / max}%`;
    track.append(fill);
    row.append(element("small", name), track, element("small", `${value}/${max}`));
    return row;
  }

  function card(u, isActive) {
    const node = element("li", undefined, `${u.side}${isActive ? " active" : ""}${u.hp > 0 ? "" : " down"}`);
    const flags = [u.staggered && "staggered", u.braced && "braced", u.steadied && "steadied"].filter(Boolean);
    node.append(element("strong", `${initials(u.name)} · ${u.name}`),
      meter("HP", u.hp, u.max_hp, "hp"), meter("Poise", u.poise, u.max_poise, "poise"),
      element("small", [`${words(u.stance)} stance`, ...flags].join(", ")));
    return node;
  }

  function button(label, onClick, pressed) {
    const node = element("button", label);
    node.type = "button";
    if (pressed !== undefined) node.setAttribute("aria-pressed", pressed);
    node.addEventListener("click", onClick);
    return node;
  }

  // `send(body)` posts one combat action and redraws the page with the answer.
  function draw(panel, combat, send) {
    const hero = combat.units.find((u) => u.id === combat.active);
    const canvas = element("canvas");
    // Never taller than the screen, so the whole board can be seen at once.
    canvas.style.maxWidth = `min(100%, ${combat.width * CELL * 1.5}px, calc((100vh - 8rem) * ${combat.width / combat.height}))`;
    canvas.setAttribute("aria-label", "Battle board");
    const controls = element("div", undefined, "controls");
    const turnEnd = element("div", undefined, "controls");
    const attacks = element("div", undefined, "controls");
    const stances = element("div", undefined, "controls");
    const redraw = () => draw(panel, combat, send);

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
      const node = button(`${ATTACKS[kind]} (${combat.costs[kind]} AP${warning})`, () => { mode = kind; redraw(); }, kind === mode);
      node.disabled = combat.ap < combat.costs[kind];
      attacks.append(node);
    }
    for (const stance of combat.stances) {
      stances.append(button(`${words(stance)} stance (${combat.costs.stance} AP)`, () => send({ type: "stance", stance })));
    }
    if (combat.can_brace) stances.append(button(`Brace (${combat.costs.brace} AP)`, () => send({ type: "brace" })));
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
    const end = button(hero ? "End turn" : "Continue", () => send({ type: "end" }));
    end.className = "btn-primary";
    turnEnd.append(end);
    if (combat.can_flee) turnEnd.append(button("Flee", () => send({ type: "flee" })));

    const roster = element("ul", undefined, "roster");
    roster.append(...combat.units.map((u) => card(u, u.id === combat.active)));
    const log = element("div", undefined, "log");
    log.setAttribute("aria-live", "polite");
    log.append(...combat.log.slice().reverse().map((entry) => element("p", entry)));

    const hint = element("p", "Blue tiles show the AP a move costs. A gold frame shows your chance to hit.", "muted");
    const board = element("div", undefined, "board");
    board.append(canvas, hint);
    const group = (title, box) => {
      const node = element("div", undefined, "group");
      node.append(element("span", title, "eyebrow"), box);
      return node;
    };
    const command = element("div", undefined, "command panel");
    command.append(group("Attack", attacks), group("Stance", stances), group("Actions and items", controls), turnEnd);
    const layout = element("div", undefined, "battle-layout");
    layout.append(board, command);
    panel.replaceChildren(turnBar(combat, hero), layout, roster, log);
    paint(canvas, combat);
    // The first fight can be drawn before the board's font has arrived.
    if (!document.fonts.check(`bold 12px Inter`)) document.fonts.load(`bold 12px Inter`).then(() => paint(canvas, combat));
  }

  return { draw };
})();
