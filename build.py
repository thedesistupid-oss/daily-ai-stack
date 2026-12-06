"""Zero-dependency static site generator for DailyAI Stack.

Clean institutional typography (Plus Jakarta Sans + Inter + JetBrains Mono),
colorful AI illustrations, custom SVG favicon, and only useful interactive sections.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import shutil
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).parent
CONFIG_PATH = ROOT / "config.json"
POSTS_DIR = ROOT / "posts"
PAGES_DIR = ROOT / "pages"
IMAGES_DIR = ROOT / "images"
OUT_DIR = ROOT / "docs"

ACCENT_CLASSES = ["top-blue", "top-green", "top-red"]


def load_config() -> dict:
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def parse_frontmatter(raw: str) -> tuple[dict, str]:
    """Parse simple YAML-like frontmatter delimited by --- lines."""
    raw = raw.lstrip("\ufeff")
    if not raw.startswith("---"):
        return {}, raw
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}, raw
    meta_block, body = parts[1], parts[2]
    meta: dict = {}
    for line in meta_block.strip().splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip().lower()
        val = val.strip().strip('"').strip("'")
        if key == "tags":
            meta[key] = [t.strip() for t in val.strip("[]").split(",") if t.strip()]
        else:
            meta[key] = val
    return meta, body.strip()


def inline_md(text: str, base_path: str = "") -> str:
    """Convert inline Markdown (links, bold, italic, code) to HTML."""
    escaped = html.escape(text, quote=False)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)

    def _img_repl(match: re.Match) -> str:
        alt, src = match.group(1), match.group(2)
        if src.startswith("/"):
            src = f"{base_path}{src}"
        return f'<img src="{src}" alt="{alt}" loading="lazy" style="max-width:100%;border-radius:12px;margin:16px 0;" />'

    escaped = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", _img_repl, escaped)

    def _link_repl(match: re.Match) -> str:
        label, url = match.group(1), match.group(2)
        if url.startswith("http://") or url.startswith("https://"):
            return f'<a href="{url}" target="_blank" rel="noopener noreferrer nofollow">{label}</a>'
        if url.startswith("/"):
            return f'<a href="{base_path}{url}">{label}</a>'
        return f'<a href="{url}">{label}</a>'

    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_repl, escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)
    return escaped


def md_to_html(md: str, base_path: str = "") -> tuple[str, list[tuple[str, str]]]:
    """Convert Markdown text into clean semantic HTML and extract H2 headings for TOC."""
    lines = md.splitlines()
    out: list[str] = []
    toc: list[tuple[str, str]] = []
    i = 0
    in_ul = False
    in_ol = False
    in_code = False
    code_lines: list[str] = []

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            close_lists()
            if not in_code:
                in_code = True
                code_lines = []
            else:
                out.append(
                    '<div class="code-box"><button class="copy-code-btn" type="button">Copy</button>'
                    "<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre></div>"
                )
                in_code = False
            i += 1
            continue

        if in_code:
            code_lines.append(line)
            i += 1
            continue

        if not stripped:
            close_lists()
            i += 1
            continue

        if stripped in ("---", "***", "___"):
            close_lists()
            out.append("<hr />")
            i += 1
            continue

        if "|" in stripped and i + 1 < len(lines) and re.match(r"^\|?[\s:-]+\|", lines[i + 1].strip()):
            close_lists()
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            out.append('<div class="table-wrap"><table><thead><tr>')
            for h in headers:
                out.append(f"<th>{inline_md(h, base_path)}</th>")
            out.append("</tr></thead><tbody>")
            i += 2
            while i < len(lines) and "|" in lines[i].strip():
                row = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out.append("<tr>")
                for cell in row:
                    out.append(f"<td>{inline_md(cell, base_path)}</td>")
                out.append("</tr>")
                i += 1
            out.append("</tbody></table></div>")
            continue

        h_match = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if h_match:
            close_lists()
            level = len(h_match.group(1))
            text = h_match.group(2).strip()
            anchor = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
            if level == 2:
                toc.append((anchor, text))
            out.append(f'<h{level} id="{anchor}">{inline_md(text, base_path)}</h{level}>')
            i += 1
            continue

        if stripped.startswith(">"):
            close_lists()
            quote_text = stripped.lstrip(">").strip()
            out.append(f"<blockquote><p>{inline_md(quote_text, base_path)}</p></blockquote>")
            i += 1
            continue

        ul_match = re.match(r"^[-*+]\s+(.+)$", stripped)
        if ul_match:
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{inline_md(ul_match.group(1), base_path)}</li>")
            i += 1
            continue

        ol_match = re.match(r"^\d+\.\s+(.+)$", stripped)
        if ol_match:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{inline_md(ol_match.group(1), base_path)}</li>")
            i += 1
            continue

        close_lists()
        para_lines = [stripped]
        while i + 1 < len(lines):
            nxt = lines[i + 1].strip()
            if (
                not nxt
                or nxt.startswith("#")
                or nxt.startswith(">")
                or nxt.startswith("```")
                or re.match(r"^[-*+]\s+", nxt)
                or re.match(r"^\d+\.\s+", nxt)
                or ("|" in nxt and i + 2 < len(lines) and re.match(r"^\|?[\s:-]+\|", lines[i + 2].strip()))
            ):
                break
            para_lines.append(nxt)
            i += 1
        out.append(f"<p>{inline_md(' '.join(para_lines), base_path)}</p>")
        i += 1

    close_lists()
    return "\n".join(out), toc


def estimate_reading_time(text: str) -> int:
    words = len(re.findall(r"\w+", text))
    return max(1, round(words / 200))


def category_emoji(cat: str) -> str:
    c = cat.lower()
    if "compar" in c or "research" in c:
        return "🔍"
    if "prompt" in c:
        return "📝"
    if "study" in c or "learn" in c:
        return "🎓"
    if "auto" in c:
        return "⚡"
    if "writ" in c:
        return "✍️"
    return "🤖"


def favicon_svg() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0052CC"/>
      <stop offset="55%" stop-color="#059669"/>
      <stop offset="100%" stop-color="#EF4444"/>
    </linearGradient>
  </defs>
  <rect width="64" height="64" rx="16" fill="#0B1120"/>
  <rect x="4" y="4" width="56" height="56" rx="13" fill="url(#g)" opacity="0.18"/>
  <path d="M32 12 L37 27 L52 32 L37 37 L32 52 L27 37 L12 32 L27 27 Z" fill="url(#g)"/>
  <circle cx="32" cy="32" r="5" fill="#FFFFFF"/>
</svg>"""


