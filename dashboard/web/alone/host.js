  /* What every page's script may use, before the parts cut out of app.js and the section's own (tools/pages.py puts all of it
     in one function). Nothing is asked for and nothing is kept: what a page shows is in the page. */
  const DATA = JSON.parse(document.getElementById("data").textContent);
  const TIME = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });       // the visitor's own form
  const nowMs = () => Date.now();
