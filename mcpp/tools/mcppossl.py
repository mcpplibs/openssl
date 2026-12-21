#!/usr/bin/env python3
"""Build tooling for mcpplibs/openssl.

The release pipeline turns an upstream OpenSSL release into an mcpp source
package in four stages, each a subcommand:

  fetch      download the upstream tarball, check it against upstream's .sha256,
             unpack it (the pristine tree every later stage reads)
  configure  run OpenSSL's own `Configure` for one platform profile in a copy of
             the pristine tree, read the build closure (prepare.pl), and, for the
             unix profile, generate every header and C file the build needs
  assemble   merge the per-platform results into one overlay: new files, the one
             patched file, the platform dispatch headers and `mcpp.toml`
  pack       write the release archive from a tree that carries the overlay

Rules the stages keep (checked by `check`):
  I1  no upstream file changes except the allow-listed patch
  I3  `mcpp.toml` lists exactly the sources OpenSSL's own build reads
  I4  the manifest version is the upstream version
  I9  every upstream file in the archive equals the one in the official tarball

Python 3 standard library only; run with `python3 -I`.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PREPARE = os.path.join(HERE, "prepare.pl")

# Options every profile is configured with. `no-asm` is the first-phase choice
# (see README): one source set for every target the consumer's compiler reaches.
COMMON_OPTIONS = ["no-shared", "no-dso", "no-tests", "no-apps", "no-engine",
                  "no-asm", "--libdir=lib"]
PROFILES = {"unix": "linux-generic64", "darwin": "darwin64-arm64-cc", "windows": "VC-WIN64A"}

# Directories and suffixes the archive carries (headers and C sources only).
SHIP_DIRS = ("crypto", "ssl", "providers", "include")
SHIP_SUFFIXES = (".c", ".h", ".inc")
SHIP_FILES = ("LICENSE.txt", "mcpp.toml", "NOTICE-MCPP.md")
# Files Configure and `build_generated` write that are replaced by dispatchers or
# produced separately; they never go into the overlay under their own name.
VARIANT_FILES = ("include/openssl/configuration.h", "include/crypto/dso_conf.h")
BUILDINF = "crypto/buildinf.h"
PATCHED = "crypto/o_str.c"
SOURCE_DATE_EPOCH = "0"


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def run(cmd, cwd=None, env=None):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=cwd, env=env)
    if r.returncode:
        die(f"command failed ({r.returncode}): {' '.join(cmd)}")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_text(data):
    """Normalise a generated text file to LF (Windows perl writes CRLF)."""
    if b"\r\n" in data:
        data = data.replace(b"\r\n", b"\n")
    if b"\r" in data:
        die("a lone carriage return in a generated file")
    return data


def tree_files(root):
    out = set()
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != ".git"]
        for f in files:
            out.add(os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/"))
    return out


def shippable(rel):
    return rel.startswith(tuple(d + "/" for d in SHIP_DIRS)) and rel.endswith(SHIP_SUFFIXES)


# ----------------------------------------------------------------------- fetch
def cmd_fetch(a):
    v = a.version
    base = f"https://github.com/openssl/openssl/releases/download/openssl-{v}/openssl-{v}.tar.gz"
    os.makedirs(a.dest, exist_ok=True)
    tgz = os.path.join(a.dest, f"openssl-{v}.tar.gz")
    for url, dst in ((base, tgz), (base + ".sha256", tgz + ".sha256")):
        if not os.path.exists(dst):
            print(f"fetch {url}")
            with urllib.request.urlopen(url) as r, open(dst, "wb") as f:
                shutil.copyfileobj(r, f)
    want = open(tgz + ".sha256").read().split()[0].lower()
    got = sha256_file(tgz)
    if want != got:
        die(f"sha256 mismatch for {tgz}: upstream says {want}, downloaded {got}")
    print(f"sha256 ok: {got}")
    tree = os.path.join(a.dest, f"openssl-{v}")
    if not os.path.isdir(tree):
        with tarfile.open(tgz) as t:
            t.extractall(a.dest, filter="data") if sys.version_info >= (3, 12) else t.extractall(a.dest)
    print(tree)


# ------------------------------------------------------------------- configure
def cmd_configure(a):
    """Configure a COPY of the pristine tree for one profile and record results."""
    profile = PROFILES[a.platform]
    work = os.path.abspath(a.work)
    if os.path.exists(work):
        shutil.rmtree(work)
    shutil.copytree(a.pristine, work)
    before = tree_files(work)
    env = dict(os.environ, SOURCE_DATE_EPOCH=SOURCE_DATE_EPOCH)
    run([a.perl, "Configure", profile] + COMMON_OPTIONS, cwd=work, env=env)
    run([a.perl, PREPARE, "--out", "mcpp_prepare.json", "--make", a.make], cwd=work, env=env)
    out = os.path.abspath(a.out)
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    shutil.copy(os.path.join(work, "mcpp_prepare.json"), os.path.join(out, "prepare.json"))
    files_dir = os.path.join(out, "files")
    if a.platform == "unix":
        # buildinf.h: upstream's own generator, fixed inputs, reproducible. (4.x
        # lists it among the generated files, 3.5.x writes it at build time.)
        bi = os.path.join(work, BUILDINF)
        if os.path.exists(bi):
            os.unlink(bi)
        r = subprocess.run([a.perl, "util/mkbuildinf.pl", "mcpp target toolchain", "mcpp"],
                           cwd=work, env=env, capture_output=True, check=True)
        with open(bi, "wb") as f:
            f.write(norm_text(r.stdout))
    # The two headers Configure and the generator write per platform, then every
    # other header and C file the generator made.
    for rel in VARIANT_FILES:
        put(work, files_dir, rel)
    new = sorted(r for r in tree_files(work) - before if shippable(r) and r not in VARIANT_FILES)
    for rel in new:
        put(work, files_dir, rel)
    if BUILDINF not in new and os.path.isfile(os.path.join(work, BUILDINF)):
        put(work, files_dir, BUILDINF)
    print(f"{a.platform}: {len(new)} new files besides the dispatched headers")


def put(src_root, dst_root, rel):
    src = os.path.join(src_root, rel)
    if not os.path.isfile(src):
        die(f"expected {rel} after configure")
    dst = os.path.join(dst_root, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(src, "rb") as f:
        data = f.read()
    if rel.endswith((".c", ".h", ".inc")):
        data = norm_text(data)
    with open(dst, "wb") as f:
        f.write(data)


# -------------------------------------------------------------------- assemble
DISPATCH_CONFIGURATION = """\
/*
 * mcpplibs/openssl: platform dispatch for OpenSSL's generated configuration.
 *
 * OpenSSL's Configure writes one configuration.h per platform. The three files
 * below are Configure's output, unchanged, for {profiles}.
 * Only 64-bit targets are covered: the unix file assumes an LP64 model.
 */
