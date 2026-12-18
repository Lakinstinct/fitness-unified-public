#!/usr/bin/env python3
"""The permission disclosure, built from the manifest instead of written by hand.

One source of truth: the Android permission set that actually ships. Everything a person
reads about permissions is generated from it:

  mobile/permissions/merged-manifest.json          the merged set, with who declared each one
  mobile/permissions/catalog.json                  the plain-English reason for each one (by hand)
  docs/PERMISSIONS.md                              the repository copy
  web/src/permissions.generated.json               read by the in-app screen and the web page
  backend/app/modules/permissions/permissions.json served at GET /api/v1/permissions
  docs/API-CONTRACT.md                             the API docs section, between markers

Three ways to get the merged set, best first:

  --merged-manifest PATH   the file Gradle writes, `app/build/intermediates/merged_manifest/<variant>/AndroidManifest.xml`.
                           Authoritative: it already contains every AAR's contributions. This is what CI uses.
  --gradle-cache DIR       read every AAR the build resolved out of the Gradle cache and merge their
                           manifests with the project's. No network, but only complete after a build.
  --resolve-maven          download the app's Maven dependencies from Google Maven and Maven Central and
                           merge their manifests too. Approximate: Gradle resolves the runtime classpath,
                           this resolves the declared graph, and test-only artifacts are skipped.

Without any of them the merge covers the project manifest plus the Capacitor plugin packages only, and
says so in `source.missing`. A permission that arrives from an AAR and is missing from the merge would
make the disclosure wrong, which is why CI runs `check` against the real merged manifest.

  python3 mobile/permissions/disclosure.py merge [options]
  python3 mobile/permissions/disclosure.py generate
  python3 mobile/permissions/disclosure.py check --merged-manifest <path>

`check` exits non-zero when the built manifest and the committed disclosure disagree, when a permission
has no catalog entry, or when a catalog entry names a permission the app no longer declares. Wired into
.github/workflows/android.yml after the APK build, so a new permission cannot ship silently.
"""

from __future__ import annotations

import argparse
import glob
import io
import json
import os
import re
import sys
import tarfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ANDROID = "{http://schemas.android.com/apk/res/android}"
TOOLS = "{http://schemas.android.com/tools}"

REPO = Path(__file__).resolve().parents[2]
PERM_DIR = REPO / "mobile" / "permissions"
MERGED = PERM_DIR / "merged-manifest.json"
CATALOG = PERM_DIR / "catalog.json"
PROJECT_MANIFEST = REPO / "mobile" / "android" / "app" / "src" / "main" / "AndroidManifest.xml"
APP_GRADLE = REPO / "mobile" / "android" / "app" / "build.gradle"
LOCKFILE = REPO / "mobile" / "package-lock.json"

# Generated artifacts. Paths are repo-relative; `generate` writes them and `check` compares them.
OUT_DOCS = "docs/PERMISSIONS.md"
OUT_WEB = "web/src/permissions.generated.json"
OUT_API = "backend/app/modules/permissions/permissions.json"
OUT_CONTRACT = "docs/API-CONTRACT.md"
CONTRACT_BEGIN = "<!-- BEGIN GENERATED: permissions (mobile/permissions/disclosure.py) -->"
CONTRACT_END = "<!-- END GENERATED: permissions -->"

MAVEN_REPOS = (
    "https://dl.google.com/dl/android/maven2",
    "https://repo1.maven.org/maven2",
)
# Test-only artifacts never reach a shipped APK, so their manifests must not reach the disclosure.
TEST_GROUPS = ("androidx.test", "com.android.support.test", "junit", "org.hamcrest",
               "org.jetbrains.kotlin", "org.robolectric")


# --------------------------------------------------------------------------- manifest reading

