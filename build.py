"""Zero-dependency static site generator styled after clean institutional tech portals.

Reads Markdown files from `posts/` and `pages/`, applies `config.json`,
and outputs complete static HTML, CSS, JS, `sitemap.xml`, `robots.txt`, and `rss.xml`
into `docs/` (ready for GitHub Pages or Cloudflare Pages).
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).parent
CONFIG_PATH = ROOT / "config.json"
POSTS_DIR = ROOT / "posts"
PAGES_DIR = ROOT / "pages"
OUT_DIR = ROOT / "docs"

ACCENT_CLASSES = ["top-blue", "top-green", "top-purple"]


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
    escaped = re.sub(
        r"!\[([^\]]*)\]\(([^)]+)\)",
        r'<img src="\2" alt="\1" loading="lazy" />',
        escaped,
    )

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
  --purple: #7C3AED;
  --purple-soft: #F5F3FF;
  --red: #DC2626;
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
  --blue-soft: rgba(37, 99, 235, 0.16);
  --green-soft: rgba(5, 150, 105, 0.16);
  --purple-soft: rgba(124, 58, 237, 0.16);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: var(--ink);
  background: var(--ivory);
  line-height: 1.65;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--blue); text-decoration: none; }
a:hover { text-decoration: underline; }
.mono { font-family: "JetBrains Mono", ui-monospace, monospace; }
h1, h2, h3, h4, h5, h6, .brand-title, .preview-title, .metric-val {
  font-family: "Plus Jakarta Sans", "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}
.container { max-width: 1200px; margin: 0 auto; padding: 0 24px; }
.article-wrap { max-width: 820px; margin: 0 auto; }

.read-progress {
  position: fixed; top: 0; left: 0; height: 3px; width: 0%;
  background: linear-gradient(90deg, var(--blue), var(--green), var(--purple));
  z-index: 120;
}

/* Top Gradient Promo Bar */
.promo-bar {
  background: linear-gradient(90deg, #0B1220 0%, #0F2942 52%, #064E3B 100%);
  color: #FFFFFF;
  font-size: 0.82rem;
  padding: 9px 16px;
}
.promo-inner {
  max-width: 1200px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  flex-wrap: wrap;
  position: relative;
}
.promo-badge {
  background: #FACC15;
  color: #0B1120;
  font-weight: 800;
  font-size: 0.7rem;
  padding: 2px 8px;
  border-radius: 999px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.promo-cta {
  background: #FFFFFF;
  color: #0B1120;
  font-weight: 700;
  padding: 4px 12px;
  border-radius: 999px;
  font-size: 0.78rem;
}
.promo-cta:hover { background: #E2E8F0; text-decoration: none; }
.promo-close {
  position: absolute;
  right: 0;
  background: transparent;
  border: 0;
  color: #94A3B8;
  font-size: 1.1rem;
  cursor: pointer;
}

/* Sticky White Translucent Header */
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
  height: 68px;
  gap: 16px;
}
.brand { display: flex; flex-direction: column; line-height: 1.05; }
.brand:hover { text-decoration: none; }
.brand-title {
  font-weight: 900;
  font-size: 1.08rem;
  letter-spacing: -0.02em;
  color: var(--blue);
  text-transform: uppercase;
}
.brand-sub {
  font-size: 0.64rem;
  font-weight: 700;
  letter-spacing: 0.14em;
  color: var(--muted);
  text-transform: uppercase;
  margin-top: 2px;
}
.nav-center { display: flex; align-items: center; gap: 6px; }
.nav-pill {
  color: var(--slate);
  font-size: 0.88rem;
  font-weight: 600;
  padding: 7px 13px;
  border-radius: 999px;
  transition: all 0.15s ease;
}
.nav-pill:hover { background: var(--surface-alt); color: var(--ink); text-decoration: none; }
.nav-pill.active { background: var(--blue-soft); color: var(--blue); font-weight: 700; }

.nav-right { display: flex; align-items: center; gap: 10px; }
.icon-btn {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--slate);
  border-radius: 999px;
  padding: 6px 11px;
  font-size: 0.8rem;
  font-weight: 700;
  cursor: pointer;
  font-family: inherit;
}
.icon-btn:hover { border-color: var(--blue); color: var(--blue); }
.btn-green-pill {
  background: var(--green);
  color: #FFFFFF;
  font-size: 0.82rem;
  font-weight: 700;
  padding: 7px 14px;
  border-radius: 999px;
  white-space: nowrap;
}
.btn-green-pill:hover { background: #047857; text-decoration: none; }
.btn-blue-pill {
  background: var(--blue);
  color: #FFFFFF;
  font-size: 0.82rem;
  font-weight: 700;
  padding: 8px 16px;
  border-radius: 999px;
  white-space: nowrap;
}
.btn-blue-pill:hover { background: #003E99; text-decoration: none; }

/* Hero Section with Graph-Paper Grid */
.hero-band {
  background-color: var(--white);
  background-image:
    linear-gradient(to right, rgba(148, 163, 184, 0.12) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(148, 163, 184, 0.12) 1px, transparent 1px);
  background-size: 32px 32px;
  border-bottom: 1px solid var(--border);
  padding: 52px 0 56px;
}
.hero-grid {
  display: grid;
  grid-template-columns: 1.18fr 0.92fr;
  gap: 36px;
  align-items: center;
}
.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: var(--surface);
  border: 1px solid var(--border);
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--slate);
  margin-bottom: 18px;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
}
.status-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--green); }
.status-tag {
  background: var(--purple-soft);
  color: var(--purple);
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 0.72rem;
}
.hero-left h1 {
  margin: 0 0 16px;
  font-size: clamp(2rem, 3.8vw, 3.15rem);
  font-weight: 900;
  line-height: 1.08;
  letter-spacing: -0.035em;
  color: var(--ink);
}
.hl-blue {
  color: var(--blue);
  text-decoration: underline;
  text-decoration-color: rgba(0, 82, 204, 0.28);
  text-decoration-thickness: 5px;
  text-underline-offset: 6px;
}
.hero-sub {
  margin: 0 0 24px;
  color: var(--slate);
  font-size: 1.04rem;
  max-width: 560px;
}
.hero-ctas { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 24px; }
.cta-primary {
  background: var(--blue);
  color: #fff;
  font-weight: 700;
  padding: 12px 22px;
  border-radius: 12px;
  font-size: 0.92rem;
  box-shadow: 0 8px 20px rgba(0, 82, 204, 0.22);
}
.cta-primary:hover { background: #003E99; text-decoration: none; }
.cta-purple {
  background: var(--purple-soft);
  color: var(--purple);
  border: 1px solid rgba(124, 58, 237, 0.25);
  font-weight: 700;
  padding: 12px 18px;
  border-radius: 12px;
  font-size: 0.92rem;
}
.cta-purple:hover { text-decoration: none; filter: brightness(0.97); }
.cta-outline {
  background: var(--surface);
  color: var(--ink);
  border: 1px solid var(--border);
  font-weight: 700;
  padding: 12px 18px;
  border-radius: 12px;
  font-size: 0.92rem;
}
.cta-outline:hover { border-color: var(--blue); text-decoration: none; }

.metrics-box {
  background: var(--ivory);
  border: 1px solid var(--border);
  border-radius: 14px;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  padding: 14px 18px;
  margin-bottom: 18px;
}
.metric-item { padding: 0 12px; }
.metric-item + .metric-item { border-left: 1px solid var(--border); }
.metric-val { font-size: 1.35rem; font-weight: 900; line-height: 1.15; }
.metric-val.blue { color: var(--blue); }
.metric-val.purple { color: var(--purple); }
.metric-lbl { font-size: 0.76rem; color: var(--muted); font-weight: 600; margin-top: 2px; }

.tracks-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 0.78rem; }
.tracks-lbl { font-weight: 700; color: var(--muted); letter-spacing: 0.06em; }
.track-chip {
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--slate);
  padding: 4px 10px;
  border-radius: 8px;
  font-weight: 600;
}

/* Right Interactive Preview Card */
.preview-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-top: 4px solid var(--green);
  border-radius: 20px;
  padding: 22px 24px;
  box-shadow: 0 20px 44px rgba(15, 23, 42, 0.08);
}
.seg-tabs {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 6px;
  background: var(--surface-alt);
  padding: 4px;
  border-radius: 12px;
  margin-bottom: 18px;
}
.seg-tab {
  border: 0;
  background: transparent;
  color: var(--slate);
  font-weight: 700;
  font-size: 0.76rem;
  padding: 8px 4px;
  border-radius: 9px;
  cursor: pointer;
  font-family: inherit;
}
.seg-tab.active { background: var(--green); color: #FFFFFF; }
.preview-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.save-badge {
  background: var(--green-soft);
  color: var(--green);
  font-size: 0.72rem;
  font-weight: 800;
  padding: 3px 10px;
  border-radius: 999px;
}
.preview-title { margin: 4px 0 6px; font-size: 1.45rem; font-weight: 900; letter-spacing: -0.02em; }
.preview-sub { margin: 0 0 14px; font-size: 0.88rem; color: var(--muted); }
.scope-box {
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px 14px;
  margin-bottom: 14px;
}
.scope-lbl { font-size: 0.7rem; font-weight: 800; color: var(--muted); letter-spacing: 0.06em; margin-bottom: 6px; }
.scope-bar { height: 7px; border-radius: 999px; background: var(--border); overflow: hidden; margin-bottom: 6px; }
.scope-fill { height: 100%; width: 92%; background: linear-gradient(90deg, var(--blue), var(--purple)); border-radius: 999px; }
.check-list { list-style: none; padding: 0; margin: 0 0 18px; }
.check-list li {
  display: flex; align-items: center; gap: 9px; font-size: 0.86rem; color: var(--slate); margin-bottom: 7px; font-weight: 500;
}
.check-dot {
  width: 18px; height: 18px; border-radius: 50%; background: var(--green-soft); color: var(--green);
  display: inline-flex; align-items: center; justify-content: center; font-size: 0.72rem; font-weight: 800; flex-shrink: 0;
}
.preview-cta {
  display: block;
  text-align: center;
  background: var(--green);
  color: #fff;
  font-weight: 800;
  padding: 13px;
  border-radius: 12px;
  font-size: 0.92rem;
}
.preview-cta:hover { background: #047857; text-decoration: none; }
.preview-foot { text-align: center; font-size: 0.74rem; color: var(--muted); margin-top: 10px; }

/* Alternating Bands */
.band-ivory { background: var(--ivory); padding: 56px 0; border-bottom: 1px solid var(--border); }
.band-white { background: var(--white); padding: 56px 0; border-bottom: 1px solid var(--border); }

.sec-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 26px;
}
.sec-tag {
  display: inline-block;
  font-size: 0.72rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  padding: 4px 10px;
  border-radius: 999px;
  margin-bottom: 8px;
}
.tag-purple { background: var(--purple-soft); color: var(--purple); }
.tag-blue { background: var(--blue-soft); color: var(--blue); }
.tag-green { background: var(--green-soft); color: var(--green); }
.sec-header h2 { margin: 0; font-size: clamp(1.5rem, 2.6vw, 2.05rem); font-weight: 900; letter-spacing: -0.025em; }
.sec-header p { margin: 4px 0 0; color: var(--muted); font-size: 0.95rem; }

/* 3-Column Color-Top Cards */
.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; }
.grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 18px; }
.grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 20px; }

.hub-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 24px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.03);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.hub-card:hover { transform: translateY(-3px); box-shadow: 0 14px 30px rgba(15, 23, 42, 0.08); }
.top-blue { border-top: 3px solid var(--blue); }
.top-green { border-top: 3px solid var(--green); }
.top-purple { border-top: 3px solid var(--purple); }
.hub-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
.hub-icon {
  width: 40px; height: 40px; border-radius: 10px; display: inline-flex; align-items: center; justify-content: center;
  font-weight: 800; font-size: 0.95rem;
}
.hi-blue { background: var(--blue-soft); color: var(--blue); }
.hi-green { background: var(--green-soft); color: var(--green); }
.hi-purple { background: var(--purple-soft); color: var(--purple); }
.mono-tag {
  font-family: "JetBrains Mono", monospace;
  font-size: 0.7rem;
  font-weight: 700;
  color: var(--muted);
  background: var(--surface-alt);
  padding: 3px 8px;
  border-radius: 6px;
}
.hub-card h3 { margin: 0 0 8px; font-size: 1.12rem; font-weight: 800; }
.hub-card h3 a { color: var(--ink); }
.hub-card h3 a:hover { color: var(--blue); text-decoration: none; }
.hub-card p { margin: 0 0 18px; color: var(--slate); font-size: 0.9rem; }
.pill-cta {
  display: block;
  text-align: center;
  padding: 10px 14px;
  border-radius: 999px;
  font-weight: 700;
  font-size: 0.84rem;
  color: #FFFFFF;
}
.pill-cta:hover { text-decoration: none; filter: brightness(0.94); }
.bg-blue { background: var(--blue); }
.bg-green { background: var(--green); }
.bg-purple { background: var(--purple); }
.bg-ink { background: #0F172A; }

/* 15-Second Finder Box */
.finder-box {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 20px;
  padding: 28px 30px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.04);
}
.finder-label { font-size: 0.74rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); margin-bottom: 10px; }
.finder-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 20px; }
.finder-row-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 22px; }
.f-btn {
  border: 1px solid var(--border);
  background: var(--surface-alt);
  color: var(--ink);
  padding: 11px 14px;
  border-radius: 12px;
  font-weight: 700;
  font-size: 0.86rem;
  cursor: pointer;
  font-family: inherit;
  text-align: left;
  transition: all 0.15s ease;
}
.f-btn:hover { border-color: var(--blue); }
.f-btn.active { background: var(--blue); color: #FFFFFF; border-color: var(--blue); }
.f-btn.active-dark { background: #0F172A; color: #FFFFFF; border-color: #0F172A; }

.finder-result {
  background: var(--ivory);
  border: 1px solid var(--border);
  border-left: 4px solid var(--green);
  border-radius: 14px;
  padding: 20px 22px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
}
.finder-result h3 { margin: 0 0 4px; font-size: 1.18rem; font-weight: 800; }
.finder-result p { margin: 0; color: var(--slate); font-size: 0.9rem; }

/* Directory Filter Bar */
.filter-bar {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 16px 18px;
  margin-bottom: 24px;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
}
.filter-pills { display: flex; flex-wrap: wrap; gap: 8px; }
.cat-pill {
  border: 1px solid var(--border);
  background: var(--surface-alt);
  color: var(--slate);
  padding: 6px 13px;
  border-radius: 999px;
  font-size: 0.82rem;
  font-weight: 700;
  cursor: pointer;
  font-family: inherit;
}
.cat-pill.active { background: var(--blue); color: #FFFFFF; border-color: var(--blue); }
.search-pill {
  border: 1px solid var(--border);
  background: var(--surface-alt);
  color: var(--ink);
  padding: 8px 16px;
  border-radius: 999px;
  font-size: 0.86rem;
  font-family: inherit;
  min-width: 240px;
  outline: none;
}
.search-pill:focus { border-color: var(--blue); }

/* 4-Step Blueprint */
.step-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 22px;
}
.step-num {
  display: inline-block;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 3px 10px;
  font-family: "JetBrains Mono", monospace;
  font-weight: 700;
  font-size: 0.78rem;
  color: var(--blue);
  margin-bottom: 12px;
}
.step-card h3 { margin: 0 0 8px; font-size: 1.05rem; font-weight: 800; }
.step-card p { margin: 0 0 14px; font-size: 0.88rem; color: var(--slate); }
.step-foot {
  border-top: 1px solid var(--border);
  padding-top: 10px;
  font-family: "JetBrains Mono", monospace;
  font-size: 0.74rem;
  color: var(--muted);
  font-weight: 700;
}

/* FAQ & Registry */
.faq-item {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  margin-bottom: 10px;
  overflow: hidden;
}
.faq-q {
  width: 100%;
  background: transparent;
  border: 0;
  padding: 16px 20px;
  text-align: left;
  font-family: inherit;
  font-size: 0.96rem;
  font-weight: 700;
  color: var(--ink);
  display: flex;
  justify-content: space-between;
  align-items: center;
  cursor: pointer;
}
.faq-a { padding: 0 20px 16px; color: var(--slate); font-size: 0.9rem; display: none; }
.faq-item.open .faq-a { display: block; }

.registry-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 20px;
  padding: 28px 32px;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 20px;
  margin-top: 28px;
}
.registry-form { display: flex; gap: 10px; flex-wrap: wrap; }
.registry-form input {
  padding: 11px 16px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface-alt);
  color: var(--ink);
  font-family: inherit;
  min-width: 240px;
}
.registry-form button {
  padding: 11px 22px;
  border-radius: 999px;
  border: 0;
  background: var(--green);
  color: #fff;
  font-weight: 700;
  cursor: pointer;
  font-family: inherit;
}

/* Article Page */
.article-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 20px;
  padding: 36px 40px;
  margin: 30px 0 40px;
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
code { font-family: "JetBrains Mono", monospace; }
.author-box {
  margin-top: 32px; padding: 18px 20px; background: var(--surface-alt);
  border: 1px solid var(--border); border-radius: 12px; font-size: 0.9rem;
}

/* Deep Navy-Black Footer */
footer { background: var(--footer-bg); color: #94A3B8; padding: 44px 0 32px; font-size: 0.86rem; }
.risk-banner {
  background: rgba(127, 29, 29, 0.22);
  border: 1px solid rgba(220, 38, 38, 0.4);
  border-radius: 14px;
  padding: 14px 18px;
  margin-bottom: 34px;
  color: #FCA5A5;
  font-size: 0.84rem;
}
.risk-banner strong { color: #FECACA; }
.footer-grid { display: grid; grid-template-columns: 1.6fr 1fr 1fr 1fr; gap: 28px; margin-bottom: 30px; }
.footer-brand { font-weight: 900; font-size: 1.05rem; color: #FFFFFF; letter-spacing: -0.02em; margin-bottom: 8px; }
.footer-pill {
  display: inline-block; background: #111827; border: 1px solid #1E293B; color: #CBD5E1;
  padding: 4px 10px; border-radius: 999px; font-size: 0.74rem; margin-top: 8px; margin-right: 6px;
}
.footer-col h4 { color: #FFFFFF; margin: 0 0 12px; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.06em; }
.footer-col a { display: block; color: #94A3B8; margin-bottom: 8px; }
.footer-col a:hover { color: #FFFFFF; text-decoration: none; }
.footer-bottom {
  border-top: 1px solid #1E293B;
  padding-top: 18px;
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  font-size: 0.8rem;
}
.top-btn {
  position: fixed; right: 20px; bottom: 20px; width: 42px; height: 42px; border-radius: 999px;
  border: 0; background: var(--blue); color: #fff; font-weight: 800; cursor: pointer; display: none; z-index: 70;
}

@media (max-width: 980px) {
  .hero-grid, .grid-4, .footer-grid { grid-template-columns: 1fr 1fr; }
  .grid-3 { grid-template-columns: 1fr 1fr; }
  .nav-center { display: none; }
}
@media (max-width: 680px) {
  .hero-grid, .grid-3, .grid-4, .grid-2, .finder-row, .finder-row-4, .footer-grid, .metrics-box { grid-template-columns: 1fr; }
  .metric-item + .metric-item { border-left: 0; border-top: 1px solid var(--border); padding-top: 10px; }
  .article-card { padding: 24px 18px; }
  .btn-green-pill { display: none; }
}
"""