def ai_hero_svg() -> str:
    """Colorful AI workflow & neural network vector illustration."""
    return """<svg viewBox="0 0 420 290" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="AI workflow illustration">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0B1120"/>
      <stop offset="100%" stop-color="#111827"/>
    </linearGradient>
    <linearGradient id="sparkGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#2563EB"/>
      <stop offset="50%" stop-color="#10B981"/>
      <stop offset="100%" stop-color="#EF4444"/>
    </linearGradient>
  </defs>
  <rect x="8" y="8" width="404" height="274" rx="24" fill="url(#bgGrad)" stroke="#1E293B" stroke-width="2"/>
  <circle cx="72" cy="64" r="46" fill="#2563EB" opacity="0.22"/>
  <circle cx="348" cy="216" r="52" fill="#10B981" opacity="0.2"/>
  <circle cx="336" cy="62" r="34" fill="#EF4444" opacity="0.22"/>

  <!-- Connection lines -->
  <path d="M96 92 C145 92, 155 145, 210 145" fill="none" stroke="#3B82F6" stroke-width="3" stroke-dasharray="6 5"/>
  <path d="M96 198 C145 198, 155 145, 210 145" fill="none" stroke="#10B981" stroke-width="3" stroke-dasharray="6 5"/>
  <path d="M210 145 C265 145, 275 92, 324 92" fill="none" stroke="#EF4444" stroke-width="3"/>
  <path d="M210 145 C265 145, 275 198, 324 198" fill="none" stroke="#10B981" stroke-width="3"/>

  <!-- Left input cards -->
  <rect x="34" y="64" width="90" height="52" rx="12" fill="#1E293B" stroke="#3B82F6" stroke-width="2"/>
  <text x="79" y="87" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" font-weight="700" fill="#93C5FD">PROMPTS</text>
  <text x="79" y="103" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10" fill="#FFFFFF">Copy &amp; Paste</text>

  <rect x="34" y="172" width="90" height="52" rx="12" fill="#1E293B" stroke="#10B981" stroke-width="2"/>
  <text x="79" y="195" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" font-weight="700" fill="#6EE7B7">RESEARCH</text>
  <text x="79" y="211" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10" fill="#FFFFFF">Live Facts</text>

  <!-- Center AI Core -->
  <circle cx="210" cy="145" r="42" fill="url(#sparkGrad)"/>
  <circle cx="210" cy="145" r="32" fill="#0B1120"/>
  <path d="M210 121 L215 138 L232 145 L215 152 L210 169 L205 152 L188 145 L205 138 Z" fill="#FFFFFF"/>

  <!-- Right output cards -->
  <rect x="296" y="64" width="92" height="52" rx="12" fill="#1E293B" stroke="#EF4444" stroke-width="2"/>
  <text x="342" y="87" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" font-weight="700" fill="#FCA5A5">AUTOMATE</text>
  <text x="342" y="103" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10" fill="#FFFFFF">No-Code Flow</text>

  <rect x="296" y="172" width="92" height="52" rx="12" fill="#1E293B" stroke="#10B981" stroke-width="2"/>
  <text x="342" y="195" text-anchor="middle" font-family="Inter, sans-serif" font-size="11" font-weight="700" fill="#6EE7B7">FREE STACK</text>
  <text x="342" y="211" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10" fill="#FFFFFF">5+ Hrs Saved</text>
</svg>"""


