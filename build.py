"""Zero-dependency static site generator for modern SaaS-style publication websites.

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

PALETTE = ["#2563eb", "#10b981", "#ef4444"]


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


def category_icon(cat: str, color: str) -> str:
    """Clean Lucide-style 24px vector icon matching the article category."""
    c = cat.lower()
    if "prompt" in c or "writing" in c:
        path = '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>'
    elif "compar" in c or "research" in c:
        path = '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>'
    elif "study" in c or "learn" in c:
        path = '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>'
    elif "auto" in c:
        path = '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>'
    else:
        path = '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/>'
    return (
        f'<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{path}</svg>'
    )


def build_css() -> str:
    return """@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {
  --blue: #2563eb;
  --green: #10b981;
  --red: #ef4444;
  --black: #09090b;
  --white: #ffffff;
  --bg: #fafafa;
  --surface: #ffffff;
  --surface-alt: #f4f4f5;
  --text: #09090b;
  --muted: #52525b;
  --border: #e4e4e7;
  --radius: 16px;
}
html[data-theme="dark"] {
  --bg: #09090b;
  --surface: #111114;
  --surface-alt: #18181b;
  --text: #fafafa;
  --muted: #a1a1aa;
  --border: #27272a;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: var(--text);
  background: var(--bg);
  line-height: 1.7;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--blue); text-decoration: none; }
a:hover { text-decoration: underline; }
.container { max-width: 1140px; margin: 0 auto; padding: 0 24px; }
.article-wrap { max-width: 800px; margin: 0 auto; }

.read-progress {
  position: fixed;
  top: 0;
  left: 0;
  height: 3px;
  width: 0%;
  background: linear-gradient(90deg, var(--blue), var(--green), var(--red));
  z-index: 100;
}

