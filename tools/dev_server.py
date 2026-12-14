#!/usr/bin/env python3
"""Run the page and its backend together, for playing on a computer.

    python3 tools/dev_server.py            # then open the two links it prints

Each window gets its identity from its address, so two windows can sit in the
same 🌐 원격 대전 room:

    http://127.0.0.1:8000/u/alice/
    http://127.0.0.1:8000/u/bob/

The page is served from this folder and `api/...` calls reach the same Flask app
the mini-app runs. Nothing here is part of the mini-app; it is only for trying the
game locally.
"""

import argparse
import os
import pathlib
import sys
import tempfile

from flask import Response, redirect, request, send_from_directory

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def build(data_dir):
    os.environ["DATA_DIR"] = data_dir
    import app as backend

    @backend.app.get("/")
    def _root():
        return redirect("/u/me/")

    @backend.app.route("/u/<user>/", methods=["GET"])
    def _page(user):
        return send_from_directory(str(ROOT), "index.html")

    @backend.app.route("/u/<user>/<path:name>", methods=["GET", "POST"])
    def _rest(user, name):
        if name.startswith("api/"):
            with backend.app.test_client() as client:
                resp = client.open(
                    "/" + name,
                    method=request.method,
                    json=request.get_json(silent=True),
                    headers={"X-User": user, "X-User-Role": "owner"},
                )
            return Response(resp.get_data(), status=resp.status_code,
                            mimetype="application/json")
        return send_from_directory(str(ROOT), name)

    return backend.app


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--data", default=tempfile.mkdtemp(prefix="mancala-dev-"))
    args = ap.parse_args()

    app = build(args.data)
    print("만칼라 dev server")
    print("  player 1: http://127.0.0.1:%d/u/alice/" % args.port)
    print("  player 2: http://127.0.0.1:%d/u/bob/" % args.port)
    print("  data dir: %s" % args.data)
    app.run(host="127.0.0.1", port=args.port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
