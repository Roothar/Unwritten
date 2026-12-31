"use strict";

// Only sends actions and draws what the server returns. Game text goes in as textContent.
const ATTRIBUTES = { MGT: "Might", AGI: "Agility", FOC: "Focus", CUN: "Cunning", PRE: "Presence", RES: "Resolve" };
const SKILLS = ["etiquette", "persuasion", "intimidation", "deception", "perception", "stealth",
  "lore_medicine", "tactics", "bladework", "ranged"];
const DEFAULTS = { etiquette: 2, persuasion: 2, perception: 2 };

const $ = (id) => document.getElementById(id);
let current = null;
let busy = false;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function words(id) {
  const text = id.replaceAll("_", " ");
  return text[0].toUpperCase() + text.slice(1);
}

async function call(path, body) {
  const options = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The server refused the request.");
  return data;
}

async function run(task) {
  if (busy) return;
  busy = true;
  document.body.classList.add("busy");
  $("error").textContent = "";
  try {
    await task();
  } catch (error) {
    $("error").textContent = error.message;
  } finally {
    busy = false;
    document.body.classList.remove("busy");
  }
}

function numberInput(box, key, label, value, min, max) {
  const row = element("div", undefined, "stat");
  const id = `stat-${key}`;
  const name = element("label", label);
  name.htmlFor = id;
  const input = element("input");
  Object.assign(input, { id, type: "number", min, max, value });
  input.dataset.key = key;
  input.addEventListener("input", countPoints);
  const step = (text, by, verb) => {
    const button = element("button", text);
    button.type = "button";
    button.setAttribute("aria-label", `${verb} ${label}`);
    button.addEventListener("click", () => {
      input.value = Math.min(max, Math.max(min, Number(input.value) + by));
      countPoints();
    });
    return button;
  };
  const stepper = element("span", undefined, "stepper");
  stepper.append(step("−", -1, "Lower"), input, step("+", 1, "Raise"));
  row.append(name, stepper);
  box.append(row);
}

function values(box) {
  return Object.fromEntries([...$(box).querySelectorAll("input")].map((i) => [i.dataset.key, Number(i.value)]));
}

function countPoints() {
  const show = (badge, box, budget) => {
    const left = budget - Object.values(values(box)).reduce((a, b) => a + b, 0);
    $(badge).textContent = `${left} points left`;
    $(badge).className = `points${left < 0 ? " over" : left === 0 ? " done" : ""}`;
  };
  show("attribute-points", "attributes", 36);
  show("skill-points", "skills", 6);
}

async function showStart() {
  Narrator.stop();
  const [packs, saves] = await Promise.all([call("api/packs"), call("api/saves")]);
  $("game").hidden = true;
  $("start").hidden = false;
  history.replaceState(null, "", location.pathname);

  const list = element("div", undefined, "save-list");
  list.append(...saves.map((save) => {
    const button = element("button", undefined, "save");
    button.type = "button";
    button.append(element("strong", save.name), element("small", `${save.updated_at} UTC`));
    button.addEventListener("click", () => run(async () => draw(await call(`api/games/${save.id}`))));
    return button;
  }));
  $("saves").replaceChildren(...(saves.length ? [element("h2", "Continue", "section-title"), list] : []));

  $("pack").replaceChildren(...packs.map((pack) => {
    const option = element("option", pack.title);
    option.value = pack.id;
    return option;
  }));
  const describe = () => {
    $("pack-description").textContent = packs.find((p) => p.id === $("pack").value)?.description ?? "No campaign is installed.";
  };
  $("pack").onchange = describe;
  describe();
  $("begin").disabled = !packs.length;
  await Library.show();
}

// A stable colour for each speaker, so voices can be told apart at a glance.
function hue(name) {
  return [...name].reduce((sum, letter) => (sum * 31 + letter.charCodeAt(0)) % 360, 7);
}

function paragraph(segment) {
  if (!segment.speaker) return element("p", segment.text);
  const node = element("div", undefined, "line");
  node.style.setProperty("--hue", hue(segment.speaker));
  const avatar = element("span", segment.speaker.split(" ").slice(0, 2).map((part) => part[0]).join(""), "avatar");
  avatar.setAttribute("aria-hidden", "true");
  const said = element("div");
  said.append(element("span", segment.speaker, "speaker"), element("p", segment.text));
  node.append(avatar, said);
  return node;
}