def read_manifest_permissions(source, label, kind):
    """Every <uses-permission> in one AndroidManifest.xml, with the attributes that matter.

    `tools:node="remove"` is the merger's way of deleting a permission another library declared;
    a removal is recorded rather than dropped so the merge can honour it.
    """
    if isinstance(source, bytes):
        raw = source
    else:
        raw = Path(source).read_bytes()
    root = ET.fromstring(raw)
    out = []
    for el in root.iter("uses-permission"):
        name = el.get(ANDROID + "name")
        if not name:
            continue
        out.append({
            "name": name,
            "max_sdk": int(el.get(ANDROID + "maxSdkVersion")) if el.get(ANDROID + "maxSdkVersion") else None,
            "remove": (el.get(TOOLS + "node") or "") == "remove",
            "declared_by": [{"kind": kind, "id": label}],
        })
    return out


def rel(path):
    """Repo-relative where it can be, so a committed snapshot is the same on every machine."""
    try:
        return str(Path(path).resolve().relative_to(REPO))
    except (ValueError, OSError):
        return str(path)


def application_id():
    txt = APP_GRADLE.read_text()
    m = re.search(r'applicationId\s+"([^"]+)"', txt) or re.search(r"applicationId\s+'([^']+)'", txt)
    return m.group(1) if m else ""


# --------------------------------------------------------------------------- the merge

def merge_permissions(entries, app_id):
    """Android's manifest merger, reduced to permissions.

    The union of every input, `${applicationId}` resolved, `tools:node="remove"` honoured, and one
    entry per name carrying every source that declared it. A name declared with different
    maxSdkVersion values keeps the widest, which is what the merged manifest ends up with.
    """
    merged = {}
    removals = set()
    for e in entries:
        name = e["name"].replace("${applicationId}", app_id)
        if e["remove"]:
            removals.add(name)
            continue
        cur = merged.setdefault(name, {"name": name, "declared_by": [], "max_sdk": None})
        for src in e["declared_by"]:
            if src not in cur["declared_by"]:
                cur["declared_by"].append(src)
        if e["max_sdk"] is not None:
            cur["max_sdk"] = e["max_sdk"] if cur["max_sdk"] is None else max(cur["max_sdk"], e["max_sdk"])
    for name in removals:
        merged.pop(name, None)
    return [merged[k] for k in sorted(merged)]


def capacitor_plugin_manifests(npm_dir, fetch):
    """The Android manifests of the Capacitor packages the lockfile resolves."""
    entries = []
    inputs = []
    if not LOCKFILE.exists():
        return entries, inputs
    packages = json.loads(LOCKFILE.read_text()).get("packages", {})
    for key, meta in sorted(packages.items()):
        if not key.startswith("node_modules/") or "capacitor" not in key:
            continue
        name = key[len("node_modules/"):]
        version = meta.get("version", "?")
        if npm_dir:
            found = sorted(glob.glob(str(Path(npm_dir) / name / "android" / "**" / "AndroidManifest.xml"), recursive=True))
            for path in found:
                entries += read_manifest_permissions(path, f"{name}@{version}", "capacitor-plugin")
                inputs.append({"kind": "capacitor-plugin", "id": f"{name}@{version}", "path": rel(path)})
            continue
        if fetch:
            raw = _npm_android_manifests(name, version)
            for arc, data in raw:
                entries += read_manifest_permissions(data, f"{name}@{version}", "capacitor-plugin")
                inputs.append({"kind": "capacitor-plugin", "id": f"{name}@{version}", "path": f"{name}@{version}:{arc}"})
    return entries, inputs


def _npm_android_manifests(name, version):
    url = f"https://registry.npmjs.org/{name}/{version}"
    with urllib.request.urlopen(url, timeout=60) as r:
        meta = json.load(r)
    with urllib.request.urlopen(meta["dist"]["tarball"], timeout=120) as r:
        blob = r.read()
    out = []
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
        for member in tf.getmembers():
            if member.name.endswith("AndroidManifest.xml") and re.search(r"/android/([^/]+/)?src/main/AndroidManifest\.xml$", member.name):
                out.append((member.name, tf.extractfile(member).read()))
    return out


