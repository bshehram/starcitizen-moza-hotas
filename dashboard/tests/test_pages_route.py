"""The pages that stand alone, on the service (plan T1160 stage B): `/daylight`, and `/ores`,
`/blueprints` and `/contracts` by the same table, is the file made by
`tools/pages.py`, byte for byte, behind every check `/` has, with no token in it and a policy of its
own. The page here is an invented file in a folder of the test's own; what the real one holds is
`tools/test_pages.py`'s.

The command that opens one, `scdash.py page`, is tested in test_cli.py (`PageCommand`)."""
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, server, service
from scdash.server import CHANGE, READ, Server
from test_service import Clock, Probe, make_junction, run_in_thread, settings

TOKEN = "test-token-not-secret-0123456789abcdef"
ADDRESSES = ("/daylight", "/daylight/")
# What the service fills into its own page, a line end of Windows, and a byte that is no UTF-8: all
# of it must come back as it stands in the file.
PAGE = (b'<!DOCTYPE html>\r\n<html lang="en-US"><head><meta name="scdash-token" content="__SCDASH_TOKEN__">'
        b'<meta name="mode" content="__SCDASH_MODE__"></head><body>__SCDASH_STYLE_NONCE__ \xc2\xb7 \xff</body></html>\n')
SECRET = b'{"token": "not for a page"}'
CSP = "connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
OWN_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
           "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class PagesCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="scdash-pages-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.docs = self.tmp / "docs"
        self.file = self.docs / "daylight" / "index.html"
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(PAGE)
        self.srv = Server(h.free_port(), TOKEN, page_vars={"terminal": "off", "mode": "live", "instance": "1/x", "orient": "auto"},
                          poll_interval=0.05, pages_dir=self.docs)
        self.changed = []
        self.srv.route("POST", "/api/view", self._change, CHANGE)
        self.srv.start()
        self.addCleanup(self.srv.stop)
        self.port = self.srv.port
        self.origin = "http://127.0.0.1:%d" % self.port

    def _change(self, req):
        self.changed.append(req.json)
        return 200, {"ok": True}

    def get(self, path, headers=None, **kw):
        return h.request(self.port, "GET", path, headers, **kw)


class ThePage(PagesCase):
    def test_the_bytes_are_the_files_own_and_nothing_is_filled_in(self):
        for path in ADDRESSES + ("/daylight?x=1",):
            status, hdr, body = self.get(path)
            self.assertEqual((status, body), (200, PAGE), path)
            self.assertEqual(hdr["content-type"], "text/html; charset=utf-8", path)
            self.assertEqual(hdr["content-length"], str(len(PAGE)), path)
        status, _, body = self.get("/")                                     # the same words in the page at / are filled in
        self.assertEqual(status, 200)
        self.assertIn(TOKEN.encode(), body)
        self.assertNotIn(b"__SCDASH_TOKEN__", body)

    def test_a_page_built_while_the_service_runs_is_served(self):
        self.file.unlink()
        self.assertEqual(self.get("/daylight")[0], 404)
        self.file.write_bytes(b"new")
        self.assertEqual(self.get("/daylight")[2], b"new")
        self.file.write_bytes(b"newer")
        self.assertEqual(self.get("/daylight")[2], b"newer")

    def test_the_headers(self):
        for path in ADDRESSES:
            hdr = self.get(path)[1]
            for k, v in server.COMMON_HEADERS:
                self.assertEqual(hdr.get(k.lower()), v, (path, k))
            self.assertEqual(hdr.get("content-security-policy"), CSP, path)
            self.assertNotIn("set-cookie", hdr)
            self.assertNotIn("access-control-allow-origin", hdr)

    def test_the_dashboards_own_policy_is_as_it_was(self):
        self.assertEqual(self.get("/")[1]["content-security-policy"], OWN_CSP)

    def test_no_token_is_in_it_and_a_change_without_one_is_still_refused(self):
        for path in ADDRESSES:
            status, hdr, body = self.get(path)
            self.assertNotIn(TOKEN.encode(), body)
            self.assertNotIn(TOKEN, " ".join(hdr.values()))
        hdr = {"Content-Type": "application/json", "Origin": self.origin, "Sec-Fetch-Site": "same-origin"}
        self.assertEqual(h.request(self.port, "POST", "/api/view", hdr, {"view": "now"})[0], 403)
        self.assertEqual(self.changed, [])
        hdr[server.TOKEN_HEADER] = TOKEN
        self.assertEqual(h.request(self.port, "POST", "/api/view", hdr, {"view": "now"})[0], 200)
        self.assertEqual(self.changed, [{"view": "now"}])