def build_js(base_path: str) -> str:
    return f"""(function () {{
  // Promo bar close
  const promoClose = document.getElementById("promoClose");
  const promoBar = document.getElementById("promoBar");
  if (promoClose && promoBar) {{
    promoClose.addEventListener("click", function () {{ promoBar.style.display = "none"; }});
  }}

  // Dark / Light mode
  const root = document.documentElement;
  const themeBtn = document.getElementById("themeToggle");
  if (localStorage.getItem("site-theme") === "dark") root.setAttribute("data-theme", "dark");
  function syncTheme() {{
    if (!themeBtn) return;
    themeBtn.textContent = root.getAttribute("data-theme") === "dark" ? "Light" : "Dark";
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

  // Hero Stack Preview Switcher
  const stackData = {{
    research: {{
      badge: "100% FREE TIER",
      title: "Perplexity + Gemini",
      sub: "Verify specs, prices, and citations in seconds without 10 browser tabs.",
      scope: "Research & Fact-Checking Stack",
      pct: "92%",
      items: ["Live web links on every answer", "Side-by-side product comparisons", "Zero setup required"],
      cta: "Read Research Guide →",
      url: "{base_path}/posts/perplexity-vs-chatgpt-for-research.html"
    }},
    writing: {{
      badge: "HUMAN-SOUNDING",
      title: "ChatGPT + Clean Prompts",
      sub: "Turn rough bullet points into clear emails, resumes, and articles.",
      scope: "Writing & Resume Stack",
      pct: "88%",
      items: ["Copy-paste resume & cover letter prompts", "Buzzword-free editing checklist", "Works on free tier"],
      cta: "Open Prompt Guide →",
      url: "{base_path}/posts/chatgpt-prompts-for-resume-and-cover-letter.html"
    }},
    study: {{
      badge: "STUDENT PICK",
      title: "NotebookLM Study Hub",
      sub: "Upload your own PDFs and lecture notes—get answers grounded in your syllabus.",
      scope: "Study & Active Recall Stack",
      pct: "95%",
      items: ["Answers strictly from your uploaded PDFs", "Audio overview for commuting", "Instant active-recall flashcards"],
      cta: "Explore Study Stack →",
      url: "{base_path}/posts/ai-tools-for-students-studying.html"
    }},
    auto: {{
      badge: "NO-CODE",
      title: "Make.com + Gmail/Sheets",
      sub: "Save attachments, log leads, and send daily digests automatically.",
      scope: "Workflow Automation Stack",
      pct: "90%",
      items: ["1,000 free operations/month", "Visual drag-and-drop builder", "Zero coding needed"],
      cta: "See Automation Guide →",
      url: "{base_path}/posts/automate-gmail-and-sheets-with-ai.html"
    }}
  }};

  document.querySelectorAll(".seg-tab").forEach(function (tab) {{
    tab.addEventListener("click", function () {{
      document.querySelectorAll(".seg-tab").forEach(function (t) {{ t.classList.remove("active"); }});
      tab.classList.add("active");
      const d = stackData[tab.getAttribute("data-stack")];
      if (!d) return;
      document.getElementById("pvBadge").textContent = d.badge;
      document.getElementById("pvTitle").textContent = d.title;
      document.getElementById("pvSub").textContent = d.sub;
      document.getElementById("pvScope").textContent = d.scope;
      document.getElementById("pvFill").style.width = d.pct;
      document.getElementById("pvCta").textContent = d.cta;
      document.getElementById("pvCta").setAttribute("href", d.url);
      const ul = document.getElementById("pvList");
      ul.innerHTML = d.items.map(function (it) {{
        return '<li><span class="check-dot">&#10003;</span><span>' + it + '</span></li>';
      }}).join("");
    }});
  }});

  // 15-Second Tool Finder
  let fGoal = "research";
  const finderMap = {{
    research: {{
      title: "Recommended: Perplexity + ChatGPT Workflow",
      desc: "Start with Perplexity for cited live facts, then use ChatGPT to structure your summary.",
      url: "{base_path}/posts/perplexity-vs-chatgpt-for-research.html"
    }},
    writing: {{
      title: "Recommended: Human-Tone Writing & Resume Prompts",
      desc: "Copy-paste prompts to tailor resumes and strip out robotic AI buzzwords.",
      url: "{base_path}/posts/best-ai-writing-tools-without-robotic-tone.html"
    }},
    study: {{
      title: "Recommended: Google NotebookLM + Flashcard Prompts",
      desc: "Upload class PDFs for grounded Q&A and instant study flashcards—100% free.",
      url: "{base_path}/posts/ai-tools-for-students-studying.html"
    }},
    automation: {{
      title: "Recommended: Make.com No-Code Workflows",
      desc: "Connect Gmail, Google Drive, and Sheets in 10 minutes on the free tier.",
      url: "{base_path}/posts/automate-gmail-and-sheets-with-ai.html"
    }}
  }};

  document.querySelectorAll(".f-btn[data-level]").forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      document.querySelectorAll(".f-btn[data-level]").forEach(function (b) {{ b.classList.remove("active"); }});
      btn.classList.add("active");
    }});
  }});
  document.querySelectorAll(".f-btn[data-goal]").forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      document.querySelectorAll(".f-btn[data-goal]").forEach(function (b) {{ b.classList.remove("active-dark"); }});
      btn.classList.add("active-dark");
      fGoal = btn.getAttribute("data-goal") || "research";
      const res = finderMap[fGoal];
      if (res) {{
        document.getElementById("finderTitle").textContent = res.title;
        document.getElementById("finderDesc").textContent = res.desc;
        document.getElementById("finderLink").setAttribute("href", res.url);
      }}
    }});
  }});

  // Library Filter & Search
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

  // FAQ Accordion
  document.querySelectorAll(".faq-q").forEach(function (qBtn) {{
    qBtn.addEventListener("click", function () {{
      qBtn.parentElement.classList.toggle("open");
    }});
  }});

  // Scroll progress & Back to Top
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

  // Share & Copy buttons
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

  // Registry form feedback
  const regForm = document.getElementById("registryForm");
  if (regForm) {{
    regForm.addEventListener("submit", function (e) {{
      e.preventDefault();
      document.getElementById("registryMsg").textContent = "Registered! Bookmark this page or subscribe via RSS for new releases.";
      regForm.reset();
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
) -> str:
    site_name = html.escape(cfg["site_name"])
    safe_title = html.escape(title)
    safe_desc = html.escape(description)
    year = dt.date.today().year
    home_href = f"{base_path}/" if base_path else "/"
    return f"""<!DOCTYPE html>
