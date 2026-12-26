"""A small web server on this computer, for tests/run.sh: it hands out one folder the way the organisers' bucket hands out
sheets and scans.  Only this computer can reach it (127.0.0.1), and tests/run.sh stops it.

  serve.py <folder> <file that gets the port>
"""
import functools
import http.server
import os
import sys


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=sys.argv[1]))
    with open(sys.argv[2] + ".part", "w") as f:
        f.write(str(server.server_port))
    os.replace(sys.argv[2] + ".part", sys.argv[2])
    server.serve_forever()
