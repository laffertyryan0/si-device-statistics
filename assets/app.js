"use strict";

const app = document.getElementById("app");
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[c]));

let DATA = [];

function renderMath() {
  if (window.renderMathInElement) {
    window.renderMathInElement(app, {
      delimiters: [
        { left: "$$", right: "$$", display: true },
        { left: "\\(", right: "\\)", display: false },
      ],
    });
  }
}

const badgeClass = (pathway) =>
  pathway === "PMA"
    ? "badge pma"
    : pathway === "De Novo"
      ? "badge denovo"
      : "badge";

const yearOf = (d) => (d.decisionDate || "").slice(0, 4);

const methodName = (slug) => {
  for (const d of DATA) {
    const found = d.statisticalMethods.find((m) => m.slug === slug);
    if (found) return found.name;
  }
  return slug;
};

function card(d) {
  return `<article class="card">
    <div>
      <span class="${badgeClass(d.pathway)}">${esc(d.pathway)}</span>
      <span class="badge">${esc(d.specialty)}</span>
      <span class="badge">${esc(yearOf(d))}</span>
    </div>
    <h3><a href="#/device/${encodeURIComponent(d.id)}">${esc(d.deviceName)}</a></h3>
    <p class="muted small">${esc(d.manufacturer)} &middot; ${esc(d.submissionNumber)}</p>
    <p class="small">${esc(d.indications)}</p>
    <div>${d.statisticalMethods
      .map(
        (m) =>
          `<a class="tag" href="#/?method=${encodeURIComponent(m.slug)}">${esc(m.name)}</a>`
      )
      .join("")}</div>
    <p><a href="#/device/${encodeURIComponent(d.id)}">Open study guide &rarr;</a></p>
  </article>`;
}

function renderIndex(initialMethod = "") {
  const specialties = [...new Set(DATA.map((d) => d.specialty))].sort();
  const pathways = [...new Set(DATA.map((d) => d.pathway))].sort();
  const years = [...new Set(DATA.map(yearOf))].sort().reverse();
  const methods = [
    ...new Set(DATA.flatMap((d) => d.statisticalMethods.map((m) => m.slug))),
  ].sort();
  const counts = pathways
    .map((p) => `${DATA.filter((d) => d.pathway === p).length} ${p}`)
    .join(" · ");

  app.innerHTML = `
    <div class="stats">
      <div class="stat"><b>${DATA.length}</b>seed submissions</div>
      <div class="stat"><b>${specialties.length}</b>specialties</div>
      <div class="stat"><b>${methods.length}</b>statistical methods</div>
      <div class="stat"><b>${esc(counts)}</b>by pathway</div>
    </div>
    <form class="controls" id="filters">
      <label>Search
        <input id="q" type="search" placeholder="device, manufacturer, method&hellip;">
      </label>
      <label>Specialty
        <select id="f-specialty">
          <option value="">All</option>
          ${specialties.map((s) => `<option>${esc(s)}</option>`).join("")}
        </select>
      </label>
      <label>Pathway
        <select id="f-pathway">
          <option value="">All</option>
          ${pathways.map((p) => `<option>${esc(p)}</option>`).join("")}
        </select>
      </label>
      <label>Year
        <select id="f-year">
          <option value="">All</option>
          ${years.map((y) => `<option>${esc(y)}</option>`).join("")}
        </select>
      </label>
      <label>Method
        <select id="f-method">
          <option value="">All</option>
          ${methods
            .map(
              (slug) =>
                `<option value="${esc(slug)}">${esc(methodName(slug))}</option>`
            )
            .join("")}
        </select>
      </label>
    </form>
    <div class="toolbar">
      <p class="muted" id="count"></p>
      <button type="button" class="btn-link" id="reset-filters">Clear filters</button>
    </div>
    <div class="grid" id="grid"></div>`;

  if (initialMethod && methods.includes(initialMethod)) {
    document.getElementById("f-method").value = initialMethod;
  }

  const draw = () => {
    const q = document.getElementById("q").value.trim().toLowerCase();
    const val = (id) => document.getElementById(id).value;
    const hits = DATA.filter(
      (d) =>
        (!q || JSON.stringify(d).toLowerCase().includes(q)) &&
        (!val("f-specialty") || d.specialty === val("f-specialty")) &&
        (!val("f-pathway") || d.pathway === val("f-pathway")) &&
        (!val("f-year") || yearOf(d) === val("f-year")) &&
        (!val("f-method") ||
          d.statisticalMethods.some((m) => m.slug === val("f-method")))
    );
    document.getElementById("grid").innerHTML =
      hits.map(card).join("") || `<p>No submissions match these filters.</p>`;
    document.getElementById("count").textContent =
      `${hits.length} of ${DATA.length} submissions`;
  };

  document.getElementById("filters").addEventListener("input", draw);
  document.getElementById("reset-filters").addEventListener("click", () => {
    document.getElementById("filters").reset();
    if (location.hash.includes("?")) {
      location.hash = "#/";
    } else {
      draw();
    }
  });
  draw();
}

