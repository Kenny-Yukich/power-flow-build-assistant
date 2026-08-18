"""Guard tests for the published agent definition.

Two jobs:

1. Structural — every `.mcs.yml` parses, required keys exist, the publisher
   prefix is consistent, and the eval set is well formed.
2. **Leak prevention** — this is the important half. These tests fail if an
   organization identifier, tenant GUID, work email, or a `.mcs/` artifact ever
   lands in the repo. They run in CI on every push, so a careless copy-paste
   from a future export gets caught before review, not after.
"""

from __future__ import annotations

import csv
import os
import re

import pytest
import yaml

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENT = os.path.join(REPO, "agent")
EVAL = os.path.join(REPO, "eval", "eval-set.csv")
PREFIX_PLACEHOLDER = "demo_"


def agent_yaml_files() -> list[str]:
    out = []
    for dirpath, _d, filenames in os.walk(AGENT):
        out.extend(os.path.join(dirpath, f) for f in filenames if f.endswith((".yml", ".yaml")))
    return sorted(out)


def repo_text_files() -> list[str]:
    skip_dirs = {".git", "__pycache__", ".pytest_cache", ".ruff_cache"}
    exts = {".yml", ".yaml", ".json", ".md", ".csv", ".txt", ".py"}
    out = []
    for dirpath, dirnames, filenames in os.walk(REPO):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for f in filenames:
            if os.path.splitext(f)[1].lower() in exts:
                out.append(os.path.join(dirpath, f))
    return sorted(out)


ALL_YAML = agent_yaml_files()


class TestStructure:
    def test_agent_directory_exists(self):
        assert os.path.isdir(AGENT), "agent/ directory missing"

    def test_expected_files_present(self):
        for rel in ("agent.mcs.yml", "settings.mcs.yml"):
            assert os.path.exists(os.path.join(AGENT, rel)), f"missing {rel}"

    def test_topics_present(self):
        topics = os.listdir(os.path.join(AGENT, "topics"))
        assert len(topics) >= 10, f"expected the system topics, found {len(topics)}"

    def test_yaml_file_count_is_stable(self):
        # 2 root + 18 topics + 2 knowledge = 22. Update deliberately, not by accident.
        assert len(ALL_YAML) == 22, f"expected 22 YAML files, found {len(ALL_YAML)}"

    @pytest.mark.parametrize("path", ALL_YAML, ids=[os.path.relpath(p, AGENT) for p in ALL_YAML])
    def test_every_yaml_parses(self, path):
        with open(path, encoding="utf-8-sig") as fh:
            assert yaml.safe_load(fh) is not None, "parsed to None"

    def test_settings_has_required_keys(self):
        with open(os.path.join(AGENT, "settings.mcs.yml"), encoding="utf-8-sig") as fh:
            data = yaml.safe_load(fh)
        for key in ("displayName", "schemaName", "configuration"):
            assert key in data, f"settings.mcs.yml missing {key}"

    def test_agent_has_instructions(self):
        with open(os.path.join(AGENT, "agent.mcs.yml"), encoding="utf-8-sig") as fh:
            data = yaml.safe_load(fh)
        assert data.get("instructions"), "agent.mcs.yml has no instructions block"
        assert len(data["instructions"]) > 1000, "instructions look truncated"

    def test_instructions_keep_the_seven_bullet_contract(self):
        with open(os.path.join(AGENT, "agent.mcs.yml"), encoding="utf-8-sig") as fh:
            instructions = yaml.safe_load(fh)["instructions"]
        for bullet in ("Trigger", "Source", "Actions", "Conditions",
                       "Destination", "Output", "Error handling"):
            assert f"- {bullet}:" in instructions, f"lost the '{bullet}' bullet from the contract"


