"use strict";

// The campaign list on the start screen: import, export, remove.
// Uses element(), call(), run(), showStart() and $ from app.js, which loads after this file.
const Library = (() => {
  function size(bytes) {
    return bytes < 1048576 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1048576).toFixed(1)} MB`;
  }

  function button(label, onClick) {
    const node = element("button", label);
    node.type = "button";
    node.addEventListener("click", onClick);
    return node;
  }

  function report(text) {
    const area = element("textarea");
    Object.assign(area, { readOnly: true, rows: 10, value: text });
    area.setAttribute("aria-label", "Validator report");
    return area;
  }

  function row(pack) {
    const item = element("li");
    item.append(element("span", `${pack.title} ${pack.version}${pack.kind === "storyline" ? " (story)" : ""}${pack.bundled ? " (built in)" : ""}`));
    const link = element("a", "Export");
    link.href = `api/library/${pack.id}/${pack.version}/export`;
    link.download = "";
    item.append(link);
    if (!pack.bundled) {
      let asked = false;
      const remove = button("Remove", () => {
        if (!asked) {
          asked = true;
          const broken = pack.saves ? ` (${pack.saves} saved game${pack.saves > 1 ? "s" : ""} will stop working)` : "";
          remove.textContent = `Confirm remove${broken}`;
          return;
        }
        run(async () => {
          const response = await fetch(`api/library/${pack.id}/${pack.version}`, { method: "DELETE" });
          if (!response.ok) {
            const { detail } = await response.json().catch(() => ({}));
            throw new Error(typeof detail === "string" ? detail : "The pack could not be removed.");
          }
          await showStart();
        });
      });
      item.append(remove);
    }
    return item;
  }

  async function show() {
    $("library-list").replaceChildren(...(await call("api/library")).map(row));
  }

  // Returns the summary, or null after showing why the pack was refused.
  async function upload(path, file) {
    const response = await fetch(path, {
      method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file,
    });
    const data = await response.json().catch(() => ({}));
    if (response.ok) return data;
    const detail = data.detail ?? {};
    const message = typeof detail === "string" ? detail : detail.message;
    const nodes = [element("p", message || "The server refused the file.", "failure")];
    if (detail.report) nodes.push(report(detail.report));
    $("import-result").replaceChildren(...nodes);
    return null;
  }

  function preview(file, pack) {
    const images = pack.images_wanted
      ? `${pack.images_missing} of ${pack.images_wanted} pictures missing.` : "No pictures needed.";
    const nodes = [
      element("h3", `${pack.title} ${pack.version}`),
      element("p", pack.description, "muted"),
      element("p", `By ${pack.author}. ${pack.scenes} scenes, ${pack.encounters} fights, ${size(pack.bytes)}. ${images}`),
    ];
    if (pack.report) {
      nodes.push(element("p", `${pack.warnings} warning${pack.warnings > 1 ? "s" : ""}. The pack can still be played.`),
        report(pack.report));
    }
    if (pack.status === "installed") {
      nodes.push(element("p", "This version is already installed.", "success"));
    } else if (pack.status === "conflict") {
      nodes.push(element("p", "This version is already installed with different content. Raise the version in manifest.json and import again.", "failure"));
    } else {
      nodes.push(button("Install", () => run(async () => {
        const done = await upload("api/library/import", file);
        if (!done) return;
        await showStart();
        $("import-result").replaceChildren(element("p", `Installed ${done.title} ${done.version}.`, "success"));
        $("pack").value = done.id;
        $("pack").onchange();
      })));
    }
    $("import-result").replaceChildren(...nodes);
  }

  const picker = document.getElementById("pack-file"); // app.js, with $, loads later
  picker.addEventListener("change", () => {
    const file = picker.files[0];
    if (!file) return;
    picker.value = ""; // so that the same file can be picked again after a fix
    run(async () => {
      $("import-result").replaceChildren(element("p", "Checking the pack...", "muted"));
      const summary = await upload("api/library/check", file);
      if (summary) preview(file, summary);
    });
  });

  return { show };
})();
