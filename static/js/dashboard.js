/*
  dashboard.js - Draws the "Claims by status" bar chart.

  This file shows how the FRONTEND talks to the BACKEND using JSON:

    1. fetch("/api/stats") sends an HTTP GET request to Flask.
    2. Flask's api_stats() function counts claims in SQLite and replies with
       JSON text, e.g. {"total": 5, "statuses": [{"label": "Submitted", "count": 1}, ...]}
    3. response.json() turns that text into a JavaScript object.
    4. We build the bars from that object.

  If anything fails, the plain HTML table that was already on the page stays
  visible, so the information is never lost.
*/

document.addEventListener("DOMContentLoaded", function () {
  const chartContainer = document.getElementById("status-chart");
  if (!chartContainer) {
    return;  // the dashboard is in its empty state: no chart to draw
  }
  loadAndDrawChart(chartContainer);
});


function loadAndDrawChart(chartContainer) {
  const statsUrl = chartContainer.dataset.statsUrl;  // from data-stats-url="/api/stats"

  fetch(statsUrl, { headers: { "Accept": "application/json" } })
    .then(function (response) {
      if (!response.ok) {
        throw new Error("Server replied with status " + response.status);
      }
      return response.json();  // parse the JSON text into an object
    })
    .then(function (stats) {
      drawBarChart(chartContainer, stats.statuses);
    })
    .catch(function (error) {
      // Keep the fallback table and log the problem for developers.
      console.error("Could not load chart data:", error);
    });
}


function drawBarChart(chartContainer, statuses) {
  // The longest bar represents the largest count. Math.max(1, ...) avoids
  // dividing by zero when every count is 0.
  const counts = statuses.map(function (status) { return status.count; });
  const largestCount = Math.max(1, ...counts);

  chartContainer.innerHTML = "";  // remove the fallback table

  // Accessible description of the whole chart for screen readers.
  chartContainer.setAttribute("role", "list");
  chartContainer.setAttribute("aria-label", "Number of claims in each status");

  const tooltip = document.createElement("div");
  tooltip.className = "chart__tooltip";
  tooltip.hidden = true;

  statuses.forEach(function (status) {
    const row = document.createElement("div");
    row.className = "chart__row";
    row.setAttribute("role", "listitem");
    row.tabIndex = 0;  // keyboard users can Tab to each bar to see its tooltip

    const label = document.createElement("span");
    label.className = "chart__label";
    label.textContent = status.label;  // textContent: safe, never runs HTML

    const track = document.createElement("div");
    track.className = "chart__track";

    const bar = document.createElement("div");
    bar.className = "chart__bar";
    if (status.count === 0) {
      bar.classList.add("chart__bar--zero");
    }
    bar.style.width = "0%";  // start at zero, then grow (see below)

    const value = document.createElement("span");
    value.className = "chart__value";
    value.textContent = status.count;

    track.appendChild(bar);
    track.appendChild(value);
    row.appendChild(label);
    row.appendChild(track);
    chartContainer.appendChild(row);

    // Percentage of the available width. The track also holds the number,
    // so we cap bars at 85% to always leave room for it.
    const widthPercent = (status.count / largestCount) * 85;
    requestAnimationFrame(function () {
      bar.style.width = widthPercent + "%";
    });

    // Tooltip on hover and keyboard focus.
    const percentOfTotal = sumOf(counts) === 0 ? 0 : Math.round((status.count / sumOf(counts)) * 100);
    const tooltipText = status.label + ": " + status.count + " claim" + (status.count === 1 ? "" : "s") + " (" + percentOfTotal + "%)";
    row.setAttribute("aria-label", tooltipText);

    function showTooltip() {
      tooltip.textContent = tooltipText;
      tooltip.hidden = false;
      // Position the tooltip just above this row, aligned with the bar's end.
      tooltip.style.top = (row.offsetTop - 34) + "px";
      tooltip.style.left = (track.offsetLeft + bar.offsetWidth) + "px";
    }
    function hideTooltip() {
      tooltip.hidden = true;
    }
    row.addEventListener("mouseenter", showTooltip);
    row.addEventListener("focus", showTooltip);
    row.addEventListener("mouseleave", hideTooltip);
    row.addEventListener("blur", hideTooltip);
  });

  chartContainer.appendChild(tooltip);
}


function sumOf(numbers) {
  let total = 0;
  for (const number of numbers) {
    total += number;
  }
  return total;
}
