// Runs before first paint (external file so the production CSP, script-src 'self', allows it).
(function () {
  try {
    var saved = localStorage.getItem("hakio.theme");
    var dark = saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
  } catch (e) { document.documentElement.setAttribute("data-theme", "light"); }
})();