<html lang="{html.escape(cfg.get('language', 'en'))}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title}</title>
  <meta name="description" content="{safe_desc}" />
  <link rel="canonical" href="{html.escape(canonical)}" />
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
</head>
<body>
  <div class="read-progress" id="readProgress"></div>
  <div class="promo-bar" id="promoBar">
    <div class="promo-inner">
      <span class="promo-badge">New</span>
      <span>Free 2026 AI Workflow Playbooks &amp; Copy-Paste Prompts Now Live</span>
      <a class="promo-cta" href="{home_href}#library">Explore Guides &rarr;</a>
      <button class="promo-close" id="promoClose" type="button" aria-label="Close">&times;</button>
    </div>
  </div>
  <header>
    <div class="container nav-inner">
      <a class="brand" href="{home_href}">
        <span class="brand-title">{site_name}</span>
        <span class="brand-sub">Research &bull; Workflows &bull; Prompts</span>
      </a>
      <nav class="nav-center">
        <a class="nav-pill active" href="{home_href}">Home</a>
        <a class="nav-pill" href="{home_href}#tools">Tools Hub</a>
        <a class="nav-pill" href="{home_href}#finder">Tool Finder</a>
        <a class="nav-pill" href="{home_href}#library">Library &amp; Guides</a>
        <a class="nav-pill" href="{base_path}/about.html">About</a>
      </nav>
      <div class="nav-right">
        <button class="icon-btn" id="themeToggle" type="button" aria-label="Toggle theme">Dark</button>
        <a class="btn-green-pill" href="{home_href}#tools">Free Stack</a>
        <a class="btn-blue-pill" href="{home_href}#library">Get Started &rarr;</a>
      </div>
    </div>
  </header>
  {body_html}
  <button class="top-btn" id="backToTop" type="button" aria-label="Back to top">&uarr;</button>
  <footer>
    <div class="container">
      <div class="risk-banner">
        <strong>Editorial &amp; AI Accuracy Notice:</strong> Software features, free tier limits, and pricing change frequently. Always verify current terms on the official tool website before subscribing.
      </div>
      <div class="footer-grid">
        <div>
          <div class="footer-brand">{site_name.upper()}</div>
          <p>{html.escape(cfg['description'])}</p>
          <span class="footer-pill">Free &amp; Tested Workflows</span>
          <span class="footer-pill">Zero Coding Needed</span>
        </div>
        <div class="footer-col">
          <h4>Guides</h4>
          <a href="{base_path}/posts/best-free-ai-tools-for-productivity.html">7 Free AI Tools</a>
          <a href="{base_path}/posts/perplexity-vs-chatgpt-for-research.html">Perplexity vs ChatGPT</a>
          <a href="{base_path}/posts/ai-tools-for-students-studying.html">Free AI Study Tools</a>
          <a href="{base_path}/posts/automate-gmail-and-sheets-with-ai.html">Gmail &amp; Sheets Automation</a>
        </div>
        <div class="footer-col">
          <h4>Prompt Lab</h4>
          <a href="{base_path}/posts/chatgpt-prompts-for-resume-and-cover-letter.html">Resume &amp; Cover Letters</a>
          <a href="{base_path}/posts/best-ai-writing-tools-without-robotic-tone.html">Human Writing Checklist</a>
          <a href="{home_href}#finder">15s Tool Finder</a>
          <a href="{base_path}/rss.xml">RSS Feed</a>
        </div>
        <div class="footer-col">
          <h4>Trust &amp; Legal</h4>
          <a href="{base_path}/about.html">About Us</a>
          <a href="{base_path}/contact.html">Contact</a>
          <a href="{base_path}/privacy-policy.html">Privacy Policy</a>
          <a href="{base_path}/affiliate-disclosure.html">Affiliate Disclosure</a>
        </div>
      </div>
      <div class="footer-bottom">
        <span>&copy; {year} {site_name}. All rights reserved.</span>
        <span>Independent AI Tool &amp; Workflow Guides</span>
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

    (OUT_DIR / "style.css").write_text(build_css(), encoding="utf-8")
    (OUT_DIR / "app.js").write_text(build_js(base_path), encoding="utf-8")

    posts: list[dict] = []
    if POSTS_DIR.exists():
        for md_file in sorted(POSTS_DIR.glob("*.md")):
            raw = md_file.read_text(encoding="utf-8")
            meta, body = parse_frontmatter(raw)
            slug = meta.get("slug") or md_file.stem
            title = meta.get("title") or slug.replace("-", " ").title()
            date_str = meta.get("date") or dt.date.today().isoformat()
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
      <span class="mono-tag">{html.escape(other['category'].upper())}</span>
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
        <div class="breadcrumb"><a href="{home_href}">Home</a> &rsaquo; {html.escape(p['category'])}</div>
        <button class="share-btn" id="shareLinkBtn" type="button">Copy Link</button>
      </div>
      <span class="sec-tag tag-blue">{html.escape(p['category'])}</span>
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
    <h2 style="margin:0 0 16px;">More Guides</h2>
    <div class="grid-2">{''.join(related_cards)}</div>
  </div>
