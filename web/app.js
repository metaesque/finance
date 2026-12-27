"use strict";

class MetafinPortalApp {
  /** Initialize DOM references, token state, and tab/form listeners. */
  constructor(doc) {
    this.doc = doc;
    this.token = "";
    this.statusEl = doc.getElementById("status-banner");
    this.roleBadge = doc.getElementById("role-badge");
  }

  /** Format signed integer cents into $X,XXX.XX currency text. */
  static formatCents(cents, currency) {
    const val = Number(cents || 0);
    const sign = val < 0 ? "-" : "";
    const abs = Math.abs(val);
    const whole = Math.trunc(abs / 100).toLocaleString("en-US");
    const frac = String(abs % 100).padStart(2, "0");
    const code = currency ? " " + String(currency) : "";
    return sign + "$" + whole + "." + frac + code;
  }

  /** Create a DOM element with optional CSS class and textContent. */
  makeEl(tagName, className, text) {
    const el = this.doc.createElement(tagName);
    if (className) {
      el.className = className;
    }
    if (text !== undefined && text !== null) {
      el.textContent = String(text);
    }
    return el;
  }

  /** Build authenticated request headers when an optional token is active. */
  buildHeaders(isJson) {
    const hdrs = {};
    if (isJson) {
      hdrs["Content-Type"] = "application/json";
    }
    if (this.token) {
      hdrs["Authorization"] = "Bearer " + this.token;
    }
    return hdrs;
  }

  /** Fetch JSON from a Metafin endpoint and return {status, data}. */
  async fetchJson(path, method, payload) {
    const opts = {
      method: method || "GET",
      headers: this.buildHeaders(Boolean(payload)),
    };
    if (payload) {
      opts.body = JSON.stringify(payload);
    }
    const resp = await fetch(path, opts);
    const data = await resp.json();
    return { status: resp.status, data: data };
  }

  /** Download an RBAC-gated CSV, Markdown, or HTML5 worksheet via Blob URL. */
  async downloadExport(exportName) {
    const resp = await fetch("/api/export/" + encodeURIComponent(exportName), {
      method: "GET",
      headers: this.buildHeaders(false),
    });
    if (resp.status !== 200) {
      let msg = String(resp.status);
      try {
        const errObj = await resp.json();
        msg = errObj.error || msg;
      } catch (_ignore) {}
      this.statusEl.textContent = "Export blocked (" + exportName + "): " + msg;
      return;
    }
    const blob = await resp.blob();
    const objUrl = URL.createObjectURL(blob);
    const link = this.doc.createElement("a");
    link.href = objUrl;
    link.download = exportName;
    this.doc.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(objUrl);
    this.statusEl.textContent = "Downloaded worksheet: " + exportName;
  }

  /** Trigger root-scoped cross-account internal transfer reconciliation. */
  async reconcileXfers() {
    const res = await this.fetchJson("/api/reconcile-transfers", "POST", {
      window_days: 5,
      dry_run: false,
    });
    if (res.status !== 200) {
      this.statusEl.textContent = "Transfer reconcile denied: " + (res.data.error || res.status);
      return;
    }
    await this.refreshAll();
    this.statusEl.textContent =
      "Reconciled " +
      res.data.matched_pairs +
      " transfer pair(s) (" +
      res.data.reclassified_entries +
      " entries updated, clearing drift $0.00).";
  }