#ifndef MCPP_OPENSSL_CONFIGURATION_DISPATCH_H
# define MCPP_OPENSSL_CONFIGURATION_DISPATCH_H

# if !defined(__LP64__) && !defined(_WIN64)
#  error "mcpplibs/openssl supports 64-bit targets only"
# endif

# if defined(_WIN32)
#  include <openssl/configuration_win64.h>
# elif defined(__APPLE__)
#  include <openssl/configuration_darwin64.h>
# else
#  include <openssl/configuration_unix64.h>
# endif

/*
 * The default install locations belong to the target, not to the machine the
 * files were generated on; OpenSSL's Makefile passes them as string-literal -D
 * options, which a package manifest cannot carry portably. They are defined here
 * for the library's own sources only (the manifest defines MCPP_OPENSSL_BUILDING
 * for them), so a program that includes this header never sees them.
 */
# if defined(MCPP_OPENSSL_BUILDING)
#  if defined(_WIN32)
#   define OPENSSLDIR "C:/Program Files/Common Files/SSL"
{engines_win}#   define MODULESDIR "C:/Program Files/OpenSSL/lib/ossl-modules"
#  else
#   define OPENSSLDIR "/usr/local/ssl"
{engines_unix}#   define MODULESDIR "/usr/local/lib/ossl-modules"
#  endif
# endif