</main>"""

        full_html = render_layout(
            cfg,
            title=f"{p['title']} | {cfg['site_name']}",
            description=p["description"],
            canonical=f"{base_url}{p['url']}",
            body_html=article_html,
            version=version,
            og_type="article",
            base_path=base_path,
        )
        (OUT_DIR / "posts" / f"{p['slug']}.html").write_text(full_html, encoding="utf-8")

    # Category counts
    cat_counts: dict[str, int] = {}
    for p in posts:
        cat_counts[p["category"]] = cat_counts.get(p["category"], 0) + 1
    cat_pills = [f'<button class="cat-pill active" type="button" data-cat="all">All Guides ({len(posts)})</button>']
    for c, cnt in cat_counts.items():
        cat_pills.append(
            f'<button class="cat-pill" type="button" data-cat="{html.escape(c.lower())}">{html.escape(c)} ({cnt})</button>'
        )

    cards = []
    cta_colors = ["bg-blue", "bg-green", "bg-purple"]
    for idx, p in enumerate(posts):
        top_cls = ACCENT_CLASSES[idx % 3]
        btn_cls = cta_colors[idx % 3]
        cards.append(
            f"""<article class="hub-card {top_cls}" data-cat="{html.escape(p['category'].lower())}">
  <div>
    <div class="hub-top">
      <span class="mono-tag">{html.escape(p['category'].upper())}</span>
      <span class="mono-tag">{p['read_mins']} MIN READ</span>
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
        <span>{len(posts)} Structured Guides &bull; Tested Workflows</span>
        <span class="status-tag">100% Free Access</span>
      </div>
      <h1>Master Everyday AI with <span class="hl-blue">Practical Clarity</span> &amp; Zero Hype.</h1>
      <p class="hero-sub">Step-by-step tutorials, free tool comparisons, and copy-paste prompts built to save real hours in your daily work and study.</p>
      <div class="hero-ctas">
        <a class="cta-primary" href="#library">Explore Guides &rarr;</a>
        <a class="cta-purple" href="#finder">15s Tool Finder</a>
        <a class="cta-outline" href="{base_path}/posts/chatgpt-prompts-for-resume-and-cover-letter.html">Copy-Paste Prompts</a>
      </div>
      <div class="metrics-box">
        <div class="metric-item"><div class="metric-val">{len(posts)}</div><div class="metric-lbl">Published Guides</div></div>
        <div class="metric-item"><div class="metric-val blue">100%</div><div class="metric-lbl">Free-Tier First</div></div>
        <div class="metric-item"><div class="metric-val purple">0 Code</div><div class="metric-lbl">Beginner Friendly</div></div>
      </div>
      <div class="tracks-row">
        <span class="tracks-lbl mono">TRACKS:</span>
        <span class="track-chip">Research</span>
        <span class="track-chip">Writing</span>
        <span class="track-chip">Study &amp; PDFs</span>
        <span class="track-chip">Automation</span>
        <span class="track-chip">Prompts</span>
      </div>
    </div>

    <div class="preview-card">
      <div class="seg-tabs">
        <button class="seg-tab active" type="button" data-stack="research">Research</button>
        <button class="seg-tab" type="button" data-stack="writing">Writing</button>
        <button class="seg-tab" type="button" data-stack="study">Study</button>
        <button class="seg-tab" type="button" data-stack="auto">Automate</button>
      </div>
      <div class="preview-top">
        <span class="save-badge" id="pvBadge">100% FREE TIER</span>
        <span class="mono-tag">QUICK STACK</span>
      </div>
      <h2 class="preview-title" id="pvTitle">Perplexity + Gemini</h2>
      <p class="preview-sub" id="pvSub">Verify specs, prices, and citations in seconds without 10 browser tabs.</p>
      <div class="scope-box">
        <div class="scope-lbl mono" id="pvScope">Research &amp; Fact-Checking Stack</div>
        <div class="scope-bar"><div class="scope-fill" id="pvFill"></div></div>
      </div>
      <ul class="check-list" id="pvList">
        <li><span class="check-dot">&#10003;</span><span>Live web links on every answer</span></li>
        <li><span class="check-dot">&#10003;</span><span>Side-by-side product comparisons</span></li>
        <li><span class="check-dot">&#10003;</span><span>Zero setup required</span></li>
      </ul>
      <a class="preview-cta" id="pvCta" href="{base_path}/posts/perplexity-vs-chatgpt-for-research.html">Read Research Guide &rarr;</a>
      <div class="preview-foot">Free workflows &bull; Tested before publishing &bull; No signup wall</div>
    </div>
  </div>
