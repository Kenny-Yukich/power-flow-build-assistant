#!/usr/bin/env python3
"""
Set the Dataverse publisher prefix before importing this agent into your tenant.

Copilot Studio schema names are namespaced by your Dataverse publisher prefix.
This repo ships with the placeholder `demo_`. Importing without changing it will
either collide with something or create components under a prefix you do not own.

    python tools/set_prefix.py --prefix mycorp
    python tools/set_prefix.py --prefix mycorp --dry-run

Your prefix is in the Power Platform admin center under
Solutions -> Publisher, or run `pac org who`.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

PLACEHOLDER = "demo"
TARGET_DIRS = ("agent",)
TEXT_EXT = {".yml", ".yaml", ".json"}

# Dataverse publisher prefixes: 2-8 chars, start with a letter, alphanumeric,
# and may not start with "mscrm" or be "crm".
PREFIX_RE = re.compile(r"^[a-z][a-z0-9]{1,7}$")
RESERVED = {"crm"}


def validate(prefix: str) -> str:
    p = prefix.strip().lower().rstrip("_")
    if not PREFIX_RE.match(p):
        raise SystemExit(
            f"error: {prefix!r} is not a valid Dataverse publisher prefix.\n"
            "       Must be 2-8 characters, start with a letter, letters and digits only."
        )
    if p in RESERVED or p.startswith("mscrm"):
        raise SystemExit(f"error: {p!r} is reserved by Dataverse.")
    return p


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prefix", required=True, help="your Dataverse publisher prefix, e.g. mycorp")
    ap.add_argument("--dry-run", action="store_true", help="report changes without writing")
    args = ap.parse_args()

    new = validate(args.prefix)
    if new == PLACEHOLDER:
        print(f"prefix is already {PLACEHOLDER!r}; nothing to do")
        return 0

    old_token = PLACEHOLDER + "_"
    new_token = new + "_"
    edits = renames = 0

    for base in TARGET_DIRS:
        if not os.path.isdir(base):
            print(f"warning: {base}/ not found — run this from the repo root", file=sys.stderr)
            continue
        for dirpath, _dirnames, filenames in os.walk(base):
            for fn in filenames:
                path = os.path.join(dirpath, fn)
                if os.path.splitext(fn)[1].lower() in TEXT_EXT:
                    with open(path, encoding="utf-8") as fh:
                        text = fh.read()
                    if old_token in text:
                        n = text.count(old_token)
                        if not args.dry_run:
                            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                                fh.write(text.replace(old_token, new_token))
                        edits += n
                        print(f"  {n:>3} replacement(s)  {path}")
                if old_token in fn:
                    dst = os.path.join(dirpath, fn.replace(old_token, new_token))
                    if not args.dry_run:
                        os.rename(path, dst)
                    renames += 1
                    print(f"      rename         {fn} -> {os.path.basename(dst)}")

    verb = "would apply" if args.dry_run else "applied"
    print(f"\n{verb} {edits} replacement(s) and {renames} rename(s): "
          f"{PLACEHOLDER!r} -> {new!r}")
    if not args.dry_run:
        print("\nNext: zip the agent/ directory and import it in Copilot Studio,")
        print("then reconnect the knowledge sources and any connection references.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
