"use strict";
const el = id => document.getElementById(id);
let entries = [];
let studyText = "";
let activeId = "";
let selection = "";

function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

function saveFile(content, type, filename) {
  const url = URL.createObjectURL(new Blob([content], {type}));
  const link = element("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function csvField(value) {
  return /[",\r\n]/.test(value) ? '"' + value.replaceAll('"', '""') + '"' : value;
}

function measurementTable(entry, index, expanded) {
  const section = element("details");
  section.className = "measurements";
  section.open = expanded;
  const title = entry.name || "Dataset " + (index + 1);
  const filename = (entry.source || "").split("/").pop();
  section.append(element("summary", [title, filename, entry.rowCount + " rows"].filter(Boolean).join(" · ")));
  if (entry.error) {
    section.append(element("p", entry.error));
    return section;
  }
  const exportButton = element("button", "Download CSV");
  exportButton.onclick = () => {
    const lines = [entry.columns, ...entry.cells].map(row => row.map(csvField).join(","));
    saveFile(lines.join("\r\n") + "\r\n", "text/csv;charset=utf-8", "noaa-" + activeId +
      "-" + (index + 1) + "-" + title.replace(/[^a-z0-9_-]+/gi, "-").slice(0, 70) + ".csv");
  };
  const viewport = element("div");
  viewport.className = "table-scroll";
  const table = element("table");
  table.setAttribute("aria-label", title + " measurements");
  viewport.append(table);
  const header = table.createTHead().insertRow();
  for (const column of entry.columns) header.append(element("th", column));
  const body = table.createTBody();
  const controls = element("div");
  controls.className = "actions";
  const previous = element("button", "Previous");
  const next = element("button", "Next");
  const range = element("span");
  range.setAttribute("aria-live", "polite");
  controls.append(exportButton, previous, range, next);
  section.append(viewport, controls);
  let start = 0;
  function render() {
    const end = Math.min(start + 25, entry.cells.length);
    body.replaceChildren();
    for (const fields of entry.cells.slice(start, end)) {
      const row = body.insertRow();
      for (const value of fields) row.insertCell().textContent = value;
    }
    range.textContent = "Rows " + (start + 1) + "–" + end + " of " + entry.rowCount;
    previous.disabled = start === 0;
    next.disabled = end === entry.cells.length;
  }
  previous.onclick = () => { start -= 25; render(); };
  next.onclick = () => { start += 25; render(); };
  section.ontoggle = () => { if (section.open && !body.rows.length) render(); };
  if (expanded) render();
  return section;
}

function showSelection() {
  const index = Number(el("dataset").value);
  const item = entries[index];
  el("tables").replaceChildren(...(item ? [measurementTable(item, index, true)] :
    entries.map((entry, number) => measurementTable(entry, number, false))));
  // Assemble from the server's exact text. Parsing and serialising measurements
  // in JavaScript would round large integers and long decimals.
  selection = item ? item.text : '{\n  "study": ' + studyText + ',\n  "datasets": [\n' +
    entries.map(entry => entry.text).join(",\n") + '\n  ]\n}';
  const previewLimit = 8000;
  const summary = item ? (item.error || item.rowCount.toLocaleString() + " measurement rows") :
    entries.length + " files · " + entries.filter(entry => entry.status === "ok").length + " converted";
  el("details").textContent = summary + (selection.length > previewLimit ? " · Showing the first 8,000 characters" : "");
  el("preview").textContent = selection.slice(0, previewLimit);
  el("feedback").textContent = "";
  el("source").hidden = !item || !/^https?:\/\//i.test(item.source || "");
  if (!el("source").hidden) el("source").href = item.source;
}

async function loadStudy() {
  const snapshot = document.body.dataset.snapshot;
  const controls = document.querySelectorAll("#lookup button, [data-example]");
  controls.forEach(button => button.disabled = true);
  el("result").hidden = true;
  el("empty").hidden = true;
  el("indicator").textContent = "Retrieving…";
  el("notice").textContent = snapshot ? "Loading Sanbao Cave measurements…" : "Retrieving the study and converting its NOAA files…";
  try {
    const url = snapshot || "/api/studies?" + new URLSearchParams({study: el("study").value, view: "workspace"});
    const response = await fetch(url);
    if (!response.headers.get("content-type")?.includes("application/json")) throw Error("The server could not finish this request. Please retry.");
    const payload = await response.json();
    if (!response.ok) throw Error(payload.error || "The study could not be retrieved.");
    entries = payload.entries;
    studyText = payload.study;
    const info = JSON.parse(studyText);
    activeId = info.id;
    el("title").textContent = info.name;
    el("api").href = snapshot ? info.source : "/api/studies/" + activeId;
    if (snapshot) el("api").textContent = "NOAA study ↗";
    el("dataset").replaceChildren(new Option("All datasets", "-1"));
    entries.forEach((entry, index) => {
      const filename = (entry.source || "").split("/").pop();
      const label = [entry.name, filename].filter(Boolean).join(" · ") || "File " + (index + 1);
      el("dataset").add(new Option(label + (entry.error ? " (unavailable)" : ""), String(index)));
    });
    const failed = entries.filter(entry => entry.error).length;
    el("notice").textContent = !entries.length ? "NOAA lists no data files for this study." :
      failed ? failed + " file(s) could not be converted. Select a file to see the reason." : "";
    el("indicator").textContent = "Study " + activeId;
    showSelection();
    el("result").hidden = false;
  } catch (error) {
    el("notice").textContent = error instanceof TypeError ? "Unable to reach Paleo Reader. Check your connection and retry." : error.message;
    el("indicator").textContent = "Retrieval failed";
    el("empty").hidden = Boolean(snapshot);
  } finally {
    controls.forEach(button => button.disabled = false);
  }
}
if (document.body.dataset.snapshot) {
  loadStudy();
} else {
  el("lookup").addEventListener("submit", event => {
    event.preventDefault();
    loadStudy();
  });
}
el("dataset").addEventListener("change", showSelection);
document.querySelectorAll("[data-example]").forEach(button => button.onclick = () => {
  el("study").value = button.dataset.example;
  el("lookup").requestSubmit();
});
el("download").onclick = () => {
  const index = Number(el("dataset").value);
  saveFile(selection, "application/json", "noaa-" + activeId + (index >= 0 ? "-dataset-" + (index + 1) : "") + ".json");
};
el("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(selection);
    el("feedback").textContent = "Copied";
  } catch {
    el("feedback").textContent = "Clipboard unavailable. Use Download JSON.";
  }
};