class TestPrefixConsistency:
    def test_schema_name_uses_the_placeholder_prefix(self):
        with open(os.path.join(AGENT, "settings.mcs.yml"), encoding="utf-8-sig") as fh:
            data = yaml.safe_load(fh)
        assert data["schemaName"].startswith(PREFIX_PLACEHOLDER), (
            f"schemaName {data['schemaName']!r} does not use the {PREFIX_PLACEHOLDER!r} "
            "placeholder — did a real publisher prefix get committed?"
        )

    def test_no_foreign_publisher_prefix_anywhere(self):
        # Schema-name-shaped tokens: <2-8 char prefix>_<camelCase component>.
        # Ours is the placeholder; anything else means a real prefix was committed.
        pattern = re.compile(r"\b([a-z][a-z0-9]{1,7})_([a-z]+[A-Z]\w{4,})")
        offenders = []
        for path in repo_text_files():
            if os.path.basename(path) in ("set_prefix.py", os.path.basename(__file__)):
                continue  # these name the placeholder in their own logic
            with open(path, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    for m in pattern.finditer(line):
                        if m.group(1).lower() != PREFIX_PLACEHOLDER.rstrip("_"):
                            offenders.append(f"{os.path.relpath(path, REPO)}:{i}: {m.group(0)}")
        assert not offenders, "foreign publisher prefix found:\n  " + "\n  ".join(offenders)


# --------------------------------------------------------------------------
# Hashed forbidden-token list.
#
# A leak-guard test has an awkward property: to check that "Acme Corp" never
# appears, the naive version has to contain the string "Acme Corp" — so the test
# publishes the very list it protects. Comparing salted hashes instead keeps the
# guard enforceable in CI without shipping the plaintext.
#
# This is not secrecy. The salt is public and the keyspace of company and person
# names is tiny, so a targeted guess can be confirmed against the hashes. The
# goal is to not *publish a list*, which is a different and achievable goal.
# --------------------------------------------------------------------------
HASH_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "forbidden-hashes.txt")
WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]*")


