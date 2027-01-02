#!/usr/bin/env python3
"""Regenerate setup.html from the canonical SSOT files, verified byte-exact.

What this is: the mirror step for the shareable Get What You Want setup page.
Why it exists: setup.html embeds copies of SKILL.md, the canonical registry
(ssot/registry.json), ssot/config.example.json, the ssot/ code, flow/registry.py, and flow_runner.py so one
saved file carries the whole empty system offline.
Embedded copies go stale the moment an SSOT file changes, and a stale
share teaches the wrong flow. This script regenerates the page from the
SSOT files, embeds a hash manifest (bundle version + SHA-256 per file),
then extracts the embedded copies back out of the generated HTML and
verifies each one is byte-exact against its SSOT file before reporting ok.
How to use:
  mirror_setup.py [--bundle-dir DIR] [--out PATH] [--config PATH]
                  [--check-only]
  --bundle-dir folder holding the SSOT files
               (default: the parent of this script's folder)
  --out        setup.html to write (default: <bundle-dir>/setup.html)
  --config     config.json/ssot/config.example.json for display values
               (default: config.json if present, else ssot/config.example.json)
  --check-only verify the existing --out file against the SSOT files and
               its manifest; write nothing
Next step: run after any change to SKILL.md, ssot/, flow/registry.py, or flow_runner.py, and before sharing
setup.html anywhere.
Attribution: adapted from Dan Koe, "How to fix your entire life in 1 day",
via Ariana Pineda; carried in the generated page and in SKILL.md.
Needs: Python 3 and requirements.txt; no external assets in the output.
"""
import argparse
import hashlib
import html
import json
import re
import sys
from pathlib import Path