def aar_manifests_from_cache(cache_dir):
    """Every AAR the Gradle cache holds, which after a build is the whole resolved graph."""
    entries, inputs = [], []
    for path in sorted(glob.glob(str(Path(cache_dir) / "**" / "*.aar"), recursive=True)):
        try:
            with zipfile.ZipFile(path) as z:
                if "AndroidManifest.xml" not in z.namelist():
                    continue
                data = z.read("AndroidManifest.xml")
        except (zipfile.BadZipFile, OSError):
            continue
        label = Path(path).name[:-4]
        entries += read_manifest_permissions(data, label, "maven-aar")
        inputs.append({"kind": "maven-aar", "id": label, "path": label})
    return entries, inputs


# --- the optional Maven resolution, for a machine that has never built the app

def _fetch(url, cache):
    key = re.sub(r"[^A-Za-z0-9._-]", "_", url)
    fp = cache / key
    if fp.exists():
        data = fp.read_bytes()
        return data or None
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            fp.write_bytes(b"")
            return None
        raise
    fp.write_bytes(data)
    return data


def _pom(g, a, v, cache):
    for repo in MAVEN_REPOS:
        data = _fetch(f"{repo}/{g.replace('.', '/')}/{a}/{v}/{a}-{v}.pom", cache)
        if data:
            return data.decode("utf-8", "replace")
    return None


def _gradle_deps(path):
    """`implementation`/`api` coordinates from one build.gradle, with its own version defaults."""
    txt = Path(path).read_text()
    vars_ = {}
    for m in re.finditer(r"hasProperty\('(\w+)'\)\s*\?\s*rootProject\.ext\.\w+\s*:\s*'([^']+)'", txt):
        vars_[m.group(1)] = m.group(2)
    for m in re.finditer(r"^\s*(\w+)\s*=\s*'([^']+)'", txt, re.M):
        vars_.setdefault(m.group(1), m.group(2))
    out = []
    for m in re.finditer(r"^\s*(implementation|api)\s+[\"']([^\"']+)[\"']", txt, re.M):
        coord = m.group(2)
        if coord.startswith(("project(", "fileTree")) or coord.count(":") < 1:
            continue
        parts = coord.split(":")
        g, a = parts[0], parts[1]
        v = parts[2] if len(parts) > 2 else None
        if v:
            v = re.sub(r"\$\{?(\w+)\}?", lambda mm: vars_.get(mm.group(1), mm.group(0)), v)
        if v and "$" not in g + a + v:
            out.append((g, a, v))
    return out


def maven_entries(cache_dir):
    """Download the declared dependency graph and merge the permissions its AARs declare."""
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    roots = _gradle_deps(APP_GRADLE)
    for path in sorted(glob.glob(str(REPO / "mobile" / "node_modules" / "**" / "android" / "build.gradle"), recursive=True)):
        roots += _gradle_deps(path)
    resolved, seen, queue = {}, set(), [(g, a, v) for g, a, v in roots]
    while queue:
        g, a, v = queue.pop(0)
        if (g, a) in seen:
            continue
        seen.add((g, a))
        resolved[(g, a)] = v
        xml = _pom(g, a, v, cache)
        if not xml:
            continue
        for m in re.finditer(r"<dependency>(.*?)</dependency>", xml, re.S):
            body = m.group(1)

            def field(tag):
                mm = re.search(rf"<{tag}>(.*?)</{tag}>", body, re.S)
                return mm.group(1).strip() if mm else None

            scope = field("scope") or "compile"
            if scope in ("test", "provided", "system") or field("optional") == "true":
                continue
            dg, da, dv = field("groupId"), field("artifactId"), field("version")
            if not (dg and da and dv) or "$" in dv:
                continue
            if dv.startswith("["):
                dv = dv.strip("[)").split(",")[0]
            if any(dg == t or dg.startswith(t + ".") for t in TEST_GROUPS) or "testing" in da:
                continue
            queue.append((dg, da, dv))
    entries, inputs = [], []
    for (g, a), v in sorted(resolved.items()):
        for repo in MAVEN_REPOS:
            data = _fetch(f"{repo}/{g.replace('.', '/')}/{a}/{v}/{a}-{v}.aar", cache)
            if not data:
                continue
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    if "AndroidManifest.xml" not in z.namelist():
                        break
                    entries += read_manifest_permissions(z.read("AndroidManifest.xml"), f"{g}:{a}:{v}", "maven-aar")
                    inputs.append({"kind": "maven-aar", "id": f"{g}:{a}:{v}", "path": f"{repo.split('//')[1].split('/')[0]}"})
            except zipfile.BadZipFile:
                pass
            break
    return entries, inputs


