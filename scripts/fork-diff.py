#!/usr/bin/env python3
"""Compare committed fork changes only in paths originating in the base tree."""
import argparse
import html
import json
import re
import subprocess
from pathlib import Path


def git(repo, *args):
    return subprocess.check_output(
        ["git", "--literal-pathspecs", "-C", str(repo), *args], stderr=subprocess.PIPE
    )


def text(data):
    return data.decode("utf-8", "replace")


def commit(repo, ref):
    return text(git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")).strip()


def report(repo, base=None, target="HEAD"):
    target = commit(repo, target)
    if base is None:
        identity = text(git(repo, "show", target + ":packages/shared/src/forkIdentity.ts"))
        match = re.search(r"upstream:\s*\{[^}]*\bsha:\s*[\"']([0-9a-f]{40})[\"']", identity)
        if not match:
            raise ValueError("Cannot find pinned upstream SHA; supply --base.")
        base = match[1]
    base = commit(repo, base)
    baseline = set(git(repo, "ls-tree", "-rz", "--name-only", base).split(b"\0"))
    common = ["diff", "--no-ext-diff", "--no-textconv", "--find-renames=50%", base, target]
    names = iter(git(repo, *common, "--name-status", "-z", "--").split(b"\0"))
    changes = []
    for status in names:
        if not status:
            break
        old = next(names)
        new = next(names) if status.startswith(b"R") else old
        changes.append((text(status), old, new))
    stats = {}
    fields = iter(git(repo, *common, "--numstat", "-z", "--").split(b"\0"))
    for entry in fields:
        if not entry:
            break
        added, removed, name = entry.split(b"\t", 2)
        old, new = (name, name) if name else (next(fields), next(fields))
        stats[(old, new)] = (None, None) if added == b"-" else (int(added), int(removed))
    files, ignored = [], []
    for status, old, new in changes:
        if status == "A" or old not in baseline:
            ignored.append(text(new))
            continue
        added, removed = stats[(old, new)]
        paths = [text(old)] if old == new else [text(old), text(new)]
        patch = text(git(repo, *common, "--no-color", "--unified=3", "--", *paths))
        files.append(dict(path=text(new), base_path=text(old), status=status,
                          added=added, removed=removed, binary=added is None, patch=patch))
    files.sort(key=lambda f: (-(f["added"] or 0) - (f["removed"] or 0), f["path"]))
    return dict(base=base, target=target, scope="Committed trees; upstream-existing files only",
                rename_policy="Git 50% similarity; undetected renames count as deletion, new path excluded",
                files_changed=len(files), added=sum(f["added"] or 0 for f in files),
                removed=sum(f["removed"] or 0 for f in files),
                binary_files=sum(f["binary"] for f in files),
                ignored_new_files=len(ignored), ignored_paths=sorted(ignored), files=files)


def render(data):
    esc = html.escape
    maximum = max((f["added"] or 0) + (f["removed"] or 0) for f in data["files"]) if data["files"] else 1
    rows = []
    for f in data["files"]:
        label = f["path"] if f["path"] == f["base_path"] else f'{f["base_path"]} → {f["path"]}'
        count = "binary / no line count" if f["binary"] else f'+{f["added"]:,} −{f["removed"]:,}'
        lines = []
        for line in f["patch"].splitlines():
            kind = "add" if line.startswith("+") else "del" if line.startswith("-") else "hunk" if line.startswith("@@") else ""
            lines.append(f'<span class="{kind}">{esc(line)}</span>')
        width = 100 * ((f["added"] or 0) + (f["removed"] or 0)) / max(maximum, 1)
        rows.append(f'<details data-path="{esc(label, quote=True)}"><summary><span>{esc(label)}</span><b>{esc(count)}</b><small>{esc(f["status"])}</small></summary><div class="bar" style="width:{width:.2f}%"></div><pre>{chr(10).join(lines)}</pre></details>')
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Upstream footprint</title>
<style>:root{color-scheme:light dark;--foreground:light-dark(#182029,#e7edf4);--muted-foreground:light-dark(#56616d,#a7b2c0);--border:light-dark(#ccd4dc,#37414d);--success:light-dark(#08773f,#74d8a0);--destructive:light-dark(#b82d37,#ffa0a8);--info:light-dark(#166bc2,#8dbbff);--chart-1:#5793cf;--font-sans:system-ui,sans-serif;--font-mono:ui-monospace,monospace}body{font:14px var(--font-sans);color:var(--foreground);margin:0}h1{font-size:23px;margin:12px 0}p{line-height:1.5;color:var(--muted-foreground)}.stats{display:flex;gap:24px;flex-wrap:wrap;margin:20px 0}.stats strong{display:block;font-size:26px}label{display:block;margin:18px 0}input{box-sizing:border-box;width:100%;padding:10px;font:inherit;border:1px solid var(--border);border-radius:6px;background:transparent;color:inherit}details{border-top:1px solid var(--border);padding:10px 0}summary{cursor:pointer;display:flex;gap:12px;align-items:baseline}summary span{flex:1;overflow-wrap:anywhere}summary b{white-space:nowrap;font:13px var(--font-mono)}small{color:var(--muted-foreground)}.bar{height:3px;background:var(--chart-1);margin-top:8px}pre{overflow:auto;font:12px/1.6 var(--font-mono);max-height:600px}pre span{display:block;min-height:1em}.add{color:var(--success)}.del{color:var(--destructive)}.hunk{color:var(--info)}code{overflow-wrap:anywhere}button{font:inherit;padding:6px 12px;cursor:pointer}#list{max-height:1100px;overflow:auto}[hidden]{display:none!important}</style>
<h1>Upstream footprint</h1><p>Only files that existed at the pinned upstream commit. New fork files excluded. Counts include existing tests, docs and lockfiles; binary files have no line count. This measures changed lines, not predicted merge conflicts.</p>
''' + f'<p>Base <code>{data["base"]}</code><br>Fork <code>{data["target"]}</code></p><div class="stats"><div><strong>{data["files_changed"]:,}</strong>existing files changed</div><div><strong>+{data["added"]:,}</strong>lines added</div><div><strong>−{data["removed"]:,}</strong>lines removed</div><div><strong>{data["ignored_new_files"]:,}</strong>new files excluded</div></div><p>{esc(data["rename_policy"])}. Committed trees only; working edits excluded.</p><label>Filter file paths<input id="search" type="search" placeholder="e.g. apps/server or .test.ts"></label><p id="visible"></p><button id="collapse">Collapse patches</button><div id="list">' + "".join(rows) + '''</div><script>const rows=[...document.querySelectorAll('details')];const search=document.querySelector('#search');function filter(){let count=0;for(const row of rows){row.hidden=!row.dataset.path.toLowerCase().includes(search.value.toLowerCase());if(!row.hidden)count++}document.querySelector('#visible').textContent=count+' files shown · sorted by added + removed lines · click a file for exact hunks'}search.addEventListener('input',filter);document.querySelector('#collapse').onclick=()=>rows.forEach(r=>r.open=false);filter();</script></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--base", help="Upstream commit/ref; default reads target's FORK_RELEASE upstream SHA")
    parser.add_argument("--target", default="HEAD", help="Committed fork ref (default HEAD)")
    parser.add_argument("--out", default="fork-diff-report", help="Output directory; report files overwritten")
    args = parser.parse_args()
    try:
        data = report(args.repo, args.base, args.target)
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(json.dumps(data, indent=2) + "\n")
        (out / "report.html").write_text(render(data))
        (out / "changes.patch").write_text("".join(f["patch"] for f in data["files"]))
        print(f'{data["files_changed"]} existing files: +{data["added"]} / -{data["removed"]} lines; '
              f'{data["ignored_new_files"]} new files excluded; {data["binary_files"]} binary changes')
        print(f'Base: {data["base"]}\nTarget: {data["target"]}\nReport: {(out / "report.html").resolve()}')
    except (subprocess.CalledProcessError, ValueError, OSError) as error:
        parser.exit(1, f"Error: {text(error.stderr) if isinstance(error, subprocess.CalledProcessError) else error}\n")


if __name__ == "__main__":
    main()
