"""parib: add map.

Builds a map of every ADD and COPY in a Dockerfile (sources to destination)
and flags instructions that are risky or can be rewritten.

>>> split_copy("--chown=app:app a.py b.py /app/")
(['a.py', 'b.py'], '/app/')
>>> check("ADD", "app.py /app/", {})[:2]
('repair', 'ADD auto-extracts local tar archives while COPY does not; app.py is not one')
>>> check("ADD", "rootfs.tar.gz /", {})[0]
'pass'
>>> check("COPY", "a b /opt/x", {})[0]
'note'
>>> check("CMD", "run.sh", {})[2]
'CMD ["run.sh"]'
>>> check("FROM", "debian", {})[0]
'note'
>>> run([])
2
"""
import json
import os
import re
import shlex
import sys

VERSION = "0.3.6"

TAR = re.compile(r"\.(tar|tgz|tar\.gz|tar\.bz2|tar\.xz)$")


def split_copy(args):
    """Return (sources, destination) of an ADD/COPY argument string, flags removed."""
    parts = [p for p in shlex.split(args) if not p.startswith("--")]
    return parts[:-1], parts[-1] if parts else ""


def join_lines(text):
    """Yield (number, keyword, args) with backslash continuations joined."""
    n, buf = 0, ""
    for line in text.splitlines():
        s = line.strip()
        if not buf and (not s or s.startswith("#")):
            continue
        if s.endswith("\\"):
            buf += s[:-1].strip() + " "
            continue
        kw, _, rest = (buf + s).partition(" ")
        n += 1
        buf = ""
        yield n, kw.upper(), rest.strip()


def check(kw, args, st):
    """Return (status, note, replacement) for one instruction; st carries state between calls."""
    if kw == "FROM":
        img = args.split()[0]
        st["from"] = True
        tag = img.rpartition(":")[2] if ":" in img.rpartition("/")[2] else ""
        if img != "scratch" and "@" not in img and not img.startswith("$") and tag in ("", "latest"):
            return "note", "the latest tag is mutable and breaks reproducible builds", None
        return "pass", "base image %s" % img, None
    if kw == "ARG" and not st.get("from"):
        st.setdefault("early", set()).add(args.split("=")[0])
        return "pass", "ARG %s is only visible to FROM lines" % args.split("=")[0], None
    if kw in ("CMD", "ENTRYPOINT") and not args.startswith("["):
        return "repair", "shell-form %s runs under /bin/sh -c and does not receive signals directly" % kw, "%s %s" % (kw, json.dumps(shlex.split(args)))
    if kw == "WORKDIR":
        st["workdir"] = True
    if kw in ("ADD", "COPY"):
        try:
            srcs, dest = split_copy(args)
        except ValueError:
            return "note", "cannot split %s arguments" % kw, None
        st.setdefault("map", {}).setdefault(dest, []).extend(srcs)
        arrow = "%s -> %s" % (", ".join(srcs), dest)
        if len(srcs) > 1 and not dest.endswith("/"):
            return "note", "%s: with several sources the destination must end in /" % arrow, None
        if kw == "ADD":
            if any("://" in s for s in srcs):
                return "note", "ADD %s fetches a remote file; prefer RUN with a checksum" % arrow, None
            if all(TAR.search(s) for s in srcs):
                return "pass", "ADD %s (archive is auto-extracted)" % arrow, None
            return "repair", "ADD auto-extracts local tar archives while COPY does not; %s is not one" % srcs[0], "COPY " + args
        if "." in srcs and not st.get("ignore"):
            return "note", "COPY %s sends the whole context; a .dockerignore file controls what reaches the build context" % arrow, None
        if not dest.startswith(("/", "$")) and not st.get("workdir"):
            return "note", "COPY %s: relative destination without WORKDIR lands in /" % arrow, None
        return "pass", "COPY %s" % arrow, None
    if st.get("early") and any(re.search(r"\$\{?%s\b" % re.escape(v), args) for v in st["early"]) and st.get("from") and kw != "ARG":
        return "note", "build arguments declared before FROM are only visible to FROM lines", None
    if kw == "RUN" and st.get("prev") == "RUN" and re.match(r"(rm |apt-get clean|apk del)", args):
        return "note", "each RUN line creates a layer, so cleanup in a later line does not shrink the image", None
    return "pass", kw.lower(), None


def run(argv):
    """Check the inputs named in argv and return an exit code."""
    limit, fail_fast, stdin, write, silent, nd = None, False, False, False, False, False
    files, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--limit":
            i += 1
            if i >= len(argv) or not argv[i].isdigit() or int(argv[i]) < 1:
                print("parib: --limit needs a positive integer", file=sys.stderr)
                return 2
            limit = int(argv[i])
        elif a in ("--fail-fast", "--write", "--silent"):
            fail_fast, write, silent = fail_fast or a == "--fail-fast", write or a == "--write", silent or a == "--silent"
        elif a == "-":
            stdin = True
        elif a == "--format":
            i += 1
            if i >= len(argv) or argv[i] != "ndjson":
                print("parib: --format only supports ndjson", file=sys.stderr)
                return 2
            nd = True
        elif a.startswith("--"):
            print("parib: unknown option " + a, file=sys.stderr)
            return 2
        else:
            files.append(a)
        i += 1
    if not files and not stdin:
        print("usage: parib FILE", file=sys.stderr)
        return 2
    try:
        text = sys.stdin.read() if stdin else open(files[0], encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        print("parib: cannot read " + ("stdin" if stdin else files[0]), file=sys.stderr)
        return 2
    st = {"ignore": stdin or os.path.exists(os.path.join(os.path.dirname(files[0]), ".dockerignore"))}
    found, fixes = 0, {}
    for n, kw, args in list(join_lines(text))[:limit]:
        status, note, repl = check(kw, args, st)
        st["prev"] = kw
        if repl:
            fixes[(kw, args)] = repl
        found += status != "pass"
        if not silent:
            print(json.dumps({"instruction": n, "status": status, "note": note}) if nd
                  else "parib [%s] instruction #%d: %s" % (status, n, note))
        if fail_fast and status != "pass":
            break
    if st.get("map") and not silent and not nd:
        print("parib [pass] add map: " + "; ".join("%s <- %s" % (d, ", ".join(s)) for d, s in st["map"].items()))
    if write:
        out = []
        for raw in text.splitlines():
            kw, _, args = raw.strip().partition(" ")
            out.append(fixes.get((kw.upper(), args.strip()), raw))
        data = "\n".join(out) + "\n"
        if stdin:
            sys.stdout.write(data)
        else:
            with open(files[0] + ".fixed", "w", encoding="utf-8") as f:
                f.write(data)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