</section>

<section id="tools" class="band-ivory">
  <div class="container">
    <div class="sec-header">
      <div>
        <span class="sec-tag tag-purple">Interactive Tools Hub</span>
        <h2>Engineered for Everyday Productivity</h2>
        <p>Start with the core free tools that replace hours of manual searching, drafting, and copy-pasting.</p>
      </div>
      <a href="#library" style="font-weight:700;">Browse All Guides &rarr;</a>
    </div>
    <div class="grid-3">
      <div class="hub-card top-blue">
        <div>
          <div class="hub-top"><span class="hub-icon hi-blue">01</span><span class="mono-tag">SEARCH &bull; CITATIONS</span></div>
          <h3>AI Research &amp; Fact-Check</h3>
          <p>Compare Perplexity and ChatGPT side by side so you get verified answers instead of hallucinations.</p>
        </div>
        <a class="pill-cta bg-blue" href="{base_path}/posts/perplexity-vs-chatgpt-for-research.html">Open Comparison &rarr;</a>
      </div>
      <div class="hub-card top-green">
        <div>
          <div class="hub-top"><span class="hub-icon hi-green">02</span><span class="mono-tag">GMAIL &bull; SHEETS</span></div>
          <h3>No-Code Automations</h3>
          <p>Connect Gmail, Google Drive, and Sheets on Make.com's free tier without writing a line of code.</p>
        </div>
        <a class="pill-cta bg-green" href="{base_path}/posts/automate-gmail-and-sheets-with-ai.html">See Blueprints &rarr;</a>
      </div>
      <div class="hub-card top-purple">
        <div>
          <div class="hub-top"><span class="hub-icon hi-purple">03</span><span class="mono-tag">PROMPTS &bull; EDITING</span></div>
          <h3>Copy-Paste Prompt Lab</h3>
          <p>Ready-to-use prompts for resumes, cover letters, and stripping robotic buzzwords out of AI drafts.</p>
        </div>
        <a class="pill-cta bg-purple" href="{base_path}/posts/chatgpt-prompts-for-resume-and-cover-letter.html">Open Prompt Lab &rarr;</a>
      </div>
    </div>
  </div>