#endif /* MCPP_OPENSSL_CONFIGURATION_DISPATCH_H */
"""

DISPATCH_DSO = """\
/* mcpplibs/openssl: platform dispatch for OpenSSL's generated dso_conf.h. */
#ifndef MCPP_OPENSSL_DSO_CONF_DISPATCH_H
# define MCPP_OPENSSL_DSO_CONF_DISPATCH_H
# if defined(_WIN32)
#  include "dso_conf_win64.h"
# elif defined(__APPLE__)
#  include "dso_conf_darwin64.h"
# else
#  include "dso_conf_unix64.h"
# endif
#endif
"""

PATCH_ANCHORS = [
    # musl implements the POSIX strerror_r even with _GNU_SOURCE defined.
    ("#elif defined(_GNU_SOURCE)\n", "#elif defined(_GNU_SOURCE) && defined(__GLIBC__)\n"),
    ("#elif (defined(_POSIX_C_SOURCE) && _POSIX_C_SOURCE >= 200112L)",
     "#elif defined(_GNU_SOURCE) || (defined(_POSIX_C_SOURCE) && _POSIX_C_SOURCE >= 200112L)"),
]

# Defines every platform shares come from configdata; these are the ones the
# generated Makefile leaves to the compiler's default feature set.
EXTRA_DEFINES = {
    "linux": ["_GNU_SOURCE"],
    "macos": ["_DARWIN_C_SOURCE"],
    "windows": [],
}
PRIVATE_INCLUDES = [".", "crypto", "crypto/modes", "providers/common/include",
                    "providers/common/include/prov", "providers/fips/include",
                    "providers/implementations/include"]


def load_variant(d):
    with open(os.path.join(d, "prepare.json")) as f:
        return json.load(f)


def libs_from_ex_libs(s):
    out = []
    for tok in s.split():
        if tok == "-pthread":
            out.append("pthread")
        elif tok.startswith("-l"):
            out.append(tok[2:])
        elif tok.lower().endswith(".lib"):
            out.append(tok[:-4].lower())
    return out


def toml_list(items, indent=4):
    pad = " " * indent
    return "[\n" + "".join(f'{pad}"{i}",\n' for i in items) + "]"


def cflags_for(defs):
    return [f"-D{d}" for d in defs]


def make_manifest(version, unix, darwin, win):
    common = sorted(set(unix["sources"]) & set(darwin["sources"]) & set(win["sources"]))
    extra = {k: sorted(set(v["sources"]) - set(common))
             for k, v in (("linux", unix), ("macos", darwin), ("windows", win))}
    defs = {k: v["defines"] + EXTRA_DEFINES[k]
            for k, v in (("linux", unix), ("macos", darwin), ("windows", win))}
    shared_defs = [d for d in defs["linux"] if all(d in defs[o] for o in ("macos", "windows"))]
    shared_defs.append("MCPP_OPENSSL_BUILDING")
    lines = [
        "[package]",
        'namespace   = "compat"',
        'name        = "openssl"',
        f'version     = "{version}"',
        'description = "OpenSSL, TLS and cryptography library: native mcpp source distribution"',
        'license     = "Apache-2.0"',
        'repo        = "https://github.com/mcpplibs/openssl"',
        'mcpp        = ">=2026.9.12.3"',
        "",
        "[targets.openssl]",
        'kind = "lib"',
        "",
        "[build]",
        'c_standard   = "c11"',
        "include_dirs = " + toml_list(["include"] + PRIVATE_INCLUDES),
        "private_include_dirs = " + toml_list(PRIVATE_INCLUDES),
        "cflags  = " + toml_list(cflags_for(shared_defs)),
        "sources = " + toml_list(common),
        "",
    ]
    libs = {"linux": libs_from_ex_libs(unix["ex_libs"]),
            "macos": libs_from_ex_libs(darwin["ex_libs"]),
            "windows": libs_from_ex_libs(win["ex_libs"])}
    cfgs = {"linux": "linux", "macos": "macos", "windows": "windows"}
    for k in ("linux", "macos", "windows"):
        own = [d for d in defs[k] if d not in shared_defs]
        flags = cflags_for(own)
        if k == "linux":
            flags.append("-pthread")
        lines.append(f"[target.'cfg({cfgs[k]})'.build]")
        lines.append("cflags  = " + toml_list(flags))
        if extra[k]:
            lines.append("sources = " + toml_list(extra[k]))
        lines.append("")
        if libs[k]:
            lines.append(f"[target.'cfg({cfgs[k]})'.runtime]")
            lines.append("libraries = " + toml_list(sorted(set(libs[k]))))
            lines.append("")
    lines += ["[[runtime.deploy]]", 'from = "LICENSE.txt"', 'to   = "licenses/openssl"', ""]
    return "\n".join(lines), common, extra


def cmd_assemble(a):
    unix, darwin, win = (load_variant(os.path.join(a.variants, k)) for k in ("unix", "darwin", "windows"))
    version = unix["version"]
    if a.version and a.version != version:
        die(f"requested {a.version} but configdata says {version}")
    major = version.split(".")[0]
    out = os.path.abspath(a.out)
    if os.path.exists(out):
        shutil.rmtree(out)
    files_out = os.path.join(out, "files")
    os.makedirs(files_out)

    ufiles = os.path.join(a.variants, "unix", "files")
    wfiles = os.path.join(a.variants, "windows", "files")

    # Platform variants of the two headers Configure writes.
    names = {"unix": "unix64", "darwin": "darwin64", "windows": "win64"}
    for plat, tag in names.items():
        src = os.path.join(a.variants, plat, "files")
        for rel, newname in (("include/openssl/configuration.h", f"include/openssl/configuration_{tag}.h"),
                             ("include/crypto/dso_conf.h", f"include/crypto/dso_conf_{tag}.h")):
            shutil.copyfile(os.path.join(src, rel), mkdir_for(files_out, newname))
    profiles = ", ".join(f"{k} ({PROFILES[k]})" for k in ("unix", "darwin", "windows"))
    write(files_out, "include/openssl/configuration.h",
          DISPATCH_CONFIGURATION.format(
              profiles=profiles,
              engines_win='#   define ENGINESDIR "C:/Program Files/OpenSSL/lib/engines-%s"\n' % major if int(major) < 4 else "",
              engines_unix='#   define ENGINESDIR "/usr/local/lib/engines-%s"\n' % major if int(major) < 4 else ""))
    write(files_out, "include/crypto/dso_conf.h", DISPATCH_DSO)

    # Everything the unix tree generated, except the two dispatched headers.
    generated = sorted(r for r in tree_files(ufiles) if r not in VARIANT_FILES)
    for rel in generated:
        shutil.copyfile(os.path.join(ufiles, rel), mkdir_for(files_out, rel))

    # Windows generated files must equal the unix ones, apart from the dispatched
    # headers and buildinf.h; anything else would need its own variant.
    if os.path.isdir(wfiles):
        wset = {r for r in tree_files(wfiles) if r not in VARIANT_FILES and r != BUILDINF}
        uset = set(generated) - {BUILDINF}
        diffs = sorted(wset ^ uset)
        for rel in sorted(wset & uset):
            if open(os.path.join(wfiles, rel), "rb").read() != open(os.path.join(ufiles, rel), "rb").read():
                diffs.append(rel + " (content)")
        if diffs:
            die("windows and unix generated files differ:\n  " + "\n  ".join(diffs[:40]))
        print(f"windows generated set equals unix: {len(wset)} files")

    # The one patched file.
    p = open(os.path.join(a.pristine, PATCHED), encoding="utf-8").read()
    for old, new in PATCH_ANCHORS:
        if p.count(old) != 1:
            die(f"patch anchor not found exactly once in {PATCHED}: {old!r} ({p.count(old)})")
        p = p.replace(old, new)
    write(files_out, PATCHED, p)

    # Every source must exist (upstream or generated).
    pristine = tree_files(a.pristine)
    avail = pristine | set(generated)
    manifest, common, extra = make_manifest(version, unix, darwin, win)
    missing = sorted({s for s in common + sum(extra.values(), []) if s not in avail})
    if missing:
        die("sources missing from the tree:\n  " + "\n  ".join(missing[:40]))
    write(files_out, "mcpp.toml", manifest)
    write(files_out, "NOTICE-MCPP.md", NOTICE.format(version=version))
    meta = {"version": version, "sources": len(common), "extra": {k: len(v) for k, v in extra.items()},
            "new_files": sorted(set(generated) | {f"include/openssl/configuration_{t}.h" for t in names.values()}
                                | {f"include/crypto/dso_conf_{t}.h" for t in names.values()}
                                | set(VARIANT_FILES) | {"mcpp.toml", "NOTICE-MCPP.md"}),
            "modified_files": [PATCHED], "replaced_by_dispatch": list(VARIANT_FILES)}
    with open(os.path.join(out, "overlay.json"), "w") as f:
        json.dump(meta, f, indent=1, sort_keys=True)
    print(f"overlay: {len(meta['new_files'])} new files, {len(common)} common sources, extra {meta['extra']}")


NOTICE = """\
# mcpplibs/openssl {version}

