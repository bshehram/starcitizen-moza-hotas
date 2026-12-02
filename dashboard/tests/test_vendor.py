"""Stage 4b-D: the vendored xterm.js files are the published release files, byte for byte.

The user's decision (BUILD-HISTORY §15): the published release file, pinned, with its license and a recorded
checksum; nothing built here, nothing fetched at run time. Each file's SHA-256 was taken from the npm
registry's published archives on 2026-11-28 (the stage brief's table) and again when they were copied
in on 2026-11-30; a changed byte (an edit, or git changing line endings on a clone) fails here.
THIRD_PARTY_NOTICES must name both packages with their versions, where they came from and their
licenses."""
import hashlib
import re
import unittest

import scdash_testlib as lib

VENDOR = lib.DASHBOARD / "web" / "vendor" / "xterm"
NOTICES = lib.DASHBOARD / "THIRD_PARTY_NOTICES"
# name: (bytes, SHA-256), from @xterm/xterm 6.0.0 and @xterm/addon-fit 0.11.0
FILES = {
    "xterm.js": (488663, "14903579ff54664cd72f8e8699e6961a6272c21863ec1c3b118cdc8af5d4a972"),
    "xterm.css": (7112, "854a7c0fb70e8b1a083c16797ab827299fb18744f5ad34f227b48337e33293c6"),
    "LICENSE": (1261, "b569f629d00f2626a8100df2a1798210535621e42164dfd426a6fe5aac7b0ccd"),
    "addon-fit.js": (1521, "ba3ea256ce0620a0992a197d6c9baea64823fc93d8da07a9e366ca9943c18527"),
    "LICENSE.addon-fit": (1103, "e256f01188af527e4d06d21d06fbf785ae9c50d4b328bf03cbe0ba7f0aa4228f"),
}
SOURCES = ("https://registry.npmjs.org/@xterm/xterm/-/xterm-6.0.0.tgz",
           "https://registry.npmjs.org/@xterm/addon-fit/-/addon-fit-0.11.0.tgz")


class TheVendoredFiles(unittest.TestCase):
    def test_each_file_is_the_published_one(self):
        for name, (size, sha) in FILES.items():
            data = (VENDOR / name).read_bytes()
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (size, sha), name)

    def test_nothing_else_is_in_the_folder(self):
        self.assertEqual(sorted(p.name for p in VENDOR.iterdir()), sorted(list(FILES) + [".gitattributes"]))

    def test_git_keeps_every_file_byte_exact(self):
        rules = [ln.split() for ln in (VENDOR / ".gitattributes").read_text(encoding="ascii").splitlines()
                 if ln.strip() and not ln.lstrip().startswith("#")]
        self.assertEqual(rules, [["*", "-text"]])

    def test_the_two_scripts_end_in_a_comment_with_no_line_break(self):
        """Why the page loads them as two files: joined into one, the second's first line would be
        swallowed by the first's last comment [seen, T020's spike]."""
        for name in ("xterm.js", "addon-fit.js"):
            tail = (VENDOR / name).read_bytes()[-200:]
            self.assertFalse(tail.endswith(b"\n"), name)
            self.assertIn(b"//# sourceMappingURL=", tail, name)


class TheNotice(unittest.TestCase):
    def setUp(self):
        self.text = NOTICES.read_text(encoding="utf-8")

    def test_both_packages_with_their_versions_and_sources(self):
        self.assertIn("@xterm/xterm 6.0.0", self.text)
        self.assertIn("@xterm/addon-fit 0.11.0", self.text)
        for url in SOURCES:
            self.assertIn(url, self.text)
        self.assertIn("dashboard/web/vendor/xterm/", self.text)

    def test_both_licenses_are_there_whole(self):
        for name in ("LICENSE", "LICENSE.addon-fit"):
            lic = (VENDOR / name).read_text(encoding="utf-8").strip()
            self.assertIn(lic, self.text, name)
        for line in ("Copyright (c) 2017-2019, The xterm.js authors (https://github.com/xtermjs/xterm.js)",
                     "Copyright (c) 2019, The xterm.js authors (https://github.com/xtermjs/xterm.js)",
                     "Copyright (c) 2012-2013, Christopher Jeffrey (https://github.com/chjj/)"):
            self.assertIn(line, self.text)

    def test_the_notice_no_longer_says_csr_is_the_only_project(self):
        self.assertIsNone(re.search(r"No code from any project other than CSR", self.text))


if __name__ == "__main__":
    unittest.main()