function rolled(entry) {
  if (entry.type === "text") return element("p", entry.text, "muted");
  const sign = entry.bonus < 0 ? "-" : "+";
  const chip = element("span", undefined, `roll ${entry.success ? "success" : "failure"}`);
  chip.append(element("b", words(entry.skill)), ` ${entry.die} ${sign} ${Math.abs(entry.bonus)} against ${entry.dc}. `,
    element("b", entry.success ? "Success." : "Failure."));
  const row = element("p");
  row.append(chip);
  return row;
}

function choiceButton(choice, index) {
  const button = action(undefined, "choose", { choice_id: choice.id });
  button.className = "choice";
  button.disabled = !choice.available;
  const tags = element("span", undefined, "tags");
  if (choice.skill) tags.append(element("span", `${words(choice.skill)} ${choice.chance}%`, "tag check"));
  if (choice.cost) tags.append(element("span", `Costs ${choice.cost.join(", ")}`, "tag cost"));
  if (!choice.available && choice.hint) tags.append(element("span", choice.hint, "tag"));
  const body = element("span");
  body.append(element("span", choice.label, "label"), tags);
  button.append(element("span", index + 1, "number"), body);
  return button;
}

function sheet(s) {
  const tiles = element("div", undefined, "tiles");
  for (const [name, value] of [["Level", s.level], ["XP", s.xp], ["Honor", s.honor], ["Silver", s.silver]]) {
    const tile = element("div");
    tile.append(element("small", name, "muted"), element("b", value));
    tiles.append(tile);
  }
  const list = (title, rows) => {
    const items = element("ul");
    items.append(...(rows.length ? rows : [["none"]]).map(([name, value]) => {
      const item = element("li");
      item.append(element("span", name), element("span", value, "muted"));
      return item;
    }));
    return [element("h3", title), items];
  };
  return [
    element("p", s.name, "who"), tiles,
    ...LevelUp.nodes(s.level_up),
    ...list("Items", s.items.map((item) => [item])),
    ...list("Companions", s.party.map((c) => [c.name, c.approval])),
    ...list("Reputation", s.reputation.map((r) => [r.name, r.value])),
  ];
}

// `quiet` redraws after a change in the sheet: stay where the player is and do not read again.
function draw(view, quiet) {
  const sameFight = current && current.id === view.id && current.combat && view.combat;
  current = view;
  location.hash = view.id;
  $("start").hidden = true;
  $("game").hidden = false;
  $("game").classList.toggle("fighting", Boolean(view.combat));
  $("campaign").textContent = view.title;
  $("location").textContent = view.location;

  $("last").replaceChildren(...view.last.map(rolled));

  const paragraphs = view.segments.map(paragraph);
  if (view.combat) paragraphs.push(element("p", view.combat.intro));
  paragraphs.push(...view.epilogue.map((text) => element("p", text)));
  $("text").replaceChildren(...paragraphs);

  if (view.combat) {
    Combat.draw($("battle"), view.combat, (body) => run(async () => {
      draw(await call(`api/games/${current.id}/combat`, { turn: current.turn, ...body }));
    }));
  } else {
    $("battle").replaceChildren();
  }

  $("choices").replaceChildren(...view.choices.map(choiceButton));
  $("sheet").replaceChildren(...sheet(view.status));
  LevelUp.announce(view.status.level_up);
  if (quiet) return;
  if (sameFight) Sfx.play(view.combat.sounds);
  else window.scrollTo(0, 0);
  // In a fight a quiet action must not cut off the line being read.
  if (!sameFight || view.narration) Narrator.read(view);
}

function action(label, kind, body) {
  const button = element("button", label);
  button.type = "button";
  button.addEventListener("click", () => run(async () => {
    draw(await call(`api/games/${current.id}/${kind}`, { turn: current.turn, ...body }));
  }));
  return button;
}

for (const [key, label] of Object.entries(ATTRIBUTES)) numberInput($("attributes"), key, label, 6, 3, 8);
for (const skill of SKILLS) numberInput($("skills"), skill, words(skill), DEFAULTS[skill] ?? 0, 0, 3);
countPoints();
// The sheet starts open where there is room for it beside the story.
$("character").open = window.matchMedia("(min-width: 62rem)").matches;

$("new-game").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => draw(await call("api/games", {
    pack_id: $("pack").value, name: $("name").value,
    attributes: values("attributes"), skills: values("skills"),
  })));
});
$("menu").addEventListener("click", () => run(showStart));

run(async () => {
  const id = location.hash.slice(1);
  if (/^\d+$/.test(id)) {
    try {
      draw(await call(`api/games/${id}`));
      return;
    } catch (error) {
      await showStart();
      throw error;
    }
  }
  await showStart();
});
