// Draws the summary charts from /api/v1/summary, each with the same numbers as a table.
"use strict";

const css = getComputedStyle(document.documentElement);
const token = (name) => css.getPropertyValue(name).trim();
const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

// Writes each value at the end of its bar.
const valueLabels = (format) => ({
  id: "valueLabels",
  afterDatasetsDraw(chart) {
    const { ctx } = chart;
    const horizontal = chart.options.indexAxis === "y";
    ctx.save();
    ctx.fillStyle = token("--ink");
    ctx.font = `600 14px ${token("--font")}`;
    ctx.textAlign = horizontal ? "left" : "center";
    ctx.textBaseline = horizontal ? "middle" : "bottom";
    chart.getDatasetMeta(0).data.forEach((bar, index) => {
      const value = chart.data.datasets[0].data[index];
      if (!value && !horizontal) return; // an empty week needs no label
      const text = format(value);
      ctx.fillText(text, bar.x + (horizontal ? 8 : 0), bar.y - (horizontal ? 0 : 6));
    });
    ctx.restore();
  },
});

function draw(figure, data) {
  const money = figure.dataset.unit === "rupees";
  const horizontal = figure.dataset.direction !== "up";
  const format = (value) => (money ? rupees.format(value) : String(value));

  const rows = figure.querySelector("tbody");
  data.labels.forEach((label, index) => {
    const row = rows.insertRow();
    row.insertCell().textContent = label;
    row.insertCell().textContent = format(data.values[index]);
  });

  const area = figure.querySelector(".chart-area");
  if (!data.values.some((value) => value > 0)) {
    area.innerHTML = '<p class="empty">Nothing to show yet. This fills up as jobs come in.</p>';
    area.style.height = "auto";
    return;
  }
  if (horizontal) area.style.height = `${data.labels.length * 44 + 8}px`;

  const valueAxis = { display: false, beginAtZero: true, grace: money ? "28%" : "12%" };
  const nameAxis = {
    grid: { display: false },
    border: { color: token("--line-strong") },
    ticks: { color: token("--ink"), font: { size: 14 }, autoSkip: false },
  };
  new Chart(area.querySelector("canvas"), {
    type: "bar",
    plugins: [valueLabels(format)],
    data: {
      labels: data.labels,
      datasets: [
        {
          data: data.values,
          backgroundColor: token("--chart-mark"),
          hoverBackgroundColor: token("--ink"),
          borderRadius: 4,
          maxBarThickness: 22,
        },
      ],
    },
    options: {
      indexAxis: horizontal ? "y" : "x",
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: { top: horizontal ? 0 : 22 } },
      font: { family: token("--font") },
      interaction: { mode: "nearest", axis: horizontal ? "y" : "x", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          displayColors: false,
          backgroundColor: token("--ink"),
          callbacks: { label: (item) => format(item.raw) },
        },
      },
      scales: horizontal ? { x: valueAxis, y: nameAxis } : { x: nameAxis, y: valueAxis },
    },
  });
}

async function load() {
  const figures = document.querySelectorAll("[data-chart]");
  try {
    const response = await fetch("/api/v1/summary", { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`Status ${response.status}`);
    const summary = await response.json();
    await document.fonts.ready;
    for (const figure of figures) draw(figure, summary[figure.dataset.chart]);
  } catch (error) {
    console.error(error);
    for (const figure of figures) {
      figure.querySelector(".chart-area").innerHTML =
        '<p class="empty">The numbers did not load. Refresh the page to try again.</p>';
    }
  }
}

load();