function renderDevice(id) {
  const d = DATA.find((x) => x.id === id);
  if (!d) {
    app.innerHTML = `<p class="error">Unknown submission. <a href="#/">Back to index</a></p>`;
    return;
  }

  const perf = d.performance.length
    ? `<table>
        <tr><th>Metric</th><th>Estimate</th><th>95% CI</th><th>Note</th></tr>
        ${d.performance
          .map(
            (p) => `<tr>
              <td>${esc(p.metric)}</td>
              <td>${esc(p.estimate ?? "Not transcribed")}</td>
              <td>${esc(p.ci ?? "Not transcribed — see audit")}</td>
              <td>${esc(p.note)}</td>
            </tr>`
          )
          .join("")}
      </table>`
    : `<p>No performance estimates have been transcribed from the FDA summary PDF yet. See the Missing Data Audit below.</p>`;

  app.innerHTML = `
    <p><a href="#/">&larr; All submissions</a></p>
    <div>
      <span class="${badgeClass(d.pathway)}">${esc(d.pathway)}</span>
      <span class="badge">${esc(d.specialty)}</span>
      <span class="badge">${esc(d.decisionDate)}</span>
    </div>
    <h2>${esc(d.deviceName)}</h2>
    <p class="muted">${esc(d.manufacturer)} &middot; Submission ${esc(d.submissionNumber)}</p>

    <section class="panel">
      <h2>Overview &amp; Regulatory Pathway</h2>
      <p>${esc(d.indications)}</p>
      <p>
        <a href="${esc(d.summaryUrl)}" rel="noopener">FDA database entry</a> &middot;
        <a href="${esc(d.fdaListingUrl)}" rel="noopener">FDA AI-enabled medical devices list</a>
      </p>
    </section>

    <section class="panel">
      <h2>Study Design &amp; Cohort</h2>
      <p><strong>Design:</strong> ${esc(d.studyDesign.design)}</p>
      <p><strong>Cohort:</strong> ${esc(d.studyDesign.cohort)}</p>
      <p><strong>Reference standard:</strong> ${esc(d.studyDesign.referenceStandard)}</p>
      <p><strong>Sample size:</strong> ${esc(
        d.studyDesign.sampleSize ??
          "Not yet transcribed from the FDA summary PDF — do not cite a number."
      )}</p>
    </section>

    <section class="panel">
      <h2>Statistical Methods &amp; Estimands</h2>
      <p class="small muted">Click any tag to browse other submissions using the same method:</p>
      <div>${d.statisticalMethods
        .map(
          (m) =>
            `<a class="tag" href="#/?method=${encodeURIComponent(m.slug)}">${esc(m.name)}</a>`
        )
        .join("")}</div>
      ${d.statisticalMethods
        .map(
          (m) => `<h3>${esc(m.name)}</h3>
            <p>${esc(m.description)}</p>
            ${m.formula ? `<p>$$${esc(m.formula)}$$</p>` : ""}`
        )
        .join("")}
    </section>

    <section class="panel">
      <h2>Performance (as reported)</h2>
      ${perf}
    </section>

    <section class="panel">
      <h2>Deep-Dive Droppers: Advanced Methods</h2>
      ${d.deepDives
        .map(
          (v) => `<details class="dropper">
            <summary>${esc(v.title)}</summary>
            <p>${esc(v.body)}</p>
            ${v.formula ? `<p>$$${esc(v.formula)}$$</p>` : ""}
            <h4>Assumptions</h4>
            <ul>${v.assumptions.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>
            <h4>Replication notes</h4>
            <p><strong>R:</strong> ${esc(v.replication.r)}</p>
            <p><strong>Python:</strong> ${esc(v.replication.python)}</p>
          </details>`
        )
        .join("")}
    </section>

    <section class="panel">
      <h2>Reproducibility Checklist</h2>
      <ul>${d.reproducibilityChecklist.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
    </section>

    <section class="audit">
      <h2>Missing Data Audit</h2>
      <p>Details omitted by the FDA summary or not yet transcribed from the source PDF. These are flagged explicitly rather than imputed:</p>
      <ul>${d.missingDataAudit.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
    </section>

    <section class="panel">
      <h2>Relevant FDA Guidance</h2>
      <ul>${d.guidance
        .map(
          (g) =>
            `<li><a href="${esc(g.url)}" rel="noopener">${esc(g.title)}</a></li>`
        )
        .join("")}</ul>
    </section>`;

  renderMath();
  window.scrollTo(0, 0);
}

function route() {
  const hash = location.hash || "#/";
  const deviceMatch = hash.match(/^#\/device\/(.+)$/);
  if (deviceMatch) {
    renderDevice(decodeURIComponent(deviceMatch[1]));
    return;
  }
  const queryIndex = hash.indexOf("?");
  const params = new URLSearchParams(
    queryIndex >= 0 ? hash.slice(queryIndex + 1) : ""
  );
  renderIndex(params.get("method") || "");
}

fetch("data/submissions.json")
  .then((r) => {
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  })
  .then((data) => {
    DATA = data.submissions;
    window.addEventListener("hashchange", route);
    route();
  })
  .catch((err) => {
    app.innerHTML = `<p class="error">Could not load <code>data/submissions.json</code> (${esc(
      err.message
    )}). Serve this repository over HTTP, e.g. <code>python3 -m http.server 8000</code>.</p>`;
  });