# --------------------------------------------------------------------------- merge command

def build_merged(args):
    app_id = application_id()
    missing = []
    inputs = []
    aar_entries, aar_inputs = [], []
    plugin_entries, plugin_inputs = [], []

    if args.merged_manifest:
        entries = read_manifest_permissions(args.merged_manifest, "gradle merged manifest", "gradle-merged-manifest")
        inputs.append({"kind": "gradle-merged-manifest", "id": "Gradle output", "path": rel(args.merged_manifest)})
        mode = "gradle-merged-manifest"
        complete = True
    else:
        mode = "reproduced"
        entries = read_manifest_permissions(PROJECT_MANIFEST, str(PROJECT_MANIFEST.relative_to(REPO)), "project")
        inputs.append({"kind": "project", "id": str(PROJECT_MANIFEST.relative_to(REPO)), "path": str(PROJECT_MANIFEST.relative_to(REPO))})
        npm_dir = Path(args.npm_dir) if args.npm_dir else (REPO / "mobile" / "node_modules")
        if not npm_dir.exists():
            npm_dir = None
        plugin_entries, plugin_inputs = capacitor_plugin_manifests(npm_dir, args.fetch_npm)
        entries += plugin_entries
        inputs += plugin_inputs
        if npm_dir is None and not args.fetch_npm:
            missing.append("Capacitor plugin packages (no mobile/node_modules; pass --fetch-npm)")
        cache = Path(args.gradle_cache) if args.gradle_cache else Path.home() / ".gradle" / "caches" / "modules-2" / "files-2.1"
        if args.resolve_maven:
            aar_entries, aar_inputs = maven_entries(Path(args.maven_cache or "/tmp/fu-maven-cache"))
            if not aar_entries:
                missing.append("Maven AAR manifests (--resolve-maven found nothing)")
        elif cache.exists():
            aar_entries, aar_inputs = aar_manifests_from_cache(cache)
            if not aar_entries:
                missing.append("Maven AAR manifests (Gradle cache has no AARs yet)")
        else:
            missing.append("Maven AAR manifests (no Gradle cache and no --resolve-maven; a permission an AAR "
                           "adds would be missing here, so the APK build in CI is the check that matters)")
        entries += aar_entries
        inputs += aar_inputs
        # A run that never looked at the AAR layer cannot prove a permission absent. Without this, merging in
        # a bare checkout silently dropped the one permission androidx.core contributes, and the check then
        # failed on a catalogue entry the app really does declare. So anything the previous snapshot says an
        # AAR declared is carried forward, marked as such, and the authoritative run in CI removes it the
        # moment Gradle's merged manifest stops listing it.
        complete = bool(plugin_inputs) and bool(aar_entries)

    perms = merge_permissions(entries, app_id)
    carried = []
    if not complete and MERGED.exists():
        previous = json.loads(MERGED.read_text())
        have = {p["name"] for p in perms}
        for p in previous.get("permissions", []):
            if p["name"] in have:
                continue
            if any(src.get("kind") == "maven-aar" for src in p.get("declared_by", [])):
                perms.append({**p, "carried": True})
                carried.append(p["name"])
        perms.sort(key=lambda p: p["name"])

    return {
        "schema": 1,
        "generated_by": "mobile/permissions/disclosure.py merge",
        "source": {
            "mode": mode,
            "complete": complete,
            "application_id": app_id,
            "project_manifest": str(PROJECT_MANIFEST.relative_to(REPO)),
            "inputs": inputs,
            "missing": missing,
            "carried": carried,
        },
        "count": len(perms),
        "permissions": perms,
    }