def build_css() -> str:
    return """:root {
  --ivory: #FAF9F6;
  --white: #FFFFFF;
  --ink: #0B1120;
  --slate: #475569;
  --muted: #64748B;
  --border: #E2E8F0;
  --blue: #0052CC;
  --blue-soft: #EFF6FF;
  --green: #059669;
  --green-soft: #ECFDF5;
  --red: #EF4444;
  --red-soft: #FEF2F2;
  --purple: #7C3AED;
  --purple-soft: #F5F3FF;
  --footer-bg: #090D16;
  --surface: #FFFFFF;
  --surface-alt: #F8FAFC;
}
html[data-theme="dark"] {
  --ivory: #0B1120;
  --white: #111827;
  --surface: #111827;
  --surface-alt: #1E293B;
  --ink: #F8FAFC;
  --slate: #CBD5E1;
  --muted: #94A3B8;
  --border: #1E293B;
  --blue-soft: rgba(37, 99, 235, 0.18);
  --green-soft: rgba(5, 150, 105, 0.18);
  --red-soft: rgba(239, 68, 68, 0.18);
  --purple-soft: rgba(124, 58, 237, 0.18);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  color: var(--ink);
  background: var(--ivory);
  line-height: 1.65;
  -webkit-font-smoothing: antialiased;
}
h1, h2, h3, h4, h5, h6, .brand-title {
  font-family: "Plus Jakarta Sans", "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
}
code, .mono, .mono-tag { font-family: "JetBrains Mono", ui-monospace, monospace; }
a { color: var(--blue); text-decoration: none; }
a:hover { text-decoration: underline; }
.container { max-width: 1160px; margin: 0 auto; padding: 0 24px; }
.article-wrap { max-width: 820px; margin: 0 auto; }

.top-accent-line {
  height: 4px;
  background: linear-gradient(90deg, var(--blue), var(--green), var(--red));
}
.read-progress {
  position: fixed; top: 0; left: 0; height: 3px; width: 0%;
  background: linear-gradient(90deg, var(--blue), var(--green), var(--red));
  z-index: 120;
}

/* Sticky Header */
header {
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border);
  position: sticky;
  top: 0;
  z-index: 60;
}
html[data-theme="dark"] header { background: rgba(11, 17, 32, 0.92); }
.nav-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 66px;
  gap: 16px;
}
.brand { display: flex; align-items: center; gap: 10px; }
.brand:hover { text-decoration: none; }
.brand-logo {
  width: 34px; height: 34px; border-radius: 10px;
  background: linear-gradient(135deg, var(--blue), var(--green) 55%, var(--red));
  color: #fff; display: inline-flex; align-items: center; justify-content: center;
  font-size: 1rem; font-weight: 800;
}
.brand-text { display: flex; flex-direction: column; line-height: 1.05; }
.brand-title { font-weight: 800; font-size: 1.05rem; letter-spacing: -0.02em; color: var(--ink); }
.brand-sub { font-size: 0.65rem; font-weight: 700; letter-spacing: 0.1em; color: var(--blue); text-transform: uppercase; margin-top: 2px; }

.nav-center { display: flex; align-items: center; gap: 6px; }
.nav-pill {
  color: var(--slate); font-size: 0.88rem; font-weight: 600;
  padding: 7px 14px; border-radius: 999px; transition: all 0.15s ease;
}
.nav-pill:hover { background: var(--surface-alt); color: var(--ink); text-decoration: none; }
.nav-pill.active { background: var(--blue-soft); color: var(--blue); font-weight: 700; }

.nav-right { display: flex; align-items: center; gap: 10px; }
.icon-btn {
  border: 1px solid var(--border); background: var(--surface); color: var(--slate);
  border-radius: 999px; padding: 6px 12px; font-size: 0.8rem; font-weight: 700; cursor: pointer; font-family: inherit;
}
.icon-btn:hover { border-color: var(--blue); color: var(--blue); }
.btn-blue-pill {
  background: var(--blue); color: #FFFFFF; font-size: 0.82rem; font-weight: 700;
  padding: 8px 16px; border-radius: 999px; white-space: nowrap;
}
.btn-blue-pill:hover { background: #003E99; text-decoration: none; }

/* Colorful Hero with AI Illustration */
.hero-band {
  background-color: var(--white);
  background-image:
    radial-gradient(circle at 12% 18%, rgba(0, 82, 204, 0.08), transparent 38%),
    radial-gradient(circle at 88% 82%, rgba(5, 150, 105, 0.08), transparent 38%),
    linear-gradient(to right, rgba(148, 163, 184, 0.11) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(148, 163, 184, 0.11) 1px, transparent 1px);
  background-size: 100% 100%, 100% 100%, 30px 30px, 30px 30px;
  border-bottom: 1px solid var(--border);
  padding: 48px 0 52px;
}
.hero-grid {
  display: grid;
  grid-template-columns: 1.15fr 0.95fr;
  gap: 36px;
  align-items: center;
}
.status-pill {
  display: inline-flex; align-items: center; gap: 8px;
  background: var(--surface); border: 1px solid var(--border);
  padding: 5px 13px; border-radius: 999px; font-size: 0.78rem; font-weight: 600;
  color: var(--slate); margin-bottom: 16px;
}
.status-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--green); }
.hero-left h1 {
  margin: 0 0 14px;
  font-size: clamp(2rem, 3.6vw, 2.95rem);
  font-weight: 800;
  line-height: 1.12;
  letter-spacing: -0.03em;
}
.hl-blue {
  background: linear-gradient(90deg, var(--blue), var(--green));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}
.hero-sub { margin: 0 0 22px; color: var(--slate); font-size: 1.03rem; max-width: 540px; }
.hero-ctas { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 20px; }
.cta-primary {
  background: var(--blue); color: #fff; font-weight: 700; padding: 12px 22px;
  border-radius: 12px; font-size: 0.92rem; box-shadow: 0 8px 20px rgba(0, 82, 204, 0.22);
}
.cta-primary:hover { background: #003E99; text-decoration: none; }
.cta-green {
  background: var(--green); color: #fff; font-weight: 700; padding: 12px 20px;
  border-radius: 12px; font-size: 0.92rem;
}
.cta-green:hover { background: #047857; text-decoration: none; }

.tracks-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 0.8rem; }
.track-chip {
  background: var(--surface); border: 1px solid var(--border); color: var(--slate);
  padding: 5px 11px; border-radius: 999px; font-weight: 600;
}
.hero-art svg { width: 100%; height: auto; display: block; border-radius: 22px; box-shadow: 0 18px 40px rgba(11, 17, 32, 0.16); }

/* Alternating Bands */
.band-ivory { background: var(--ivory); padding: 48px 0; border-bottom: 1px solid var(--border); }
.band-white { background: var(--white); padding: 48px 0; border-bottom: 1px solid var(--border); }

.sec-header { margin-bottom: 22px; }
.sec-tag {
  display: inline-block; font-size: 0.72rem; font-weight: 800;
  text-transform: uppercase; letter-spacing: 0.06em; padding: 4px 10px;
  border-radius: 999px; margin-bottom: 8px;
}
.tag-blue { background: var(--blue-soft); color: var(--blue); }
.tag-green { background: var(--green-soft); color: var(--green); }
.tag-red { background: var(--red-soft); color: var(--red); }
.sec-header h2 { margin: 0; font-size: clamp(1.45rem, 2.5vw, 1.9rem); font-weight: 800; letter-spacing: -0.02em; }
.sec-header p { margin: 4px 0 0; color: var(--muted); font-size: 0.94rem; }

/* 15-Second AI Tool Finder */
.finder-box {
  background: var(--surface); border: 1px solid var(--border); border-radius: 20px;
  padding: 24px 28px; box-shadow: 0 8px 24px rgba(15, 23, 42, 0.04);
}
.finder-label { font-size: 0.74rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); margin-bottom: 10px; }
.finder-row-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 18px; }
.f-btn {
  border: 1px solid var(--border); background: var(--surface-alt); color: var(--ink);
  padding: 12px 14px; border-radius: 12px; font-weight: 700; font-size: 0.88rem;
  cursor: pointer; font-family: inherit; text-align: left; transition: all 0.15s ease;
}
.f-btn:hover { border-color: var(--blue); }
.f-btn.active-dark { background: #0B1120; color: #FFFFFF; border-color: #0B1120; }
html[data-theme="dark"] .f-btn.active-dark { background: var(--blue); border-color: var(--blue); }

.finder-result {
  background: var(--ivory); border: 1px solid var(--border); border-left: 4px solid var(--green);
  border-radius: 14px; padding: 18px 22px; display: flex; justify-content: space-between;
  align-items: center; flex-wrap: wrap; gap: 16px;
}
.finder-result h3 { margin: 0 0 4px; font-size: 1.12rem; font-weight: 800; }
.finder-result p { margin: 0; color: var(--slate); font-size: 0.9rem; }

/* Filter & 3x2 Colorful Cards */
.filter-bar {
  background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
  padding: 14px 18px; margin-bottom: 24px; display: flex; flex-wrap: wrap;
  gap: 12px; align-items: center; justify-content: space-between;
}
.filter-pills { display: flex; flex-wrap: wrap; gap: 8px; }
.cat-pill {
  border: 1px solid var(--border); background: var(--surface-alt); color: var(--slate);
  padding: 6px 13px; border-radius: 999px; font-size: 0.82rem; font-weight: 700; cursor: pointer; font-family: inherit;
}
.cat-pill.active { background: var(--blue); color: #FFFFFF; border-color: var(--blue); }
.search-pill {
  border: 1px solid var(--border); background: var(--surface-alt); color: var(--ink);
  padding: 8px 16px; border-radius: 999px; font-size: 0.86rem; font-family: inherit; min-width: 230px; outline: none;
}
.search-pill:focus { border-color: var(--blue); }

.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; }
.grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 20px; }

.hub-card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
  padding: 22px; display: flex; flex-direction: column; justify-content: space-between;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.03); transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.hub-card:hover { transform: translateY(-4px); box-shadow: 0 16px 30px rgba(15, 23, 42, 0.09); }
.top-blue { border-top: 4px solid var(--blue); }
.top-green { border-top: 4px solid var(--green); }
.top-red { border-top: 4px solid var(--red); }

.hub-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.emoji-badge {
  width: 40px; height: 40px; border-radius: 11px; display: inline-flex; align-items: center; justify-content: center;
  font-size: 1.25rem;
}
.eb-0 { background: var(--blue-soft); }
.eb-1 { background: var(--green-soft); }
.eb-2 { background: var(--red-soft); }
.mono-tag {
  font-size: 0.7rem; font-weight: 700; color: var(--muted); background: var(--surface-alt);
  padding: 4px 9px; border-radius: 6px;
}
.hub-card h3 { margin: 0 0 8px; font-size: 1.12rem; font-weight: 800; line-height: 1.35; }
.hub-card h3 a { color: var(--ink); }
.hub-card h3 a:hover { color: var(--blue); text-decoration: none; }
.hub-card p { margin: 0 0 18px; color: var(--slate); font-size: 0.9rem; }
.pill-cta {
  display: block; text-align: center; padding: 10px 14px; border-radius: 999px;
  font-weight: 700; font-size: 0.84rem; color: #FFFFFF;
}
.pill-cta:hover { text-decoration: none; filter: brightness(0.93); }
.bg-blue { background: var(--blue); }
.bg-green { background: var(--green); }
.bg-red { background: var(--red); }
.bg-ink { background: #0B1120; }

/* Magic Prompt Builder */
.mpb-wrap { display: flex; flex-direction: column; gap: 16px; }
.mpb-input {
  width: 100%; min-height: 92px; padding: 14px 16px; border-radius: 14px;
  border: 1px solid var(--border); background: var(--surface-alt); color: var(--ink);
  font-family: inherit; font-size: 0.96rem; resize: vertical; outline: none; line-height: 1.5;
}
.mpb-input:focus { border-color: var(--blue); box-shadow: 0 0 0 3px rgba(0, 82, 204, 0.12); }
.mpb-star-row { display: flex; justify-content: center; align-items: center; }
@keyframes starGlow {
  0%, 100% { box-shadow: 0 0 0 0 rgba(37, 99, 235, 0.45), 0 8px 24px rgba(5, 150, 105, 0.3); transform: scale(1); }
  50% { box-shadow: 0 0 22px 4px rgba(16, 185, 129, 0.55), 0 10px 28px rgba(37, 99, 235, 0.4); transform: scale(1.03); }
}
@keyframes starTwinkle {
  0%, 100% { transform: rotate(0deg) scale(1); }
  50% { transform: rotate(15deg) scale(1.18); }
}
.magic-star-btn {
  display: inline-flex; align-items: center; gap: 10px;
  background: linear-gradient(135deg, #0052CC 0%, #059669 55%, #EF4444 100%);
  color: #FFFFFF; border: 0; border-radius: 999px; padding: 13px 28px;
  font-family: "Plus Jakarta Sans", sans-serif; font-size: 0.96rem; font-weight: 800;
  cursor: pointer; animation: starGlow 2.4s infinite ease-in-out;
  transition: filter 0.15s ease;
}
.magic-star-btn:hover { filter: brightness(1.08); }
.magic-star-icon { display: inline-flex; animation: starTwinkle 2s infinite ease-in-out; font-size: 1.15rem; }
.pb-output {
  background: #0B1120; color: #F8FAFC; border-radius: 14px; padding: 18px 20px;
  font-family: "JetBrains Mono", monospace; font-size: 0.85rem; line-height: 1.6;
  position: relative; white-space: pre-wrap; border-left: 4px solid var(--green);
  min-height: 110px;
}
.pb-copy {
  position: absolute; top: 12px; right: 12px; background: var(--blue); color: #fff;
  border: 0; border-radius: 8px; padding: 6px 13px; font-size: 0.78rem; font-weight: 700; cursor: pointer;
}
.pb-copy:hover { background: #003E99; }

/* FAQ */
.faq-item {
  background: var(--surface); border: 1px solid var(--border); border-radius: 14px; margin-bottom: 10px; overflow: hidden;
}
.faq-q {
  width: 100%; background: transparent; border: 0; padding: 16px 20px; text-align: left;
  font-family: inherit; font-size: 0.95rem; font-weight: 700; color: var(--ink);
  display: flex; justify-content: space-between; align-items: center; cursor: pointer;
}
.faq-a { padding: 0 20px 16px; color: var(--slate); font-size: 0.9rem; display: none; }
.faq-item.open .faq-a { display: block; }

/* Article Page */
.article-card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 20px;
  padding: 36px 40px; margin: 30px 0 40px;
}
.article-top-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; }
.breadcrumb { font-size: 0.85rem; color: var(--muted); font-weight: 600; }
.share-btn {
  border: 1px solid var(--border); background: var(--surface-alt); color: var(--ink);
  padding: 6px 12px; border-radius: 8px; font-size: 0.82rem; font-weight: 700; cursor: pointer;
}
.article-card h1 { font-size: clamp(1.75rem, 3vw, 2.3rem); line-height: 1.2; letter-spacing: -0.025em; margin: 8px 0 12px; }
.meta { font-size: 0.88rem; color: var(--muted); font-weight: 600; }
.disclosure {
  background: var(--blue-soft); border-left: 3px solid var(--blue);
  padding: 12px 16px; border-radius: 8px; font-size: 0.88rem; margin: 20px 0 24px;
}
.toc-box {
  background: var(--surface-alt); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px 20px; margin: 20px 0 28px;
}
.toc-box strong { display: block; margin-bottom: 8px; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--blue); }
.toc-box ul { margin: 0; padding-left: 18px; }
.toc-box li { margin-bottom: 4px; font-size: 0.92rem; }
.article-card h2 { margin-top: 32px; margin-bottom: 12px; font-size: 1.36rem; border-bottom: 1px solid var(--border); padding-bottom: 6px; }
.table-wrap { overflow-x: auto; margin: 20px 0; border: 1px solid var(--border); border-radius: 12px; }
table { width: 100%; border-collapse: collapse; font-size: 0.92rem; }
th { background: #0B1120; color: #fff; font-weight: 700; padding: 12px 14px; text-align: left; }
td { border-bottom: 1px solid var(--border); padding: 12px 14px; }
tr:last-child td { border-bottom: 0; }
tr:nth-child(even) td { background: var(--surface-alt); }
blockquote {
  margin: 20px 0; padding: 14px 18px; border-left: 3px solid var(--green);
  background: var(--green-soft); border-radius: 0 10px 10px 0; font-weight: 600;
}
blockquote p { margin: 0; }
.code-box { position: relative; margin: 18px 0; }
.copy-code-btn {
  position: absolute; top: 10px; right: 10px; background: #1E293B; color: #fff;
  border: 1px solid #334155; border-radius: 6px; padding: 4px 10px; font-size: 0.76rem; font-weight: 700; cursor: pointer;
}
pre { background: #0B1120; color: #F8FAFC; padding: 18px; border-radius: 12px; overflow-x: auto; font-size: 0.88rem; margin: 0; }
.author-box {
  margin-top: 32px; padding: 18px 20px; background: var(--surface-alt);
  border: 1px solid var(--border); border-radius: 12px; font-size: 0.9rem;
}

/* Clean Footer */
footer { background: var(--footer-bg); color: #94A3B8; padding: 42px 0 30px; font-size: 0.86rem; }
.footer-grid { display: grid; grid-template-columns: 1.6fr 1fr 1fr; gap: 28px; margin-bottom: 26px; }
.footer-brand { font-weight: 800; font-size: 1.05rem; color: #FFFFFF; margin-bottom: 8px; }
.footer-col h4 { color: #FFFFFF; margin: 0 0 10px; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.06em; }
.footer-col a { display: block; color: #94A3B8; margin-bottom: 7px; }
.footer-col a:hover { color: #FFFFFF; text-decoration: none; }
.footer-bottom {
  border-top: 1px solid #1E293B; padding-top: 16px; display: flex;
  justify-content: space-between; flex-wrap: wrap; gap: 12px; font-size: 0.8rem;
}
.top-btn {
  position: fixed; right: 20px; bottom: 20px; width: 42px; height: 42px; border-radius: 999px;
  border: 0; background: var(--blue); color: #fff; font-weight: 800; cursor: pointer; display: none; z-index: 70;
}

@media (max-width: 960px) {
  .hero-grid, .grid-3 { grid-template-columns: 1fr 1fr; }
  .nav-center { display: none; }
}
@media (max-width: 680px) {
  .hero-grid, .grid-3, .grid-2, .finder-row-4, .pb-grid, .footer-grid { grid-template-columns: 1fr; }
  .article-card { padding: 24px 18px; }
}
"""


