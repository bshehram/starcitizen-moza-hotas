  /* What the dashboard gives its sections, given here with no service (tools/pages.py puts this before the parts it cuts out
     of app.js, and all of it in one function). Nothing is asked for and nothing is kept: what a page shows is in the page. */
  const DATA = JSON.parse(document.getElementById("data").textContent);
  const TIME = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });       // the visitor's own form
  const nowMs = () => Date.now();
  const dayNow = null, dayAsk = () => null;                 // the user's own place, and the buttons that tell the service of it
  function catFetch(S, path, model, notWords, draw) {       // app.js's own, but the answer is here already
    S.cseq += 1;
    S.cat = model(DATA.catalog);
    S.cstate = S.cat ? "held" : "failed";
    S.cerr = S.cat ? "" : notWords;
    draw();
  }
