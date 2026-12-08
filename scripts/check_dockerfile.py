#!/usr/bin/env python3
"""Lint a Dockerfile for a small, safe, reproducible image.

Usage:
    python check_dockerfile.py path/to/Dockerfile

Looks for a .dockerignore next to the Dockerfile. Checks the pinned base digest,
tags, multi-stage build, non-root user, layer order for the cache, secrets in
ARG and ENV, COPY of env or key files, .dockerignore coverage, healthcheck,
exec-form start, apt and pip hygiene, remote ADD, curl-to-shell, chmod 777,
base image size class and RUN layer count.

Each check prints OK, WARN or FAIL, with line numbers where they apply.
Score: OK counts 1, WARN counts 0.5, FAIL counts 0, over all checks, out of 100.
Severe FAILs (secret in ARG or ENV, COPY of a key file, curl to shell,
:latest or no tag, running as root) then take 5 points each, never below 0.
Exit code is always 0.
"""
import argparse
import os
import re

SECRET_NAME = re.compile(r"(PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|PRIVATE_KEY|ACCESS_KEY)", re.I)
SECRET_FILE = re.compile(r"(^|/)(\.env|id_rsa|[\w.-]+\.pem|[\w.-]+\.key|credentials?\.json)$", re.I)
INSTALL = re.compile(r"(pip3?|npm|yarn|pnpm|go|cargo|bundle|composer)\s+(install|ci|download|build|fetch)\b|"
                     r"apt-get\s+install|apk\s+add")
FULL_BASE = re.compile(r"^(ubuntu|debian|centos|fedora|node|python|golang|ruby|php|openjdk)(:|$)")
SLIM_HINT = re.compile(r"slim|alpine|distroless|minimal|scratch|busybox", re.I)
CURL_SHELL = re.compile(r"(curl|wget)\b[^|\n]*\|\s*(sudo\s+)?(sh|bash|zsh)\b")
SEVERE = ("secret", "COPY of", "curl or wget", "uses :latest", "running as root")
IGNORE_NEEDED = {".git": (".git", "/.git", ".git/", "**/.git", "**/.git/"),
                 ".env": (".env", "/.env", "**/.env")}


def logical_lines(text):
    """Join continuation lines. Return (line number of first physical line, instruction text)."""
    out, buf, start = [], "", None
    for n, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if start is None:
            if not stripped or stripped.startswith("#"):
                continue
            start = n
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
            continue
        buf += stripped
        out.append((start, buf))
        buf, start = "", None
    if buf and start is not None:
        out.append((start, buf))
    return out


def instr(text):
    parts = text.split(None, 1)
    if not parts:
        return "", ""
    return parts[0].upper(), (parts[1] if len(parts) > 1 else "")


def check_base(ins):
    froms = [(n, instr(t)[1]) for n, t in ins if instr(t)[0] == "FROM"]
    if not froms:
        return [("FAIL", "base: no FROM line")], froms
    refs = [(n, arg.split()[0] if arg.split() else "") for n, arg in froms]
    out = []
    undigested = [n for n, r in refs if r != "scratch" and not re.search(r"@sha256:[0-9a-f]{64}$", r)]
    if undigested:
        out.append(("FAIL", f"base: no 64-hex digest on FROM at line {undigested[0]}"))
    else:
        out.append(("OK", f"base: all {len(refs)} FROM lines pinned by digest"))
    untagged = []
    for n, r in refs:
        if r == "scratch" or "@" in r:
            continue
        last = r.rsplit("/", 1)[-1]
        if ":" not in last or last.split(":", 1)[1] == "latest":
            untagged.append(n)
    if untagged:
        out.append(("FAIL", f"base image uses :latest or no tag at line {untagged[0]}"))
    name = refs[-1][1].split("@")[0]
    if FULL_BASE.match(name) and not SLIM_HINT.search(name):
        out.append(("WARN", f"base image is a full OS variant ({name}), prefer slim or distroless"))
    else:
        out.append(("OK", f"base image variant: {name}"))
    return out, froms


