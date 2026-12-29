// The public board: a podium for the first three, then a row each. Names are only ever added as text.
(function () {
  var box = document.getElementById("board");
  var found = document.getElementById("found");
  var input = document.getElementById("name");
  var searches = 0;
  var buttons = document.querySelectorAll("[data-period]");
  var el = DevQuest.element;
  var wanted = "";
  var DAY = 86400000;

  // Pip, drawn in pixels: a colour from the name, so people are easy to spot.
  function pip(name) {
    var svg = "http://www.w3.org/2000/svg";
    var hash = 0;
    for (var i = 0; i < name.length; i++) hash = (hash * 31 + name.charCodeAt(i)) % 997;
    var made = document.createElementNS(svg, "svg");
    made.setAttribute("viewBox", "0 0 11 11");
    made.setAttribute("class", "pip tone" + hash % 5);
    made.setAttribute("aria-hidden", "true");
    [["body", 5, 0, 1, 2], ["body", 1, 2, 9, 9], ["face", 2, 3, 7, 6],
      ["ink", 3, 4, 1, 2], ["ink", 7, 4, 1, 2], ["ink", 4, 7, 3, 1]].forEach(function (part) {
      var rect = document.createElementNS(svg, "rect");
      ["class", "x", "y", "width", "height"].forEach(function (key, n) { rect.setAttribute(key, part[n]); });
      made.appendChild(rect);
    });
    return made;
  }

  // One dot for each day of the week, filled for the days played.
  function dots(days) {
    var made = el("span", undefined, "dots");
    made.setAttribute("aria-label", days + " of 7 days");
    for (var i = 0; i < 7; i++) made.appendChild(el("i", "", i < days ? "on" : ""));
    return made;
  }

  function add(parent, children) {
    children.forEach(function (child) { parent.appendChild(child); });
    return parent;
  }

  function step(row, place) {
    var made = el("li", undefined, "step place" + place);
    if (!row) {
      return add(made, [el("span", "?", "unclaimed"), el("strong", "Open spot"),
        el("span", "Could be you", "small"), el("b", String(place), "block")]);
    }
    return add(made, [pip(row.handle), el("strong", row.handle), dots(row.active_days),
      el("span", row.points + " pts", "score"), el("b", String(row.rank), "block")]);
  }

  function podium(rows) {
    var made = el("ol", undefined, "podium");
    // Drawn second, first, third, so the winner stands in the middle.
    return add(made, [step(rows[1], 2), step(rows[0], 1), step(rows[2], 3)]);
  }

  function ranking(rows, best) {
    var made = el("ol", undefined, "ranking");
    rows.forEach(function (row) {
      var bar = el("span", undefined, "bar");
      var filled = el("i");
      filled.style.width = Math.max(3, Math.round(100 * row.points / best)) + "%";
      bar.appendChild(filled);
      made.appendChild(add(el("li"), [el("b", String(row.rank), "rank"), pip(row.handle),
        el("strong", row.handle), dots(row.active_days), bar,
        el("span", row.points + " pts", "score")]));
    });
    return made;
  }

  function matches(period, name, rows) {
    if (!rows.length) {
      return el("p", "No public player called that " + (period === "week" ? "this week" : "last week") +
        ". You're listed once you've turned private off and played that week.", "empty");
    }
    var best = Math.max.apply(null, rows.map(function (row) { return row.points; })) || 1;
    return ranking(rows, best);
  }

  // Asked of the server, so it finds people below the top 100 too.
  function find() {
    var name = input.value.trim().replace(/^@/, "");
    var period = wanted;
    var search = ++searches;
    if (!name) return found.replaceChildren();
    found.replaceChildren(el("p", "Looking...", "empty"));
    DevQuest.call("GET", "/api/global/find?period=" + period + "&name=" + encodeURIComponent(name))
      .then(function (data) {
        if (search === searches) found.replaceChildren(matches(period, name, data.rows));
      }).catch(function (error) {
        if (search === searches) found.replaceChildren(el("p", error.message, "error"));
      });
  }

  function day(date) {
    return date.toLocaleDateString(undefined, {month: "short", day: "numeric", timeZone: "UTC"});
  }

  function heading(period, week) {
    var start = new Date(week + "T00:00:00Z");
    var end = new Date(start.getTime() + 6 * DAY);
    var text = day(start) + " to " + day(end);
    if (period === "week") {
      var left = Math.ceil((end.getTime() + DAY - Date.now()) / DAY);
      if (left > 0) text += " · " + (left === 1 ? "last day" : left + " days left");
    }
    document.getElementById("week").textContent = text;
  }

  function draw(period, data) {
    heading(period, data.week);
    var rows = data.rows;
    var parts = [podium(rows)];
    if (!rows.length) {
      parts.push(el("p", period === "week"
        ? "Nobody is on the board yet this week. The top spot is free."
        : "Nobody was on the board last week.", "empty"));
    } else if (rows.length > 3) {
      var best = Math.max.apply(null, rows.map(function (row) { return row.points; })) || 1;
      parts.push(ranking(rows.slice(3), best));
    }
    box.replaceChildren.apply(box, parts);
  }

  function failed(period, error) {
    var again = el("button", "Try again", "main");
    again.addEventListener("click", function () { show(period); });
    box.replaceChildren(el("p", error.message, "error"), again);
  }

  function show(period) {
    wanted = period;
    buttons.forEach(function (button) {
      button.setAttribute("aria-pressed", button.dataset.period === period);
    });
    document.getElementById("when").textContent = period === "week" ? "this week?" : "last week?";
    DevQuest.call("GET", "/api/global?period=" + period).then(function (data) {
      if (wanted === period) draw(period, data);
    }).catch(function (error) {
      if (wanted === period) failed(period, error);
    });
    find();
  }

  document.getElementById("find").addEventListener("submit", function (event) {
    event.preventDefault();
    find();
  });
  // Emptying the box puts the list away.
  input.addEventListener("input", function () { if (!input.value.trim()) find(); });

  buttons.forEach(function (button) {
    button.addEventListener("click", function () { show(button.dataset.period); });
  });
  show("week");
})();
