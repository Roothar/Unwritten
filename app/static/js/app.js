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
  $("error").textContent = "";
  try {
    await task();
  } catch (error) {
    $("error").textContent = error.message;
  } finally {
    busy = false;
  }
}

function numberInput(box, key, label, value, min, max) {
  const row = element("label", label);
  const input = element("input");
  Object.assign(input, { type: "number", min, max, value });
  input.dataset.key = key;
  input.addEventListener("input", countPoints);
  row.append(input);
  box.append(row);
}

function values(box) {
  return Object.fromEntries([...$(box).querySelectorAll("input")].map((i) => [i.dataset.key, Number(i.value)]));
}

function countPoints() {
  const total = (box) => Object.values(values(box)).reduce((a, b) => a + b, 0);
  $("attribute-points").textContent = `${36 - total("attributes")} points left`;
  $("skill-points").textContent = `${6 - total("skills")} points left`;
}

async function showStart() {
  Narrator.stop();
  const [packs, saves] = await Promise.all([call("api/packs"), call("api/saves")]);
  $("game").hidden = true;
  $("start").hidden = false;
  history.replaceState(null, "", location.pathname);

  $("saves").replaceChildren(...(saves.length ? [element("h2", "Continue")] : []), ...saves.map((save) => {
    const button = element("button", `${save.name}, ${save.updated_at} UTC`);
    button.type = "button";
    button.addEventListener("click", () => run(async () => draw(await call(`api/games/${save.id}`))));
    const row = element("p");
    row.append(button);
    return row;
  }));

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

function draw(view) {
  const sameFight = current && current.id === view.id && current.combat && view.combat;
  current = view;
  location.hash = view.id;
  $("start").hidden = true;
  $("game").hidden = false;
  $("location").textContent = view.location;

  $("last").replaceChildren(...view.last.map((entry) => {
    if (entry.type === "text") return element("p", entry.text, "muted");
    const sign = entry.bonus < 0 ? "-" : "+";
    return element("p", `${words(entry.skill)}: ${entry.die} ${sign} ${Math.abs(entry.bonus)} against ${entry.dc}. ${entry.success ? "Success." : "Failure."}`,
      entry.success ? "success" : "failure");
  }));

  const paragraphs = view.segments.map((segment) => {
    const node = element("p");
    if (segment.speaker) node.append(element("span", segment.speaker, "speaker"));
    node.append(segment.text);
    return node;
  });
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

  const buttons = view.choices.map((choice) => {
    let label = choice.label;
    if (choice.skill) label += ` [${words(choice.skill)} ${choice.chance}%]`;
    if (choice.cost) label += ` [Costs ${choice.cost.join(", ")}]`;
    if (!choice.available && choice.hint) label += ` (${choice.hint})`;
    const button = action(label, "choose", { choice_id: choice.id });
    button.disabled = !choice.available;
    return button;
  });
  $("choices").replaceChildren(...buttons);

  const s = view.status;
  $("sheet").replaceChildren(...[
    `${s.name}, level ${s.level} (${s.xp} XP)`,
    `Honor ${s.honor}. Silver ${s.silver}.`,
    `Items: ${s.items.join(", ") || "none"}`,
    `Companions: ${s.party.map((c) => `${c.name} (${c.approval})`).join(", ") || "none"}`,
    `Reputation: ${s.reputation.map((r) => `${r.name} ${r.value}`).join(", ") || "none"}`,
  ].map((line) => element("p", line)));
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