/* Sleek Navbar */
header {
  background: rgba(9, 9, 11, 0.92);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  color: var(--white);
  position: sticky;
  top: 0;
  z-index: 50;
  border-bottom: 1px solid #27272a;
}
.nav-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 64px;
  gap: 16px;
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-weight: 800;
  font-size: 1.12rem;
  letter-spacing: -0.03em;
  color: var(--white);
}
.brand:hover { text-decoration: none; }
.brand-mark {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: linear-gradient(135deg, var(--blue), var(--green) 55%, var(--red));
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.9rem;
  font-weight: 800;
  color: #fff;
}
.nav-right { display: flex; align-items: center; gap: 22px; }
.nav-links { display: flex; gap: 20px; font-size: 0.9rem; align-items: center; }
.nav-links a { color: #a1a1aa; font-weight: 600; transition: color 0.15s ease; }
.nav-links a:hover { color: var(--white); text-decoration: none; }
.theme-btn {
  background: #18181b;
  color: var(--white);
  border: 1px solid #3f3f46;
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 0.8rem;
  font-weight: 700;
  cursor: pointer;
  font-family: inherit;
}
.theme-btn:hover { border-color: var(--blue); color: #93c5fd; }

/* Modern SaaS Hero with Grid & Integrated Search */
.hero-wrap {
  background: var(--black);
  color: var(--white);
  border-bottom: 1px solid #27272a;
  background-image:
    radial-gradient(ellipse 60% 50% at 20% 0%, rgba(37, 99, 235, 0.22), transparent),
    radial-gradient(ellipse 50% 50% at 85% 20%, rgba(16, 185, 129, 0.16), transparent),
    radial-gradient(ellipse 40% 40% at 50% 100%, rgba(239, 68, 68, 0.12), transparent),
    linear-gradient(to right, rgba(255,255,255,0.03) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255,255,255,0.03) 1px, transparent 1px);
  background-size: 100% 100%, 100% 100%, 100% 100%, 36px 36px, 36px 36px;
  padding: 64px 0 56px;
  margin-bottom: 36px;
}
.hero-inner { max-width: 760px; margin: 0 auto; text-align: center; }
.hero-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: rgba(255,255,255,0.07);
  border: 1px solid rgba(255,255,255,0.14);
  padding: 5px 14px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #e4e4e7;
  margin-bottom: 18px;
}
.hero-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); }
.hero-inner h1 {
  margin: 0 0 14px;
  font-size: clamp(2rem, 4.2vw, 3.1rem);
  line-height: 1.12;
  letter-spacing: -0.035em;
  font-weight: 800;
}
.hero-inner p {
  margin: 0 auto 28px;
  color: #a1a1aa;
  font-size: 1.08rem;
  max-width: 600px;
}
.hero-search-box {
  display: flex;
  align-items: center;
  max-width: 540px;
  margin: 0 auto 20px;
  background: #18181b;
  border: 1px solid #3f3f46;
  border-radius: 14px;
  padding: 6px 6px 6px 16px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
}
.hero-search-box:focus-within { border-color: var(--blue); }
.hero-search-box input {
  flex: 1;
  background: transparent;
  border: 0;
  color: #fff;
  font-size: 0.96rem;
  font-family: inherit;
  outline: none;
}
.hero-search-box input::placeholder { color: #71717a; }
.hero-search-tag {
  background: #27272a;
  color: #d4d4d8;
  font-size: 0.76rem;
  font-weight: 700;
  padding: 6px 12px;
  border-radius: 9px;
}
.hero-pills { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; }
.pill-btn {
  border: 1px solid #27272a;
  background: rgba(255,255,255,0.05);
  color: #d4d4d8;
  padding: 6px 14px;
  border-radius: 999px;
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
  transition: all 0.15s ease;
}
.pill-btn:hover { border-color: var(--blue); color: #fff; }
.pill-btn.active { background: var(--blue); color: #fff; border-color: var(--blue); }

/* Quick Stack Bento Row */
.section-label {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.section-label h2 { margin: 0; font-size: 1.22rem; font-weight: 800; letter-spacing: -0.02em; }
.section-label span { font-size: 0.84rem; color: var(--muted); font-weight: 600; }

.stack-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 14px;
  margin-bottom: 44px;
}
.stack-item {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  transition: transform 0.15s ease, border-color 0.15s ease;
}
.stack-item:hover { transform: translateY(-2px); border-color: var(--blue); text-decoration: none; }
.stack-top { display: flex; justify-content: space-between; align-items: center; }
.stack-name { font-weight: 800; font-size: 0.98rem; color: var(--text); }
.tier-tag {
  font-size: 0.7rem;
  font-weight: 800;
  padding: 2px 8px;
  border-radius: 999px;
  text-transform: uppercase;
}
.tier-free { background: rgba(16, 185, 129, 0.14); color: #059669; }
.tier-blue { background: rgba(37, 99, 235, 0.14); color: #2563eb; }
.tier-red { background: rgba(239, 68, 68, 0.14); color: #dc2626; }
.stack-desc { font-size: 0.84rem; color: var(--muted); margin: 0; line-height: 1.45; }

/* 3x2 Clean Bento Article Grid */
.grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 20px;
  margin-bottom: 52px;
}
.card {
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 22px;
  background: var(--surface);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
}
.card:hover {
  transform: translateY(-3px);
  border-color: var(--blue);
  box-shadow: 0 12px 28px rgba(9, 9, 11, 0.08);
}
.card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
}
.icon-box {
  width: 42px;
  height: 42px;
  border-radius: 11px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.ib-0 { background: rgba(37, 99, 235, 0.1); }
.ib-1 { background: rgba(16, 185, 129, 0.1); }
.ib-2 { background: rgba(239, 68, 68, 0.1); }
.badge {
  font-size: 0.72rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  padding: 4px 10px;
  border-radius: 999px;
}
.badge-0 { background: rgba(37, 99, 235, 0.12); color: var(--blue); }
.badge-1 { background: rgba(16, 185, 129, 0.12); color: #059669; }
.badge-2 { background: rgba(239, 68, 68, 0.12); color: var(--red); }

.card h3 { margin: 0 0 8px; font-size: 1.12rem; line-height: 1.35; letter-spacing: -0.015em; }
.card h3 a { color: var(--text); }
.card h3 a:hover { color: var(--blue); text-decoration: none; }
.card p { margin: 0 0 18px; color: var(--muted); font-size: 0.9rem; line-height: 1.55; }
.card-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-top: 14px;
  border-top: 1px solid var(--border);
  font-size: 0.82rem;
  color: var(--muted);
  font-weight: 600;
}
.read-link { font-weight: 700; color: var(--blue); }

/* Subscribe Banner */
.subscribe-box {
  background: var(--black);
  color: var(--white);
  border-radius: 20px;
  padding: 32px 36px;
  margin-bottom: 56px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  border: 1px solid #27272a;
}
.subscribe-box h2 { margin: 0 0 6px; font-size: 1.32rem; }
.subscribe-box p { margin: 0; color: #a1a1aa; font-size: 0.94rem; }
.subscribe-form { display: flex; gap: 10px; flex-wrap: wrap; }
.subscribe-form input {
  padding: 11px 14px;
  border-radius: 10px;
  border: 1px solid #3f3f46;
  background: #18181b;
  color: var(--white);
  font-family: inherit;
  min-width: 240px;
}
.subscribe-form button {
  padding: 11px 20px;
  border-radius: 10px;
  border: 0;
  background: var(--green);
  color: var(--black);
  font-weight: 800;
  cursor: pointer;
  font-family: inherit;
}
.subscribe-msg { font-size: 0.86rem; color: var(--green); font-weight: 700; margin-top: 8px; }

/* Article Page */
.article-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 20px;
  padding: 36px 40px;
  margin: 30px 0 40px;
}
.article-top-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
}
.breadcrumb { font-size: 0.85rem; color: var(--muted); font-weight: 600; }
.share-btn {
  border: 1px solid var(--border);
  background: var(--surface-alt);
  color: var(--text);
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 0.82rem;
  font-weight: 700;
  cursor: pointer;
  font-family: inherit;
}
.share-btn:hover { border-color: var(--blue); color: var(--blue); }
.article-card h1 { font-size: clamp(1.75rem, 3vw, 2.3rem); line-height: 1.2; letter-spacing: -0.025em; margin: 8px 0 12px; }
.meta { font-size: 0.88rem; color: var(--muted); font-weight: 600; }
.disclosure {
  background: rgba(37, 99, 235, 0.08);
  border-left: 3px solid var(--blue);
  padding: 12px 16px;
  border-radius: 8px;
  font-size: 0.88rem;
  margin: 20px 0 24px;
}
.toc-box {
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px 20px;
  margin: 20px 0 28px;
}
.toc-box strong { display: block; margin-bottom: 8px; font-size: 0.82rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--blue); }
.toc-box ul { margin: 0; padding-left: 18px; }
.toc-box li { margin-bottom: 4px; font-size: 0.92rem; }
.article-card h2 {
  margin-top: 34px;
  margin-bottom: 12px;
  font-size: 1.38rem;
  letter-spacing: -0.02em;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--border);
}
.article-card h3 { margin-top: 24px; margin-bottom: 8px; font-size: 1.14rem; }
.article-card ul, .article-card ol { padding-left: 22px; }
.article-card li { margin-bottom: 8px; }
.article-card hr { border: 0; border-top: 1px solid var(--border); margin: 28px 0; }
blockquote {
  margin: 22px 0;
  padding: 14px 18px;
  border-left: 3px solid var(--green);
  background: rgba(16, 185, 129, 0.08);
  border-radius: 0 10px 10px 0;
  font-weight: 600;
}
blockquote p { margin: 0; }
.table-wrap { overflow-x: auto; margin: 22px 0; border: 1px solid var(--border); border-radius: 12px; }
table { width: 100%; border-collapse: collapse; font-size: 0.92rem; }
th { background: var(--black); color: var(--white); font-weight: 700; padding: 12px 14px; text-align: left; }
td { border-bottom: 1px solid var(--border); padding: 12px 14px; text-align: left; }
tr:last-child td { border-bottom: 0; }
tr:nth-child(even) td { background: var(--surface-alt); }
code { background: var(--surface-alt); padding: 2px 6px; border-radius: 5px; font-size: 0.88em; color: var(--red); font-weight: 600; }
.code-box { position: relative; margin: 18px 0; }
.copy-code-btn {
  position: absolute;
  top: 10px;
  right: 10px;
  background: #27272a;
  color: #fff;
  border: 1px solid #3f3f46;
  border-radius: 6px;
  padding: 4px 10px;
  font-size: 0.76rem;
  font-weight: 700;
  cursor: pointer;
}
.copy-code-btn:hover { background: var(--blue); }
pre {
  background: var(--black);
  color: #f8fafc;
  padding: 18px;
  border-radius: 12px;
  overflow-x: auto;
  font-size: 0.9rem;
  border-left: 3px solid var(--blue);
  margin: 0;
}
pre code { background: transparent; padding: 0; color: inherit; font-weight: 400; }

.author-box {
  margin-top: 36px;
  padding: 20px 22px;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 14px;
  font-size: 0.92rem;
}
.author-box strong { display: block; margin-bottom: 4px; color: var(--text); font-size: 1rem; }
.author-box p { margin: 0; color: var(--muted); }
.more-guides { margin: 0 0 56px; }
.more-guides h2 { font-size: 1.24rem; font-weight: 800; margin-bottom: 16px; }
.grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 20px; }

/* Back to Top */
.top-btn {
  position: fixed;
  right: 22px;
  bottom: 22px;
  width: 42px;
  height: 42px;
  border-radius: 10px;
  border: 0;
  background: var(--black);
  color: #fff;
  font-weight: 800;
  font-size: 1.05rem;
  cursor: pointer;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
  display: none;
  z-index: 60;
}
.top-btn:hover { background: var(--blue); }

/* Footer */
footer { background: var(--black); color: #a1a1aa; padding: 44px 0 32px; font-size: 0.88rem; border-top: 1px solid #27272a; }
.footer-grid { display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 28px; margin-bottom: 28px; }
.footer-brand { font-weight: 800; font-size: 1.1rem; color: var(--white); margin-bottom: 8px; }
.footer-desc { color: #71717a; margin: 0; max-width: 340px; }
.footer-col h4 { color: var(--white); margin: 0 0 10px; font-size: 0.82rem; text-transform: uppercase; letter-spacing: 0.05em; }
.footer-col a { display: block; color: #a1a1aa; margin-bottom: 7px; }
.footer-col a:hover { color: var(--white); text-decoration: none; }
.footer-bottom {
  border-top: 1px solid #27272a;
  padding-top: 18px;
  color: #71717a;
  font-size: 0.82rem;
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

@media (max-width: 960px) {
  .stack-row { grid-template-columns: repeat(2, 1fr); }
  .grid { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 660px) {
  .stack-row, .grid, .grid-2, .footer-grid { grid-template-columns: 1fr; }
  .hero-wrap { padding: 42px 0 38px; }
  .article-card { padding: 24px 20px; }
  .nav-links { gap: 12px; font-size: 0.84rem; }
}
"""


def build_js() -> str:
    return """(function () {
  const root = document.documentElement;
  const themeBtn = document.getElementById("themeToggle");
  if (localStorage.getItem("site-theme") === "dark") root.setAttribute("data-theme", "dark");
  function syncBtn() {
    if (!themeBtn) return;
    themeBtn.textContent = root.getAttribute("data-theme") === "dark" ? "Light" : "Dark";
  }
  syncBtn();
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      if (next === "dark") root.setAttribute("data-theme", "dark");
      else root.removeAttribute("data-theme");
      localStorage.setItem("site-theme", next);
      syncBtn();
    });
  }

  const searchInput = document.getElementById("postSearch");
  const filterBtns = document.querySelectorAll(".pill-btn[data-cat]");
  const cards = document.querySelectorAll("#postGrid .card");
  let activeCat = "all";

  function applyFilters() {
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    let visible = 0;
    cards.forEach(function (card) {
      const cat = (card.getAttribute("data-cat") || "").toLowerCase();
      const text = card.textContent.toLowerCase();
      const show = (activeCat === "all" || cat === activeCat) && (!q || text.includes(q));
      card.style.display = show ? "flex" : "none";
      if (show) visible++;
    });
    const emptyEl = document.getElementById("noResults");
    if (emptyEl) emptyEl.style.display = visible === 0 ? "block" : "none";
  }

  if (searchInput) searchInput.addEventListener("input", applyFilters);
  filterBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      filterBtns.forEach(function (b) { b.classList.remove("active"); });
      btn.classList.add("active");
      activeCat = btn.getAttribute("data-cat") || "all";
      applyFilters();
    });
  });

  const progressBar = document.getElementById("readProgress");
  const topBtn = document.getElementById("backToTop");
  window.addEventListener("scroll", function () {
    const y = window.scrollY;
    if (topBtn) topBtn.style.display = y > 280 ? "block" : "none";
    if (progressBar) {
      const h = document.documentElement.scrollHeight - window.innerHeight;
      progressBar.style.width = h > 0 ? Math.min(100, (y / h) * 100) + "%" : "0%";
    }
  });
  if (topBtn) {
    topBtn.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  const shareBtn = document.getElementById("shareLinkBtn");
  if (shareBtn) {
    shareBtn.addEventListener("click", function () {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(window.location.href);
        shareBtn.textContent = "Copied!";
        setTimeout(function () { shareBtn.textContent = "Copy Link"; }, 1800);
      }
    });
  }
  document.querySelectorAll(".copy-code-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const code = btn.parentElement.querySelector("code");
      if (code && navigator.clipboard) {
        navigator.clipboard.writeText(code.textContent);
        btn.textContent = "Copied!";
        setTimeout(function () { btn.textContent = "Copy"; }, 1800);
      }
    });
  });

  const subForm = document.getElementById("subscribeForm");
  if (subForm) {
    subForm.addEventListener("submit", function (e) {
      e.preventDefault();
      const msg = document.getElementById("subscribeMsg");
      if (msg) msg.textContent = "Saved! Follow via RSS or bookmark this page for weekly drops.";
      subForm.reset();
    });
  }
})();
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
    initial = html.escape(cfg["site_name"][:1].upper())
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
  <link rel="alternate" type="application/rss+xml" title="{site_name} RSS" href="{base_path}/rss.xml" />
  <link rel="stylesheet" href="{base_path}/style.css?v={version}" />