BUNDLE_DIR_DEFAULT = Path(__file__).resolve().parent.parent
for _folder in (BUNDLE_DIR_DEFAULT / "flow", BUNDLE_DIR_DEFAULT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import registry as registry_mod  # noqa: E402
from ssot import loader  # noqa: E402

SETUP_EMBED_FILES = [
    "SKILL.md",
    *loader.SSOT_FILES,
    "ssot/__init__.py",
    "ssot/models.py",
    "ssot/loader.py",
    "ssot/export_schema.py",
    "requirements.txt",
    "flow/registry.py",
    "flow/checkin_proof.py",
    "flow/clock.py",
    "flow/crisis.py",
    "flow/due.py",
    "flow/pause.py",
    "flow/private_files.py",
    "flow_runner.py",
    "flow/dialogue_state.py",
    "flow/reply_obligations.py",
    "flow/store.py",
    "flow/voice_adapter.py",
    "flow/playback_confirmation.py",
    "flow/watchdog.py",
    "flow/repair_amend.py",
    "flow/meta_router.py",
]
BUNDLE_VERSION = loader.load_config(
    loader.ssot_paths()[loader.CONFIG_FILE]).bundle_version
PRE_RE = re.compile(
    r'<pre data-file="(?P<name>[^"]+)" data-sha256="(?P<sha>[0-9a-f]{64})">'
    r'(?P<body>.*?)</pre>', re.S)
MANIFEST_RE = re.compile(
    r'<script type="application/json" id="bundle-manifest">(?P<body>.*?)</script>',
    re.S)
ROOT_TOKENS_RE = re.compile(r":root\s*\{(?P<body>[^}]*)\}", re.S)
TOKEN_DECL_RE = re.compile(r"(--[\w-]+)\s*:\s*([^;]+);")


def refuse(msg):
    sys.exit(f"REFUSED: {msg}")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def load_ssot(bundle_dir):
    files = {}
    for name in SETUP_EMBED_FILES:
        path = bundle_dir / name
        try:
            files[name] = (loader.read_ssot_bytes(name, bundle_dir)
                           if name in loader.SSOT_FILES else path.read_bytes())
        except (OSError, loader.SsotError) as e:
            refuse(f"cannot read SSOT file {path} (error: {e}). Why: setup.html "
                   f"must embed the real SSOT files, never a reconstruction. "
                   f"Fix: restore {name} in {bundle_dir} and re-run.")
    return files


def load_config(bundle_dir, config_arg):
    try:
        # The page describes this folder, so a session's own config override
        # must not change it.
        path = loader.config_path(config_arg, bundle_dir, use_env=False)
        config, path = registry_mod.load_config(bundle_dir, path)
    except registry_mod.RegistryError as e:
        refuse(str(e))
    return config, str(path)


def load_tokens(bundle_dir):
    """Read the Coach Hype colour and type variables from visual/tokens.css."""
    path = Path(bundle_dir) / "visual" / "tokens.css"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        refuse(f"cannot read tokens file {path} (error: {e}). Why: the setup "
               f"page wears the same colours and type as the other pages. "
               f"Fix: restore visual/tokens.css in {bundle_dir} and re-run.")
    match = ROOT_TOKENS_RE.search(text)
    if not match:
        refuse(f"tokens file {path} has no :root variables. Why: the setup "
               f"page reads its colours and type from there. "
               f"Fix: restore the :root block in {path} and re-run.")
    pairs = TOKEN_DECL_RE.findall(match.group("body"))
    if not pairs:
        refuse(f"tokens file {path} has no CSS variables. Why: the setup "
               f"page reads its colours and type from there. "
               f"Fix: restore the variables in {path} and re-run.")
    return "".join(f"{name}:{value.strip()};" for name, value in pairs)


def manifest_for(files, questions, launch):
    return {
        "bundle": "get-what-you-want-flow",
        "bundle_version": BUNDLE_VERSION,
        "questions_version": questions.get("version"),
        "logging_model": "one-leg: answers file sole source of truth; "
                         "Space mirror optional/may lag; no Dropbox patch",
        "attribution": f"Adapted from Dan Koe, '{launch.get('article_title', '')}', "
                       "via Ariana Pineda's Instagram breakdown. "
                       "Wording is an adaptation, not Dan Koe verbatim.",
        "files": {name: {"sha256": sha256_bytes(data), "bytes": len(data)}
                  for name, data in files.items()},
    }


def render(bundle_dir, files, config):
    try:
        questions = registry_mod.load_registry(bundle_dir)
    except registry_mod.RegistryError as e:
        refuse(str(e))
    try:
        tz = registry_mod.timezone_name(config)
        schedule = registry_mod.schedule_config(config, questions)
    except registry_mod.RegistryError as e:
        refuse(str(e))
    launch = config.get("launch", {})
    manifest = manifest_for(files, questions, launch)
    tokens_css = load_tokens(bundle_dir)
    person = config.get("person", {})
    name = person.get("name", "you")
    host = person.get("host")
    slug = config.get("space", {}).get("slug")
    counts = registry_mod.derive_counts(questions)

    def esc(value):
        return html.escape(str(value), quote=True)

    phase_html = []
    total = 0
    for phase in registry_mod.phases_with_schedule(questions, schedule):
        items = []
        for q in phase.get("questions", []):
            total += 1
            sched = f" · {esc(q['scheduled'])}" if q.get("scheduled") else ""
            slots = ""
            if q.get("slots"):
                slot_text = "; ".join(
                    f"{s['name']} ({s['label']}, min {s['min']}, max {s['max']})"
                    for s in q["slots"])
                slots = f"<br><span class='sched'>slots: {esc(slot_text)}</span>"
            items.append(f"<li><strong>{esc(q['id'])} · {esc(q['key'])}</strong>"
                         f"{sched}<br>{esc(q['question'])}{slots}</li>")
        phase_html.append(
            f"<h2>{esc(phase.get('label', phase.get('phase', '')))}</h2>"
            f"<p class='sched'>{esc(phase.get('scheduled', ''))}</p>"
            f"<ol>{''.join(items)}</ol>")

    manifest_rows = "".join(
        f"<tr><td><code>{esc(n)}</code></td><td>{info['bytes']}</td>"
        f"<td><code>{info['sha256']}</code></td></tr>"
        for n, info in manifest["files"].items())
    embedded = []
    for fname in SETUP_EMBED_FILES:
        text = files[fname].decode("utf-8")
        embedded.append(
            f"<h2>{esc(fname)}</h2>"
            f"<p class='sched'>verbatim copy · sha256 "
            f"<code>{manifest['files'][fname]['sha256']}</code> · save as "
            f"<code>{esc(fname)}</code></p>"
            f'<pre data-file="{esc(fname)}" '
            f'data-sha256="{manifest["files"][fname]["sha256"]}">'
            f"{html.escape(text, quote=True)}</pre>")

    host_text = f" Host: {esc(host)}." if host else ""
    ssot_code_html = ", ".join(f"<code>{esc(n)}</code>" for n in SETUP_EMBED_FILES)
    slug_text = (f" Space mirror <code>{esc(slug)}</code> is optional and may "
                 f"lag; it never blocks logging." if slug else "")
    attribution_html = (
        f"adapted from Dan Koe, “{esc(launch.get('article_title', ''))}” "
        f"(<a href=\"{esc(launch.get('letter_url', ''))}\">letter</a> · "
        f"<a href=\"{esc(launch.get('x_post_url', ''))}\">X</a>), via "
        f"Ariana Pineda’s <a href=\"{esc(launch.get('breakdown_url', ''))}\">"
        "Instagram breakdown</a>. Wording below is an adaptation, not Dan Koe "
        "verbatim.")
    style = (
        f":root{{{tokens_css}}}body{{font-family:var(--text);max-width:760px;"
        "margin:2rem auto;padding:0 1rem;line-height:1.55;color:var(--body);"
        "background:var(--void)}"
        "h1{font-family:var(--display);color:var(--white);font-weight:700}"
        "a{color:var(--gold)}"
        "code,pre{font-family:var(--label);font-size:.85em}"
        "pre{background:var(--card);color:var(--white);border:1px solid var(--line);"
        "padding:1rem;overflow:auto;border-radius:8px;white-space:pre-wrap;"
        "word-break:break-word}"
        "li{margin:.6rem 0}.sched{color:var(--muted)}"
        "button{font-family:var(--text);padding:.6rem 1rem;border-radius:999px;"
        "border:1px solid var(--gold);background:var(--raised);color:var(--white);"
        "cursor:pointer}"
        "table{border-collapse:collapse;font-size:.8em}"
        "td{border-top:1px solid var(--line);padding:.35rem .5rem;"
        "vertical-align:top;word-break:break-all}")
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Get What You Want flow — self-contained setup</title>
<style>{style}</style></head><body>
<h1>what you want.</h1>
<p><strong>What this is:</strong> a self-contained setup page for the Get What You Want daily flow — morning excavation, daytime interrupts, night-before plan, evening synthesis ({total} exact questions, {counts['slots']} slots across {counts['slot_questions']} questions). No external assets; save this one file and it works offline, with any LLM. Bundle version {BUNDLE_VERSION}; questions version {esc(questions.get('version'))}; registry version {esc(questions.get('registry_version'))}. Configured for {esc(name)} in {esc(tz)}.{host_text}</p>
<p><strong>Why it exists:</strong> LLM turns are stateless and context dilutes, so agents improvise questions. This system holds state in files: one questions single-source-of-truth, an append-only answers file, and a fail-closed runner.</p>
<p><strong>Attribution:</strong> {attribution_html}</p>
<p><strong>Logging (one leg):</strong> the answers file written by <code>flow_runner.py</code>, confirmed by its hash receipt, is the sole source of truth.{slug_text} No Dropbox state patch is part of logging.</p>
<p><strong>How to use it:</strong> 1) Save the {len(SETUP_EMBED_FILES)} blocks at the bottom as {ssot_code_html} in one folder, keeping the <code>ssot/</code> subfolder (keep the bundle's <code>scripts/</code> and <code>INSTALL.md</code> too when sharing the full skill; this page embeds the canonical SSOT files). 2) Install the packages in <code>requirements.txt</code> in that folder: <code>python3 -m venv .venv &amp;&amp; . .venv/bin/activate &amp;&amp; pip install -r requirements.txt</code>. 3) Point your agent at <code>SKILL.md</code>. 4) Each session it runs <code>flow_runner.py --date YYYY-MM-DD --next</code>, asks only that exact question, and logs your verbatim answer (multi-part questions: <code>--partial</code> per required slot until all slots fill, then <code>--log</code>; missed question: <code>--nudge</code> once, <code>--skip</code>, backfill with <code>--late</code>). <strong>Next step:</strong> run <code>python3 flow_runner.py --date $(TZ={esc(tz)} date +%F) --next</code> and answer the exact question it prints.</p>
<p><button onclick="const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([document.documentElement.outerHTML],{{type:'text/html'}}));a.download='get-what-you-want-setup.html';a.click()">Download this setup page</button></p>
<h2>Hash manifest</h2>
<p class='sched'>bundle version {BUNDLE_VERSION} · questions version {esc(questions.get('version'))} · verify an extracted copy with <code>sha256sum</code> against this table, or run <code>scripts/mirror_setup.py --check-only</code>.</p>
<table><tr><td><strong>file</strong></td><td><strong>bytes</strong></td><td><strong>sha256</strong></td></tr>{manifest_rows}</table>
{''.join(phase_html)}
{''.join(embedded)}
<script type="application/json" id="bundle-manifest">{json.dumps(manifest, indent=2)}</script>
</body></html>
"""
    return page, manifest, total


def verify(page_text, files):
    """Extract embedded copies and manifest; return (ok, report dict)."""
    problems = []
    extracted = {}
    for m in PRE_RE.finditer(page_text):
        extracted[m.group("name")] = (m.group("sha"),
                                      html.unescape(m.group("body")).encode("utf-8"))
    for name in SETUP_EMBED_FILES:
        if name not in extracted:
            problems.append(f"missing embedded copy: {name}")
            continue
        declared_sha, data = extracted[name]
        if data != files[name]:
            problems.append(f"embedded {name} is not byte-exact against the SSOT file")
        if declared_sha != sha256_bytes(files[name]):
            problems.append(f"declared sha256 for {name} does not match the SSOT file")
        if sha256_bytes(data) != declared_sha:
            problems.append(f"extracted {name} does not hash to its declared sha256")
    extra = sorted(set(extracted) - set(SETUP_EMBED_FILES))
    if extra:
        problems.append(f"unexpected embedded copies: {', '.join(extra)}")
    mm = MANIFEST_RE.search(page_text)
    manifest = None
    if not mm:
        problems.append("missing bundle-manifest JSON block")
    else:
        try:
            manifest = json.loads(mm.group("body"))
        except json.JSONDecodeError as e:
            problems.append(f"bundle-manifest is not valid JSON: {e}")
    if manifest:
        if manifest.get("bundle_version") != BUNDLE_VERSION:
            problems.append(f"manifest bundle_version {manifest.get('bundle_version')!r} "
                            f"!= {BUNDLE_VERSION!r}")
        for name in SETUP_EMBED_FILES:
            entry = manifest.get("files", {}).get(name, {})
            if entry.get("sha256") != sha256_bytes(files[name]):
                problems.append(f"manifest sha256 for {name} does not match the SSOT file")
            if entry.get("bytes") != len(files[name]):
                problems.append(f"manifest byte count for {name} does not match the SSOT file")
    return (not problems), {"problems": problems,
                            "extracted": sorted(extracted),
                            "manifest": manifest}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bundle-dir", help="folder holding the SSOT files "
                    "(default: parent of this script's folder)")
    ap.add_argument("--out", help="setup.html path (default: <bundle-dir>/setup.html)")
    ap.add_argument("--config", help="config path for display values")
    ap.add_argument("--check-only", action="store_true",
                    help="verify existing setup.html; write nothing")
    a = ap.parse_args()

    bundle_dir = (Path(a.bundle_dir).expanduser() if a.bundle_dir
                  else Path(__file__).resolve().parent.parent)
    out = Path(a.out).expanduser() if a.out else bundle_dir / "setup.html"
    files = load_ssot(bundle_dir)
    config, config_path = load_config(bundle_dir, a.config)

    if a.check_only:
        try:
            page_text = out.read_text()
        except OSError as e:
            refuse(f"cannot read {out} (error: {e}). Why: --check-only verifies "
                   f"an existing setup.html. Fix: run without --check-only to "
                   f"generate it first.")
        ok, report = verify(page_text, files)
        print(json.dumps({"ok": ok, "check_only": True, "out": str(out),
                          "bundle_dir": str(bundle_dir), "config": config_path,
                          "verification": report}, indent=2))
        sys.exit(0 if ok else 1)

    page, manifest, total = render(bundle_dir, files, config)
    ok, report = verify(page, files)
    if not ok:
        refuse("generated page failed byte-exact verification: "
               + "; ".join(report["problems"])
               + ". Why: a setup page whose embedded copies differ from the "
                 "SSOT files must never ship. Fix: report this as a "
                 "mirror_setup.py bug; nothing was written.")
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page)
    except OSError as e:
        refuse(f"cannot write {out} (error: {e}). Why: the verified page "
               f"could not be saved. Fix: choose a writable --out path.")
    # Read back from disk and verify again: the receipt is about the file
    # that exists, not the string that was in memory.
    ok_disk, report_disk = verify(out.read_text(), files)
    print(json.dumps({
        "ok": ok_disk,
        "out": str(out),
        "out_sha256": sha256_bytes(out.read_bytes()),
        "out_bytes": out.stat().st_size,
        "bundle_dir": str(bundle_dir),
        "config": config_path,
        "questions": total,
        "manifest": manifest,
        "verification": {"problems": report_disk["problems"],
                         "extracted": report_disk["extracted"],
                         "byte_exact": ok_disk},
    }, indent=2))
    sys.exit(0 if ok_disk else 1)


if __name__ == "__main__":
    main()
