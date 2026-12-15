"""Render docs/ARCHITECTURE.md to docs/ARCHITECTURE.pdf (A4) with a local Chrome or Edge.

  python3 scripts/docs_to_pdf.py

Handles only the Markdown that file uses (headings, lists, tables, bold, code, links).
The mermaid block is drawn as an HTML/CSS flow (DIAGRAM below), so nothing is
downloaded; keep DIAGRAM in step with the mermaid block when the flow changes.
"""
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
src, pdf = ROOT / "docs" / "ARCHITECTURE.md", ROOT / "docs" / "ARCHITECTURE.pdf"
REPO = "https://github.com/mahmoudchaer/ArcVault/blob/main/docs/"

def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    def link(m):
        href = m.group(2)
        if not href.startswith("http"):
            href = REPO + href
        return f'<a href="{href}">{m.group(1)}</a>'
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, t)

DIAGRAM = """
<div class="flow">
  <div class="box">1. Intake<small>Gmail &middot; form &middot; webhook</small></div><div class="arr">&rarr;</div>
  <div class="box">2. Normalize</div><div class="arr">&rarr;</div>
  <div class="box llm">3. Classify<small>1 LLM call</small></div><div class="arr">&rarr;</div>
  <div class="box">4. Validate<div class="side">invalid &rarr; retry Classify once</div></div><div class="arr">&rarr;</div>
  <div class="box">5. Route &amp; escalate</div><div class="arr">&rarr;</div>
  <div class="box">6. Store<small>Sheet + queue tabs</small></div>
</div>"""

lines = src.read_text(encoding="utf-8").splitlines()
body, i = [], 0
while i < len(lines):
    ln = lines[i]
    if ln.startswith("```"):
        i += 1
        while not lines[i].startswith("```"):
            i += 1
        body.append(DIAGRAM)
        i += 1
        continue
    if ln.startswith("# "):
        body.append(f"<h1>{inline(ln[2:])}</h1>")
    elif ln.startswith("## "):
        body.append(f"<h2>{inline(ln[3:])}</h2>")
    elif ln.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].startswith("|"):
            rows.append([c.strip() for c in lines[i].strip("|").split("|")])
            i += 1
        head, data = rows[0], [r for r in rows[2:]]
        t = "<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
        t += "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in data)
        body.append(t + "</tbody></table>")
        continue
    elif re.match(r"^(- |\d+\. )", ln):
        tag = "ol" if ln[0].isdigit() else "ul"
        items = []
        while i < len(lines) and re.match(r"^(- |\d+\. )", lines[i]):
            items.append(re.sub(r"^(- |\d+\. )", "", lines[i]))
            i += 1
        body.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>")
        continue
    elif ln.strip():
        para = [ln]
        while i + 1 < len(lines) and lines[i + 1].strip() and not re.match(r"^(#|\||- |\d+\. |```)", lines[i + 1]):
            i += 1
            para.append(lines[i])
        body.append(f"<p>{inline(' '.join(para))}</p>")
    i += 1

CSS = """
@page { size: A4; margin: 14mm 15mm; }
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 9.6pt; line-height: 1.38; color: #1a1a1a; }
h1 { font-size: 16pt; margin: 0 0 4pt; }
h2 { font-size: 11.5pt; margin: 11pt 0 4pt; padding-bottom: 2pt; border-bottom: 1px solid #ccc; break-after: avoid; }
p { margin: 4pt 0; }
ul, ol { margin: 3pt 0; padding-left: 16pt; }
li { margin: 2pt 0; }
code { font-family: Consolas, monospace; font-size: 8.8pt; background: #f2f2f2; padding: 0 2px; border-radius: 2px; }
a { color: #1a5fb4; text-decoration: none; }
table { border-collapse: collapse; width: 100%; margin: 5pt 0; break-inside: avoid; }
th, td { border: 1px solid #ccc; padding: 3pt 5pt; text-align: left; vertical-align: top; }
th { background: #f2f2f2; }
.flow { display: flex; align-items: flex-start; gap: 3pt; margin: 6pt 0 8pt; break-inside: avoid; }
.box { flex: 1; border: 1px solid #888; border-radius: 4px; padding: 4pt; font-size: 8pt; text-align: center; font-weight: 600; background: #fafafa; }
.box small { display: block; font-weight: 400; color: #444; margin-top: 2pt; }
.box.llm { background: #FDE7C7; border-color: #C2410C; }
.box.code { background: #eef8ef; border-color: #2e7d32; }
.side { font-weight: 400; font-size: 7.2pt; color: #444; border-top: 1px dashed #aaa; margin-top: 3pt; padding-top: 2pt; }
.arr { align-self: center; color: #666; }
"""
out = Path(tempfile.mkdtemp()) / "architecture.html"
out.write_text(f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>ArcVault Triage: Architecture</title>'
               f"<style>{CSS}</style></head><body>{''.join(body)}</body></html>", encoding="utf-8")
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
browser = next((b for b in BROWSERS if Path(b).exists()), None) or next(
    (shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "msedge") if shutil.which(n)), None)
if not browser:
    sys.exit("No Chrome or Edge found; open " + str(out) + " in a browser and print it to PDF.")
subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                f"--print-to-pdf={pdf}", out.as_uri()], check=True, capture_output=True)
print("wrote", pdf)

