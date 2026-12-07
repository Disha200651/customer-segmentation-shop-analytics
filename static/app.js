const CLUSTER_COLORS = ["#0d9488", "#2563eb", "#d97706", "#7c3aed", "#db2777", "#4f46e5"];
const PAGE_SIZE = 10;

let dashboardState = null;
let selectedCluster = "ALL";
let selectedCategory = "ALL";
let searchTerm = "";
let sortField = "sales_value";
let sortAsc = false;
let currentPage = 1;

let scatterChart = null;
let segmentBarChart = null;
let categoryBarChart = null;
let bandBarChart = null;

async function fetchOverview() {
  try {
    const res = await fetch("/api/overview");
    if (!res.ok) {
      throw new Error(`Failed to load dashboard data (${res.status})`);
    }
    dashboardState = await res.json();
    populateCategoryDropdown(dashboardState.categories || []);
    currentPage = 1;
    renderAll();
  } catch (err) {
    console.error("Dashboard load error:", err);
  }
}

function populateCategoryDropdown(categories) {
  const select = document.getElementById("category-filter");
  if (!select) return;
  const prev = selectedCategory;
  select.innerHTML = `<option value="ALL">All Categories</option>` +
    categories.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
  if (categories.includes(prev)) {
    select.value = prev;
  } else {
    selectedCategory = "ALL";
    select.value = "ALL";
  }
}

function getFilteredCustomers() {
  if (!dashboardState) return [];
  const q = searchTerm.trim().toLowerCase();
  return dashboardState.customers.filter((row) => {
    const matchCluster = selectedCluster === "ALL" || row.cluster === selectedCluster;
    const matchCat = selectedCategory === "ALL" || row.category === selectedCategory;
    const matchQuery =
      !q ||
      row.name.toLowerCase().includes(q) ||
      row.customer_id.toLowerCase().includes(q) ||
      row.contact.toLowerCase().includes(q) ||
      row.category.toLowerCase().includes(q);
    return matchCluster && matchCat && matchQuery;
  });
}

function renderAll() {
  if (!dashboardState) return;
  const filtered = getFilteredCustomers();

  renderKpis(dashboardState.kpis, filtered);
  renderSegmentPills(dashboardState.segments);
  renderScatterChart(filtered);
  renderSegmentCountChart(dashboardState.segments);
  renderCategorySalesChart(filtered);
  renderBandChart(dashboardState.band_chart);
  renderTopCustomersTable(filtered);
  renderSegmentSummaryTable(dashboardState.segments);
  renderRegularBuyers(filtered, dashboardState.kpis.regular_threshold);
  renderGroupRecommendations(dashboardState.segments);
  renderDirectoryTable(filtered);
}

function renderKpis(kpis, filtered) {
  const strip = document.getElementById("kpi-strip");
  if (!strip) return;

  const isFiltered = selectedCluster !== "ALL" || selectedCategory !== "ALL" || searchTerm.trim() !== "";
  const totalCust = isFiltered ? filtered.length : kpis.total_customers;
  const regCount = isFiltered
    ? filtered.filter((r) => r.is_regular).length
    : kpis.regular_buyers;
  const outlierCount = isFiltered
    ? filtered.filter((r) => r.dbscan === -1).length
    : kpis.outliers;
  const salesSum = isFiltered
    ? filtered.reduce((acc, r) => acc + r.sales_value, 0)
    : kpis.total_sales;
  const avgSpend = filtered.length
    ? filtered.reduce((acc, r) => acc + r.spending_score, 0) / filtered.length
    : kpis.avg_spend_score;

  const cards = [
    { label: "Total Customers", val: totalCust.toLocaleString(), color: "#0d9488" },
    { label: "Regular Buyers", val: regCount.toLocaleString(), color: "#16a34a" },
    { label: "Customer Groups", val: kpis.customer_groups, color: "#2563eb" },
    { label: "Outliers (-1)", val: outlierCount.toLocaleString(), color: "#dc2626" },
    { label: "Total Sales", val: salesSum.toLocaleString(undefined, { maximumFractionDigits: 1 }), color: "#0f766e" },
    { label: "Avg Spend Score", val: avgSpend.toFixed(1), color: "#d97706" },
  ];

  strip.innerHTML = cards
    .map(
      (c) => `
      <div class="kpi-card" style="border-top-color: ${c.color};">
        <div class="kpi-label">${c.label}</div>
        <div class="kpi-value">${c.val}</div>
      </div>
    `
    )
    .join("");
}