def build_js(base_path: str) -> str:
    return f"""(function () {{
  const root = document.documentElement;
  const themeBtn = document.getElementById("themeToggle");
  if (localStorage.getItem("site-theme") === "dark") root.setAttribute("data-theme", "dark");
  function syncTheme() {{
    if (!themeBtn) return;
    themeBtn.textContent = root.getAttribute("data-theme") === "dark" ? "☀️ Light" : "🌙 Dark";
  }}
  syncTheme();
  if (themeBtn) {{
    themeBtn.addEventListener("click", function () {{
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      if (next === "dark") root.setAttribute("data-theme", "dark");
      else root.removeAttribute("data-theme");
      localStorage.setItem("site-theme", next);
      syncTheme();
    }});
  }}

  const finderMap = {{
    research: {{
      title: "🔍 Perplexity + ChatGPT Workflow",
      desc: "Start with Perplexity for cited live facts, then use ChatGPT to structure your summary.",
      url: "{base_path}/posts/perplexity-vs-chatgpt-for-research.html"
    }},
    writing: {{
      title: "✍️ Human-Tone Writing & Resume Prompts",
      desc: "Copy-paste prompts to tailor resumes and strip out robotic AI buzzwords.",
      url: "{base_path}/posts/best-ai-writing-tools-without-robotic-tone.html"
    }},
    study: {{
      title: "🎓 Google NotebookLM + Flashcard Prompts",
      desc: "Upload class PDFs for grounded Q&A and instant study flashcards—100% free.",
      url: "{base_path}/posts/ai-tools-for-students-studying.html"
    }},
    automation: {{
      title: "⚡ Make.com No-Code Workflows",
      desc: "Connect Gmail, Google Drive, and Sheets in 10 minutes on the free tier.",
      url: "{base_path}/posts/automate-gmail-and-sheets-with-ai.html"
    }}
  }};

  document.querySelectorAll(".f-btn[data-goal]").forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      document.querySelectorAll(".f-btn[data-goal]").forEach(function (b) {{ b.classList.remove("active-dark"); }});
      btn.classList.add("active-dark");
      const res = finderMap[btn.getAttribute("data-goal") || "research"];
      if (res) {{
        document.getElementById("finderTitle").textContent = res.title;
        document.getElementById("finderDesc").textContent = res.desc;
        document.getElementById("finderLink").setAttribute("href", res.url);
      }}
    }});
  }});

  const searchInput = document.getElementById("postSearch");
  const catBtns = document.querySelectorAll(".cat-pill[data-cat]");
  const cards = document.querySelectorAll("#postGrid .hub-card");
  let activeCat = "all";
  function applyFilters() {{
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    let visible = 0;
    cards.forEach(function (card) {{
      const cat = (card.getAttribute("data-cat") || "").toLowerCase();
      const text = card.textContent.toLowerCase();
      const show = (activeCat === "all" || cat === activeCat) && (!q || text.includes(q));
      card.style.display = show ? "flex" : "none";
      if (show) visible++;
    }});
    const emptyEl = document.getElementById("noResults");
    if (emptyEl) emptyEl.style.display = visible === 0 ? "block" : "none";
  }}
  if (searchInput) searchInput.addEventListener("input", applyFilters);
  catBtns.forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      catBtns.forEach(function (b) {{ b.classList.remove("active"); }});
      btn.classList.add("active");
      activeCat = btn.getAttribute("data-cat") || "all";
      applyFilters();
    }});
  }});

  document.querySelectorAll(".faq-q").forEach(function (qBtn) {{
    qBtn.addEventListener("click", function () {{
      qBtn.parentElement.classList.toggle("open");
    }});
  }});

  const progressBar = document.getElementById("readProgress");
  const topBtn = document.getElementById("backToTop");
  window.addEventListener("scroll", function () {{
    const y = window.scrollY;
    if (topBtn) topBtn.style.display = y > 280 ? "block" : "none";
    if (progressBar) {{
      const h = document.documentElement.scrollHeight - window.innerHeight;
      progressBar.style.width = h > 0 ? Math.min(100, (y / h) * 100) + "%" : "0%";
    }}
  }});
  if (topBtn) {{
    topBtn.addEventListener("click", function () {{ window.scrollTo({{ top: 0, behavior: "smooth" }}); }});
  }}

  const shareBtn = document.getElementById("shareLinkBtn");
  if (shareBtn) {{
    shareBtn.addEventListener("click", function () {{
      if (navigator.clipboard) {{
        navigator.clipboard.writeText(window.location.href);
        shareBtn.textContent = "Copied!";
        setTimeout(function () {{ shareBtn.textContent = "Copy Link"; }}, 1600);
      }}
    }});
  }}
  document.querySelectorAll(".copy-code-btn").forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      const code = btn.parentElement.querySelector("code");
      if (code && navigator.clipboard) {{
        navigator.clipboard.writeText(code.textContent);
        btn.textContent = "Copied!";
        setTimeout(function () {{ btn.textContent = "Copy"; }}, 1600);
      }}
    }});
  }});

  // Magic Prompt Builder
  const mpbInput = document.getElementById("mpbInput");
  const mpbBtn = document.getElementById("mpbStarBtn");
  const mpbOut = document.getElementById("pbOutText");
  const pbCopy = document.getElementById("pbCopyBtn");

  function craftMagicPrompt(raw) {{
    const text = raw.trim();
    if (!text) {{
      return "Type your idea or task in the box above, then click the shining star to generate a clean, ready-to-use prompt.";
    }}
    const l = text.toLowerCase();
    if (/(email|mail|reply|boss|client|leave|follow up|apology|cold)/.test(l)) {{
      return "Act as an experienced communicator.\\n\\nTask: Write a clear, natural email for this situation:\\n\"" + text + "\"\\n\\nRules:\\n- Keep it under 130 words\\n- Sound polite, direct, and human (no corporate clichés)\\n- End with one clear next step\\n- Give me 2 subject line options.";
    }}
    if (/(resume|cv|cover letter|job|interview|linkedin)/.test(l)) {{
      return "Act as a senior hiring manager and career coach.\\n\\nTask: Help me with this career request:\\n\"" + text + "\"\\n\\nRules:\\n- Focus on measurable outcomes and strong action verbs\\n- Never invent fake numbers (use [Add Metric] where needed)\\n- Keep language crisp, ATS-friendly, and free of buzzwords.";
    }}
    if (/(excel|sheet|formula|python|code|script|sql|html|css|js|bug|debug)/.test(l)) {{
      return "Act as a senior software and spreadsheet engineer.\\n\\nTask: Solve this accurately:\\n\"" + text + "\"\\n\\nRules:\\n- Give the exact working formula or clean code first\\n- Explain how it works in 3 short bullet points\\n- Point out 1 common edge case or mistake to avoid.";
    }}
    if (/(youtube|video|reel|blog|article|script|post|caption|tweet|thread)/.test(l)) {{
      return "Act as a sharp content editor.\\n\\nTask: Create engaging material for:\\n\"" + text + "\"\\n\\nRules:\\n- Start with a strong hook in the very first sentence\\n- Use short paragraphs and concrete examples\\n- Ban generic AI words (delve, tapestry, elevate, game-changer, unlock).";
    }}
    if (/(study|exam|notes|summarize|summary|pdf|learn|explain|homework)/.test(l)) {{
      return "Act as a patient, clear tutor.\\n\\nTask: Teach or summarize this topic:\\n\"" + text + "\"\\n\\nRules:\\n- Explain in plain English with one real-world example\\n- Break it into 5 quick bullet takeaways\\n- End with 3 short self-test questions so I can check my understanding.";
    }}
    return "Act as a practical domain expert.\\n\\nGoal: \"" + text + "\"\\n\\nPlease deliver:\\n1. A clear, step-by-step plan or direct answer\\n2. Concrete examples I can apply immediately\\n3. Any common pitfalls to avoid\\n\\nStyle: Direct, plain English, zero fluff or generic buzzwords.";
  }}

  if (mpbBtn && mpbInput && mpbOut) {{
    mpbBtn.addEventListener("click", function () {{
      const txt = mpbInput.value;
      mpbOut.textContent = "✨ Crafting your prompt...";
      setTimeout(function () {{
        mpbOut.textContent = craftMagicPrompt(txt);
      }}, 260);
    }});
  }}
  if (pbCopy && mpbOut) {{
    pbCopy.addEventListener("click", function () {{
      if (navigator.clipboard) {{
        navigator.clipboard.writeText(mpbOut.textContent);
        pbCopy.textContent = "Copied!";
        setTimeout(function () {{ pbCopy.textContent = "Copy Prompt"; }}, 1600);
      }}
    }});
  }}
}})();
"""