class TheGuard(PagesCase):
    """What `/` refuses these addresses refuse, with the same answer, and they take what `/` takes."""

    def same_as_the_page(self, want, method="GET", headers=None, **kw):
        first = h.request(self.port, method, "/", headers, **kw)
        self.assertEqual(first[0], want, ("/", method, headers, kw))
        for path in ADDRESSES:
            status, _, body = h.request(self.port, method, path, headers, **kw)
            self.assertEqual(status, want, (path, method, headers, kw))
            self.assertNotIn(b"DOCTYPE", body)
            self.assertEqual(body, first[2], (path, method, headers, kw))

    def test_a_wrong_host(self):
        for host in ("evil.example", "evil.example:%d" % self.port, "127.0.0.1", "127.0.0.1:%d" % (self.port + 1),
                     "localhost.:%d" % self.port, "127.0.0.2:%d" % self.port, "user@127.0.0.1:%d" % self.port,
                     "[::1]:%d" % self.port, "", False):
            self.same_as_the_page(403, host=host)
        self.same_as_the_page(403, headers={"Host": "127.0.0.1:%d" % self.port})        # two Host lines

    def test_a_foreign_origin(self):
        for origin in ("http://evil.example", "null", "http://127.0.0.1:%d" % (self.port + 1),
                       "https://127.0.0.1:%d" % self.port, ""):
            self.same_as_the_page(403, headers={"Origin": origin})

    def test_a_request_another_site_made(self):
        for site in ("cross-site", "same-site", "", "anything"):
            self.same_as_the_page(403, headers={"Sec-Fetch-Site": site})

    def test_a_header_sent_twice(self):
        for name, value in (("Sec-Fetch-Site", "none"), ("Origin", self.origin)):
            for path in ("/",) + ADDRESSES:
                raw = ("GET %s HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n" % (path, self.port) + ("%s: %s\r\n" % (name, value)) * 2 + "\r\n")
                self.assertEqual(h.raw_request(self.port, raw.encode("ascii"))[0], 403, (path, name))

    def test_what_the_page_takes_they_take(self):
        for headers in ({"Sec-Fetch-Site": "none"}, {"Sec-Fetch-Site": "same-origin"}, {"Origin": self.origin}):
            for path in ("/",) + ADDRESSES:
                self.assertEqual(self.get(path, headers)[0], 200, (path, headers))
        for host in ("localhost:%d" % self.port, "LOCALHOST:%d" % self.port):
            for path in ("/",) + ADDRESSES:
                self.assertEqual(self.get(path, host=host)[0], 200, (path, host))

    def test_only_get(self):
        for method in ("HEAD", "PUT", "DELETE", "PATCH", "OPTIONS"):
            self.same_as_the_page(405, method=method)
        self.same_as_the_page(405, method="POST", headers={"Content-Type": "application/json", "Origin": self.origin,
                                                           server.TOKEN_HEADER: TOKEN}, body={})

    def test_a_whole_address_as_the_target(self):
        for path in ("/",) + ADDRESSES:
            self.assertEqual(self.get("http://127.0.0.1:%d%s" % (self.port, path))[0], 400, path)

    def test_the_route_names_the_pages_guard(self):
        for path in ("/",) + ADDRESSES:
            self.assertEqual([(m, g) for m, (g, _) in self.srv.routes[path].items()], [("GET", READ)], path)


class OtherAddresses(PagesCase):
    def test_nothing_else_answers(self):
        (self.docs / "index.html").write_bytes(b"the front page")
        (self.docs / "daylight" / "other.txt").write_bytes(b"beside it")
        (self.tmp / "run.json").write_bytes(SECRET)
        # ("//daylight" is not here: Python's http.server reads "//x" as "/x", at every address alike.)
        for path in ("/daylight/x", "/daylight/index.html", "/daylight/other.txt", "/daylight//", "/Daylight",
                     "/DAYLIGHT/", "/daylight/../app.js", "/daylight/../../run.json", "/daylight/..", "/daylight/.",
                     "/daylight/%2e%2e/app.js", "/%64aylight", "/daylight%2f", "/daylight\\", "/daylight;x", "/daylight.html",
                     "/docs/daylight/index.html", "/docs/", "/index.html"):
            status, _, body = self.get(path)
            self.assertEqual((status, body), (404, b'{"error":"not found"}'), path)

    def test_the_table(self):
        names = ("daylight", "ores", "blueprints", "contracts")
        self.assertEqual(server.PAGES, {"/" + n: n + "/index.html" for n in names})
        self.assertEqual(self.srv.pages, {a: n + "/index.html" for n in names for a in ("/" + n, "/" + n + "/")})
        self.assertEqual(Server(h.free_port(), TOKEN).pages_dir, config.REPO_ROOT / "docs")
        for path in self.srv.pages:
            self.assertNotIn(path, self.srv.files)

    def test_every_page_of_the_table_is_its_own_file_and_one_not_built_is_a_404(self):
        for name in ("ores", "blueprints", "contracts"):
            for path in ("/" + name, "/" + name + "/"):
                self.assertEqual((self.get(path)[0], self.get(path)[2]), (404, b'{"error":"not found"}'), path)
            (self.docs / name).mkdir()
            (self.docs / name / "index.html").write_bytes(name.encode())
            for path in ("/" + name, "/" + name + "/"):
                self.assertEqual((self.get(path)[0], self.get(path)[2], self.get(path)[1]["content-security-policy"]), (200, name.encode(), CSP), path)
        self.assertEqual(self.get("/daylight")[2], PAGE)


