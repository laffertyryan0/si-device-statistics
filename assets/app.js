"use strict";

const app = document.getElementById("app");
const PAGE_SIZE = 24;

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

const isTodo = (text) => String(text ?? "").trim().startsWith("TODO:");

const isSkeleton = (d) =>
  !Array.isArray(d.deepDives) ||
  d.deepDives.length === 0 ||
  isTodo(d.indications);

const yearOf = (d) =>
  d.decisionDate === "1970-01-01" ? "" : (d.decisionDate || "").slice(0, 4);

const formatDate = (d) =>
  d.decisionDate === "1970-01-01" ? "Date unverified" : d.decisionDate;

const buildSearchText = (d) =>
  [
    d.deviceName,
    d.manufacturer,
    d.submissionNumber,
    d.specialty,
    d.pathway,
    d.decisionDate,
    isTodo(d.indications) ? "" : d.indications,
    ...(d.statisticalMethods || []).flatMap((m) => [m.name, m.slug]),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();

const methodName = (slug) => {
  for (const d of DATA) {
    const found = d.statisticalMethods.find((m) => m.slug === slug);
    if (found) return found.name;
  }
  return slug;
};

function card(d) {
  const skeleton = isSkeleton(d);
  const yr = yearOf(d);
  const summary = isTodo(d.indications)
    ? "Synced from the FDA AI-enabled medical devices list. Clinical study design and statistical methods have not yet been transcribed from the source FDA summary PDF."
    : d.indications;
  const visibleMethods = d.statisticalMethods.filter(
    (m) => m.slug !== "pending-pdf-review"
  );

  return `<article class="card">
    <div>
      <span class="badge ${skeleton ? "catalog" : "guide"}">${
        skeleton ? "Catalog record" : "Study guide"
      }</span>
      <span class="${badgeClass(d.pathway)}">${esc(d.pathway)}</span>
      <span class="badge">${esc(d.specialty)}</span>
      ${yr ? `<span class="badge">${esc(yr)}</span>` : ""}
    </div>
    <h3><a href="#/device/${encodeURIComponent(d.id)}">${esc(d.deviceName)}</a></h3>
    <p class="muted small">${esc(d.manufacturer)} &middot; ${esc(d.submissionNumber)}</p>
    <p class="small">${esc(summary)}</p>
    ${
      visibleMethods.length
        ? `<div>${visibleMethods
            .map(
              (m) =>
                `<a class="tag" href="#/?method=${encodeURIComponent(m.slug)}">${esc(m.name)}</a>`
            )
            .join("")}</div>`
        : `<p class="muted small">Methods pending FDA summary PDF transcription.</p>`
    }
    <p><a href="#/device/${encodeURIComponent(d.id)}">${
      skeleton ? "View catalog record" : "Open study guide"
    } &rarr;</a></p>
  </article>`;
}

function renderIndex(initialMethod = "") {
  const specialties = [
    ...new Set(DATA.map((d) => d.specialty).filter((s) => !isTodo(s))),
  ].sort();
  const pathways = [...new Set(DATA.map((d) => d.pathway))].sort();
  const years = [...new Set(DATA.map(yearOf).filter(Boolean))].sort().reverse();
  const methods = [
    ...new Set(
      DATA.flatMap((d) => d.statisticalMethods.map((m) => m.slug)).filter(
        (slug) => slug !== "pending-pdf-review"
      )
    ),
  ].sort();
  const guideCount = DATA.filter((d) => !isSkeleton(d)).length;
  const catalogOnlyCount = DATA.length - guideCount;
  const counts = pathways
    .map((p) => `${DATA.filter((d) => d.pathway === p).length} ${p}`)
    .join(" · ");

  app.innerHTML = `
    <div class="stats">
      <div class="stat"><b>${DATA.length}</b>submissions</div>
      ${
        catalogOnlyCount > 0
          ? `<div class="stat"><b>${guideCount}</b>detailed study guides</div>`
          : ""
      }
      <div class="stat"><b>${specialties.length}</b>specialties</div>
      <div class="stat"><b>${methods.length}</b>statistical methods</div>
      <div class="stat"><b>${esc(counts)}</b>by pathway</div>
    </div>
    <form class="controls" id="filters">
      <label class="search-field">Search
        <input id="q" type="search" placeholder="device, manufacturer, submission #, method&hellip;">
      </label>
      <label>Coverage
        <select id="f-coverage">
          <option value="">All</option>
          <option value="guide">Detailed study guides</option>
          <option value="catalog">Catalog records</option>
        </select>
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
      <label>Sort
        <select id="f-sort">
          <option value="guides-first">Study guides first</option>
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="name">Device name A&ndash;Z</option>
        </select>
      </label>
    </form>
    <div class="toolbar">
      <p class="muted" id="count"></p>
      <button type="button" class="btn-link" id="reset-filters">Clear filters</button>
    </div>
    <div class="grid" id="grid"></div>
    <div class="load-more-wrap" id="load-more-wrap"></div>`;

  if (initialMethod && methods.includes(initialMethod)) {
    document.getElementById("f-method").value = initialMethod;
  }

  let visibleCount = PAGE_SIZE;

  const sortHits = (list, mode) => {
    const copy = [...list];
    if (mode === "newest") {
      copy.sort((a, b) => (b.decisionDate || "").localeCompare(a.decisionDate || ""));
    } else if (mode === "oldest") {
      copy.sort((a, b) => (a.decisionDate || "").localeCompare(b.decisionDate || ""));
    } else if (mode === "name") {
      copy.sort((a, b) => (a.deviceName || "").localeCompare(b.deviceName || ""));
    } else {
      copy.sort((a, b) => {
        const skDiff = Number(isSkeleton(a)) - Number(isSkeleton(b));
        if (skDiff !== 0) return skDiff;
        return (b.decisionDate || "").localeCompare(a.decisionDate || "");
      });
    }
    return copy;
  };

  const draw = (resetPage = false) => {
    if (resetPage) visibleCount = PAGE_SIZE;
    const q = document.getElementById("q").value.trim().toLowerCase();
    const val = (id) => document.getElementById(id).value;
    const coverage = val("f-coverage");
    const filtered = DATA.filter(
      (d) =>
        (!q || d._search.includes(q)) &&
        (!coverage ||
          (coverage === "guide" ? !isSkeleton(d) : isSkeleton(d))) &&
        (!val("f-specialty") || d.specialty === val("f-specialty")) &&
        (!val("f-pathway") || d.pathway === val("f-pathway")) &&
        (!val("f-year") || yearOf(d) === val("f-year")) &&
        (!val("f-method") ||
          d.statisticalMethods.some((m) => m.slug === val("f-method")))
    );
    const hits = sortHits(filtered, val("f-sort"));
    const shown = hits.slice(0, visibleCount);

    document.getElementById("grid").innerHTML =
      shown.map(card).join("") || `<p>No submissions match these filters.</p>`;
    document.getElementById("count").textContent =
      shown.length < hits.length
        ? `Showing ${shown.length} of ${hits.length} matching submissions (${DATA.length} total)`
        : `${hits.length} of ${DATA.length} submissions`;

    const remaining = hits.length - shown.length;
    const moreWrap = document.getElementById("load-more-wrap");
    if (remaining > 0) {
      const nextBatch = Math.min(PAGE_SIZE, remaining);
      moreWrap.innerHTML = `<button type="button" class="btn-primary" id="load-more">Show ${nextBatch} more (${remaining} remaining)</button>`;
      document.getElementById("load-more").addEventListener("click", () => {
        visibleCount += PAGE_SIZE;
        draw(false);
      });
    } else {
      moreWrap.innerHTML = "";
    }
  };

  document.getElementById("filters").addEventListener("input", () => draw(true));
  document.getElementById("reset-filters").addEventListener("click", () => {
    document.getElementById("filters").reset();
    if (location.hash.includes("?")) {
      location.hash = "#/";
    } else {
      draw(true);
    }
  });
  draw(true);
}

function renderDevice(id) {
  const d = DATA.find((x) => x.id === id);
  if (!d) {
    app.innerHTML = `<p class="error">Unknown submission. <a href="#/">Back to index</a></p>`;
    return;
  }

  const skeleton = isSkeleton(d);
  const displayField = (value, fallback) =>
    isTodo(value) ? fallback : value;
  const visibleMethods = d.statisticalMethods.filter(
    (m) => m.slug !== "pending-pdf-review"
  );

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

  const methodsHtml = visibleMethods.length
    ? `<p class="small muted">Click any tag to browse other submissions using the same method:</p>
      <div>${visibleMethods
        .map(
          (m) =>
            `<a class="tag" href="#/?method=${encodeURIComponent(m.slug)}">${esc(m.name)}</a>`
        )
        .join("")}</div>
      ${visibleMethods
        .map(
          (m) => `<h3>${esc(m.name)}</h3>
            <p>${esc(m.description)}</p>
            ${m.formula ? `<p>$$${esc(m.formula)}$$</p>` : ""}`
        )
        .join("")}`
    : `<p>Statistical methods have not yet been transcribed from the ${esc(
        d.submissionNumber
      )} FDA summary PDF.</p>`;

  const deepDivesHtml = d.deepDives.length
    ? d.deepDives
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
        .join("")
    : `<p>No deep-dive method notes have been authored for this catalog record yet. Consult the linked FDA database entry for the primary summary document.</p>`;

  const checklistItems = d.reproducibilityChecklist.map((c) =>
    isTodo(c)
      ? `Download and verify the ${d.submissionNumber} FDA summary PDF before reproducing study calculations.`
      : c
  );

  app.innerHTML = `
    <p><a href="#/">&larr; All submissions</a></p>
    <div>
      <span class="badge ${skeleton ? "catalog" : "guide"}">${
        skeleton ? "Catalog record" : "Study guide"
      }</span>
      <span class="${badgeClass(d.pathway)}">${esc(d.pathway)}</span>
      <span class="badge">${esc(d.specialty)}</span>
      <span class="badge">${esc(formatDate(d))}</span>
    </div>
    <h2>${esc(d.deviceName)}</h2>
    <p class="muted">${esc(d.manufacturer)} &middot; Submission ${esc(d.submissionNumber)}</p>

    <section class="panel">
      <h2>Overview &amp; Regulatory Pathway</h2>
      <p>${esc(
        displayField(
          d.indications,
          `Cleared/approved Indications for Use have not yet been transcribed from the ${d.submissionNumber} FDA summary PDF.`
        )
      )}</p>
      <p>
        <a href="${esc(d.summaryUrl)}" rel="noopener">FDA database entry</a> &middot;
        <a href="${esc(d.fdaListingUrl)}" rel="noopener">FDA AI-enabled medical devices list</a>
      </p>
    </section>

    <section class="panel">
      <h2>Study Design &amp; Cohort</h2>
      <p><strong>Design:</strong> ${esc(
        displayField(
          d.studyDesign.design,
          "Not yet transcribed from the FDA summary PDF."
        )
      )}</p>
      <p><strong>Cohort:</strong> ${esc(
        displayField(
          d.studyDesign.cohort,
          "Not yet transcribed from the FDA summary PDF."
        )
      )}</p>
      <p><strong>Reference standard:</strong> ${esc(
        displayField(
          d.studyDesign.referenceStandard,
          "Not yet transcribed from the FDA summary PDF."
        )
      )}</p>
      <p><strong>Sample size:</strong> ${esc(
        d.studyDesign.sampleSize ??
          "Not yet transcribed from the FDA summary PDF — do not cite a number."
      )}</p>
    </section>

    <section class="panel">
      <h2>Statistical Methods &amp; Estimands</h2>
      ${methodsHtml}
    </section>

    <section class="panel">
      <h2>Performance (as reported)</h2>
      ${perf}
    </section>

    <section class="panel">
      <h2>Deep-Dive Droppers: Advanced Methods</h2>
      ${deepDivesHtml}
    </section>

    <section class="panel">
      <h2>Reproducibility Checklist</h2>
      <ul>${checklistItems.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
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
    DATA = data.submissions.map((d) => ({ ...d, _search: buildSearchText(d) }));
    window.addEventListener("hashchange", route);
    route();
  })
  .catch((err) => {
    app.innerHTML = `<p class="error">Could not load <code>data/submissions.json</code> (${esc(
      err.message
    )}). Serve this repository over HTTP, e.g. <code>python3 -m http.server 8000</code>.</p>`;
  });