def check_multistage(froms):
    if len(froms) >= 2:
        return "OK", f"stages: multi-stage build with {len(froms)} FROM lines"
    return "WARN", "stages: single stage, build tools may ship in the final image"


def check_user(ins):
    users = [(n, instr(t)[1].strip()) for n, t in ins if instr(t)[0] == "USER"]
    if not users:
        return "FAIL", "running as root: no USER instruction"
    n, last = users[-1]
    if last.lower() in ("root", "0", "0:0", "root:root"):
        return "FAIL", f"running as root: USER {last} at line {n}"
    return "OK", f"user: non-root USER {last} at line {n}"


def check_layer_order(ins):
    whole_copy = None
    for n, t in ins:
        k, arg = instr(t)
        if k == "COPY" and whole_copy is None:
            sources = [a for a in arg.split() if not a.startswith("--")][:-1]
            if any(s in (".", "./") for s in sources):
                whole_copy = n
        if k == "RUN" and whole_copy is not None and INSTALL.search(arg):
            return ("FAIL", f"layer order: whole-context COPY at line {whole_copy} comes before an install "
                            f"at line {n}, copy the manifest first")
    if whole_copy is None:
        return "OK", "layer order: no whole-context COPY"
    return "OK", f"layer order: whole-context COPY at line {whole_copy} has no install after it"


def check_secrets(ins):
    hits = []
    for n, t in ins:
        k, arg = instr(t)
        if k == "COPY" and any(SECRET_FILE.search(a) for a in arg.split() if not a.startswith("--")):
            hits.append((n, "COPY of a secret or key file"))
        if k not in ("ARG", "ENV"):
            continue
        for tok in arg.split():
            name, _, value = tok.partition("=")
            if name.upper().endswith(("_FILE", "_PATH")) or not SECRET_NAME.search(name):
                continue
            if k == "ARG":
                hits.append((n, "secret name in ARG, the value is kept in the image history"))
            elif value.strip("\"'"):
                hits.append((n, "secret value set in ENV, use a secret mount or runtime injection"))
    if not hits:
        return "OK", "secrets: none in ARG, ENV or COPY"
    first, what = hits[0]
    more = f" ({len(hits)} in total)" if len(hits) > 1 else ""
    return "FAIL", f"{what} at line {first}{more}"


def check_ignore(path):
    ignore = os.path.join(os.path.dirname(os.path.abspath(path)), ".dockerignore")
    if not os.path.isfile(ignore):
        return "FAIL", ".dockerignore: missing next to the Dockerfile"
    with open(ignore, encoding="utf-8", errors="replace") as fh:
        entries = {ln.strip() for ln in fh if ln.strip() and not ln.strip().startswith("#")}
    missing = [name for name, forms in IGNORE_NEEDED.items() if not entries & set(forms)]
    if missing:
        return "WARN", f".dockerignore: does not exclude {', '.join(missing)}"
    return "OK", f".dockerignore: present with {len(entries)} entries, excludes .git and .env"


def check_healthcheck(ins):
    for _, t in ins:
        k, arg = instr(t)
        if k == "HEALTHCHECK" and arg.upper().strip() != "NONE":
            return "OK", "healthcheck: HEALTHCHECK set"
    return "WARN", "healthcheck: none, the orchestrator only sees the process exit"


def check_exec_form(ins):
    for n, t in ins:
        k, arg = instr(t)
        if k in ("CMD", "ENTRYPOINT") and not arg.strip().startswith("["):
            return "FAIL", f"start: shell form at line {n}, use exec form so SIGTERM reaches the process"
    return "OK", "start: exec form for CMD and ENTRYPOINT"