def cmd_merge(args):
    data = build_merged(args)
    out = Path(args.out) if args.out else MERGED
    out.write_text(json.dumps(data, indent=1, sort_keys=False) + "\n")
    print(f"{out.relative_to(REPO) if out.is_relative_to(REPO) else out}: {data['count']} permissions "
          f"({data['source']['mode']})")
    for m in data["source"]["missing"]:
        print(f"  missing: {m}")
    for name in data["source"].get("carried", []):
        print(f"  carried forward from the last snapshot: {name}")
    if not data["source"].get("complete") and not data["source"].get("carried"):
        print("  this run could not see the AAR layer, so a permission a dependency declares may be missing here")
    return 0


# --------------------------------------------------------------------------- payload

GROUP_ORDER = [
    ("location", "Location"),
    ("activity", "Activity and sensors"),
    ("health", "Health Connect"),
    ("camera", "Camera"),
    ("audio", "Microphone and sound"),
    ("bluetooth", "Bluetooth"),
    ("notifications", "Notifications and alarms"),
    ("background", "Running in the background"),
    ("network", "Network"),
    ("nfc", "NFC"),
    ("install", "Installing updates"),
    ("security", "Device security"),
    ("internal", "Defined by the app itself"),
]


def build_payload(merged, catalog):
    perms = []
    for p in merged["permissions"]:
        entry = catalog["permissions"].get(p["name"])
        if not entry:
            raise SystemExit(
                f"no catalog entry for {p['name']}. Every permission in the merged manifest needs a plain-English "
                f"reason in mobile/permissions/catalog.json before the disclosure can be generated.")
        perms.append({
            "id": p["name"],
            "short": entry["short"],
            "group": entry["group"],
            "feature": entry["feature"],
            "why": entry["why"],
            "need": entry["need"],
            "if_refused": entry["if_refused"],
            "prompts": entry.get("prompts", True),
            "audience": entry.get("audience", "you"),
            "android_note": entry.get("android_note"),
            "declared_by": [s["id"] for s in p["declared_by"]],
            "max_sdk": p["max_sdk"],
        })
    groups = []
    for gid, title in GROUP_ORDER:
        items = [p for p in perms if p["group"] == gid]
        if items:
            groups.append({"id": gid, "title": title, "items": items})
    known = {g["id"] for g in groups}
    stray = sorted({p["group"] for p in perms} - known)
    if stray:
        raise SystemExit(f"catalog.json uses group ids that are not in GROUP_ORDER: {', '.join(stray)}")
    asked = [p for p in perms if p["audience"] == "you"]

    # The first-start screens: one per ask, in order. Each names the permissions it covers, so a
    # permission that loses its screen shows up here rather than going quiet.
    declared = {p["id"] for p in perms}
    first_start = []
    for step in catalog.get("first_start", []):
        unknown = [pid for pid in step.get("permissions", []) if pid not in declared]
        if unknown:
            raise SystemExit(f"first-start step {step['id']} covers permissions this build does not declare: "
                             f"{', '.join(unknown)}")
        if step.get("copy") != "component" and not (step.get("title") and step.get("body")):
            raise SystemExit(f"first-start step {step['id']} has no words: give it title, body and lines in catalog.json")
        first_start.append({k: step[k] for k in ("id", "permissions", "label", "icon", "title", "body", "lines", "foot", "copy")
                            if k in step})

    return {
        "schema": 1,
        "generated_by": "mobile/permissions/disclosure.py generate",
        "application_id": merged["source"]["application_id"],
        "source": {
            "mode": merged["source"]["mode"],
            "missing": merged["source"]["missing"],
            "inputs": [i["id"] for i in merged["source"]["inputs"]],
        },
        "counts": {
            "total": len(perms),
            "asked": len(asked),
            "internal": len(perms) - len(asked),
            "required": len([p for p in asked if p["need"] == "required"]),
            "optional": len([p for p in asked if p["need"] != "required"]),
        },
        "intro": catalog["intro"],
        "first_start": first_start,
        "groups": groups,
        "permissions": perms,
    }


