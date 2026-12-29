// Draws the two charts with Chart.js, using the numbers Django put in the page.
const data = JSON.parse(document.getElementById("chart-data").textContent);
const color = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const charts = [];

function formatDate(text) {
  // Midday avoids the date changing in time zones behind or ahead of UTC.
  return new Date(text + "T12:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function options(legend) {
  return {
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { display: legend, align: "start", labels: { color: color("--ink"), usePointStyle: true, boxHeight: 7 } },
      tooltip: { callbacks: { label: (item) => `${item.dataset.label}: ${Math.round(item.parsed.y)} µg/m³` } },
    },
    scales: {
      x: { grid: { display: false }, ticks: { color: color("--muted"), maxRotation: 0, autoSkipPadding: 24 } },
      y: {
        beginAtZero: true,
        border: { display: false },
        grid: { color: color("--grid") },
        ticks: { color: color("--muted"), maxTicksLimit: 6 },
        title: { display: true, text: "µg/m³", color: color("--muted") },
      },
    },
  };
}

function draw() {
  charts.splice(0).forEach((chart) => chart.destroy());
  charts.push(
    new Chart(document.getElementById("history"), {
      type: "line",
      data: {
        labels: data.dates.map(formatDate),
        datasets: [
          { label: "Measured", data: data.measured, borderColor: color("--blue"), backgroundColor: color("--blue"), borderWidth: 2, pointRadius: data.dates.length > 100 ? 0 : 2, pointHoverRadius: 5 },
          { label: "Forecast", data: data.predicted, showLine: false, borderColor: color("--card"), backgroundColor: color("--orange"), pointStyle: "rectRot", pointRadius: 7, pointHoverRadius: 9 },
        ],
      },
      options: options(true),
    }),
    new Chart(document.getElementById("months"), {
      type: "bar",
      data: {
        labels: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        datasets: [{ label: "Typical day", data: data.months, backgroundColor: color("--blue"), borderRadius: 4, maxBarThickness: 44 }],
      },
      options: options(false),
    }),
  );
}

draw();
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", draw);
