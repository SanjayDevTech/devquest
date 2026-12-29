// Shared by the leaderboard and your own page. Everything from the server is added as text.
var DevQuest = (function () {
  var local = location.hostname === "127.0.0.1" || location.hostname === "localhost";
  var API = local ? "http://127.0.0.1:8787" : "https://devquest.sanjay.workers.dev";

  function call(method, path, body, token) {
    var headers = {};
    if (token) headers.Authorization = "Bearer " + token;
    return fetch(API + path, {
      method: method, headers: headers, body: body ? JSON.stringify(body) : undefined
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) {
          var error = new Error(data.error || "Something went wrong.");
          error.status = response.status;
          throw error;
        }
        return data;
      });
    }, function () {
      throw new Error("Couldn't reach the leaderboard. Try again later.");
    });
  }

  function element(tag, text, classes) {
    var made = document.createElement(tag);
    if (text !== undefined) made.textContent = text;
    if (classes) made.className = classes;
    return made;
  }

  // columns: [heading, key or function, is a number]
  function table(columns, rows, empty) {
    if (!rows.length) return element("p", empty, "quiet");
    var made = element("table");
    var head = made.createTHead().insertRow();
    columns.forEach(function (column) {
      head.appendChild(element("th", column[0], column[2] ? "num" : ""));
    });
    var body = made.createTBody();
    rows.forEach(function (row) {
      var line = body.insertRow();
      columns.forEach(function (column) {
        var value = typeof column[1] === "function" ? column[1](row) : row[column[1]];
        line.appendChild(element("td", String(value), column[2] ? "num" : ""));
      });
    });
    var wrap = element("div", undefined, "scroll");
    wrap.appendChild(made);
    return wrap;
  }

  return {call: call, element: element, table: table};
})();