# --------------------------------------------------------------------------- generated surfaces

def _md_cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_docs(payload, merged):
    c = payload["counts"]
    lines = [
        "# What this app asks your phone for",
        "",
        "<!-- Generated by mobile/permissions/disclosure.py from the built manifest. Do not edit by hand:",
        "     a new permission shows up here the next time the disclosure is generated, and the build",
        "     fails until it has a plain-English reason in mobile/permissions/catalog.json. -->",
        "",
        f"The Android app declares **{c['total']} permissions**: {c['asked']} that Android can ask you about, "
        f"and {c['internal']} that the app defines for itself and you are never shown.",
        f"Of the {c['asked']} you can be asked about, {c['required']} are needed for the app to work at all "
        f"and {c['optional']} can be refused, with the app carrying on without that feature.",
        "",
        payload["intro"],
        "",
    ]
    if payload.get("first_start"):
        lines += ["## How the app asks", "",
                  "On the phone, each ask gets its own screen the first time the app starts, with one "
                  "Continue that leads to Android's own dialog. Nothing is listed up front. A screen is "
                  "skipped when the answer is already given, and each is shown once.", "",
                  "| Screen | Permissions it covers |", "| --- | --- |"]
        for step in payload["first_start"]:
            title = step.get("title") or step.get("label") or step["id"]
            covers = ", ".join(f"`{pid.split('.')[-1]}`" for pid in step["permissions"]) or "Apple Health (iOS only)"
            lines.append(f"| {_md_cell(title)} | {covers} |")
        lines.append("")
        component = [s["id"] for s in payload["first_start"] if s.get("copy") == "component"]
        if component:
            lines += [f"The words for {', '.join(component)} live in `web/src/views/PermissionSteps.jsx`, "
                      "because they are translated there; the rest come from this file, so they cannot drift "
                      "from the permission they describe.", ""]
    for g in payload["groups"]:
        lines += [f"## {g['title']}", "", "| Permission | What it is for | Needed? | If you say no |",
                  "| --- | --- | --- | --- |"]
        for p in g["items"]:
            need = "Required" if p["need"] == "required" else "Optional"
            if p["audience"] != "you":
                need = "Never asked"
            lines.append(f"| **{_md_cell(p['short'])}**<br>`{p['id']}` | {_md_cell(p['why'])} | {need} | {_md_cell(p['if_refused'])} |")
        lines.append("")
    by_kind = {}
    for entry in merged["source"]["inputs"]:
        by_kind.setdefault(entry["kind"], []).append(entry["id"])
    lines += ["## Where this list comes from", "",
              f"Application id: `{payload['application_id']}`. "
              + ("Read from the manifest Gradle merged, so it is the list that ships." if merged["source"]["mode"] == "gradle-merged-manifest"
                 else "Merged from the project manifest, the Capacitor packages and the Maven dependencies; "
                      "the APK build re-checks it against the manifest Gradle itself merges."), ""]
    if merged["source"]["missing"]:
        lines += ["Not covered by this run:", ""] + [f"- {m}" for m in merged["source"]["missing"]] + [""]
    labels = {"project": "project manifest", "capacitor-plugin": "Capacitor packages with a manifest",
              "maven-aar": "Maven dependencies with a manifest", "gradle-merged-manifest": "Gradle merged manifest"}
    lines += ["Inputs:", ""]
    for kind, ids in by_kind.items():
        if kind == "project":
            lines.append(f"- project manifest: `{ids[0]}`")
        else:
            lines.append(f"- {labels.get(kind, kind)}: {len(ids)}")
    lines.append("")
    lines += ["The full list, with the source that declared each permission, is in "
              "`mobile/permissions/merged-manifest.json`.", ""]
    extra = [p for p in payload["permissions"] if p["max_sdk"]]
    if extra:
        lines += ["Android version limits:", ""] + [
            f"- `{p['id']}` is only declared up to Android API {p['max_sdk']}, so newer phones never see it."
            for p in extra] + [""]
    lines += ["## How to keep it true", "",
              "```sh",
              "# after a build, against the manifest Gradle actually merged",
              "python3 mobile/permissions/disclosure.py check \\",
              "  --merged-manifest mobile/android/app/build/intermediates/merged_manifest/debug/AndroidManifest.xml",
              "```",
              "",
              "The check fails when a permission in the built manifest has no entry in "
              "`mobile/permissions/catalog.json`, when a catalog entry names a permission the app no longer "
              "declares, or when any generated file here differs from what the manifest produces. "
              "`.github/workflows/android.yml` runs it on every APK build.", ""]
    return "\n".join(lines)


