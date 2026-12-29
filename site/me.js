// Opened by `quest board web`. The one-time code is after "#", which is never sent to a server.
(function () {
  var KEY = "devquest-session";
  var box = document.getElementById("me");
  var el = DevQuest.element;
  var KINDS = {leetcode: "LeetCode", leetcode_hint: "LeetCode with hints", concept: "Concept",
    duel: "Duel", build: "Build", review: "Review", learned: "Learned", custom: "Your own task",
    boss_pass: "Boss passed", boss_done: "Boss finished"};

  function say(text, classes) { box.replaceChildren(el("p", text, classes)); }

  function counted(kinds) {
    var found = {};
    kinds.forEach(function (kind) { found[kind] = (found[kind] || 0) + 1; });
    return Object.keys(found).map(function (kind) {
      return (KINDS[kind] || kind) + (found[kind] > 1 ? " x" + found[kind] : "");
    }).join(", ");
  }

  function date(text) { return text ? text.slice(0, 10) : "never"; }

  function visibility(data) {
    var line = el("p", data.banned ? "This account has been removed from the leaderboards."
      : data.private ? "You're private: only your groups see you."
      : "You're public: your username, active days and points are on the global board." +
        (data.rank ? " This week you're number " + data.rank + "." : ""), "note");
    var button = el("button", data.private ? "Go public" : "Go private", "main");
    button.addEventListener("click", function () {
      if (data.private && !confirm("Anyone will be able to see your GitHub username, active days " +
          "and points on the global board. Go public?")) return;
      button.disabled = true;
      DevQuest.call("PUT", "/api/me/private", {private: !data.private}, token()).then(load, failed);
    });
    return data.banned ? [line] : [line, button];
  }

  function token() { return sessionStorage.getItem(KEY) || ""; }

  function failed(error) {
    if (error.status === 401) sessionStorage.removeItem(KEY);
    say(error.message, "error");
  }

  function load() {
    return DevQuest.call("GET", "/api/me", null, token()).then(function (data) {
      var parts = [el("h2", data.handle)].concat(visibility(data), [
        el("h2", "Weeks"),
        DevQuest.table([["Week of", "week"], ["Active days", "active_days", true],
          ["Points", "points", true]], data.weeks, "Nothing uploaded yet."),
        el("h2", "Days"),
        DevQuest.table([["Day", "day"], ["Attempts", function (d) { return counted(d.kinds); }],
          ["Before cap", "before", true], ["Counted", "counted", true]],
          data.days, "Nothing uploaded yet."),
        el("h2", "Groups"),
        DevQuest.table([["Name", "name"], ["Yours", function (g) { return g.owner ? "yes" : ""; }]],
          data.groups, "You're not in a group."),
        el("h2", "Computers"),
        DevQuest.table([["Computer", "id"], ["Signed in", function (c) { return date(c.created_at); }],
          ["Last upload", function (c) { return date(c.last_sync_at); }]],
          data.computers, "None signed in."),
        el("p", "This is everything the server holds about your play. To remove it all, run " +
          "quest board delete.", "quiet")
      ]);
      box.replaceChildren.apply(box, parts);
    }, failed);
  }

  var code = location.hash.slice(1);
  if (code) history.replaceState(null, "", location.pathname); // keep it out of history
  var start = code
    ? DevQuest.call("POST", "/api/web/session", {code: code}).then(function (found) {
        sessionStorage.setItem(KEY, found.token);
      })
    : Promise.resolve();
  start.then(function () {
    if (!token()) return say("Open this page from DevQuest: quest board web");
    return load();
  }).catch(failed);
})();