class WhatStandsInItsPlace(PagesCase):
    """The rig files' rule: a plain file with one name, through no link, looked at at each request."""

    def refused(self):
        for path in ADDRESSES:
            status, _, body = self.get(path)
            self.assertEqual((status, body), (404, b'{"error":"not found"}'), path)

    def setUp(self):
        super().setUp()
        self.assertEqual(self.get("/daylight")[0], 200)                     # served until it is swapped
        self.outside = self.tmp / "outside"
        self.outside.mkdir()

    def test_no_file(self):
        self.file.unlink()
        self.refused()
        self.file.parent.rmdir()
        self.refused()
        self.docs.rmdir()
        self.refused()

    def test_a_folder(self):
        self.file.unlink()
        self.file.mkdir()
        self.refused()

    def test_a_hard_link(self):
        (self.outside / "run.json").write_bytes(SECRET)
        self.file.unlink()
        try:
            os.link(self.outside / "run.json", self.file)
        except OSError:
            self.skipTest("no hard link could be made here")
        self.refused()

    def test_a_symbolic_link(self):
        (self.outside / "run.json").write_bytes(SECRET)
        self.file.unlink()
        try:
            os.symlink(self.outside / "run.json", self.file)
        except OSError:
            self.skipTest("no symbolic link could be made here (Windows asks for a right for it)")
        self.refused()

    def test_a_junction_on_the_way(self):
        (self.outside / "daylight").mkdir()
        (self.outside / "daylight" / "index.html").write_bytes(SECRET)
        self.file.parent.rename(self.tmp / "moved")
        if not make_junction(self.file.parent, self.outside / "daylight"):
            self.skipTest("no junction could be made here")
        self.assertEqual(self.file.read_bytes(), SECRET, "the junction leads there")
        self.refused()
        os.rmdir(self.file.parent) if os.name == "nt" else os.unlink(self.file.parent)
        self.docs.rename(self.tmp / "docs-moved")
        self.assertTrue(make_junction(self.docs, self.outside))
        self.addCleanup(lambda: os.rmdir(self.docs) if os.name == "nt" else os.unlink(self.docs))
        self.assertEqual(self.file.read_bytes(), SECRET, "and so does this one")
        self.refused()

    def test_two_megabytes_and_no_more(self):
        self.assertEqual(server.MAX_PAGE_FILE_BYTES, 2 * 1024 * 1024)
        self.file.write_bytes(b"x" * server.MAX_PAGE_FILE_BYTES)
        status, _, body = self.get("/daylight")
        self.assertEqual((status, len(body)), (200, server.MAX_PAGE_FILE_BYTES))
        self.file.write_bytes(b"x" * (server.MAX_PAGE_FILE_BYTES + 1))
        self.refused()


class OnTheService(unittest.TestCase):
    """The real service, live and as a replay, gives the page."""

    def test_live_and_in_a_replay(self):
        for mode in ("live", "replay"):
            with self.subTest(mode=mode):
                inst = h.Instance()
                self.addCleanup(inst.cleanup)
                inst.write_log(h.log_bytes())
                page = inst.dir / "docs" / "daylight" / "index.html"
                page.parent.mkdir(parents=True)
                page.write_bytes(PAGE)
                with mock.patch.object(config, "PAGES_DIR", inst.dir / "docs"):
                    svc = service.Service(inst.data, inst.log, settings(), mode=mode, probe=Probe(False), names=lib.NAMES,
                                          clock=Clock(1.8e9))
                    self.addCleanup(svc.close)
                    t, _ = run_in_thread(svc)
                    self.addCleanup(threading.Thread.join, t, 30)
                    self.addCleanup(svc.request_stop)
                    port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 15)
                    self.assertTrue(port, "the instance came up")
                    for path in ADDRESSES:
                        status, hdr, body = h.request(port, "GET", path)
                        self.assertEqual((status, body), (200, PAGE), path)
                        self.assertEqual(hdr["content-security-policy"], CSP, path)
                        self.assertNotIn(svc.token.encode(), body)
                    self.assertEqual(h.request(port, "GET", "/daylight", host="evil.example")[0], 403)


if __name__ == "__main__":
    unittest.main()