def render_contract(payload):
    c = payload["counts"]
    lines = [CONTRACT_BEGIN, "", "## Permissions", "",
             "`GET /api/v1/permissions` returns the app's permission disclosure, generated from the built "
             "Android manifest. No authentication: it describes the app, not the account.", "",
             f"{c['total']} permissions, {c['asked']} of them ones Android can ask a person about. "
             "Each entry carries `why` (plain English), `need` (`required` or `optional`), `if_refused`, "
             "`feature`, `group`, `prompts` (whether Android ever shows a dialog) and `audience` "
             "(`you`, or `internal` for a permission the app defines for itself).", "",
             "```",
             "GET /api/v1/permissions",
             "-> 200 {",
             '     "counts": {"total": %d, "asked": %d, "required": %d, "optional": %d},' % (
                 c["total"], c["asked"], c["required"], c["optional"]),
             '     "groups": [{"id": "location", "title": "Location", "items": [',
             '        {"id": "android.permission.ACCESS_FINE_LOCATION", "short": "Precise location",',
             '         "why": "…", "need": "optional", "if_refused": "…", "feature": "…",',
             '         "prompts": true, "audience": "you", "declared_by": ["project"]}]}],',
             '     "first_start": [{"id": "location", "permissions": ["…"], "title": "…"}],',
             '     "permissions": [ … every permission, flat … ]',
             "   }",
             "```", "",
             "`first_start` is the order the phone asks in: one screen per ask on first start, each with "
             "the permissions it covers. The app renders those screens from this file, so a new ask cannot "
             "ship without a reason written for it.", "", CONTRACT_END]
    return "\n".join(lines)


def write_contract(existing):
    if CONTRACT_BEGIN in existing:
        head, rest = existing.split(CONTRACT_BEGIN, 1)
        tail = rest.split(CONTRACT_END, 1)[1] if CONTRACT_END in rest else ""
        return head + "@@SECTION@@" + tail
    return existing.rstrip("\n") + "\n\n@@SECTION@@\n"


def build_outputs(payload, merged):
    docs = render_docs(payload, merged)
    body = json.dumps(payload, indent=1) + "\n"
    contract_path = REPO / OUT_CONTRACT
    existing = contract_path.read_text() if contract_path.exists() else ""
    contract = write_contract(existing).replace("@@SECTION@@", render_contract(payload))
    return {OUT_DOCS: docs, OUT_WEB: body, OUT_API: body, OUT_CONTRACT: contract}


def cmd_generate(args):
    merged = json.loads(Path(args.merged or MERGED).read_text())
    catalog = json.loads(CATALOG.read_text())
    payload = build_payload(merged, catalog)
    outputs = build_outputs(payload, merged)
    for rel, content in outputs.items():
        path = REPO / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        print(f"wrote {rel}")
    c = payload["counts"]
    print(f"{c['total']} permissions: {c['asked']} asked, {c['internal']} internal, "
          f"{c['required']} required, {c['optional']} optional")
    return 0


def reconcile(merged, catalog, reference):
    """The two directions that keep the list and its reasons in step."""
    problems = []
    declared = {p["name"] for p in merged["permissions"]}
    catalogued = set(catalog["permissions"])
    for name in sorted(declared - catalogued):
        problems.append(f"{name} is in {reference} with no catalog entry: add one to mobile/permissions/catalog.json")
    for name in sorted(catalogued - declared):
        problems.append(f"{name} has a catalog entry but {reference} does not declare it: remove the entry, "
                        f"or the disclosure would claim a permission the app does not have")
    return problems