def render_layout(
    cfg: dict,
    title: str,
    description: str,
    canonical: str,
    body_html: str,
    version: int,
    og_type: str = "website",
    base_path: str = "",
    schema_json: str = "",
) -> str:
    site_name = html.escape(cfg["site_name"])
    safe_title = html.escape(title)
    safe_desc = html.escape(description)
    year = dt.date.today().year
    home_href = f"{base_path}/" if base_path else "/"
    ga_id = cfg.get("ga_id", "").strip()
    adsense_id = cfg.get("adsense_id", "").strip()
    ga_tag = ""
    if ga_id:
        ga_tag = (
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={html.escape(ga_id)}"></script>\n'
            f'  <script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}'
            f'gtag("js",new Date());gtag("config","{html.escape(ga_id)}");</script>'
        )
    adsense_tag = ""
    if adsense_id:
        adsense_tag = (
            f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={html.escape(adsense_id)}" '
            f'crossorigin="anonymous"></script>'
        )
    return f"""<!DOCTYPE html>
<html lang="{html.escape(cfg.get('language', 'en'))}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title}</title>
  <meta name="description" content="{safe_desc}" />
  <link rel="canonical" href="{html.escape(canonical)}" />
  <link rel="icon" type="image/svg+xml" href="{base_path}/favicon.svg" />
  <meta property="og:type" content="{og_type}" />
  <meta property="og:title" content="{safe_title}" />
  <meta property="og:description" content="{safe_desc}" />
  <meta property="og:url" content="{html.escape(canonical)}" />
  <meta property="og:site_name" content="{site_name}" />
  <meta name="twitter:card" content="summary_large_image" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet" />
  <link rel="alternate" type="application/rss+xml" title="{site_name} RSS" href="{base_path}/rss.xml" />
  <link rel="stylesheet" href="{base_path}/style.css?v={version}" />
  {ga_tag}
  {adsense_tag}
  {f'<script type="application/ld+json">{schema_json}</script>' if schema_json else ''}
</head>
<body>
  <div class="read-progress" id="readProgress"></div>
  <div class="top-accent-line"></div>
  <header>
    <div class="container nav-inner">
      <a class="brand" href="{home_href}">
        <span class="brand-logo">&#10022;</span>
        <span class="brand-text">
          <span class="brand-title">{site_name}</span>
          <span class="brand-sub">AI Tools &bull; Prompts &bull; Workflows</span>
        </span>
      </a>
      <nav class="nav-center">
        <a class="nav-pill active" href="{home_href}">Home</a>
        <a class="nav-pill" href="{home_href}#finder">Tool Finder</a>
        <a class="nav-pill" href="{home_href}#magic-prompt">✨ Magic Prompt</a>
        <a class="nav-pill" href="{home_href}#library">Guides</a>
        <a class="nav-pill" href="{base_path}/about.html">About</a>
      </nav>
      <div class="nav-right">
        <button class="icon-btn" id="themeToggle" type="button" aria-label="Toggle theme">🌙 Dark</button>
        <a class="btn-blue-pill" href="{home_href}#library">Explore Guides &rarr;</a>
      </div>
    </div>
  </header>
  {body_html}
  <button class="top-btn" id="backToTop" type="button" aria-label="Back to top">&uarr;</button>
  <footer>
    <div class="container">
      <div class="footer-grid">
        <div>
          <div class="footer-brand">&#10022; {site_name}</div>
          <p style="margin:0;max-width:340px;">{html.escape(cfg['description'])}</p>
        </div>
        <div class="footer-col">
          <h4>Popular Guides</h4>
          <a href="{base_path}/posts/best-free-ai-tools-for-productivity.html">🤖 7 Free AI Tools</a>
          <a href="{base_path}/posts/perplexity-vs-chatgpt-for-research.html">🔍 Perplexity vs ChatGPT</a>
          <a href="{base_path}/posts/chatgpt-prompts-for-resume-and-cover-letter.html">📝 Resume Prompts</a>
          <a href="{base_path}/posts/automate-gmail-and-sheets-with-ai.html">⚡ Gmail &amp; Sheets Flow</a>
        </div>
        <div class="footer-col">
          <h4>Site &amp; Legal</h4>
          <a href="{base_path}/about.html">About Us</a>
          <a href="{base_path}/contact.html">Contact</a>
          <a href="{base_path}/privacy-policy.html">Privacy Policy</a>
          <a href="{base_path}/affiliate-disclosure.html">Affiliate Disclosure</a>
        </div>
      </div>
      <div class="footer-bottom">
        <span>&copy; {year} {site_name}. All rights reserved.</span>
        <span>Practical AI Workflows &bull; Built for Everyday Readers</span>
      </div>
    </div>
  </footer>
  <script src="{base_path}/app.js?v={version}"></script>
</body>
</html>
"""