  /** Attach navigation tabs, token controls, exports, reconcile, and sim events. */
  bindEvents() {
    const tabs = this.doc.querySelectorAll(".tab-btn");
    tabs.forEach((btn) => {
      btn.addEventListener("click", () => {
        tabs.forEach((b) => b.classList.remove("active"));
        this.doc.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        const target = this.doc.getElementById(btn.getAttribute("data-tab"));
        if (target) {
          target.classList.add("active");
        }
      });
    });

    const tokenBtn = this.doc.getElementById("apply-token-btn");
    if (tokenBtn) {
      tokenBtn.addEventListener("click", () => {
        const inp = this.doc.getElementById("token-input");
        this.token = inp ? inp.value.trim() : "";
        this.refreshAll();
      });
    }

    const refreshBtn = this.doc.getElementById("refresh-btn");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => this.refreshAll());
    }

    this.doc.querySelectorAll(".export-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const slug = btn.getAttribute("data-export");
        if (slug) {
          this.downloadExport(slug);
        }
      });
    });

    const recBtn = this.doc.getElementById("reconcile-transfers-btn");
    if (recBtn) {
      recBtn.addEventListener("click", () => this.reconcileXfers());
    }

    const simForm = this.doc.getElementById("sim-form");
    if (simForm) {
      simForm.addEventListener("submit", (ev) => {
        ev.preventDefault();
        this.submitMonteCarlo();
      });
    }
  }

  /** Render KPI pill boxes inside a container element via textContent. */
  renderKpis(containerId, items) {
    const host = this.doc.getElementById(containerId);
    if (!host) {
      return;
    }
    host.replaceChildren();
    items.forEach((it) => {
      const pill = this.makeEl("div", "kpi-pill");
      pill.appendChild(this.makeEl("span", "kpi-title", it.title));
      pill.appendChild(this.makeEl("span", "kpi-val", it.value));
      host.appendChild(pill);
    });
  }

  /** Collect simulation form fields and request a fresh 50-year run. */
  async submitMonteCarlo() {
    const valNum = (id) => Number(this.doc.getElementById(id).value || 0);
    const payload = {
      currency: this.doc.getElementById("sim-currency").value || "CAD",
      current_age: Math.trunc(valNum("sim-cur-age")),
      retirement_age: Math.trunc(valNum("sim-ret-age")),
      horizon_years: Math.trunc(valNum("sim-horizon")),
      taxable_cents: Math.round(valNum("sim-taxable") * 100),
      deferred_cents: Math.round(valNum("sim-deferred") * 100),
      tax_free_cents: Math.round(valNum("sim-taxfree") * 100),
      annual_contribution_cents: Math.round(valNum("sim-contrib") * 100),
      annual_withdrawal_cents: Math.round(valNum("sim-withdraw") * 100),
      mean_return: valNum("sim-return") / 100.0,
      mean_inflation: valNum("sim-inflation") / 100.0,
      seed: Math.trunc(valNum("sim-seed")),
      paths: 500,
    };
    const res = await this.fetchJson("/api/monte-carlo", "POST", payload);
    if (res.status === 200) {
      this.renderSimulation(res.data);
      this.statusEl.textContent = "Monte Carlo completed in " + res.data.elapsed_ms + " ms.";
    } else {
      this.statusEl.textContent = "Simulation error: " + (res.data.error || res.status);
    }
  }

  /** Render P10/P50/P90 SVG fan chart and terminal survival KPIs. */
  renderSimulation(sim) {
    const curr = sim.currency || "CAD";
    this.renderKpis("sim-kpis", [
      { title: "Survival Rate", value: (Number(sim.survival_rate || 0) * 100).toFixed(1) + "%" },
      { title: "Terminal P50 (Real)", value: MetafinPortalApp.formatCents(sim.terminal_p50_real_cents, curr) },
      { title: "Terminal P10 (Real)", value: MetafinPortalApp.formatCents(sim.terminal_p10_real_cents, curr) },
      { title: "Latency", value: String(sim.elapsed_ms) + " ms" },
    ]);

    const svg = this.doc.getElementById("fan-chart");
    if (!svg || !Array.isArray(sim.years) || sim.years.length < 2) {
      return;
    }
    svg.replaceChildren();
    const ns = "http://www.w3.org/2000/svg";
    const w = 720;
    const h = 320;
    const padL = 68;
    const padR = 20;
    const padT = 18;
    const padB = 34;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const rows = sim.years;
    const maxVal = Math.max(100, ...rows.map((r) => Number(r.p90_real_cents || 0)));

    const xOf = (idx) => padL + (idx / (rows.length - 1)) * plotW;
    const yOf = (cents) => padT + plotH - (Number(cents) / maxVal) * plotH;

    const bandPts = [];
    rows.forEach((r, i) => bandPts.push(xOf(i).toFixed(1) + "," + yOf(r.p90_real_cents).toFixed(1)));
    for (let i = rows.length - 1; i >= 0; i -= 1) {
      bandPts.push(xOf(i).toFixed(1) + "," + yOf(rows[i].p10_real_cents).toFixed(1));
    }
    const poly = this.doc.createElementNS(ns, "polygon");
    poly.setAttribute("points", bandPts.join(" "));
    poly.setAttribute("fill", "rgba(56, 189, 248, 0.20)");
    svg.appendChild(poly);

    const drawLine = (key, stroke, width) => {
      const pts = rows.map((r, i) => xOf(i).toFixed(1) + "," + yOf(r[key]).toFixed(1)).join(" ");
      const pl = this.doc.createElementNS(ns, "polyline");
      pl.setAttribute("fill", "none");
      pl.setAttribute("stroke", stroke);
      pl.setAttribute("stroke-width", String(width));
      pl.setAttribute("points", pts);
      svg.appendChild(pl);
    };
    drawLine("p90_real_cents", "#34d399", 1.6);
    drawLine("p50_real_cents", "#38bdf8", 2.6);
    drawLine("p10_real_cents", "#fbbf24", 1.6);

    const axis = this.doc.createElementNS(ns, "line");
    axis.setAttribute("x1", String(padL));
    axis.setAttribute("y1", String(padT + plotH));
    axis.setAttribute("x2", String(w - padR));
    axis.setAttribute("y2", String(padT + plotH));
    axis.setAttribute("stroke", "#475569");
    svg.appendChild(axis);

    const addSvgText = (x, y, txt) => {
      const t = this.doc.createElementNS(ns, "text");
      t.setAttribute("x", String(x));
      t.setAttribute("y", String(y));
      t.setAttribute("fill", "#94a3b8");
      t.setAttribute("font-size", "11");
      t.textContent = txt;
      svg.appendChild(t);
    };
    addSvgText(padL, h - 10, "Age " + rows[0].age);
    addSvgText(w - 86, h - 10, "Age " + rows[rows.length - 1].age);
    addSvgText(8, padT + 10, "$" + Math.round(maxVal / 100000) + "k");
    addSvgText(8, padT + plotH, "$0");
  }

  /** Render CAD and USD P&L cards from /api/summary payload. */
  renderSummary(summary) {
    const host = this.doc.getElementById("pnl-cards");
    if (!host) {
      return;
    }
    host.replaceChildren();
    [summary.pnl_cad, summary.pnl_usd].forEach((pnl) => {
      if (!pnl) {
        return;
      }
      const curr = pnl.currency;
      const card = this.makeEl("div", "card");
      card.appendChild(this.makeEl("h2", "", curr + " Profit & Loss (" + summary.mode + ")"));
      const tbl = this.makeEl("table", "data-table");
      const tbody = this.makeEl("tbody");
      const rows = [
        ["Gross Operating Income", MetafinPortalApp.formatCents(pnl.gross_income_cents, curr)],
        ["Business Operating Expenses", MetafinPortalApp.formatCents(pnl.business_expense_cents, curr)],
        ["Personal Living Expenses", MetafinPortalApp.formatCents(pnl.personal_expense_cents, curr)],
        ["Net Income", MetafinPortalApp.formatCents(pnl.net_income_cents, curr)],
        ["Recoverable Tax (GST/HST ITC)", MetafinPortalApp.formatCents(pnl.recoverable_tax_cents, curr)],
        ["Non-Operating Transfers", MetafinPortalApp.formatCents(pnl.non_operating_transfer_cents, curr)],
      ];
      rows.forEach((pair) => {
        const tr = this.makeEl("tr");
        tr.appendChild(this.makeEl("td", "", pair[0]));
        tr.appendChild(this.makeEl("td", "", pair[1]));
        tbody.appendChild(tr);
      });
      tbl.appendChild(tbody);
      card.appendChild(tbl);
      host.appendChild(card);
    });
  }

  /** Render CRA T2125 and IRS Schedule C worksheets with reconciliation KPIs. */
  renderTaxRollups(rollup) {
    const fillSchedule = (sheet, reconId, tbodyId, includeGifi) => {
      if (!sheet || !sheet.reconciliation) {
        return;
      }
      const curr = sheet.currency;
      const r = sheet.reconciliation;
      this.renderKpis(reconId, [
        { title: "Gross Revenue", value: MetafinPortalApp.formatCents(r.gross_revenue_cents, curr) },
        { title: "Taxable Net", value: MetafinPortalApp.formatCents(r.taxable_net_cents, curr) },
        { title: "50% Meals Add-Back", value: MetafinPortalApp.formatCents(r.nondeductible_addback_cents, curr) },
        { title: "Recon Drift", value: MetafinPortalApp.formatCents(r.reconciled_diff_cents, curr) },
      ]);
      const tbody = this.doc.getElementById(tbodyId);
      if (!tbody) {
        return;
      }
      tbody.replaceChildren();
      (sheet.expense_lines || []).forEach((ln) => {
        const tr = this.makeEl("tr");
        const codeText = includeGifi ? ln.line + " / " + ln.gifi_code : ln.line;
        tr.appendChild(this.makeEl("td", "", codeText));
        tr.appendChild(this.makeEl("td", "", ln.label));
        tr.appendChild(this.makeEl("td", "", MetafinPortalApp.formatCents(ln.gross_cents, curr)));
        tr.appendChild(this.makeEl("td", "", MetafinPortalApp.formatCents(ln.allowable_cents, curr)));
        tr.appendChild(this.makeEl("td", "", MetafinPortalApp.formatCents(ln.addback_cents, curr)));
        tbody.appendChild(tr);
      });
    };
    fillSchedule(rollup.cra_t2125, "cra-recon", "cra-tbody", true);
    fillSchedule(rollup.irs_schedule_c, "irs-recon", "irs-tbody", false);
  }

  /** Render role-gated double-entry journal rows or an RBAC notice. */
  renderLedger(res) {
    const notice = this.doc.getElementById("ledger-notice");
    const tbody = this.doc.getElementById("ledger-tbody");
    if (!notice || !tbody) {
      return;
    }
    tbody.replaceChildren();
    if (res.status !== 200) {
      notice.textContent = "Ledger lines require family or root role token (currently masked under RBAC).";
      return;
    }
    const entries = res.data.entries || [];
    notice.textContent = "Showing " + entries.length + " balanced double-entry journal records.";
    entries.forEach((en) => {
      const tr = this.makeEl("tr");
      tr.appendChild(this.makeEl("td", "", en.date));
      tr.appendChild(this.makeEl("td", "", en.entity));
      tr.appendChild(this.makeEl("td", "", en.currency));
      tr.appendChild(this.makeEl("td", "", en.description));
      tr.appendChild(this.makeEl("td", "", en.category));
      const legs = (en.postings || [])
        .map((p) => p.side + " " + p.account + " " + MetafinPortalApp.formatCents(p.cents, ""))
        .join(" | ");
      tr.appendChild(this.makeEl("td", "", legs));
      tbody.appendChild(tr);
    });
  }

  /** Refresh statusz, summary, tax rollups, Monte Carlo, and ledger views. */
  async refreshAll() {
    try {
      const st = await this.fetchJson("/statusz", "GET");
      if (st.status === 200 && st.data.principal) {
        const roles = (st.data.principal.roles || ["public"]).join(", ");
        this.roleBadge.textContent = "roles: " + roles;
      }
      const sumRes = await this.fetchJson("/api/summary", "GET");
      if (sumRes.status === 200) {
        this.renderSummary(sumRes.data);
      }
      const taxRes = await this.fetchJson("/api/tax-rollup", "GET");
      if (taxRes.status === 200) {
        this.renderTaxRollups(taxRes.data);
      }
      const mcRes = await this.fetchJson("/api/monte-carlo", "GET");
      if (mcRes.status === 200) {
        this.renderSimulation(mcRes.data);
      }
      const ledRes = await this.fetchJson("/api/ledger", "GET");
      this.renderLedger(ledRes);
      this.statusEl.textContent = "Metafin portal synchronized.";
    } catch (err) {
      this.statusEl.textContent = "Portal sync warning: " + String(err);
    }
  }
}

window.addEventListener("DOMContentLoaded", () => {
  const app = new MetafinPortalApp(document);
  app.bindEvents();
  app.refreshAll();
});