def stale_files(payload, merged):
    problems = []
    for rel, content in build_outputs(payload, merged).items():
        path = REPO / rel
        current = path.read_text() if path.exists() else ""
        if current != content:
            problems.append(f"{rel} is out of date: run `python3 mobile/permissions/disclosure.py generate` "
                            f"(and commit the result)")
    return problems


def cmd_check(args):
    catalog = json.loads(CATALOG.read_text())
    notes = []

    if args.merged_manifest:
        # Authoritative: Gradle's own merged manifest, which is the list that ships.
        merged = build_merged(args)
        reference = "the built manifest"
        problems = reconcile(merged, catalog, reference)
    else:
        # No build here. The committed snapshot is what the surfaces were generated from, so it is what
        # they are checked against; the app side is re-verified only when this run can see the whole
        # dependency graph.
        if not MERGED.exists():
            print("no mobile/permissions/merged-manifest.json: run `disclosure.py merge` first", file=sys.stderr)
            return 1
        merged = json.loads(MERGED.read_text())
        reference = "the committed merged-manifest.json"
        problems = reconcile(merged, catalog, reference)
        if args.resolve_maven or args.gradle_cache:
            fresh = build_merged(args)
            if fresh["source"]["complete"]:
                have = {p["name"] for p in merged["permissions"]}
                now = {p["name"] for p in fresh["permissions"]}
                for name in sorted(have - now):
                    problems.append(f"{name} is in the committed snapshot but this merge of the app does not "
                                    f"declare it: run `disclosure.py merge` and commit the result")
                for name in sorted(now - have):
                    problems.append(f"{name} is declared by the app but missing from the committed snapshot: "
                                    f"run `disclosure.py merge` and commit the result")
            else:
                notes.append("the app side was not re-verified: this run has no complete AAR layer, so a "
                             "permission that only a dependency declares cannot be seen here. The APK build "
                             "in CI checks it against Gradle's merged manifest.")
        else:
            notes.append("the app side was not re-verified: pass --merged-manifest (a build) or --resolve-maven "
                         "to compare this snapshot against the app itself")

    try:
        payload = build_payload(merged, catalog)
    except SystemExit as e:  # a permission with no reason: a problem to report, not a crash
        msg = str(e)
        # The same gap is already reported above as "X is in the built manifest with no catalog entry".
        if not any(msg.split(".")[0] in p for p in problems):
            problems.append(msg)
        payload = None
    if payload:
        problems += stale_files(payload, merged)

    if problems:
        print("the permission disclosure does not match " + reference + ":", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        for n in notes:
            print(f"note: {n}", file=sys.stderr)
        return 1
    c = payload["counts"]
    print(f"permission disclosure matches {reference}: {c['total']} permissions "
          f"({c['asked']} asked, {c['internal']} internal) via {merged['source']['mode']}")
    for n in notes:
        print(f"note: {n}", file=sys.stderr)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the app's permission disclosure from the built manifest.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--merged-manifest", help="AndroidManifest.xml Gradle merged (authoritative)")
        p.add_argument("--gradle-cache", help="Gradle cache holding the resolved AARs")
        p.add_argument("--npm-dir", help="node_modules holding the Capacitor packages")
        p.add_argument("--fetch-npm", action="store_true", help="download the Capacitor packages from the npm registry")
        p.add_argument("--resolve-maven", action="store_true", help="download the Maven dependencies and read their AARs")
        p.add_argument("--maven-cache", help="where --resolve-maven keeps what it downloads")

    p = sub.add_parser("merge", help="write mobile/permissions/merged-manifest.json")
    common(p)
    p.add_argument("--out")
    p.set_defaults(func=cmd_merge)

    p = sub.add_parser("generate", help="write the four surfaces from the merged manifest")
    p.add_argument("--merged")
    p.set_defaults(func=cmd_generate)

    p = sub.add_parser("check", help="fail if the built manifest and the disclosure disagree")
    common(p)
    p.set_defaults(func=cmd_check)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
