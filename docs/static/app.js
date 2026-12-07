"use strict";
const el = id => document.getElementById(id);
let entries = [];
let studyText = "";
let activeId = "";
let selection = "";

function showSelection() {
  const index = Number(el("dataset").value);
  const item = entries[index];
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
  const url = URL.createObjectURL(new Blob([selection], {type: "application/json"}));
  const link = document.createElement("a");
  link.href = url;
  const index = Number(el("dataset").value);
  link.download = "noaa-" + activeId + (index >= 0 ? "-dataset-" + (index + 1) : "") + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
el("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(selection);
    el("feedback").textContent = "Copied";
  } catch {
    el("feedback").textContent = "Clipboard unavailable. Use Download JSON.";
  }
};