</head>
<body>
  <div class="read-progress" id="readProgress"></div>
  <header>
    <div class="container nav-inner">
      <a class="brand" href="{home_href}">
        <span class="brand-mark">{initial}</span>
        <span>{site_name}</span>
      </a>
      <div class="nav-right">
        <nav class="nav-links">
          <a href="{home_href}">Guides</a>
          <a href="{base_path}/about.html">About</a>
          <a href="{base_path}/contact.html">Contact</a>
          <a href="{base_path}/affiliate-disclosure.html">Disclosure</a>
        </nav>
        <button class="theme-btn" id="themeToggle" type="button" aria-label="Toggle theme">Dark</button>
      </div>
    </div>
  </header>
  {body_html}
  <button class="top-btn" id="backToTop" type="button" aria-label="Back to top">&uarr;</button>
  <footer>
    <div class="container">
      <div class="footer-grid">
        <div>
          <div class="footer-brand">{site_name}</div>
          <p class="footer-desc">{html.escape(cfg['description'])}</p>
        </div>
        <div class="footer-col">
          <h4>Explore</h4>
          <a href="{home_href}">All Guides</a>
          <a href="{base_path}/about.html">About Us</a>
          <a href="{base_path}/contact.html">Contact</a>
        </div>
        <div class="footer-col">
          <h4>Legal</h4>
          <a href="{base_path}/privacy-policy.html">Privacy Policy</a>
          <a href="{base_path}/affiliate-disclosure.html">Affiliate Disclosure</a>
          <a href="{base_path}/sitemap.xml">Sitemap</a>
        </div>
      </div>
      <div class="footer-bottom">
        <span>&copy; {year} {site_name}. All rights reserved.</span>
        <span>{html.escape(cfg.get('footer_note', 'Simple AI workflows for everyday work.'))}</span>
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
    (OUT_DIR / "app.js").write_text(build_js(), encoding="utf-8")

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
            color = PALETTE[r_idx % 3]
            related_cards.append(
                f"""<article class="card">
  <div>
    <div class="card-top">
      <span class="icon-box ib-{r_idx % 3}">{category_icon(other['category'], color)}</span>
      <span class="badge badge-{r_idx % 3}">{html.escape(other['category'])}</span>
    </div>
    <h3><a href="{base_path}{other['url']}">{html.escape(other['title'])}</a></h3>
    <p>{html.escape(other['description'])}</p>
  </div>
  <div class="card-foot">
    <span>{other['read_mins']} min read</span>
    <a class="read-link" href="{base_path}{other['url']}">Read &rarr;</a>
  </div>
</article>"""
            )
            if len(related_cards) >= 2:
                break

        more_html = ""
        if related_cards:
            more_html = f"""<section class="more-guides article-wrap">
  <h2>Keep Reading</h2>
  <div class="grid-2">{''.join(related_cards)}</div>
</section>"""

        author_name = html.escape(cfg.get("author", cfg["site_name"]))
        author_bio = html.escape(cfg.get("author_bio", ""))
        article_html = f"""<main class="container">
  <div class="article-wrap">
    <article class="article-card">
      <div class="article-top-bar">
        <div class="breadcrumb"><a href="{home_href}">Home</a> &rsaquo; {html.escape(p['category'])}</div>
        <button class="share-btn" id="shareLinkBtn" type="button">Copy Link</button>
      </div>
      <span class="badge badge-{idx % 3}">{html.escape(p['category'])}</span>
      <h1>{html.escape(p['title'])}</h1>
      <div class="meta">Updated {html.escape(p['date'])} &bull; {p['read_mins']} min read &bull; {author_name}</div>
      <div class="disclosure">{html.escape(cfg.get('affiliate_notice', ''))}</div>
      {toc_html}
      {content_html}
      <div class="author-box">
        <strong>{author_name}</strong>
        <p>{author_bio}</p>
      </div>
    </article>
  </div>
  {more_html}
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

    categories: list[str] = []
    for p in posts:
        if p["category"] not in categories:
            categories.append(p["category"])
    cat_pills = ['<button class="pill-btn active" type="button" data-cat="all">All Guides</button>']
    for c in categories:
        cat_pills.append(
            f'<button class="pill-btn" type="button" data-cat="{html.escape(c.lower())}">{html.escape(c)}</button>'
        )

    cards = []
    for idx, p in enumerate(posts):
        color = PALETTE[idx % 3]
        cards.append(
            f"""<article class="card" data-cat="{html.escape(p['category'].lower())}">
  <div>
    <div class="card-top">
      <span class="icon-box ib-{idx % 3}">{category_icon(p['category'], color)}</span>
      <span class="badge badge-{idx % 3}">{html.escape(p['category'])}</span>
    </div>
    <h3><a href="{base_path}{p['url']}">{html.escape(p['title'])}</a></h3>
    <p>{html.escape(p['description'])}</p>
  </div>
  <div class="card-foot">
    <span>{html.escape(p['date'])} &bull; {p['read_mins']} min read</span>
    <a class="read-link" href="{base_path}{p['url']}">Read &rarr;</a>
  </div>
