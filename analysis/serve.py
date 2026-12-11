"""Local static server for the site: like `python -m http.server`, plus `Cache-Control: no-cache`
so a rebuilt site is never mixed with JS modules the browser kept from an earlier build."""

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


def main(directory, port):
    server = ThreadingHTTPServer(("", int(port)), partial(NoCacheHandler, directory=directory))
    server.serve_forever()


if __name__ == "__main__":
    main(*sys.argv[1:3])