</section>

<section id="finder" class="band-white">
  <div class="container">
    <div class="sec-header">
      <div>
        <span class="sec-tag tag-blue">Interactive Recommendation</span>
        <h2>Find Your Exact AI Stack in 15 Seconds</h2>
        <p>Pick your experience level and primary goal to jump straight to the right guide.</p>
      </div>
    </div>
    <div class="finder-box">
      <div class="finder-label">1. Your Current Experience</div>
      <div class="finder-row">
        <button class="f-btn active" type="button" data-level="beginner">Complete Beginner</button>
        <button class="f-btn" type="button" data-level="daily">Daily AI User</button>
        <button class="f-btn" type="button" data-level="builder">Workflow Builder</button>
      </div>
      <div class="finder-label">2. What Do You Want to Do Today?</div>
      <div class="finder-row-4">
        <button class="f-btn active-dark" type="button" data-goal="research">Research &amp; Facts</button>
        <button class="f-btn" type="button" data-goal="writing">Writing &amp; Resumes</button>
        <button class="f-btn" type="button" data-goal="study">Study &amp; PDFs</button>
        <button class="f-btn" type="button" data-goal="automation">Automate Tasks</button>
      </div>
      <div class="finder-result">
        <div>
          <h3 id="finderTitle">Recommended: Perplexity + ChatGPT Workflow</h3>
          <p id="finderDesc">Start with Perplexity for cited live facts, then use ChatGPT to structure your summary.</p>
        </div>
        <a class="btn-blue-pill" id="finderLink" href="{base_path}/posts/perplexity-vs-chatgpt-for-research.html">Open Guide &rarr;</a>
      </div>
    </div>
  </div>