function renderSegmentPills(segments) {
  const wrap = document.getElementById("segment-filter-pills");
  if (!wrap) return;

  const allActive = selectedCluster === "ALL" ? "active" : "";
  const allBtn = `<button type="button" class="seg-pill ${allActive}" data-c="ALL">All Segments</button>`;
  const segBtns = segments
    .map((s) => {
      const active = String(selectedCluster) === String(s.cluster) ? "active" : "";
      return `<button type="button" class="seg-pill ${active}" data-c="${s.cluster}">${escapeHtml(s.name)} (${s.count})</button>`;
    })
    .join("");

  wrap.innerHTML = allBtn + segBtns;
  wrap.querySelectorAll(".seg-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedCluster = btn.dataset.c === "ALL" ? "ALL" : Number(btn.dataset.c);
      currentPage = 1;
      renderAll();
    });
  });
}

// Scatter: Frequency vs Spend Score, with DBSCAN outliers (-1) highlighted in red
function renderScatterChart(rows) {
  const canvas = document.getElementById("freqSpendScatter");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (scatterChart) scatterChart.destroy();

  const normalRows = rows.filter((r) => r.dbscan !== -1);
  const outlierRows = rows.filter((r) => r.dbscan === -1);
  const clusters = [...new Set(normalRows.map((r) => r.cluster))].sort((a, b) => a - b);

  const datasets = clusters.map((cid) => {
    const segName =
      dashboardState.segments.find((s) => s.cluster === cid)?.name || `Group ${cid}`;
    return {
      label: segName,
      data: normalRows
        .filter((r) => r.cluster === cid)
        .map((r) => ({
          x: r.purchase_frequency,
          y: r.spending_score,
          name: r.name,
          seg: segName,
        })),
      backgroundColor: CLUSTER_COLORS[cid % CLUSTER_COLORS.length],
    };
  });

  if (outlierRows.length) {
    datasets.push({
      label: "Outlier (-1)",
      data: outlierRows.map((r) => ({
        x: r.purchase_frequency,
        y: r.spending_score,
        name: r.name,
        seg: "DBSCAN Outlier (-1)",
      })),
      backgroundColor: "#dc2626",
      pointRadius: 6,
      pointStyle: "triangle",
    });
  }

  scatterChart = new Chart(ctx, {
    type: "scatter",
    data: { datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        tooltip: {
          callbacks: {
            label: (context) => {
              const pt = context.raw;
              return `${pt.name} (${pt.seg}): Visits=${pt.x}, Spend Score=${pt.y}`;
            },
          },
        },
      },
      scales: {
        x: { title: { display: true, text: "Purchase Frequency (Visits)" } },
        y: { title: { display: true, text: "Spending Score" } },
      },
    },
  });
}

function renderSegmentCountChart(segments) {
  const canvas = document.getElementById("segmentCountChart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (segmentBarChart) segmentBarChart.destroy();

  segmentBarChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: segments.map((s) => s.name),
      datasets: [
        {
          label: "Customers",
          data: segments.map((s) => s.count),
          backgroundColor: segments.map((s, i) => CLUSTER_COLORS[s.cluster % CLUSTER_COLORS.length] || CLUSTER_COLORS[i]),
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true } },
      onClick: (_, elements) => {
        if (elements.length) {
          const idx = elements[0].index;
          const clickedCluster = segments[idx].cluster;
          selectedCluster = selectedCluster === clickedCluster ? "ALL" : clickedCluster;
          currentPage = 1;
          renderAll();
        }
      },
    },
  });
}

function renderCategorySalesChart(rows) {
  const canvas = document.getElementById("categorySalesChart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (categoryBarChart) categoryBarChart.destroy();

  const totals = {};
  rows.forEach((r) => {
    totals[r.category] = (totals[r.category] || 0) + r.sales_value;
  });
  const sorted = Object.entries(totals).sort((a, b) => b[1] - a[1]).slice(0, 8);

  categoryBarChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: sorted.map(([cat]) => cat),
      datasets: [
        {
          label: "Sales / Spend",
          data: sorted.map(([, val]) => Number(val.toFixed(1))),
          backgroundColor: "#0f5257",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true } },
    },
  });
}

function renderBandChart(bandInfo) {
  const card = document.getElementById("band-chart-card");
  if (!card) return;
  if (!bandInfo || !bandInfo.labels.length) {
    card.classList.add("hidden");
    return;
  }
  card.classList.remove("hidden");
  const titleEl = document.getElementById("band-chart-title");
  if (titleEl) titleEl.textContent = bandInfo.title;

  const canvas = document.getElementById("bandSalesChart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (bandBarChart) bandBarChart.destroy();

  bandBarChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: bandInfo.labels,
      datasets: [
        {
          label: "Sales / Spend",
          data: bandInfo.values,
          backgroundColor: "#2563eb",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true } },
    },
  });
}

