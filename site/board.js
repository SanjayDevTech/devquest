(function () {
  var box = document.getElementById("board");
  var buttons = document.querySelectorAll("[data-period]");
  var wanted = "";

  function show(period) {
    wanted = period;
    buttons.forEach(function (button) {
      button.setAttribute("aria-pressed", button.dataset.period === period);
    });
    DevQuest.call("GET", "/api/global?period=" + period).then(function (data) {
      if (wanted !== period) return;
      box.replaceChildren(
        DevQuest.element("p", "Week of " + data.week, "quiet"),
        DevQuest.table([["#", "rank", true], ["GitHub", "handle"], ["Active days", "active_days", true],
          ["Points", "points", true]], data.rows, "Nobody yet."));
    }).catch(function (error) {
      if (wanted === period) box.replaceChildren(DevQuest.element("p", error.message, "error"));
    });
  }

  buttons.forEach(function (button) {
    button.addEventListener("click", function () { show(button.dataset.period); });
  });
  show("week");
})();