</section>

<section id="library" class="band-ivory">
  <div class="container">
    <div class="sec-header">
      <div>
        <span class="sec-tag tag-green">Full Knowledge Base</span>
        <h2>Guides, Prompts &amp; Comparisons</h2>
        <p>Filter by track or search any keyword across all published guides.</p>
      </div>
    </div>
    <div class="filter-bar">
      <div class="filter-pills">{''.join(cat_pills)}</div>
      <input class="search-pill" id="postSearch" type="search" placeholder="Search topic, tool, or prompt..." aria-label="Search guides" />
    </div>
    <div class="grid-3" id="postGrid">
      {''.join(cards)}
    </div>
    <p id="noResults" style="display:none;text-align:center;color:var(--muted);">No matching guides found. Try another keyword.</p>
  </div>
</section>

<section class="band-white">
  <div class="container">
    <div class="sec-header">
      <div>
        <span class="sec-tag tag-blue">How We Work</span>
        <h2>The 4-Step Practical AI Workflow</h2>
        <p>Keep your stack simple—four habits cover almost every daily task.</p>
      </div>
    </div>
    <div class="grid-4">
      <div class="step-card">
        <span class="step-num">01</span>
        <h3>Pick One Bottleneck</h3>
        <p>Start with one repetitive task—research, email drafts, or messy PDF notes.</p>
        <div class="step-foot">Task Alignment</div>
      </div>
      <div class="step-card">
        <span class="step-num">02</span>
        <h3>Use Free Tiers First</h3>
        <p>Test free plans on Perplexity, NotebookLM, and Make before paying for anything.</p>
        <div class="step-foot">Zero-Cost Testing</div>
      </div>
      <div class="step-card">
        <span class="step-num">03</span>
        <h3>Apply Clean Prompts</h3>
        <p>Ban robotic buzzwords and feed concrete context so output matches your voice.</p>
        <div class="step-foot">Human-First Tone</div>
      </div>
      <div class="step-card">
        <span class="step-num">04</span>
        <h3>Verify Before Sending</h3>
        <p>Spend two minutes checking numbers, links, and facts—never publish blind.</p>
        <div class="step-foot">Accuracy Check</div>
      </div>
    </div>
  </div>
