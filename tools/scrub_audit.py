#!/usr/bin/env python3
"""
scrub_audit.py — pre-publish audit for a repo you are about to push public.

Zero dependencies. Python 3.8+.

    python scrub_audit.py /path/to/repo
    python scrub_audit.py /path/to/repo --history        # also scan git history
    python scrub_audit.py /path/to/repo --report out.md  # write markdown report
    python scrub_audit.py /path/to/repo --strict         # REVIEW findings also fail

Exit codes:
    0  clean (or only REVIEW findings without --strict)
    1  CRITICAL findings present  -> do not push
    2  usage / runtime error

What it checks
    1. Built-in secret patterns (API keys, tokens, connection strings, keys)
    2. Org-specific denylist from denylist.yml (terms + regexes)
    3. Risky filenames (.env, *.pem, appsettings.json, data dumps, ...)
    4. Git history: blob contents across all refs + commit author identities
    5. Repo metadata: remotes, branch names, tags

It is deliberately noisy at REVIEW level. Read every finding once, then use
--allow to suppress the ones you have judged safe.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import OrderedDict

# --------------------------------------------------------------------------
# Minimal YAML-subset parser so this stays dependency-free on locked-down
# corporate machines. Handles exactly the shape of denylist.yml:
#   key:
#     terms:
#       - value
#     patterns:
#       - name: x
#         regex: 'y'
# --------------------------------------------------------------------------


def _strip_quotes(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1]
    return s


def parse_denylist(path):
    if not os.path.exists(path):
        return {}
    out = {}
    section = None       # 'critical' / 'review'
    subsection = None    # 'terms' / 'patterns'
    pending = None       # dict being built for a patterns entry

    def flush():
        nonlocal pending
        if pending and pending.get("regex"):
            out[section]["patterns"].append(pending)
        pending = None

    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            indent = len(line) - len(line.lstrip())
            body = line.strip()

            if indent == 0 and body.endswith(":"):
                flush()
                section = body[:-1].strip()
                subsection = None
                out[section] = {"terms": [], "patterns": []}
                continue
            if section is None:
                continue
            if indent == 2 and body.endswith(":") and body[:-1].strip() in ("terms", "patterns"):
                flush()
                subsection = body[:-1].strip()
                continue
            if subsection == "terms" and body.startswith("- "):
                out[section]["terms"].append(_strip_quotes(body[2:]))
                continue
            if subsection == "patterns":
                if body.startswith("- "):
                    flush()
                    pending = {}
                    body = body[2:].strip()
                if pending is not None and ":" in body:
                    k, v = body.split(":", 1)
                    pending[k.strip()] = _strip_quotes(v)
                continue
    flush()
    return out


# --------------------------------------------------------------------------
# Built-in secret / infrastructure patterns
# --------------------------------------------------------------------------

CRITICAL_PATTERNS = [
    ("anthropic-key",        r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    ("openai-key",           r"sk-(?:proj-)?[A-Za-z0-9_\-]{32,}"),
    ("github-token",         r"gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,}"),
    ("aws-access-key",       r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("google-api-key",       r"\bAIza[0-9A-Za-z_\-]{30,}"),
    ("slack-token",          r"\bxox[baprs]-[0-9A-Za-z\-]{10,}"),
    ("private-key-block",    r"-----BEGIN (?:RSA |EC |OPENSSH |PGP |DSA )?PRIVATE KEY-----"),
    ("azure-storage-cs",     r"DefaultEndpointsProtocol=.{0,80}AccountKey=[A-Za-z0-9+/=]{20,}"),
    ("sql-connection-pw",    r"(?i)(?:Server|Data\s+Source)\s*=[^;\n]{1,120};[^\n]{0,200}?(?:Password|Pwd)\s*=\s*[^;\s\"']{3,}"),
    ("odbc-uid-pwd",         r"(?i)UID=[^;\n]{1,60};\s*PWD=[^;\s\"']{3,}"),
    ("azure-sas-token",      r"[?&]s[irv]g?=[A-Za-z0-9%+/=]{20,}&?(?:se|sp|sv)="),
    ("power-automate-url",   r"https://[a-z0-9-]+\.logic\.azure\.com[^\s\"'<>]{0,200}sig=[A-Za-z0-9_\-]{20,}"),
    ("teams-webhook",        r"https://[a-z0-9.-]*(?:webhook\.office\.com|outlook\.office\.com/webhook)/[^\s\"'<>]+"),
    ("slack-webhook",        r"https://hooks\.slack\.com/services/[A-Za-z0-9/_\-]+"),
    ("assigned-secret",      r"(?i)\b(?:api[_-]?key|apikey|secret|client[_-]?secret|password|passwd|pwd|token|auth[_-]?token|access[_-]?key|sas[_-]?token)\s*[:=]\s*[\"']([^\"'\s]{8,})[\"']"),
    ("basic-auth-in-url",    r"https?://[^/\s:@]{2,}:[^/\s:@]{3,}@[A-Za-z0-9.-]+"),
    ("jwt",                  r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
]

REVIEW_PATTERNS = [
    ("guid",                 r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"),
    ("sharepoint-url",       r"https://[a-z0-9-]+\.sharepoint\.com/[^\s\"'<>]*"),
    ("dataverse-url",        r"https://[a-z0-9-]+\.crm\d*\.dynamics\.com[^\s\"'<>]*"),
    ("private-ipv4",         r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"),
    ("windows-user-path",    r"[A-Za-z]:\\Users\\[A-Za-z0-9._\- ]+"),
    ("smtp-host",            r"(?i)\b(?:smtp|mail|exchange|relay)[0-9]*\.[A-Za-z0-9.-]+\.(?:com|net|local|corp|internal)\b"),
    ("internal-tld",         r"\b[A-Za-z0-9-]+\.(?:local|corp|internal|lan|intranet)\b"),
    ("port-on-host",         r"\b[A-Za-z][A-Za-z0-9-]{2,}\.(?:com|net|local|corp)\:\d{2,5}\b"),
    ("long-base64",          r"[\"'][A-Za-z0-9+/]{60,}={0,2}[\"']"),
    ("hardcoded-email",      r"[A-Za-z0-9._%+\-]+@(?!example\.(?:com|org)|test\.|localhost)[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"),
]

RISKY_FILENAMES = [
    # .env is critical; .env.example / .env.sample / .env.template are the
    # intended, committed placeholder files and are not flagged.
    ("env-file",        r"(?i)^\.env$|^\.env\.(?!example$|sample$|template$|dist$)..*$"),
    ("cert-or-key",     r"(?i)\.(pem|pfx|p12|key|jks|keystore|ppk)$"),
    ("app-settings",    r"(?i)^(appsettings.*\.json|local\.settings\.json|secrets\.json|credentials(\.json)?|\.npmrc|\.pypirc|\.netrc)$"),
    ("data-dump",       r"(?i)\.(csv|tsv|xlsx|xlsm|xls|mdb|accdb|bak|dmp|sqlite3?|db|parquet)$"),
    ("bi-artifact",     r"(?i)\.(pbix|pbit|twb|twbx|rdl)$"),
    ("power-platform",  r"(?i)(^customizations\.xml$|^solution\.xml$|.*_Solution\.zip$|\.msapp$)"),
    ("terraform-state", r"(?i)^terraform\.tfstate(\.backup)?$"),
    ("office-doc",      r"(?i)\.(docx?|pptx?|pdf|msg|eml|vsdx?)$"),
    ("archive",         r"(?i)\.(zip|7z|rar|tar|tgz|gz)$"),
]

SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "env", "__pycache__", ".mypy_cache",
    ".pytest_cache", "dist", "build", ".next", ".nuxt", "target", "bin", "obj",
    ".terraform", ".idea", ".vs", "site-packages", ".tox", "coverage",
}

BINARY_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".svg", ".mp4",
    ".mov", ".avi", ".mp3", ".wav", ".woff", ".woff2", ".ttf", ".eot", ".so",
    ".dll", ".exe", ".pyd", ".class", ".jar", ".pyc", ".zip", ".7z", ".gz",
    ".tar", ".pdf", ".xlsx", ".docx", ".pptx", ".pbix",
}

MAX_BYTES = 4 * 1024 * 1024   # skip files larger than this for content scan


# --------------------------------------------------------------------------

class Finding(object):
    __slots__ = ("severity", "kind", "rule", "location", "line", "excerpt")

    def __init__(self, severity, kind, rule, location, line, excerpt):
        self.severity = severity
        self.kind = kind
        self.rule = rule
        self.location = location
        self.line = line
        self.excerpt = excerpt

    def key(self):
        return (self.severity, self.rule, self.location, self.line)

    def as_dict(self):
        return OrderedDict([
            ("severity", self.severity), ("kind", self.kind), ("rule", self.rule),
            ("location", self.location), ("line", self.line), ("excerpt", self.excerpt),
        ])


def redact(text, keep=6):
    """Show enough of a match to identify it, not enough to leak it."""
    text = text.replace("\n", " ").replace("\r", " ").strip()
    if len(text) <= keep * 2:
        return text
    return text[:keep] + "..." + text[-keep:] + " ({} chars)".format(len(text))


def excerpt_line(line, match_text, width=140):
    line = line.replace("\t", " ").strip()
    if len(line) <= width:
        return line
    idx = line.find(match_text[:20])
    if idx < 0:
        return line[:width] + " ..."
    start = max(0, idx - 40)
    return ("..." if start else "") + line[start:start + width] + " ..."


def compile_rules(denylist):
    """Return list of (severity, rule_name, compiled_regex)."""
    rules = []
    for name, pat in CRITICAL_PATTERNS:
        rules.append(("CRITICAL", "secret:" + name, re.compile(pat)))
    for name, pat in REVIEW_PATTERNS:
        rules.append(("REVIEW", "infra:" + name, re.compile(pat)))

    for sev_key, sev in (("critical", "CRITICAL"), ("review", "REVIEW")):
        block = denylist.get(sev_key) or {}
        for term in block.get("terms", []):
            term = term.strip()
            if not term:
                continue
            # whole-word-ish match, tolerant of the term containing spaces
            esc = re.escape(term).replace(r"\ ", r"[\s_\-]?")
            rules.append((sev, "org:" + term, re.compile(r"(?<![A-Za-z0-9])" + esc + r"(?![A-Za-z0-9])", re.IGNORECASE)))
        for p in block.get("patterns", []):
            try:
                rules.append((sev, "org:" + p.get("name", "pattern"), re.compile(p["regex"])))
            except re.error as exc:
                sys.stderr.write("  ! bad regex in denylist ({}): {}\n".format(p.get("name"), exc))
    return rules


def scan_text(text, location, rules, findings, allow):
    for lineno, line in enumerate(text.splitlines(), 1):
        if len(line) > 5000:
            line = line[:5000]
        for sev, rule, rx in rules:
            if rule in allow:
                continue
            m = rx.search(line)
            if not m:
                continue
            hit = m.group(0)
            ex = redact(hit) if sev == "CRITICAL" and rule.startswith("secret:") else excerpt_line(line, hit)
            findings.append(Finding(sev, "content", rule, location, lineno, ex))


def iter_worktree(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            yield os.path.join(dirpath, fn)


def scan_worktree(root, rules, findings, allow):
    scanned = 0
    for path in iter_worktree(root):
        rel = os.path.relpath(path, root).replace("\\", "/")
        base = os.path.basename(path)

        for kind, pat in RISKY_FILENAMES:
            if re.search(pat, base):
                sev = "CRITICAL" if kind in ("env-file", "cert-or-key", "app-settings", "terraform-state") else "REVIEW"
                if ("file:" + kind) not in allow:
                    findings.append(Finding(sev, "filename", "file:" + kind, rel, 0,
                                            "file present in tree — confirm it should ship"))

        ext = os.path.splitext(base)[1].lower()
        if ext in BINARY_EXT:
            continue
        try:
            if os.path.getsize(path) > MAX_BYTES:
                findings.append(Finding("REVIEW", "filename", "file:large", rel, 0,
                                        "{} bytes — too large to scan, review by hand".format(os.path.getsize(path))))
                continue
            with open(path, "rb") as fh:
                blob = fh.read()
            if b"\x00" in blob[:4096]:
                continue
            text = blob.decode("utf-8", errors="replace")
        except (OSError, IOError) as exc:
            findings.append(Finding("REVIEW", "filename", "file:unreadable", rel, 0, str(exc)))
            continue
        scan_text(text, rel, rules, findings, allow)
        scanned += 1
    return scanned


def git(root, *args):
    try:
        out = subprocess.run(["git"] + list(args), cwd=root, capture_output=True, timeout=300)
        if out.returncode != 0:
            return None
        return out.stdout.decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None


def scan_metadata(root, rules, findings, allow):
    if not os.path.isdir(os.path.join(root, ".git")):
        findings.append(Finding("REVIEW", "meta", "meta:no-git", ".", 0,
                                "not a git repo — nothing to inspect (this is fine for a fresh copy)"))
        return
    for label, args in (("remotes", ("remote", "-v")),
                        ("branches", ("branch", "-a")),
                        ("tags", ("tag", "--list")),
                        ("authors", ("log", "--all", "--format=%an <%ae>%n%cn <%ce>"))):
        out = git(root, *args)
        if out:
            uniq = "\n".join(sorted(set(l.strip() for l in out.splitlines() if l.strip())))
            scan_text(uniq, ".git/{}".format(label), rules, findings, allow)


def scan_history(root, rules, findings, allow):
    if not os.path.isdir(os.path.join(root, ".git")):
        return 0
    listing = git(root, "rev-list", "--all", "--objects")
    if listing is None:
        findings.append(Finding("REVIEW", "history", "history:unavailable", ".git", 0,
                                "could not read git history"))
        return 0
    blobs = OrderedDict()
    for line in listing.splitlines():
        parts = line.split(" ", 1)
        if len(parts) == 2 and parts[1].strip():
            blobs.setdefault(parts[0], parts[1].strip())
    checked = 0
    for sha, name in blobs.items():
        ext = os.path.splitext(name)[1].lower()
        if ext in BINARY_EXT:
            continue
        raw = subprocess.run(["git", "cat-file", "-p", sha], cwd=root,
                             capture_output=True)
        if raw.returncode != 0:
            continue
        blob = raw.stdout
        if len(blob) > MAX_BYTES or b"\x00" in blob[:4096]:
            continue
        scan_text(blob.decode("utf-8", errors="replace"),
                  "history:{}@{}".format(name, sha[:8]), rules, findings, allow)
        checked += 1
    return checked


def dedupe(findings):
    seen = set()
    out = []
    for f in findings:
        k = f.key()
        if k in seen:
            continue
        seen.add(k)
        out.append(f)
    order = {"CRITICAL": 0, "REVIEW": 1}
    out.sort(key=lambda f: (order.get(f.severity, 9), f.rule, f.location, f.line))
    return out


def summarize(findings):
    counts = OrderedDict()
    for f in findings:
        counts.setdefault((f.severity, f.rule), 0)
        counts[(f.severity, f.rule)] += 1
    return counts


def write_markdown(path, root, findings, stats):
    crit = [f for f in findings if f.severity == "CRITICAL"]
    rev = [f for f in findings if f.severity == "REVIEW"]
    lines = []
    lines.append("# Pre-publish audit\n")
    lines.append("**Repo:** `{}`  \n".format(root))
    lines.append("**Files scanned:** {}  •  **History blobs scanned:** {}  \n".format(
        stats.get("files", 0), stats.get("blobs", 0)))
    lines.append("**CRITICAL:** {}  •  **REVIEW:** {}\n".format(len(crit), len(rev)))
    lines.append("\n> Excerpts of detected secrets are redacted. "
                 "This report may still contain confidential strings from REVIEW "
                 "findings — do not commit it to the public repo.\n")

    lines.append("\n## Rule summary\n")
    lines.append("| Severity | Rule | Hits |")
    lines.append("| --- | --- | ---: |")
    for (sev, rule), n in sorted(summarize(findings).items(),
                                 key=lambda kv: (kv[0][0] != "CRITICAL", -kv[1])):
        lines.append("| {} | `{}` | {} |".format(sev, rule, n))

    for title, group in (("CRITICAL — resolve before pushing", crit),
                         ("REVIEW — judge each one", rev)):
        lines.append("\n## {}\n".format(title))
        if not group:
            lines.append("_None._\n")
            continue
        lines.append("| Location | Line | Rule | Excerpt |")
        lines.append("| --- | ---: | --- | --- |")
        for f in group[:600]:
            ex = f.excerpt.replace("|", "\\|").replace("`", "'")
            lines.append("| `{}` | {} | `{}` | {} |".format(f.location, f.line, f.rule, ex[:200]))
        if len(group) > 600:
            lines.append("\n_{} more not shown; see the JSON output._\n".format(len(group) - 600))

    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pre-publish audit for a repo going public.")
    ap.add_argument("repo", help="path to the repo/folder to scan")
    ap.add_argument("--denylist", default=None,
                    help="path to denylist.yml (default: alongside this script)")
    ap.add_argument("--history", action="store_true", help="also scan all git history blobs")
    ap.add_argument("--report", default=None, help="write a markdown report here")
    ap.add_argument("--json", dest="json_out", default=None, help="write findings as JSON here")
    ap.add_argument("--strict", action="store_true", help="REVIEW findings also cause a nonzero exit")
    ap.add_argument("--allow", default="", help="comma-separated rule names to suppress")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.repo)
    if not os.path.isdir(root):
        sys.stderr.write("error: not a directory: {}\n".format(root))
        return 2

    dl_path = args.denylist or os.path.join(os.path.dirname(os.path.abspath(__file__)), "denylist.yml")
    denylist = parse_denylist(dl_path)
    if not denylist:
        sys.stderr.write("warning: no denylist loaded from {} — running with built-in "
                         "patterns only.\n".format(dl_path))
    rules = compile_rules(denylist)
    allow = set(x.strip() for x in args.allow.split(",") if x.strip())

    findings = []
    print("scanning working tree: {}".format(root))
    nfiles = scan_worktree(root, rules, findings, allow)
    scan_metadata(root, rules, findings, allow)
    nblobs = 0
    if args.history:
        print("scanning git history (all refs)...")
        nblobs = scan_history(root, rules, findings, allow)

    findings = dedupe(findings)
    stats = {"files": nfiles, "blobs": nblobs}

    crit = sum(1 for f in findings if f.severity == "CRITICAL")
    rev = len(findings) - crit

    print("\n{} rules • {} files • {} history blobs".format(len(rules), nfiles, nblobs))
    print("CRITICAL: {}   REVIEW: {}".format(crit, rev))
    print("-" * 72)
    for (sev, rule), n in sorted(summarize(findings).items(),
                                 key=lambda kv: (kv[0][0] != "CRITICAL", -kv[1])):
        print("  {:8} {:34} {:>4}".format(sev, rule[:34], n))
    print("-" * 72)
    for f in [x for x in findings if x.severity == "CRITICAL"][:40]:
        print("  CRITICAL {}:{} [{}] {}".format(f.location, f.line, f.rule, f.excerpt[:100]))

    if args.report:
        write_markdown(args.report, root, findings, stats)
        print("\nreport: {}".format(args.report))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump({"repo": root, "stats": stats,
                       "findings": [f.as_dict() for f in findings]}, fh, indent=2)
        print("json:   {}".format(args.json_out))

    if crit:
        print("\nRESULT: BLOCKED — {} critical finding(s). Do not push.".format(crit))
        return 1
    if rev and args.strict:
        print("\nRESULT: BLOCKED (--strict) — {} review finding(s).".format(rev))
        return 1
    if rev:
        print("\nRESULT: no criticals. {} review finding(s) to judge by hand.".format(rev))
        return 0
    print("\nRESULT: CLEAN.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
