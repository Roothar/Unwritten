"use strict";

// Campaign Studio: sends the form and the answers, draws what the server returns.
const $ = (id) => document.getElementById(id);
const ORDER = ["world", "graph", "dialogue", "done"];
let draft = null;
let modelServer = false;
let timer = null;
let busy = false;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function call(path, body, method) {
  const options = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  if (method) options.method = method;
  const response = await fetch(`api/studio${path}`, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The server refused the request.");
  return data;
}

async function run(task) {
  if (busy) return;
  busy = true;
  $("error").textContent = "";
  $("notice").textContent = "";
  try {
    await task();
  } catch (error) {
    $("error").textContent = error.message;
  } finally {
    busy = false;
  }
}

async function showHome() {
  clearTimeout(timer);
  draft = null;
  history.replaceState(null, "", location.pathname);
  const data = await call("");
  modelServer = data.model_server;
  $("model-name").textContent = data.model || "The server's default model.";
  $("draft").hidden = true;
  $("home").hidden = false;

  const rows = data.drafts.map((row) => {
    const button = element("button", `${row.title} (${row.stage === "done" ? "written" : `at: ${row.stage}`})`);
    button.type = "button";
    button.addEventListener("click", () => run(() => open(row.id)));
    return button;
  });
  $("drafts").replaceChildren(...(rows.length ? [element("h2", "Drafts", "section-title")] : []), ...rows);

  const select = $("brief").elements.world_id;
  select.replaceChildren(...data.worlds.map((world) => {
    const option = element("option", world.title);
    option.value = world.id;
    return option;
  }));
}

async function open(id) {
  const view = await call(`/drafts/${id}`);
  $("answer").value = "";
  $("prompt").hidden = true;
  $("file-text").value = "";
  $("files").open = false;
  $("home").hidden = true;
  $("draft").hidden = false;
  show(view);
}

function show(view) {
  draft = view;
  history.replaceState(null, "", `#${view.id}`);
  $("draft-title").textContent = view.title;
  for (const step of $("steps").children) {
    const at = ORDER.indexOf(view.stage);
    const mine = ORDER.indexOf(step.dataset.stage);
    step.className = mine < at ? "done" : mine === at ? "current" : "";
    step.hidden = view.kind === "storyline" && step.dataset.stage === "world";
  }
  const written = view.stage === "dialogue" ? `${view.scenes_written} of ${view.scenes} scenes have their words.` : "";
  $("progress").textContent = view.running
    ? `The model is writing (attempt ${view.attempt}). This can take several minutes. ${written}`
    : view.stage === "done" ? "Everything is written." : written;
  $("problem").textContent = view.problem;
  const open = !view.running && view.stage !== "done";
  $("auto").hidden = !modelServer || view.stage === "done";
  $("generate").disabled = view.running;
  $("manual").hidden = !open;
  $("counts").textContent = `${view.errors} errors, ${view.warnings} warnings.`;
  $("report").value = view.report;
  $("report").hidden = !view.report;
  const chosen = $("file").value;
  $("file").replaceChildren(element("option", "Choose a file"), ...view.files.map((name) => element("option", name)));
  $("file").firstChild.value = "";
  $("file").value = view.files.includes(chosen) ? chosen : "";
  $("save-file").disabled = view.running;
  $("delete").disabled = view.running;
  $("install").disabled = view.running || !view.installable;
  $("export").hidden = view.running || !view.installable;
  $("export").href = `api/studio/drafts/${view.id}/export`;

  clearTimeout(timer);
  if (view.running) timer = setTimeout(poll, 3000);
}

async function poll() {
  const id = draft?.id;
  if (!id) return;
  try {
    const view = await call(`/drafts/${id}`);
    if (draft?.id === id) show(view);
  } catch {
    timer = setTimeout(poll, 10000); // the server may be restarting
  }
}

$("brief").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.target.elements;
  const body = {};
  for (const name of ["kind", "title", "conflict", "setting", "tone", "difficulty", "notes"]) body[name] = form[name].value;
  for (const name of ["acts", "scenes_per_act", "factions", "companions"]) body[name] = Number(form[name].value);
  if (body.kind === "storyline") body.world_id = form.world_id.value || null;
  run(async () => {
    const view = await call("/drafts", body);
    event.target.reset();
    showKind();
    await open(view.id);
  });
});

function showKind() {
  const storyline = $("brief").elements.kind.value === "storyline";
  $("world-field").hidden = !storyline;
  for (const node of document.querySelectorAll(".world-only")) node.hidden = storyline;
}

$("brief").elements.kind.addEventListener("change", showKind);
$("close").addEventListener("click", () => run(showHome));
$("generate").addEventListener("click", () => run(async () => show(await call(`/drafts/${draft.id}/generate`, {}))));

$("copy").addEventListener("click", () => run(async () => {
  const { text } = await call(`/drafts/${draft.id}/prompt`);
  $("prompt").value = text;
  // Plain http on the home network has no clipboard API, so fall back to selecting the text.
  try {
    await navigator.clipboard.writeText(text);
    $("notice").textContent = "Request copied.";
  } catch {
    $("prompt").hidden = false;
    $("prompt").focus();
    $("prompt").select();
    $("notice").textContent = document.execCommand("copy") ? "Request copied." : "Copy the selected text below.";
  }
}));

$("submit-answer").addEventListener("click", () => run(async () => {
  const text = $("answer").value.trim();
  if (!text) throw new Error("Paste the answer first.");
  const view = await call(`/drafts/${draft.id}/answer`, { text });
  if (!view.problem) {
    $("answer").value = "";
    $("notice").textContent = "Accepted.";
  }
  $("prompt").hidden = true;
  show(view);
  window.scrollTo(0, 0);
}));

$("file").addEventListener("change", () => run(async () => {
  const name = $("file").value;
  $("file-text").value = name ? (await call(`/drafts/${draft.id}/file?name=${encodeURIComponent(name)}`)).text : "";
}));

$("save-file").addEventListener("click", () => run(async () => {
  const name = $("file").value;
  if (!name) throw new Error("Choose a file first.");
  show(await call(`/drafts/${draft.id}/file`, { name, text: $("file-text").value }));
  $("notice").textContent = "Saved.";
}));

$("install").addEventListener("click", () => run(async () => {
  const done = await call(`/drafts/${draft.id}/install`, {});
  $("notice").textContent = `Installed ${done.title} ${done.version}. Start it from the game's New game screen.`;
  window.scrollTo(0, 0);
}));

let armed = null;
$("delete").addEventListener("click", () => {
  if (armed !== draft.id) {
    armed = draft.id;
    $("delete").textContent = "Confirm delete";
    return;
  }
  run(async () => {
    await call(`/drafts/${draft.id}`, null, "DELETE");
    armed = null;
    $("delete").textContent = "Delete draft";
    await showHome();
  });
});

run(async () => {
  const id = location.hash.slice(1);
  await showHome();
  if (/^[0-9a-f]{12}$/.test(id)) await open(id);
});
