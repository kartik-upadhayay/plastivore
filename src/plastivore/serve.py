"""`python -m plastivore.serve` - the one command.

WARMS EVERYTHING BEFORE IT STARTS LISTENING. ESM-2 cold start is 21.5 s on
this machine and 7.6-8.6 s warm. Paying that on the first judge interaction
would be twenty seconds of silence with no explanation, so it is paid here
while nobody is watching.

The gate is run at startup too, so the app is never in the state of having
predictions available with no validation behind them.
"""

from __future__ import annotations

import argparse
import os
import sys

from plastivore.api.server import make_server
from plastivore.api.state import AppState
from plastivore.config import SERVER
from plastivore.version import APP_VERSION


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="plastivore-serve")
    ap.add_argument("--host", default=SERVER.host)
    ap.add_argument("--port", type=int, default=SERVER.port)
    ap.add_argument("--scaffold", default="ispetase_wt")
    ap.add_argument("--no-warm", action="store_true",
                    help="skip warm-up (development only; the first request pays it)")
    ap.add_argument("--no-gate", action="store_true",
                    help="do not run the gate at startup (design stays locked)")
    args = ap.parse_args(argv)

    # Belt and braces: run.ps1 sets this too, but the shipping path must never
    # reach the network even when started by hand.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

    print(f"PLASTIVORE {APP_VERSION}", flush=True)
    print(f"  HF_HUB_OFFLINE = {os.environ.get('HF_HUB_OFFLINE')}", flush=True)

    state = AppState()

    if not args.no_warm:
        state.warm(scaffold_id=args.scaffold)
    else:
        print("  WARM-UP SKIPPED - the first request will pay the cold start "
              "(about 21 s).", flush=True)

    if not args.no_gate:
        print("Running the validation gate before accepting requests:", flush=True)
        res = state.run_gate(args.scaffold)
        print(f"  verdict      {res.overall.value}", flush=True)
        print(f"  {res.reason}", flush=True)
        if res.design_locked:
            print("  DESIGN PANEL LOCKED: POST /api/design will return 409.",
                  flush=True)
        else:
            print("  token minted; the design path is open.", flush=True)
        if res.stability and res.stability.claim_supported is False:
            print(f"  NOTE: {res.stability.verdict_text}", flush=True)
    else:
        print("  GATE NOT RUN - POST /api/design will return 409 until it is.",
              flush=True)

    server = make_server(state, host=args.host, port=args.port)
    url = f"http://{args.host}:{args.port}/"
    print(f"\nListening on {url}", flush=True)
    print("  Ctrl+C to stop.\n", flush=True)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping", flush=True)
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
