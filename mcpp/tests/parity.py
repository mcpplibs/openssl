#!/usr/bin/env python3
"""Compare the package with OpenSSL's own build of the same version.

mcpp builds the package; OpenSSL's `Configure` and `make` build libcrypto and
libssl on this machine with the options the package was generated with, and with
the package's compiler when that targets musl (mcpp's default on linux aarch64):
OpenSSL leaves async fibres out on musl and reads fewer CPU features there, so a
build against this machine's glibc is not the same library. Then:

  symbols  the two export the same set of external symbols
  cpu      the two detect the same CPU features
  speed    the package reaches --min-ratio of OpenSSL's own build

Run from a runner that has a C compiler, make and perl (unix only). Python 3
standard library only; run with `python3 -I`.
"""
import argparse
import glob
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OPTIONS = ["no-shared", "no-dso", "no-tests", "no-apps", "no-engine", "--libdir=lib"]
ROUNDS = 15


def run(cmd, cwd=None, capture=False):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=cwd, text=True, capture_output=capture)
    if r.returncode:
        if capture:
            print(r.stdout[-4000:], r.stderr[-4000:], sep="\n")
        sys.exit(f"error: command failed ({r.returncode})")
    return r.stdout


def symbols(files):
    # Apple's nm has no --defined-only; -U means the same there.
    flags = ["-gU"] if platform.system() == "Darwin" else ["-g", "--defined-only"]
    found = set()
    for i in range(0, len(files), 200):
        out = subprocess.run(["nm", *flags, *files[i:i + 200]], text=True,
                             capture_output=True, check=True).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) == 3:
                found.add(parts[2])
    return found


def musl_compiler(project):
    """The C compiler mcpp built the package with, when that compiler targets musl."""
    for database in glob.glob(os.path.join(project, "target", "*", "*", "compile_commands.json")):
        with open(database) as f:
            for entry in json.load(f):
                if re.search(r"[/\\]crypto[/\\]cryptlib\.c$", entry["file"]):
                    cc = (entry.get("arguments") or shlex.split(entry["command"]))[0]
                    return cc if "-musl-" in os.path.basename(cc) else None
    sys.exit("error: no compile command for the package's crypto/cryptlib.c")


def rates(*programs):
    """Every rate each program reports, and the CPU features it reports. The programs
    take turns, and every other round in the opposite order, so that a runner whose
    speed changes during the check changes it for both."""
    samples, cpus = [{} for _ in programs], [None] * len(programs)
    for turn in range(ROUNDS):
        order = list(enumerate(programs))
        for i, program in order[::-1] if turn % 2 else order:
            for line in run([program], capture=True).splitlines():
                name, value = line.split(None, 1)
                if name == "cpu":
                    cpus[i] = value
                else:
                    samples[i].setdefault(name, []).append(float(value))
    return samples, cpus


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pristine", required=True, help="the unpacked upstream release")
    ap.add_argument("--asset", required=True, help="the unpacked package")
    ap.add_argument("--work", required=True)
    ap.add_argument("--toolchain", required=True, help="the mcpp toolchain that builds the package")
    ap.add_argument("--min-ratio", type=float, default=0.9)
    a = ap.parse_args()

    work = os.path.abspath(a.work)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)

    project = os.path.join(work, "bench")
    shutil.copytree(os.path.join(HERE, "bench"), os.path.join(project, "src"),
                    ignore=shutil.ignore_patterns("mcpp.toml.in"))
    with open(os.path.join(HERE, "bench", "mcpp.toml.in")) as f:
        manifest = f.read().replace("@ASSET@", os.path.abspath(a.asset))
    with open(os.path.join(project, "mcpp.toml"), "w") as f:
        f.write(manifest)
    # The default profile: what a user gets from `mcpp build` with nothing else said.
    run(["mcpp", "build", "--toolchain", a.toolchain], cwd=project)

    upstream = os.path.join(work, "upstream")
    shutil.copytree(a.pristine, upstream)
    target = []
    if platform.system() == "Darwin":
        target = ["darwin64-%s-cc" % ("arm64" if platform.machine() == "arm64" else "x86_64")]
    cc = musl_compiler(project)
    if cc:
        target.append("CC=" + cc)
    run(["perl", "Configure", *target, *OPTIONS], cwd=upstream, capture=True)
    run(["make", "-j%d" % (os.cpu_count() or 4), "build_libs"], cwd=upstream, capture=True)
    libs = [os.path.join(upstream, "libssl.a"), os.path.join(upstream, "libcrypto.a")]

    programs, objects = [], []
    for root, _, files in os.walk(os.path.join(project, "target")):
        for f in files:
            path = os.path.join(root, f)
            if f == "bench" and os.path.basename(root) == "bin":
                programs.append(path)
            elif f.endswith(".o") and re.search(r"[/\\]compat_openssl[/\\]", path):
                objects.append(path)
    if len(programs) != 1 or not objects:
        sys.exit(f"error: found {len(programs)} programs and {len(objects)} objects")

    failed = []
    want, have = symbols(libs), symbols(objects)
    print(f"symbols: OpenSSL's build {len(want)}, the package {len(have)}")
    for title, names in (("missing from the package", want - have),
                         ("only in the package", have - want)):
        if names:
            failed.append(f"{len(names)} symbols {title}")
            print(f"  {title}: {' '.join(sorted(names)[:40])}")

    reference = os.path.join(work, "bench-upstream")
    cxx = os.environ.get("CXX", "c++")
    extra = [] if platform.system() == "Darwin" else ["-ldl", "-pthread"]
    if cc:
        cxx = re.sub(r"gcc$", "g++", cc)
        extra.append("-static")
    run([cxx, "-O2", "-std=c++17", "-I" + os.path.join(upstream, "include"),
         os.path.join(HERE, "bench", "main.cpp"), *libs, *extra, "-o", reference])
    (theirs, ours), (their_cpu, our_cpu) = rates(reference, programs[0])
    print(f"cpu: OpenSSL's build {their_cpu}, the package {our_cpu}")
    if their_cpu != our_cpu:
        failed.append("the package detects other CPU features than OpenSSL's build")
    for name in theirs:
        best_theirs, best_ours = max(theirs[name]), max(ours[name])
        ratio = best_ours / best_theirs
        print(f"speed: {name:16} OpenSSL's build {best_theirs:9.0f}  package {best_ours:9.0f}  {ratio:.2f}")
        if ratio < a.min_ratio:
            failed.append(f"{name} at {ratio:.2f} of OpenSSL's build")
            for who, values in (("OpenSSL's build", theirs[name]), ("the package", ours[name])):
                print(f"  {who}, every round: {' '.join(f'{v:.0f}' for v in values)}")

    if failed:
        sys.exit("error: " + "; ".join(failed))
    print("parity ok")


if __name__ == "__main__":
    main()
