// Draws the two charts with Chart.js, using the numbers Django put in the page.
const data = JSON.parse(document.getElementById("chart-data").textContent);
const color = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
// Django decides which band each value belongs to. The colours are in dashboard.css.
const bandColors = (bands) => bands.map((band) => (band ? color("--" + band) : "transparent"));
const charts = [];

function formatDate(text) {
  // Midday avoids the date changing in time zones behind or ahead of UTC.
  return new Date(text + "T12:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function options() {
  return {
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { display: false }, // the page has its own colour key
      tooltip: { callbacks: { label: (item) => `${item.dataset.label}: ${Math.round(item.parsed.y)} µg/m³` } },
    },
    scales: {
      x: { grid: { display: false }, border: { color: color("--quiet") }, ticks: { color: color("--muted"), maxRotation: 0, autoSkipPadding: 24 } },
      y: {
        beginAtZero: true,
        border: { display: false },
        grid: { color: color("--line") },
        ticks: { color: color("--muted"), maxTicksLimit: 6 },
        title: { display: true, text: "µg/m³", color: color("--muted") },
      },
    },
  };
}

function draw() {
  charts.splice(0).forEach((chart) => chart.destroy());
  const manyBars = data.dates.length > 100;
  charts.push(
    new Chart(document.getElementById("history"), {
      data: {
        labels: data.dates.map(formatDate),
        datasets: [
          { type: "line", label: "Forecast", data: data.predicted, showLine: false, clip: false, borderColor: color("--card"), borderWidth: 2, backgroundColor: color("--ink"), pointStyle: "rectRot", pointRadius: 7, pointHoverRadius: 9 },
          { type: "bar", label: "Measured", data: data.measured, backgroundColor: bandColors(data.measured_bands), borderRadius: manyBars ? 0 : 3, barPercentage: 1, categoryPercentage: manyBars ? 1 : 0.85 },
        ],
      },
      options: options(),
    }),
    new Chart(document.getElementById("months"), {
      type: "bar",
      data: {
        labels: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        datasets: [{ label: "Typical day", data: data.months, backgroundColor: bandColors(data.month_bands), borderRadius: 4, categoryPercentage: 0.9 }],
      },
      options: options(),
    }),
  );
}

draw();
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", draw);