def main() -> None:
    cfg = load_config()
    version = int(time.time())
    base_url = cfg["base_url"].rstrip("/")
    base_path = urlparse(base_url).path.rstrip("/")
    home_href = f"{base_path}/" if base_path else "/"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "posts").mkdir(parents=True, exist_ok=True)

    (OUT_DIR / "favicon.svg").write_text(favicon_svg(), encoding="utf-8")
    (OUT_DIR / "style.css").write_text(build_css(), encoding="utf-8")
    (OUT_DIR / "app.js").write_text(build_js(base_path), encoding="utf-8")
    if IMAGES_DIR.exists():
        dest_images = OUT_DIR / "images"
        if dest_images.exists():
            shutil.rmtree(dest_images)
        shutil.copytree(IMAGES_DIR, dest_images)

    today_iso = dt.date.today().isoformat()
    posts: list[dict] = []
    if POSTS_DIR.exists():
        for md_file in sorted(POSTS_DIR.glob("*.md")):
            raw = md_file.read_text(encoding="utf-8")
            meta, body = parse_frontmatter(raw)
            slug = meta.get("slug") or md_file.stem
            title = meta.get("title") or slug.replace("-", " ").title()
            date_str = meta.get("date") or today_iso
            if date_str > today_iso:
                print(f"Skipping scheduled post ({date_str}): {md_file.name}")
                continue
            desc = meta.get("description") or cfg["description"]
            category = meta.get("category") or "Guides"
            read_mins = estimate_reading_time(body)
            url_path = f"/posts/{slug}.html"
            posts.append(
                {
                    "slug": slug,
                    "title": title,
                    "date": date_str,
                    "description": desc,
                    "category": category,
                    "read_mins": read_mins,
                    "url": url_path,
                    "body": body,
                }
            )

    posts.sort(key=lambda p: p["date"], reverse=True)

    for idx, p in enumerate(posts):
        content_html, toc = md_to_html(p["body"], base_path)
        toc_html = ""
        if len(toc) >= 2:
            toc_links = "".join(
                f'<li><a href="#{html.escape(anchor)}">{html.escape(text)}</a></li>'
                for anchor, text in toc
            )
            toc_html = f'<nav class="toc-box"><strong>In This Guide</strong><ul>{toc_links}</ul></nav>'

        related_cards = []
        for r_idx, other in enumerate(posts):
            if other["slug"] == p["slug"]:
                continue
            top_cls = ACCENT_CLASSES[r_idx % 3]
            related_cards.append(
                f"""<article class="hub-card {top_cls}">
  <div>
    <div class="hub-top">
      <span class="emoji-badge eb-{r_idx % 3}">{category_emoji(other['category'])}</span>
      <span class="mono-tag">{other['read_mins']} MIN</span>
    </div>
    <h3><a href="{base_path}{other['url']}">{html.escape(other['title'])}</a></h3>
    <p>{html.escape(other['description'])}</p>
  </div>
  <a class="pill-cta bg-ink" href="{base_path}{other['url']}">Read Guide &rarr;</a>
</article>"""
            )
            if len(related_cards) >= 2:
                break

        author_name = html.escape(cfg.get("author", cfg["site_name"]))
        author_bio = html.escape(cfg.get("author_bio", ""))
        article_html = f"""<main class="container" style="padding-bottom: 48px;">
  <div class="article-wrap">
    <article class="article-card">
      <div class="article-top-bar">
        <div class="breadcrumb"><a href="{home_href}">Home</a> &rsaquo; {category_emoji(p['category'])} {html.escape(p['category'])}</div>
        <button class="share-btn" id="shareLinkBtn" type="button">Copy Link</button>
      </div>
      <span class="sec-tag tag-blue">{category_emoji(p['category'])} {html.escape(p['category'])}</span>
      <h1>{html.escape(p['title'])}</h1>
      <div class="meta">Updated {html.escape(p['date'])} &bull; {p['read_mins']} min read &bull; {author_name}</div>
      <div class="disclosure">{html.escape(cfg.get('affiliate_notice', ''))}</div>
      {toc_html}
      {content_html}
      <div class="author-box">
        <strong>{author_name}</strong>
        <p style="margin:0;color:var(--slate);">{author_bio}</p>
      </div>
    </article>
    <h2 style="margin:0 0 16px;">Keep Reading</h2>
    <div class="grid-2">{''.join(related_cards)}</div>
  </div>
</main>"""

        article_schema = json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "Article",
                "headline": p["title"],
                "description": p["description"],
                "datePublished": p["date"],
                "author": {"@type": "Organization", "name": cfg.get("author", cfg["site_name"])},
                "mainEntityOfPage": f"{base_url}{p['url']}",
            }
        )
        full_html = render_layout(
            cfg,
            title=f"{p['title']} | {cfg['site_name']}",
            description=p["description"],
            canonical=f"{base_url}{p['url']}",
            body_html=article_html,
            version=version,
            og_type="article",
            base_path=base_path,
            schema_json=article_schema,
        )
        (OUT_DIR / "posts" / f"{p['slug']}.html").write_text(full_html, encoding="utf-8")

    cat_counts: dict[str, int] = {}
    for p in posts:
        cat_counts[p["category"]] = cat_counts.get(p["category"], 0) + 1
    cat_pills = [f'<button class="cat-pill active" type="button" data-cat="all">✨ All ({len(posts)})</button>']
    for c, cnt in cat_counts.items():
        cat_pills.append(
            f'<button class="cat-pill" type="button" data-cat="{html.escape(c.lower())}">{category_emoji(c)} {html.escape(c)} ({cnt})</button>'
        )

    cards = []
    cta_colors = ["bg-blue", "bg-green", "bg-red"]
    for idx, p in enumerate(posts):
        top_cls = ACCENT_CLASSES[idx % 3]
        btn_cls = cta_colors[idx % 3]
        cards.append(
            f"""<article class="hub-card {top_cls}" data-cat="{html.escape(p['category'].lower())}">
  <div>
    <div class="hub-top">
      <span class="emoji-badge eb-{idx % 3}">{category_emoji(p['category'])}</span>
      <span class="mono-tag">{html.escape(p['category'].upper())} &bull; {p['read_mins']}M</span>
    </div>
    <h3><a href="{base_path}{p['url']}">{html.escape(p['title'])}</a></h3>
    <p>{html.escape(p['description'])}</p>
  </div>
  <a class="pill-cta {btn_cls}" href="{base_path}{p['url']}">Read Guide &rarr;</a>
</article>"""
        )

    index_body = f"""<section class="hero-band">
  <div class="container hero-grid">
    <div class="hero-left">
      <div class="status-pill">
        <span class="status-dot"></span>
        <span>Free AI Workflows &bull; Tested Prompts &bull; Zero Hype</span>
      </div>
      <h1>Use Everyday AI with <span class="hl-blue">Practical Clarity</span> &amp; Real Speed.</h1>
      <p class="hero-sub">Simple tool comparisons, copy-paste prompts, and no-code automations that save hours every week—no technical background needed.</p>
      <div class="hero-ctas">
        <a class="cta-primary" href="#library">Browse All Guides &rarr;</a>
        <a class="cta-green" href="#finder">🎯 15s Tool Finder</a>
      </div>
      <div class="tracks-row">
        <span class="track-chip">🔍 Research</span>
        <span class="track-chip">✍️ Writing</span>
        <span class="track-chip">🎓 Study</span>
        <span class="track-chip">⚡ Automation</span>
        <span class="track-chip">📝 Prompts</span>
      </div>
    </div>
    <div class="hero-art">
      {ai_hero_svg()}
    </div>
  </div>
</section>

<section id="finder" class="band-ivory">
  <div class="container">
    <div class="sec-header">
      <span class="sec-tag tag-green">🎯 Quick Match</span>
      <h2>Find Your Right AI Tool in 15 Seconds</h2>
      <p>Pick what you want to get done today and jump straight to the right guide.</p>
    </div>
    <div class="finder-box">
      <div class="finder-label">Choose Your Goal</div>
      <div class="finder-row-4">
        <button class="f-btn active-dark" type="button" data-goal="research">🔍 Research &amp; Facts</button>
        <button class="f-btn" type="button" data-goal="writing">✍️ Writing &amp; Resumes</button>
        <button class="f-btn" type="button" data-goal="study">🎓 Study &amp; PDFs</button>
        <button class="f-btn" type="button" data-goal="automation">⚡ Automate Tasks</button>
      </div>
      <div class="finder-result">
        <div>
          <h3 id="finderTitle">🔍 Perplexity + ChatGPT Workflow</h3>
          <p id="finderDesc">Start with Perplexity for cited live facts, then use ChatGPT to structure your summary.</p>
        </div>
        <a class="btn-blue-pill" id="finderLink" href="{base_path}/posts/perplexity-vs-chatgpt-for-research.html">Open Guide &rarr;</a>
      </div>
    </div>
  </div>
</section>

<section id="library" class="band-white">
  <div class="container">
    <div class="sec-header">
      <span class="sec-tag tag-blue">📚 Guides &amp; Playbooks</span>
      <h2>Latest AI Tutorials &amp; Prompts</h2>
      <p>Filter by category or search any tool or topic.</p>
    </div>
    <div class="filter-bar">
      <div class="filter-pills">{''.join(cat_pills)}</div>
      <input class="search-pill" id="postSearch" type="search" placeholder="Search tools, prompts..." aria-label="Search guides" />
    </div>
    <div class="grid-3" id="postGrid">
      {''.join(cards)}
    </div>
    <p id="noResults" style="display:none;text-align:center;color:var(--muted);">No matching guides found. Try another keyword.</p>
  </div>
</section>

<section id="magic-prompt" class="band-ivory">
  <div class="container">
    <div class="sec-header">
      <span class="sec-tag tag-blue">✨ Free Smart Tool</span>
      <h2>Magic Prompt Builder</h2>
      <p>Write what you need in plain words, click the shining star, and get a structured prompt ready for ChatGPT, Claude, or Gemini.</p>
    </div>
    <div class="finder-box mpb-wrap">
      <div>
        <label class="finder-label" for="mpbInput">1. What Do You Need Help With?</label>
        <textarea class="mpb-input" id="mpbInput" placeholder="e.g. Write a polite email asking my client for feedback, or create a Google Sheets formula to sum monthly expenses..."></textarea>
      </div>
      <div class="mpb-star-row">
        <button class="magic-star-btn" id="mpbStarBtn" type="button">
          <span class="magic-star-icon">&#10024;</span>
          <span>Generate Magic Prompt</span>
        </button>
      </div>
      <div>
        <div class="finder-label">2. Your Ready-to-Use Prompt</div>
        <div class="pb-output">
          <button class="pb-copy" id="pbCopyBtn" type="button">Copy Prompt</button>
          <span id="pbOutText">Type anything above and click the shining star to craft a sharp, buzzword-free prompt.</span>
        </div>
      </div>
    </div>
  </div>
</section>

<section class="band-white">
  <div class="container">
    <div class="sec-header">
      <span class="sec-tag tag-red">💡 Quick Answers</span>
      <h2>Frequently Asked Questions</h2>
    </div>
    <div class="faq-item open">
      <button class="faq-q" type="button"><span>Do I need paid AI subscriptions for these workflows?</span><span>+</span></button>
      <div class="faq-a">No. Every guide prioritizes free plans (Perplexity Free, ChatGPT Free, Google NotebookLM, and Make.com's free tier).</div>
    </div>
    <div class="faq-item">
      <button class="faq-q" type="button"><span>Do I need coding skills to automate Gmail or Sheets?</span><span>+</span></button>
      <div class="faq-a">Not at all. All automation guides use visual drag-and-drop steps anyone can set up in 10 minutes.</div>
    </div>
  </div>
</section>"""

    site_schema = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": cfg["site_name"],
            "url": f"{base_url}/",
            "description": cfg["description"],
        }
    )
    (OUT_DIR / "index.html").write_text(
        render_layout(
            cfg,
            title=f"{cfg['site_name']} - {cfg['tagline']}",
            description=cfg["description"],
            canonical=f"{base_url}/",
            body_html=index_body,
            version=version,
            base_path=base_path,
            schema_json=site_schema,
        ),
        encoding="utf-8",
    )

    page_urls: list[str] = ["/"]
    if PAGES_DIR.exists():
        for md_file in sorted(PAGES_DIR.glob("*.md")):
            raw = md_file.read_text(encoding="utf-8")
            meta, body = parse_frontmatter(raw)
            slug = meta.get("slug") or md_file.stem
            title = meta.get("title") or slug.replace("-", " ").title()
            desc = meta.get("description") or cfg["description"]
            page_html, _ = md_to_html(body, base_path)
            body_html = f'<main class="container" style="padding-bottom:48px;"><div class="article-wrap"><article class="article-card"><h1>{html.escape(title)}</h1>{page_html}</article></div></main>'
            url_path = f"/{slug}.html"
            (OUT_DIR / f"{slug}.html").write_text(
                render_layout(
                    cfg,
                    title=f"{title} | {cfg['site_name']}",
                    description=desc,
                    canonical=f"{base_url}{url_path}",
                    body_html=body_html,
                    version=version,
                    base_path=base_path,
                ),
                encoding="utf-8",
            )
            page_urls.append(url_path)

    (OUT_DIR / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {base_url}/sitemap.xml\n",
        encoding="utf-8",
    )

    url_entries = []
    for u in page_urls:
        url_entries.append(f"  <url><loc>{base_url}{u}</loc></url>")
    for p in posts:
        url_entries.append(f"  <url><loc>{base_url}{p['url']}</loc><lastmod>{p['date']}</lastmod></url>")
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(url_entries)
        + "\n</urlset>\n"
    )
    (OUT_DIR / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")

    rss_items = []
    for p in posts[:20]:
        rss_items.append(
            f"""  <item>
    <title>{html.escape(p['title'])}</title>
    <link>{base_url}{p['url']}</link>
    <description>{html.escape(p['description'])}</description>
    <pubDate>{p['date']}</pubDate>
  </item>"""
        )
    rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
  <title>{html.escape(cfg['site_name'])}</title>
  <link>{base_url}/</link>
  <description>{html.escape(cfg['description'])}</description>
{chr(10).join(rss_items)}
</channel>
</rss>
"""
    (OUT_DIR / "rss.xml").write_text(rss_xml, encoding="utf-8")
    print(f"Built {len(posts)} posts and {len(page_urls) - 1} pages into {OUT_DIR}")


if __name__ == "__main__":
    main()