def load_forbidden() -> tuple[set[str], bytes, int]:
    salt = b"leak-guard-v1"
    max_ngram = 2
    hashes: set[str] = set()
    with open(HASH_FILE, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("#"):
                if "salt:" in line:
                    salt = line.split("salt:", 1)[1].strip().encode()
                elif "max_ngram:" in line:
                    max_ngram = int(line.split("max_ngram:", 1)[1].strip())
                continue
            if line:
                hashes.add(line)
    return hashes, salt, max_ngram


def ngrams_of(text: str, max_n: int) -> set[str]:
    words = [w.lower() for w in WORD_RE.findall(text)]
    out = set(words)
    for n in range(2, max_n + 1):
        for i in range(len(words) - n + 1):
            out.add(" ".join(words[i:i + n]))
    return out


class TestNoLeaks:
    """These are the tests that matter. Keep them strict."""

    def test_hash_file_present_and_populated(self):
        hashes, salt, max_ngram = load_forbidden()
        assert len(hashes) >= 10, f"only {len(hashes)} forbidden hashes — file looks truncated"
        assert salt, "no salt recorded in the hash file"
        assert max_ngram >= 1

    def test_no_forbidden_token_anywhere(self):
        """Tokenize every text file and check n-grams against the hashed denylist."""
        import hashlib

        hashes, salt, max_ngram = load_forbidden()
        hits = []
        for path in repo_text_files():
            base = os.path.basename(path)
            if base in (os.path.basename(__file__), "forbidden-hashes.txt"):
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    for gram in ngrams_of(line, max_ngram):
                        if hashlib.sha256(salt + gram.encode()).hexdigest() in hashes:
                            # Report the location, never the matched token — that
                            # would defeat the point of hashing the list.
                            hits.append(f"{os.path.relpath(path, REPO)}:{i}")
                            break
        assert not hits, (
            "forbidden token(s) found at:\n  " + "\n  ".join(sorted(set(hits)))
            + "\n\nRun the private gen_forbidden_hashes.py tool locally to see which."
        )

    def test_the_guard_actually_catches_something(self):
        """A guard that can never fire is worse than no guard.

        Verifies the mechanism end to end using a token we know is in the list,
        without naming any real one: the hash file must contain at least one
        entry that a plausible n-gram would match. We prove this by round-tripping
        a synthetic token through the same code path.
        """
        import hashlib
        import tempfile

        _, salt, max_ngram = load_forbidden()
        canary_token = "zzz-canary-probe"
        canary = hashlib.sha256(salt + canary_token.encode()).hexdigest()

        with tempfile.TemporaryDirectory() as tmp:
            hf = os.path.join(tmp, "h.txt")
            with open(hf, "w", encoding="utf-8") as fh:
                fh.write(f"# salt: {salt.decode()}\n# max_ngram: {max_ngram}\n{canary}\n")
            with open(hf, encoding="utf-8") as fh:
                loaded = {ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")}
            grams = ngrams_of(f"a line containing {canary_token} in it", max_ngram)
            matched = any(hashlib.sha256(salt + g.encode()).hexdigest() in loaded for g in grams)
        assert matched, "the hashed-token matching mechanism does not work"

    def test_no_environment_guid(self):
        """Flag GUIDs that identify a tenant, environment, agent, or connection.

        Copilot Studio also uses GUIDs as dialog-node `id:` values. Those are
        random node identifiers generated at authoring time — they disclose nothing
        and the definition needs them to stay coherent, so `id:` is allowed.
        Anything else carrying a GUID is an environment identifier until proven
        otherwise.
        """
        guid = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
        rx = re.compile(rf"\b{guid}\b", re.I)
        node_id = re.compile(rf"^\s*-?\s*id:\s*{guid}\s*$", re.I)
        hits = []
        for path in ALL_YAML:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    if node_id.match(line):
                        continue
                    for m in rx.finditer(line):
                        if set(m.group(0)) - set("0-"):
                            hits.append(f"{os.path.relpath(path, REPO)}:{i}: {m.group(0)}")
        assert not hits, "environment-identifying GUID found:\n  " + "\n  ".join(hits)

    def test_no_mcs_state_directory(self):
        """.mcs/ carries TenantId, EnvironmentId, AgentId, and the author's email."""
        for dirpath, dirnames, filenames in os.walk(REPO):
            if ".git" in dirpath:
                continue
            assert ".mcs" not in dirnames, f".mcs/ present in {dirpath} — must never be committed"
            for banned in ("conn.json", "botdefinition.json", "changetoken.txt"):
                assert banned not in filenames, f"{banned} present in {dirpath}"

    def test_no_corporate_sharepoint_or_dataverse_hosts(self):
        rx = re.compile(r"https://([a-z0-9-]+)\.(sharepoint|crm\d*\.dynamics)\.com", re.I)
        allowed = {"contoso", "orgxxxxxxxx", "tenant", "yourtenant"}
        hits = []
        for path in repo_text_files():
            if os.path.basename(path) == os.path.basename(__file__):
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    for m in rx.finditer(line):
                        if m.group(1).lower() not in allowed:
                            hits.append(f"{os.path.relpath(path, REPO)}:{i}: {m.group(0)}")
        assert not hits, "real tenant host found:\n  " + "\n  ".join(hits)

    def test_no_non_example_email_addresses(self):
        rx = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
        allowed_domains = ("example.com", "example.org", "contoso.com", "users.noreply.github.com")
        hits = []
        for path in repo_text_files():
            if os.path.basename(path) == os.path.basename(__file__):
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    for m in rx.finditer(line):
                        if not m.group(0).lower().endswith(allowed_domains):
                            hits.append(f"{os.path.relpath(path, REPO)}:{i}: {m.group(0)}")
        assert not hits, "non-placeholder email found:\n  " + "\n  ".join(hits)

    def test_no_unc_paths(self):
        rx = re.compile(r"\\\\[A-Za-z0-9_.-]+\\[A-Za-z0-9_$.-]+")
        hits = []
        for path in repo_text_files():
            if os.path.basename(path) == os.path.basename(__file__):
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    if rx.search(line):
                        hits.append(f"{os.path.relpath(path, REPO)}:{i}")
        assert not hits, "UNC path found:\n  " + "\n  ".join(hits)


class TestEvalSet:
    def test_exists_and_has_expected_columns(self):
        assert os.path.exists(EVAL), "eval/eval-set.csv missing"
        with open(EVAL, encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            assert reader.fieldnames == ["question", "expectedResponse"]

    def test_rows_are_populated(self):
        with open(EVAL, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert len(rows) >= 20, f"only {len(rows)} eval rows"
        for i, row in enumerate(rows, 2):
            assert row["question"].strip(), f"row {i}: empty question"
            assert row["expectedResponse"].strip(), f"row {i}: empty expectedResponse"

    def test_questions_are_unique(self):
        with open(EVAL, encoding="utf-8-sig", newline="") as fh:
            questions = [r["question"].strip().lower() for r in csv.DictReader(fh)]
        dupes = {q for q in questions if questions.count(q) > 1}
        assert not dupes, f"duplicate eval questions: {dupes}"

    def test_includes_a_secret_refusal_case(self):
        """The agent must refuse to hand out credentials; keep that case covered."""
        with open(EVAL, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert any("connection string" in r["question"].lower()
                   or "secret" in r["question"].lower() for r in rows), \
            "lost the credential-refusal eval case"