function renderTopCustomersTable(rows) {
  const tbody = document.getElementById("top-customers-body");
  if (!tbody) return;

  const sorted = [...rows].sort((a, b) => b.sales_value - a.sales_value).slice(0, 10);
  const maxVal = sorted.length ? Math.max(...sorted.map((r) => r.sales_value), 1) : 1;

  tbody.innerHTML = sorted
    .map((r) => {
      const pct = Math.min(100, Math.round((r.sales_value / maxVal) * 100));
      return `
        <tr>
          <td><strong>${escapeHtml(r.name)}</strong> <span class="hint">(${escapeHtml(r.customer_id)})</span></td>
          <td>${escapeHtml(r.category)}</td>
          <td>
            <div class="cell-bar-wrap">
              <span>${r.sales_value.toFixed(1)}</span>
              <div class="cell-bar-track">
                <div class="cell-bar-fill bar-teal" style="width: ${pct}%;"></div>
              </div>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

function renderSegmentSummaryTable(segments) {
  const tbody = document.getElementById("segment-summary-body");
  if (!tbody) return;

  const maxSales = segments.length ? Math.max(...segments.map((s) => s.total_sales), 1) : 1;
  const rowsToShow =
    selectedCluster === "ALL" ? segments : segments.filter((s) => s.cluster === selectedCluster);

  tbody.innerHTML = rowsToShow
    .map((s) => {
      const barClass =
        s.tone === "green" ? "bar-green" : s.tone === "amber" ? "bar-amber" : "bar-red";
      const pct = Math.min(100, Math.round((s.total_sales / maxSales) * 100));
      return `
        <tr>
          <td>
            <strong>${escapeHtml(s.name)}</strong>
            <div class="hint">${escapeHtml(s.action)}</div>
          </td>
          <td>${s.count} <span class="hint">(${s.share_pct}%)</span></td>
          <td>
            <div class="cell-bar-wrap">
              <span>${s.total_sales.toFixed(1)}</span>
              <div class="cell-bar-track">
                <div class="cell-bar-fill ${barClass}" style="width: ${pct}%;"></div>
              </div>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

function renderRegularBuyers(rows, threshold) {
  const subEl = document.getElementById("regular-subtitle");
  if (subEl) subEl.textContent = `≥ ${threshold} visits`;

  const el = document.getElementById("regular-buyers-list");
  if (!el) return;

  const regulars = [...rows]
    .filter((r) => r.is_regular)
    .sort((a, b) => b.purchase_frequency - a.purchase_frequency)
    .slice(0, 10);

  if (!regulars.length) {
    el.innerHTML = `<div class="list-row">No regular buyers match the current filter.</div>`;
    return;
  }

  el.innerHTML = regulars
    .map(
      (r) => `
      <div class="list-row">
        <strong>${escapeHtml(r.name)}</strong> <span class="hint">(${escapeHtml(r.customer_id)})</span>
        <span class="badge-reg">Regular • ${r.purchase_frequency} visits</span>
        <div class="hint" style="margin-top:3px;">${escapeHtml(r.segment_name)} • ${escapeHtml(r.category)} • Contact: ${escapeHtml(r.contact)}</div>
      </div>
    `
    )
    .join("");
}

function renderGroupRecommendations(segments) {
  const el = document.getElementById("group-recommendations-list");
  if (!el) return;

  el.innerHTML = segments
    .map((s) => {
      const borderColor =
        s.tone === "green" ? "#16a34a" : s.tone === "amber" ? "#d97706" : "#dc2626";
      return `
        <div class="list-row" style="border-left: 4px solid ${borderColor};">
          <strong>${escapeHtml(s.name)}</strong> <span class="hint">(${s.count} customers • Avg Visits: ${s.avg_frequency})</span>
          <div style="margin-top:4px;">${escapeHtml(s.action)}</div>
        </div>
      `;
    })
    .join("");
}

function renderDirectoryTable(rows) {
  const tbody = document.getElementById("directory-tbody");
  if (!tbody) return;

  const sorted = [...rows].sort((a, b) => {
    const valA = a[sortField];
    const valB = b[sortField];
    if (typeof valA === "string" || typeof valB === "string") {
      return sortAsc
        ? String(valA).localeCompare(String(valB))
        : String(valB).localeCompare(String(valA));
    }
    return sortAsc ? valA - valB : valB - valA;
  });

  const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  if (currentPage > totalPages) currentPage = totalPages;
  const start = (currentPage - 1) * PAGE_SIZE;
  const pageRows = sorted.slice(start, start + PAGE_SIZE);

  const dirCount = document.getElementById("directory-count");
  if (dirCount) {
    dirCount.textContent = `Showing ${pageRows.length} of ${sorted.length} matching customers`;
  }
  const pageInd = document.getElementById("page-indicator");
  if (pageInd) {
    pageInd.textContent = `Page ${currentPage} of ${totalPages}`;
  }
  const prevBtn = document.getElementById("prev-page");
  if (prevBtn) prevBtn.disabled = currentPage <= 1;
  const nextBtn = document.getElementById("next-page");
  if (nextBtn) nextBtn.disabled = currentPage >= totalPages;

  tbody.innerHTML = pageRows
    .map(
      (r) => `
      <tr>
        <td>
          <strong>${escapeHtml(r.name)}</strong>
          ${r.is_regular ? `<span class="badge-reg">Regular</span>` : ""}
          <div class="hint">${escapeHtml(r.customer_id)}</div>
        </td>
        <td>
          <div>${escapeHtml(r.category)}</div>
          <div class="hint">${escapeHtml(r.contact)}</div>
        </td>
        <td><strong>${escapeHtml(r.segment_name)}</strong></td>
        <td>${r.purchase_frequency}</td>
        <td>${r.spending_score}</td>
        <td>${r.sales_value.toFixed(1)}</td>
        <td>${escapeHtml(r.recommendation)}</td>
      </tr>
    `
    )
    .join("");
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Event listeners
const categoryFilter = document.getElementById("category-filter");
if (categoryFilter) {
  categoryFilter.addEventListener("change", (e) => {
    selectedCategory = e.target.value;
    currentPage = 1;
    renderAll();
  });
}

const customerSearch = document.getElementById("customer-search");
if (customerSearch) {
  customerSearch.addEventListener("input", (e) => {
    searchTerm = e.target.value;
    currentPage = 1;
    renderAll();
  });
}

document.querySelectorAll("th.sortable").forEach((th) => {
  th.addEventListener("click", () => {
    const field = th.dataset.sort;
    if (sortField === field) {
      sortAsc = !sortAsc;
    } else {
      sortField = field;
      sortAsc = false;
    }
    renderDirectoryTable(getFilteredCustomers());
  });
});

const prevPageBtn = document.getElementById("prev-page");
if (prevPageBtn) {
  prevPageBtn.addEventListener("click", () => {
    if (currentPage > 1) {
      currentPage -= 1;
      renderDirectoryTable(getFilteredCustomers());
    }
  });
}

const nextPageBtn = document.getElementById("next-page");
if (nextPageBtn) {
  nextPageBtn.addEventListener("click", () => {
    const totalPages = Math.max(1, Math.ceil(getFilteredCustomers().length / PAGE_SIZE));
    if (currentPage < totalPages) {
      currentPage += 1;
      renderDirectoryTable(getFilteredCustomers());
    }
  });
}

const uploadForm = document.getElementById("upload-form");
if (uploadForm) {
  uploadForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("csv-file");
    const feedback = document.getElementById("upload-feedback");
    if (!fileInput || !fileInput.files.length) return;

    const formData = new FormData();
    formData.append("file", fileInput.files[0]);
    formData.append("k", document.getElementById("k-clusters").value);
    formData.append("eps", document.getElementById("dbscan-eps").value);

    if (feedback) {
      feedback.className = "feedback-msg";
      feedback.textContent = "Running K-Means and DBSCAN segmentation...";
    }

    const res = await fetch("/api/upload", { method: "POST", body: formData });
    const data = await res.json();

    if (!res.ok) {
      if (feedback) {
        feedback.className = "feedback-msg feedback-err";
        feedback.textContent = data.error || "Could not process CSV file.";
      }
      return;
    }

    if (feedback) {
      feedback.className = "feedback-msg feedback-ok";
      feedback.textContent = data.message;
    }
    selectedCluster = "ALL";
    selectedCategory = "ALL";
    await fetchOverview();
  });
}

const predictForm = document.getElementById("predict-form");
if (predictForm) {
  predictForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const output = document.getElementById("predict-output");
    if (output) output.classList.remove("hidden");

    const res = await fetch("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        annual_income: parseFloat(document.getElementById("pred_income").value),
        spending_score: parseFloat(document.getElementById("pred_spend").value),
        purchase_frequency: parseFloat(document.getElementById("pred_freq").value),
      }),
    });
    const data = await res.json();

    if (!output) return;
    if (!res.ok) {
      output.innerHTML = `<strong style="color:#dc2626;">Error:</strong> ${escapeHtml(data.error)}`;
      return;
    }

    output.innerHTML = `
      <div>
        <strong>${escapeHtml(data.segment_name)}</strong>
        ${data.is_regular ? `<span class="badge-reg">Regular Buyer</span>` : ""}
      </div>
      <div class="hint" style="margin-top:4px;">${escapeHtml(data.action)}</div>
    `;
  });
}

fetchOverview();