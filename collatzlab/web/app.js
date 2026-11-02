/* collatzlab web UI - no dependencies, no build step */
"use strict";

const CollatzLab = (() => {
  const fmt = (x) => (x === null || x === undefined) ? "-"
      : (typeof x === "number" ? x.toLocaleString("en-US") : x);

  async function getJSON(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${url} -> HTTP ${r.status}`);
    return r.json();
  }

  /* Expensive aggregates may be computing on first use (the server answers
     202 {"status":"computing"} and computes in the background) - poll. */
  async function getReady(url, onWait) {
    for (;;) {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`${url} -> HTTP ${r.status}`);
      const d = await r.json();
      if (d && d.status === "computing") {
        if (onWait) onWait();
        await new Promise((res) => setTimeout(res, 2000));
        continue;
      }
      return d;
    }
  }

  function card(label, value) {
    return `<div class="card"><div class="label">${label}</div>
            <div class="value">${value}</div></div>`;
  }

  function table(el, headers, rows) {
    el.innerHTML =
      `<thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead>` +
      `<tbody>${rows.map((r) =>
        `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody>`;
  }

  /* ---------------- dashboard ---------------- */

  async function dashboard() {
    const waiting = () => {
      const el = document.getElementById("status-cards");
      if (!el.dataset.loaded) {
        el.innerHTML = `<p class="dim">computing statistics... ` +
          `(the first load over a large database can take a few minutes)</p>`;
      }
    };
    try {
      const [status, overview, records, delay, charts] = await Promise.all([
        getJSON("/api/status"), getReady("/api/overview", waiting),
        getReady("/api/records?top=15", waiting),
        getReady("/api/delay-records", waiting),
        getJSON("/api/charts"),
      ]);
      document.getElementById("status-cards").dataset.loaded = "1";
      document.getElementById("status-cards").innerHTML = [
        card("rows logged", fmt(status.rows)),
        card("start range", `${fmt(status.min_start)} - ${fmt(status.max_start)}`),
        card("guard-exceeded", fmt(status.guard_hits)),
        card("mean steps", overview.mean_steps ? overview.mean_steps.toFixed(2) : "-"),
        card("odd fraction", overview.odd_fraction
             ? (100 * overview.odd_fraction).toFixed(2) + "%" : "-"),
        card("max steps", overview.max_steps ? fmt(overview.max_steps) : "-"),
        card("database", (status.db_bytes / 1e9).toFixed(2) + " GB"),
      ].join("");

      const dr = delay.classes || {};
      const drRows = Object.keys(dr).sort((a, b) => a - b).map((d) => {
        const [n, steps, peak] = dr[d][0];
        return [`${d}-digit`, fmt(n), fmt(steps), fmt(peak)];
      });
      table(document.getElementById("delay-records"),
            ["class", "hardest n", "steps", "peak"], drRows);

      table(document.getElementById("champions"),
            ["#", "start n", "steps"],
            (records.stopping_time || []).slice(-15).map((c, i) =>
              [i + 1, fmt(c[0]), fmt(c[1])]));

      table(document.getElementById("peak-champions"),
            ["#", "start n", "peak"],
            (records.peak || []).slice(-15).map((c, i) =>
              [i + 1, fmt(c[0]), fmt(c[1])]));

      const box = document.getElementById("charts");
      if (charts.charts.length) {
        box.innerHTML = charts.charts.map((f) =>
          `<figure><img loading="lazy" src="/charts/${f}" alt="${f}">
           <figcaption class="dim">${f.replace(/\.png$/, "")}</figcaption></figure>`
        ).join("");
      }
    } catch (err) {
      document.getElementById("status-cards").innerHTML =
        `<p class="dim">failed to load: ${err.message}</p>`;
    }
  }
  /* ---------------- trajectory explorer ---------------- */

  function drawTrajectory(canvas, values, peakIndex) {
    const ctx = canvas.getContext("2d");
    const W = canvas.width, H = canvas.height;
    ctx.clearRect(0, 0, W, H);
    if (values.length < 2) return;
    const lg = values.map((v) => Math.log10(v + 1));
    const maxLg = Math.max(...lg);
    const pad = 40;
    const x = (i) => pad + (W - 2 * pad) * i / (values.length - 1);
    const y = (v) => H - pad - (H - 2 * pad) * v / (maxLg || 1);

    ctx.strokeStyle = "#263042"; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(pad, H - pad); ctx.lineTo(W - pad, H - pad);
    ctx.moveTo(pad, pad); ctx.lineTo(pad, H - pad); ctx.stroke();

    ctx.fillStyle = "#7d8ba1"; ctx.font = "12px monospace";
    ctx.fillText("steps ->", W - 90, H - 12);
    ctx.fillText("log10(value)", 6, 18);

    ctx.strokeStyle = "#4dd6e8"; ctx.lineWidth = 1.6;
    ctx.beginPath();
    lg.forEach((v, i) => (i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v))));
    ctx.stroke();

    const pi = Math.min(peakIndex, values.length - 1);
    ctx.fillStyle = "#f2c14e";
    ctx.beginPath(); ctx.arc(x(pi), y(lg[pi]), 5, 0, 2 * Math.PI); ctx.fill();
    ctx.fillText(`peak ${values[pi].toLocaleString("en-US")}`,
                 Math.min(x(pi) + 8, W - 170), y(lg[pi]) - 8);
  }

  async function explorer() {
    const form = document.getElementById("traj-form");
    const input = document.getElementById("traj-n");

    async function load(n) {
      try {
        const d = await getJSON(`/api/trajectory?n=${n}`);
        document.getElementById("traj-stats").innerHTML = [
          card("total steps", fmt(d.steps)),
          card("peak", fmt(d.peak)),
          card("peak at step", fmt(d.peak_index)),
          card("odd / even", `${fmt(d.odd_steps)} / ${fmt(d.even_steps)}`),
          card("glide", fmt(d.glide)),
          card("status", d.resolved ? "resolved" : "guard exceeded"),
        ].join("");

        drawTrajectory(document.getElementById("traj-canvas"),
                       d.values, d.peak_index);

        document.getElementById("traj-values").innerHTML =
          `<table><thead><tr><th>step</th><th>value</th><th></th></tr></thead>` +
          `<tbody>${d.values.map((v, i) =>
            `<tr><td>${i}</td><td>${fmt(v)}</td><td>` +
            (v === d.peak ? '<span style="color:var(--gold)">peak</span>' : "") +
            `</td></tr>`).join("")}</tbody></table>`;

        let note = d.truncated
          ? `trajectory truncated to the first ${fmt(d.values.length)} values`
          : "";
        if (d.logged) {
          note += ` | logged row: steps ${fmt(d.logged.steps)}, peak ` +
                  `${fmt(d.logged.peak)} (matches engine: ` +
                  `${d.logged.steps === d.steps && d.logged.peak === d.peak})`;
        }
        document.getElementById("traj-note").textContent = note;
        history.replaceState(null, "", `/trajectory?n=${n}`);
      } catch (err) {
        document.getElementById("traj-note").textContent = `error: ${err.message}`;
      }
    }

    form.addEventListener("submit", (e) => {
      e.preventDefault();
      load(input.value);
    });
    const qn = new URLSearchParams(location.search).get("n");
    if (qn) input.value = qn;
    load(input.value);
  }

  return { dashboard, explorer };
})();
