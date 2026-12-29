"""Runs Apex without its window, for people who work on Apex itself. In the office, use the Apex program."""
import argparse
import sys

from apexwin import server
from apexwin.pc import data_folder


def main():
    ap = argparse.ArgumentParser(description="Apex, without its window")
    ap.add_argument("--port", type=int, default=8060)
    ap.add_argument("--restore", metavar="BACKUP", help="put a backup file back, then stop")
    a = ap.parse_args()
    if a.restore:
        return server.restore(a.restore, data_folder())
    say = lambda port: print(f"Apex runs at http://127.0.0.1:{port} on this PC only. Press Ctrl+C to stop.")  # noqa: E731 - the port it really got
    return server.run(data_folder(), port=a.port, office=False, ready=say)


if __name__ == "__main__":
    sys.exit(main())