</article>"""
        )

    index_body = f"""<section class="hero-wrap">
  <div class="container hero-inner">
    <div class="hero-badge"><span class="hero-dot"></span>{html.escape(cfg.get('hero_badge', 'AI Tools & Workflows'))}</div>
    <h1>{html.escape(cfg['tagline'])}</h1>
    <p>{html.escape(cfg['description'])}</p>
    <div class="hero-search-box">
      <input id="postSearch" type="search" placeholder="Search tools, prompts, or workflows..." aria-label="Search guides" />
      <span class="hero-search-tag">Instant Filter</span>
    </div>
    <div class="hero-pills">
      {''.join(cat_pills)}
    </div>
  </div>
</section>
<main class="container">
  <div class="section-label">
    <h2>Starter Free AI Stack</h2>
    <span>Popular Picks</span>
  </div>
  <section class="stack-row">
    <a class="stack-item" href="{base_path}/posts/perplexity-vs-chatgpt-for-research.html">
      <div class="stack-top"><span class="stack-name">Perplexity</span><span class="tier-tag tier-blue">Free Tier</span></div>
      <p class="stack-desc">Fast web research with clickable source links.</p>
    </a>
    <a class="stack-item" href="{base_path}/posts/chatgpt-prompts-for-resume-and-cover-letter.html">
      <div class="stack-top"><span class="stack-name">ChatGPT / Claude</span><span class="tier-tag tier-free">Free Tier</span></div>
      <p class="stack-desc">Drafting, brainstorming, and structured writing.</p>
    </a>
    <a class="stack-item" href="{base_path}/posts/ai-tools-for-students-studying.html">
      <div class="stack-top"><span class="stack-name">NotebookLM</span><span class="tier-tag tier-free">100% Free</span></div>
      <p class="stack-desc">Ask questions grounded in your own PDFs &amp; notes.</p>
    </a>
    <a class="stack-item" href="{base_path}/posts/automate-gmail-and-sheets-with-ai.html">
      <div class="stack-top"><span class="stack-name">Make.com</span><span class="tier-tag tier-red">1,000 Ops/mo</span></div>
      <p class="stack-desc">Connect Gmail, Drive, and Sheets without code.</p>
    </a>
  </section>

  <div class="section-label">
    <h2>Latest Guides &amp; Playbooks</h2>
    <span>{len(posts)} Published</span>
  </div>
  <section class="grid" id="postGrid">
    {''.join(cards)}
  </section>
  <p id="noResults" style="display:none; text-align:center; color:var(--muted); margin-bottom:48px;">No matching guides found. Try another keyword.</p>

  <section class="subscribe-box">
    <div>
      <h2>Get Weekly Workflow Drops</h2>
      <p>Practical prompts and free tool roundups—zero spam.</p>
      <div class="subscribe-msg" id="subscribeMsg"></div>
    </div>
    <form class="subscribe-form" id="subscribeForm">
      <input type="email" placeholder="you@example.com" required aria-label="Email address" />
      <button type="submit">Notify Me</button>
    </form>
  </section>
</main>"""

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
            body_html = f'<main class="container"><div class="article-wrap"><article class="article-card"><h1>{html.escape(title)}</h1>{page_html}</article></div></main>'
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
