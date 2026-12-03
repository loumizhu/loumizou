#!/usr/bin/env python3
"""
Loumizou Static Blog Generator (`blog-build.py`)
Reads `blog/posts.json` and builds:
  - `blog/posts-data.js` (compact index data for fast progressive infinite-scroll loading)
  - `blog/index.html` (minimal top bar + immediate clickable post cards loaded in batches of 15)
  - `blog/posts/<slug>/index.html` (individual shareable post pages with OpenGraph previews)
  - `blog/feed.xml` (RSS 2.0 feed)
  - Updates `sitemap.xml` with `/blog/` and all published post URLs + images.
"""

from datetime import datetime
from html import escape
from pathlib import Path
import json
import re
import shutil

SITE_DIR = Path(__file__).resolve().parent
BLOG_DIR = SITE_DIR / "blog"
POSTS_DIR = BLOG_DIR / "posts"
POSTS_JSON = BLOG_DIR / "posts.json"
SITEMAP_PATH = SITE_DIR / "sitemap.xml"

BASE_URL = "https://loumizhu.github.io/loumizou/"
SITEMAP_START = "  <!-- lz-blog-sitemap -->"
SITEMAP_END = "  <!-- /lz-blog-sitemap -->"
BATCH_SIZE = 15


def format_date_human(iso_date: str) -> str:
    try:
        dt = datetime.strptime(iso_date[:10], "%Y-%m-%d")
        return dt.strftime("%b %d, %Y")
    except Exception:
        return iso_date


def render_inline_md(text: str) -> str:
    """Escape HTML and render minimal inline Markdown: [label](url), **bold**, *italic*."""
    s = escape(text)
    s = re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
        s,
    )
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
    return s


def render_story_html(story: str) -> str:
    if not story or not story.strip():
        return ""
    blocks = re.split(r"\n\s*\n", story.strip())
    paras = []
    for blk in blocks:
        lines = [render_inline_md(ln.strip()) for ln in blk.splitlines() if ln.strip()]
        if lines:
            paras.append("<p>" + "<br>".join(lines) + "</p>")
    if not paras:
        return ""
    return '<div class="entry-story">\n' + "\n".join(paras) + "\n</div>"