This archive is OpenSSL {version} (Apache-2.0, see LICENSE.txt) packaged as an mcpp
source library. It adds, and changes, only the following; `git diff openssl-{version}
mcpp/{version}` in https://github.com/mcpplibs/openssl shows all of it.

* `mcpp.toml` describes the build to mcpp.
* The headers and C files OpenSSL's own `Configure` and `make build_generated` write
  (`include/openssl/*.h`, `crypto/**`, `providers/**` generated sources), generated for
  the profiles named in `include/openssl/configuration.h`.
* `include/openssl/configuration.h` and `include/crypto/dso_conf.h` are small
  dispatchers over the per-platform files Configure wrote.
* `crypto/o_str.c`: the `strerror_r` selection recognises musl (the POSIX signature).

Built with `no-asm no-shared no-dso no-engine no-apps no-tests`.
"""


def write(root, rel, text):
    path = mkdir_for(root, rel)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def mkdir_for(root, rel):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


# ------------------------------------------------------------------------ pack
def cmd_overlay(a):
    """Copy an overlay onto a tree (pristine copy or a git checkout)."""
    with open(os.path.join(a.overlay, "overlay.json")) as f:
        meta = json.load(f)
    files = os.path.join(a.overlay, "files")
    for rel in sorted(tree_files(files)):
        shutil.copyfile(os.path.join(files, rel), mkdir_for(a.tree, rel))
    print(f"overlay applied to {a.tree}: {len(tree_files(files))} files")


def archive_members(tree):
    members = [r for r in sorted(tree_files(tree)) if shippable(r) or r in SHIP_FILES]
    return members


def build_tar(tree, version):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as t:
        top = tarfile.TarInfo(f"openssl-{version}")
        top.type = tarfile.DIRTYPE
        top.mode, top.mtime = 0o755, 0
        t.addfile(top)
        seen = set()
        for rel in archive_members(tree):
            for d in dirs_of(rel):
                if d not in seen:
                    seen.add(d)
                    ti = tarfile.TarInfo(f"openssl-{version}/{d}")
                    ti.type = tarfile.DIRTYPE
                    ti.mode, ti.mtime = 0o755, 0
                    t.addfile(ti)
            path = os.path.join(tree, rel)
            ti = tarfile.TarInfo(f"openssl-{version}/{rel}")
            ti.size = os.path.getsize(path)
            ti.mode, ti.mtime = 0o644, 0
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = ""
            with open(path, "rb") as f:
                t.addfile(ti, f)
    return buf.getvalue()


def dirs_of(rel):
    parts = rel.split("/")[:-1]
    return ["/".join(parts[:i + 1]) for i in range(len(parts))]


def cmd_pack(a):
    with open(os.path.join(a.tree, "mcpp.toml")) as f:
        m = re.search(r'^version\s*=\s*"([^"]+)"', f.read(), re.M)
    version = m.group(1)
    raw = build_tar(a.tree, version)
    out = os.path.abspath(a.out)
    with open(out, "wb") as raw_f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_f, mtime=0, compresslevel=9) as g:
            g.write(raw)
    digest = hashlib.sha256(raw).hexdigest()
    print(f"packed {out}")
    print(f"sha256 {sha256_file(out)}  (archive)")
    print(f"sha256 {digest}  (uncompressed tar: the reproducible identity)")
    with open(out + ".tar.sha256", "w") as f:
        f.write(digest + "\n")


# ---------------------------------------------------------------------- branch
ALLOWED_DELETE_PREFIX = ".github/"


def git(repo, *args, check=True, capture=True):
    r = subprocess.run(["git", "-C", repo, *args], check=False, capture_output=capture, text=True)
    if check and r.returncode:
        die(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip() if capture else ""


def cmd_branch(a):
    """Commit the overlay on top of the upstream tag (or the previous release of
    the line) as branch mcpp/<version>; refuse anything I1 does not allow."""
    v = a.version
    repo = os.path.abspath(a.repo)
    tag = f"openssl-{v}"
    branch = f"mcpp/{v}"
    git(repo, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    have = git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
    base = branch if have else tag
    wt = os.path.abspath(a.worktree)
    if os.path.exists(wt):
        die(f"{wt} exists")
    git(repo, "worktree", "add", "--detach", wt, base)
    try:
        for rel in sorted(tree_files(os.path.join(a.overlay, "files"))):
            shutil.copyfile(os.path.join(a.overlay, "files", rel), mkdir_for(wt, rel))
        # Upstream's own CI would run on every push to the branch; it has no
        # business in a package branch.
        if os.path.isdir(os.path.join(wt, ".github")):
            git(wt, "rm", "-rq", ".github")
        git(wt, "add", "-A")
        # I1 against the upstream tag.
        names = git(wt, "diff", "--cached", "--name-status", "--no-renames", tag).splitlines()
        bad = []
        for line in names:
            st, rel = line.split("\t", 1)
            if st == "A" or (st == "M" and rel == PATCHED) or (st == "D" and rel.startswith(ALLOWED_DELETE_PREFIX)):
                continue
            bad.append(line)
        if bad:
            die("I1: changes to upstream files beyond the allow-list:\n  " + "\n  ".join(bad[:20]))
        print(f"I1 ok: {len(names)} entries against {tag}")
        env = dict(os.environ)
        msg = f"mcpp: native source distribution of openssl-{v}\n\nSee NOTICE-MCPP.md for what this branch adds to the upstream tag."
        r = subprocess.run(["git", "-C", wt, "commit", "-q", "-m", msg], env=env)
        if r.returncode:
            die("commit failed (nothing to commit?)")
        head = git(wt, "rev-parse", "HEAD")
        git(repo, "branch", "-f", branch, head)
        print(f"{branch} -> {head}")
        print(wt)
    finally:
        pass


# ----------------------------------------------------------------------- check
def cmd_check(a):
    """Invariants on a tree that carries the overlay."""
    tree = a.tree
    with open(os.path.join(tree, "mcpp.toml")) as f:
        manifest = f.read()
    ver = re.search(r'^version\s*=\s*"([^"]+)"', manifest, re.M).group(1)
    # I4: version
    vh = open(os.path.join(tree, "include/openssl/opensslv.h"), encoding="utf-8").read()
    m = re.search(r'#\s*define\s+OPENSSL_VERSION_STR\s+"([^"]+)"', vh)
    if not m or m.group(1) != ver:
        die(f"I4: manifest {ver} != opensslv.h {m.group(1) if m else None}")
    # I3: every listed source exists
    srcs = re.findall(r'^\s+"([^"]+\.c)",$', manifest, re.M)
    miss = [s for s in srcs if not os.path.isfile(os.path.join(tree, s))]
    if miss:
        die("I3: sources missing: " + ", ".join(miss[:10]))
    if len(srcs) != len(set(srcs)):
        die("I3: duplicate sources")
    # I9: upstream files unchanged
    if a.pristine:
        with open(os.path.join(a.overlay, "overlay.json")) as f:
            meta = json.load(f)
        changed = []
        for rel in archive_members(tree):
            if rel in meta["new_files"] or rel in meta["modified_files"]:
                continue
            p = os.path.join(a.pristine, rel)
            if not os.path.isfile(p):
                changed.append(rel + " (not upstream, not overlay)")
            elif open(p, "rb").read() != open(os.path.join(tree, rel), "rb").read():
                changed.append(rel)
        if changed:
            die("I9: files differ from the official tarball:\n  " + "\n  ".join(changed[:20]))
    print(f"check ok: version {ver}, {len(srcs)} sources listed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch"); p.add_argument("version"); p.add_argument("dest"); p.set_defaults(fn=cmd_fetch)
    p = sub.add_parser("configure")
    p.add_argument("--pristine", required=True); p.add_argument("--platform", choices=PROFILES, required=True)
    p.add_argument("--work", required=True); p.add_argument("--out", required=True)
    p.add_argument("--perl", default="perl"); p.add_argument("--make", required=True)
    p.set_defaults(fn=cmd_configure)
    p = sub.add_parser("assemble")
    p.add_argument("--pristine", required=True); p.add_argument("--variants", required=True)
    p.add_argument("--out", required=True); p.add_argument("--version", default=None)
    p.set_defaults(fn=cmd_assemble)
    p = sub.add_parser("overlay"); p.add_argument("--overlay", required=True); p.add_argument("--tree", required=True)
    p.set_defaults(fn=cmd_overlay)
    p = sub.add_parser("pack"); p.add_argument("--tree", required=True); p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_pack)
    p = sub.add_parser("branch"); p.add_argument("--version", required=True); p.add_argument("--repo", required=True)
    p.add_argument("--overlay", required=True); p.add_argument("--worktree", required=True)
    p.set_defaults(fn=cmd_branch)
    p = sub.add_parser("check"); p.add_argument("--tree", required=True)
    p.add_argument("--pristine", default=None); p.add_argument("--overlay", default=None)
    p.set_defaults(fn=cmd_check)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