</section>

<section class="band-ivory">
  <div class="container">
    <div class="sec-header">
      <div>
        <span class="sec-tag tag-purple">Quick Answers</span>
        <h2>Frequently Asked Questions</h2>
      </div>
    </div>
    <div class="faq-item open">
      <button class="faq-q" type="button"><span>Do I need paid AI subscriptions to follow these guides?</span><span>+</span></button>
      <div class="faq-a">No. Every workflow on this site prioritizes free tiers (Perplexity Free, ChatGPT Free, Google NotebookLM, and Make.com's 1,000-op free plan).</div>
    </div>
    <div class="faq-item">
      <button class="faq-q" type="button"><span>Do I need to know coding to set up automations?</span><span>+</span></button>
      <div class="faq-a">Not at all. All automation tutorials use visual drag-and-drop connectors between Gmail, Google Drive, and Sheets.</div>
    </div>
    <div class="faq-item">
      <button class="faq-q" type="button"><span>How do you choose which tools to feature?</span><span>+</span></button>
      <div class="faq-a">We focus on tools with reliable free tiers, clear pricing, and real time savings—no sponsored rankings.</div>
    </div>

    <div class="registry-card">
      <div>
        <h3 style="margin:0 0 4px;">Release Registry</h3>
        <p style="margin:0;color:var(--slate);font-size:0.9rem;">Get notified when new prompt packs and tool comparisons are published.</p>
        <div id="registryMsg" style="font-size:0.84rem;color:var(--green);font-weight:700;margin-top:6px;"></div>
      </div>
      <form class="registry-form" id="registryForm">
        <input type="email" placeholder="you@example.com" required aria-label="Email address" />
        <button type="submit">Register</button>
      </form>
    </div>
  </div>
</section>"""

    (OUT_DIR / "index.html").write_text(
        render_layout(
            cfg,
            title=f"{cfg['site_name']} - {cfg['tagline']}",
            description=cfg["description"],
            canonical=f"{base_url}/",
            body_html=index_body,
            version=version,
            base_path=base_path,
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