def plain_excerpt(story: str, fallback: str = "", max_len: int = 180) -> str:
    txt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", story or "")
    txt = re.sub(r"[*_`]+", "", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    if not txt:
        txt = fallback
    if len(txt) > max_len:
        txt = txt[: max_len - 1].rsplit(" ", 1)[0] + "…"
    return txt


SEARCH_ICON_SVG = (
    '<svg viewBox="0 0 24 24" aria-hidden="true">'
    '<circle cx="11" cy="11" r="7"></circle>'
    '<line x1="21" y1="21" x2="16.65" y2="16.65"></line>'
    "</svg>"
)


def blog_header_html(root_prefix: str, blog_home: str, blog_title: str, show_search: bool) -> str:
    """Clean blog-only top bar: Logo + Journal Title on left; Portfolio link + Search icon on right."""
    search_block = ""
    if show_search:
        search_block = f"""      <div id="lz-search-wrap" class="lz-search-wrap">
        <input id="journal-search" class="lz-search-input" type="search" placeholder="Search journal..." aria-label="Search journal posts">
        <button id="lz-search-btn" type="button" class="lz-search-btn" aria-label="Search posts" title="Search posts">{SEARCH_ICON_SVG}</button>
      </div>"""

    return f"""<header class="lz-site-header">
  <div class="lz-space-layer lz-space-bg" aria-hidden="true"></div>
  <div class="lz-space-layer lz-space-stars" aria-hidden="true"></div>
  <div class="lz-space-layer lz-space-nebula" aria-hidden="true"></div>
  <div class="lz-header-inner">
    <a class="lz-brand-group" href="{blog_home}" title="{escape(blog_title)}">
      <img src="{root_prefix}img/Logo-Signature-Z-Gharbi-loumizou-Maghribi-DAUB-Inked-400px.png" alt="Loumizou Logo" width="68" height="52">
      <span class="lz-brand-title">{escape(blog_title)}</span>
    </a>
    <div class="lz-header-right">
      <a class="lz-portfolio-link" href="{root_prefix}index.html">Portfolio Website</a>
{search_block}
    </div>
  </div>
</header>"""


def site_footer_html(root_prefix: str) -> str:
    return f"""<footer class="unified-site-footer">
  <div class="unified-footer-inner">
    <nav class="unified-footer-menu" aria-label="Footer Navigation">
      <a href="{root_prefix}index.html">Portfolio</a>
      <a href="{root_prefix}blog/index.html" aria-current="page">Art Journal</a>
      <a href="{root_prefix}about/index.html">Contact</a>
    </nav>
    <span class="unified-footer-separator" aria-hidden="true">|</span>
    <div class="unified-footer-rights">
      &copy; all rights reserved &mdash; <a href="mailto:zou.gharbi@gmail.com">zou.gharbi@gmail.com</a>
    </div>
  </div>
</footer>"""


LIGHTBOX_HTML = """<div id="lz-lightbox" class="lz-lightbox" role="dialog" aria-modal="true" aria-label="Artwork Viewer">
  <button type="button" class="lz-lightbox-close" aria-label="Close">&times; Close</button>
  <img id="lz-lightbox-img" src="" alt="">
  <div id="lz-lightbox-caption" class="lz-lightbox-caption"></div>
</div>
<script>
(function() {
  var lb = document.getElementById('lz-lightbox');
  var lbImg = document.getElementById('lz-lightbox-img');
  var lbCap = document.getElementById('lz-lightbox-caption');
  if (!lb) return;
  function closeLb() {
    lb.classList.remove('is-open');
    document.body.style.overflow = '';
  }
  document.addEventListener('click', function(e) {
    var btn = e.target.closest('.entry-img-btn');
    if (btn) {
      var img = btn.querySelector('img');
      if (img) {
        lbImg.src = img.currentSrc || img.src;
        lbImg.alt = img.alt || '';
        lbCap.textContent = btn.getAttribute('data-caption') || img.alt || '';
        lbCap.style.display = lbCap.textContent ? 'block' : 'none';
        lb.classList.add('is-open');
        document.body.style.overflow = 'hidden';
      }
      return;
    }
    if (e.target === lb || e.target.closest('.lz-lightbox-close')) {
      closeLb();
    }
  });
  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape' && lb.classList.contains('is-open')) closeLb();
  });
})();
</script>"""


def build_posts_data_js(posts: list[dict]) -> str:
    """Compact JS payload so dynamic batch loading works on both GitHub Pages and file:///."""
    compact = []
    for p in posts:
        imgs = p.get("images") or []
        first_img = imgs[0] if imgs else None
        compact.append(
            {
                "slug": p["slug"],
                "title": p.get("title") or "Untitled",
                "date": p.get("date") or "",
                "dateHuman": format_date_human(p.get("date") or ""),
                "excerpt": plain_excerpt(p.get("story") or "", "", max_len=200),
                "search": f"{p.get('title', '')} {p.get('story', '')} {' '.join(p.get('tags') or [])} {p.get('date', '')}".lower(),
                "img": first_img["src"] if first_img else "",
                "w": first_img.get("width") if first_img else 0,
                "h": first_img.get("height") if first_img else 0,
                "imgCount": len(imgs),
            }
        )
    payload = json.dumps(compact, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"window.__LZ_POSTS__ = {payload};\n"


def build_index_page(data: dict, posts: list[dict]) -> str:
    blog_title = data.get("blogTitle") or "Loumizou — Art Journal"
    blog_subtitle = data.get("blogSubtitle") or "Illustrations, character studies, sketches & studio notes."
    og_img = ""
    for p in posts:
        if p.get("images"):
            og_img = BASE_URL + "blog/" + p["images"][0]["src"]
            break
    og_img_tag = f'\n  <meta property="og:image" content="{escape(og_img)}">' if og_img else ""

    return f"""<!DOCTYPE html>
<html lang="en-US">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(blog_title)}</title>
  <meta name="description" content="{escape(blog_subtitle)}">
  <link rel="canonical" href="{BASE_URL}blog/">
  <link rel="alternate" type="application/rss+xml" title="{escape(blog_title)}" href="feed.xml">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{escape(blog_title)}">
  <meta property="og:description" content="{escape(blog_subtitle)}">
  <meta property="og:url" content="{BASE_URL}blog/">{og_img_tag}
  <meta name="twitter:card" content="summary_large_image">
  <link rel="stylesheet" href="../css/pixel-operator.css">
  <link rel="stylesheet" href="css/blog.css">
</head>
<body>
{blog_header_html("../", "index.html", blog_title, show_search=True)}

<main class="journal-shell">
  <div id="search-status-bar" class="search-status-bar" aria-live="polite">
    <span id="search-status-text"></span>
    <button id="search-clear-btn" type="button" class="search-clear-btn">Clear</button>
  </div>

  <section id="journal-stream" class="journal-stream" aria-label="Art journal posts"></section>

  <div id="journal-empty" class="journal-empty">No matching posts found.</div>

  <div id="load-more-wrap" class="load-more-wrap">
    <button id="load-more-btn" type="button" class="load-more-btn">Load More Posts</button>
    <div id="load-more-meta" class="load-more-meta"></div>
  </div>
  <div id="scroll-sentinel" style="height:1px;" aria-hidden="true"></div>
</main>

{site_footer_html("../")}
<script src="posts-data.js"></script>
<script>
(function() {{
  var ALL = window.__LZ_POSTS__ || [];
  var BATCH = {BATCH_SIZE};
  var stream = document.getElementById('journal-stream');
  var emptyEl = document.getElementById('journal-empty');
  var moreWrap = document.getElementById('load-more-wrap');
  var moreBtn = document.getElementById('load-more-btn');
  var moreMeta = document.getElementById('load-more-meta');
  var sentinel = document.getElementById('scroll-sentinel');

  var searchWrap = document.getElementById('lz-search-wrap');
  var searchBtn = document.getElementById('lz-search-btn');
  var searchInput = document.getElementById('journal-search');
  var statusBar = document.getElementById('search-status-bar');
  var statusText = document.getElementById('search-status-text');
  var clearBtn = document.getElementById('search-clear-btn');

  var filtered = ALL;
  var rendered = 0;

  function esc(s) {{
    return String(s || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }}

  function cardHtml(p) {{
    var media = '';
    if (p.img) {{
      var wh = (p.w && p.h) ? ' width="' + p.w + '" height="' + p.h + '"' : '';
      var badge = p.imgCount > 1 ? '<span class="card-multi-badge">' + p.imgCount + ' images</span>' : '';
      media =
        '<div class="card-media">' +
          badge +
          '<img class="card-img" src="' + esc(p.img) + '" alt="' + esc(p.title) + '"' + wh + ' loading="lazy" decoding="async">' +
        '</div>';
    }}
    var excerpt = p.excerpt ? '<p class="card-excerpt">' + esc(p.excerpt) + '</p>' : '';
    return (
      '<a class="journal-card" href="posts/' + esc(p.slug) + '/index.html">' +
        media +
        '<div class="card-body">' +
          '<div class="card-head-row">' +
            '<h2 class="card-title">' + esc(p.title) + '</h2>' +
            '<time class="card-date" datetime="' + esc(p.date) + '">' + esc(p.dateHuman) + '</time>' +
          '</div>' +
          excerpt +
        '</div>' +
      '</a>'
    );
  }}

  function renderNextBatch() {{
    if (rendered >= filtered.length) return;
    var end = Math.min(rendered + BATCH, filtered.length);
    var frag = document.createElement('div');
    var html = '';
    for (var i = rendered; i < end; i++) {{
      html += cardHtml(filtered[i]);
    }}
    frag.innerHTML = html;
    while (frag.firstChild) stream.appendChild(frag.firstChild);
    rendered = end;
    updateFooterState();
  }}

  function updateFooterState() {{
    emptyEl.style.display = filtered.length === 0 ? 'block' : 'none';
    if (rendered < filtered.length) {{
      moreWrap.style.display = 'flex';
      moreMeta.textContent = 'Showing ' + rendered + ' of ' + filtered.length + ' posts';
    }} else if (filtered.length > 0) {{
      moreWrap.style.display = 'flex';
      moreBtn.style.display = 'none';
      moreMeta.textContent = 'All ' + filtered.length + ' posts loaded';
    }} else {{
      moreWrap.style.display = 'none';
    }}
    if (rendered < filtered.length) {{
      moreBtn.style.display = '';
    }}
  }}

  function resetStream(q) {{
    var term = (q || '').trim().toLowerCase();
    filtered = term ? ALL.filter(function(p) {{ return p.search.indexOf(term) !== -1; }}) : ALL;
    stream.innerHTML = '';
    rendered = 0;
    if (term) {{
      statusBar.classList.add('is-visible');
      statusText.textContent = filtered.length + ' result' + (filtered.length === 1 ? '' : 's') + ' for "' + q.trim() + '"';
    }} else {{
      statusBar.classList.remove('is-visible');
    }}
    renderNextBatch();
  }}

  moreBtn.addEventListener('click', renderNextBatch);

  if ('IntersectionObserver' in window) {{
    var io = new IntersectionObserver(function(entries) {{
      if (entries[0] && entries[0].isIntersecting) renderNextBatch();
    }}, {{ rootMargin: '600px 0px' }});
    io.observe(sentinel);
  }}

  searchBtn.addEventListener('click', function() {{
    var isOpen = searchWrap.classList.toggle('is-open');
    if (isOpen) {{
      searchInput.focus();
    }} else if (!searchInput.value.trim()) {{
      searchInput.blur();
    }}
  }});

  searchInput.addEventListener('input', function() {{
    resetStream(searchInput.value);
  }});

  searchInput.addEventListener('keydown', function(e) {{
    if (e.key === 'Escape') {{
      searchInput.value = '';
      resetStream('');
      searchWrap.classList.remove('is-open');
    }}
  }});

  clearBtn.addEventListener('click', function() {{
    searchInput.value = '';
    resetStream('');
    searchWrap.classList.remove('is-open');
  }});

  resetStream('');
}})();
</script>
</body>
</html>
"""


def render_media_html(post: dict, img_prefix: str) -> str:
    imgs = post.get("images") or []
    if not imgs:
        return ""
    figures = []
    for img in imgs:
        src = f"{img_prefix}{img['src']}"
        alt = escape(img.get("alt") or post.get("title") or "")
        cap = img.get("caption") or ""
        wh = ""
        if img.get("width") and img.get("height"):
            wh = f' width="{int(img["width"])}" height="{int(img["height"])}"'
        figcap = f'\n      <figcaption class="entry-figcaption">{escape(cap)}</figcaption>' if cap else ""
        figures.append(
            f'    <figure class="entry-figure">\n'
            f'      <button type="button" class="entry-img-btn" data-caption="{escape(cap or post.get("title", ""))}" aria-label="View full artwork: {alt}">\n'
            f'        <img class="entry-img" src="{escape(src)}" alt="{alt}"{wh} decoding="async">\n'
            f'      </button>{figcap}\n'
            f'    </figure>'
        )
    return '  <div class="entry-media">\n' + "\n".join(figures) + "\n  </div>"


def build_single_post_page(data: dict, post: dict, newer: dict | None, older: dict | None) -> str:
    blog_title = data.get("blogTitle") or "Loumizou — Art Journal"
    title = post.get("title") or "Untitled"
    slug = post["slug"]
    date_iso = post.get("date") or ""
    date_human = format_date_human(date_iso)
    desc = plain_excerpt(post.get("story") or "", f"{title} — illustration by Loumizou")
    canonical = f"{BASE_URL}blog/posts/{slug}/"
    og_img = ""
    if post.get("images"):
        og_img = f"{BASE_URL}blog/{post['images'][0]['src']}"

    og_img_tag = f'\n  <meta property="og:image" content="{escape(og_img)}">' if og_img else ""

    pager_items = []
    if newer:
        pager_items.append(
            f'<a class="pager-card" href="../{escape(newer["slug"])}/index.html">'
            f'<span class="pager-label">&larr; Newer Post</span>'
            f'<span class="pager-title">{escape(newer["title"])}</span></a>'
        )
    else:
        pager_items.append("<div></div>")

    if older:
        pager_items.append(
            f'<a class="pager-card is-next" href="../{escape(older["slug"])}/index.html">'
            f'<span class="pager-label">Older Post &rarr;</span>'
            f'<span class="pager-title">{escape(older["title"])}</span></a>'
        )
    else:
        pager_items.append("<div></div>")

    media_html = render_media_html(post, "../../")
    story_html = render_story_html(post.get("story") or "")

    return f"""<!DOCTYPE html>
<html lang="en-US">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)} — {escape(blog_title)}</title>
  <meta name="description" content="{escape(desc)}">
  <link rel="canonical" href="{escape(canonical)}">
  <meta property="og:type" content="article">
  <meta property="og:title" content="{escape(title)}">
  <meta property="og:description" content="{escape(desc)}">
  <meta property="og:url" content="{escape(canonical)}">{og_img_tag}
  <meta name="twitter:card" content="summary_large_image">
  <link rel="stylesheet" href="../../../css/pixel-operator.css">
  <link rel="stylesheet" href="../../css/blog.css">
</head>
<body>
{blog_header_html("../../../", "../../index.html", blog_title, show_search=False)}

<main class="journal-shell">
  <div class="post-breadcrumb">
    <a class="back-link" href="../../index.html">&larr; Back to Art Journal</a>
  </div>

  <article class="journal-entry">
    <header class="entry-header">
      <h1 class="entry-title">{escape(title)}</h1>
      <time class="entry-date" datetime="{escape(date_iso)}">{escape(date_human)}</time>
    </header>
{media_html}
{story_html}
  </article>

  <nav class="post-pager" aria-label="Post navigation">
    {"".join(pager_items)}
  </nav>
</main>

{site_footer_html("../../../")}
{LIGHTBOX_HTML}
</body>
</html>
"""


def build_rss_feed(data: dict, posts: list[dict]) -> str:
    blog_title = escape(data.get("blogTitle") or "Loumizou — Art Journal")
    blog_desc = escape(data.get("blogSubtitle") or "Illustrations, sketches, studies & studio notes.")
    items = []
    for p in posts[:30]:
        url = f"{BASE_URL}blog/posts/{p['slug']}/"
        desc = escape(plain_excerpt(p.get("story") or "", p.get("title") or ""))
        try:
            dt = datetime.strptime(p["date"][:10], "%Y-%m-%d")
            pub_date = dt.strftime("%a, %d %b %Y 12:00:00 +0000")
        except Exception:
            pub_date = ""
        items.append(
            f"    <item>\n"
            f"      <title>{escape(p.get('title') or 'Untitled')}</title>\n"
            f"      <link>{escape(url)}</link>\n"
            f"      <guid>{escape(url)}</guid>\n"
            f"      <pubDate>{pub_date}</pubDate>\n"
            f"      <description>{desc}</description>\n"
            f"    </item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        f"    <title>{blog_title}</title>\n"
        f"    <link>{BASE_URL}blog/</link>\n"
        f"    <description>{blog_desc}</description>\n"
        + "\n".join(items)
        + "\n  </channel>\n</rss>\n"
    )


def update_sitemap(posts: list[dict]) -> None:
    if not SITEMAP_PATH.exists():
        return
    txt = SITEMAP_PATH.read_text(encoding="utf-8")
    today = datetime.now().strftime("%Y-%m-%d")
    blog_blocks = [
        SITEMAP_START,
        "  <url>",
        f"    <loc>{BASE_URL}blog/</loc>",
        f"    <lastmod>{today}</lastmod>",
        "    <changefreq>weekly</changefreq>",
        "    <priority>0.9</priority>",
        "  </url>",
    ]
    for p in posts:
        blog_blocks.append("  <url>")
        blog_blocks.append(f"    <loc>{BASE_URL}blog/posts/{p['slug']}/</loc>")
        blog_blocks.append(f"    <lastmod>{p.get('date', today)[:10]}</lastmod>")
        blog_blocks.append("    <changefreq>monthly</changefreq>")
        blog_blocks.append("    <priority>0.7</priority>")
        for img in p.get("images") or []:
            blog_blocks.append(
                f"    <image:image><image:loc>{BASE_URL}blog/{img['src']}</image:loc></image:image>"
            )
        blog_blocks.append("  </url>")
    blog_blocks.append(SITEMAP_END)
    replacement = "\n".join(blog_blocks)

    if SITEMAP_START in txt and SITEMAP_END in txt:
        txt = re.sub(
            re.escape(SITEMAP_START) + r".*?" + re.escape(SITEMAP_END),
            replacement,
            txt,
            flags=re.S,
        )
    else:
        txt = txt.replace("</urlset>", replacement + "\n</urlset>")

    SITEMAP_PATH.write_text(txt, encoding="utf-8")


def build_blog() -> dict:
    if not POSTS_JSON.exists():
        raise FileNotFoundError(f"Missing {POSTS_JSON}")

    data = json.loads(POSTS_JSON.read_text(encoding="utf-8"))
    all_posts = data.get("posts") or []
    published = [p for p in all_posts if not p.get("draft")]
    published.sort(key=lambda p: (p.get("date", ""), p.get("id", "")), reverse=True)

    # Write compact JS index for progressive loading + lightweight blog/index.html
    (BLOG_DIR / "posts-data.js").write_text(build_posts_data_js(published), encoding="utf-8")
    (BLOG_DIR / "index.html").write_text(build_index_page(data, published), encoding="utf-8")

    # Clean stale post folders & write individual post pages
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    active_slugs = {p["slug"] for p in published}
    for child in POSTS_DIR.iterdir():
        if child.is_dir() and child.name not in active_slugs:
            shutil.rmtree(child)

    for idx, post in enumerate(published):
        newer = published[idx - 1] if idx > 0 else None
        older = published[idx + 1] if idx + 1 < len(published) else None
        pdir = POSTS_DIR / post["slug"]
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "index.html").write_text(
            build_single_post_page(data, post, newer, older), encoding="utf-8"
        )

    # Write RSS feed & update sitemap
    (BLOG_DIR / "feed.xml").write_text(build_rss_feed(data, published), encoding="utf-8")
    update_sitemap(published)

    return {
        "published": len(published),
        "drafts": len(all_posts) - len(published),
        "total": len(all_posts),
    }


if __name__ == "__main__":
    stats = build_blog()
    print(
        f"Built static blog: {stats['published']} published posts, "
        f"{stats['drafts']} drafts -> {BLOG_DIR / 'index.html'}"
    )