def check_apt(ins):
    bad = []
    for n, t in ins:
        k, arg = instr(t)
        if k == "RUN" and re.search(r"apt-get\s+install", arg):
            if "--no-install-recommends" not in arg:
                bad.append((n, "recommended packages not disabled"))
            if "/var/lib/apt/lists" not in arg:
                bad.append((n, "apt lists not removed in the same layer"))
    if not bad:
        return "OK", "apt: no recommended packages, lists cleaned in the same layer"
    return "WARN", f"apt: {bad[0][1]} at line {bad[0][0]}"


def check_pip(ins):
    bad = [n for n, t in ins if instr(t)[0] == "RUN" and re.search(r"pip3?\s+install", t) and "--no-cache-dir" not in t]
    if bad:
        return "WARN", f"pip: install without --no-cache-dir at line {bad[0]}"
    return "OK", "pip: no cache kept in the layer"


def check_add(ins):
    bad = [n for n, t in ins if instr(t)[0] == "ADD" and re.search(r"https?://", instr(t)[1])]
    if bad:
        return "FAIL", f"ADD fetches a remote URL at line {bad[0]}, use a checksummed RUN download"
    return "OK", "ADD: no remote URLs"


def check_curl(ins):
    bad = [n for n, t in ins if instr(t)[0] == "RUN" and CURL_SHELL.search(t)]
    if bad:
        return "FAIL", f"curl or wget piped to a shell at line {bad[0]}"
    return "OK", "downloads: no remote script piped to a shell"


def check_chmod(ins):
    bad = [n for n, t in ins if re.search(r"chmod\s+(-R\s+)?777", t)]
    if bad:
        return "FAIL", f"chmod 777 at line {bad[0]}, grant the owner and group only"
    return "OK", "permissions: no world-writable chmod"


def check_run_count(ins):
    runs = [n for n, t in ins if instr(t)[0] == "RUN"]
    if len(runs) > 6:
        return "WARN", f"layers: {len(runs)} RUN lines, combine related commands with &&"
    return "OK", f"layers: {len(runs)} RUN lines"


def run(path, text):
    ins = logical_lines(text)
    base_res, froms = check_base(ins)
    res = list(base_res)
    res.append(check_multistage(froms))
    res.append(check_user(ins))
    res.append(check_layer_order(ins))
    res.append(check_secrets(ins))
    res.append(check_ignore(path))
    res.append(check_healthcheck(ins))
    res.append(check_exec_form(ins))
    res.append(check_apt(ins))
    res.append(check_pip(ins))
    res.append(check_add(ins))
    res.append(check_curl(ins))
    res.append(check_chmod(ins))
    res.append(check_run_count(ins))
    return res


def score(res):
    total = len(res)
    ok = sum(1 for s, _ in res if s == "OK")
    warn = sum(1 for s, _ in res if s == "WARN")
    severe = sum(1 for s, msg in res if s == "FAIL" and any(key in msg for key in SEVERE))
    base = 100 * (ok + 0.5 * warn) / total if total else 0
    return max(0, round(base - 5 * severe))


def main():
    ap = argparse.ArgumentParser(description="Lint a Dockerfile for size, safety and cache use.")
    ap.add_argument("dockerfile", help="path to the Dockerfile")
    args = ap.parse_args()
    try:
        with open(args.dockerfile, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as exc:
        print(f"Could not read {args.dockerfile}: {exc}")
        print("Score: 0/100")
        return 0

    res = run(args.dockerfile, text)
    print(f"Dockerfile check: {args.dockerfile}")
    print()
    for status, msg in res:
        print(f"[{status:<4}] {msg}")
    ok = sum(1 for s, _ in res if s == "OK")
    warn = sum(1 for s, _ in res if s == "WARN")
    fail = sum(1 for s, _ in res if s == "FAIL")
    print()
    print(f"OK {ok}  WARN {warn}  FAIL {fail}  of {len(res)} checks")
    print(f"Score: {score(res)}/100")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
