#!/usr/bin/env python3
"""
Import WordPress blog posts (SQL/.sql.gz dump + uploads) or a standalone WP uploads folder
into Loumizou's static blog (`blog/posts.json` + optimized WebP images in `blog/images/`).
"""

import argparse
import gzip
import html
import json
import re
import shutil
from pathlib import Path
from PIL import Image, ImageOps

SITE_DIR = Path(__file__).resolve().parent
BLOG_DIR = SITE_DIR / "blog"
BLOG_IMAGES_DIR = BLOG_DIR / "images"
POSTS_JSON = BLOG_DIR / "posts.json"

LIVE_2026_DIR = (
    SITE_DIR.parent
    / "Backup Blog.loumizou.com"
    / "Backup Blog.loumizou.com - live from 2026"
)
DEFAULT_SQL = (
    LIVE_2026_DIR
    / "wp-content"
    / "updraft"
    / "backup_2023-12-10-1015_zou039s_sketchbook_49231ee651a5-db.gz"
)
DEFAULT_UPLOADS = LIVE_2026_DIR / "wp-content" / "uploads"
FALLBACK_2014_UPLOADS = SITE_DIR.parent / "backup 2014" / "blog" / "wp-content" / "uploads"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff"}
MAX_WIDTH = 1800
WEBP_QUALITY = 84
WEBP_METHOD = 6


def slugify(text: str) -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"['’\"]+", "", text)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-") or "post"


def unescape_mysql(val: str) -> str:
    """Decode MySQL single-quoted string escapes."""
    out = []
    i = 0
    n = len(val)
    esc_map = {"n": "\n", "r": "\r", "t": "\t", "'": "'", '"': '"', "\\": "\\", "0": "\0"}
    while i < n:
        ch = val[i]
        if ch == "\\" and i + 1 < n:
            nxt = val[i + 1]
            out.append(esc_map.get(nxt, nxt))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def parse_sql_table(sql_text: str, table: str) -> list[list[str]]:
    """Extract all rows from INSERT INTO `<table>` VALUES ...; statements."""
    rows = []
    pattern = re.compile(rf"INSERT INTO `{re.escape(table)}` VALUES (.*?);\r?\n", re.S)
    for m in pattern.finditer(sql_text):
        s = m.group(1)
        row, val = [], []
        in_str, esc, in_row, was_str = False, False, False, False
        for ch in s:
            if not in_row:
                if ch == "(":
                    in_row = True
                    row, val, was_str = [], [], False
                continue
            if in_str:
                if esc:
                    val.append(ch)
                    esc = False
                elif ch == "\\":
                    val.append(ch)
                    esc = True
                elif ch == "'":
                    in_str = False
                else:
                    val.append(ch)
            else:
                if ch == "'":
                    in_str = True
                    was_str = True
                    val = []  # discard leading whitespace before opening quote
                elif ch == ",":
                    raw_v = "".join(val)
                    row.append(unescape_mysql(raw_v) if was_str else raw_v.strip())
                    val, was_str = [], False
                elif ch == ")":
                    raw_v = "".join(val)
                    row.append(unescape_mysql(raw_v) if was_str else raw_v.strip())
                    rows.append(row)
                    in_row = False
                else:
                    if not was_str:
                        val.append(ch)
    return rows


def read_sql_text(sql_path: Path) -> str:
    if sql_path.suffix.lower() == ".gz":
        with gzip.open(sql_path, "rt", encoding="utf-8", errors="replace") as f:
            return f.read()
    return sql_path.read_text(encoding="utf-8", errors="replace")


def optimize_to_webp(src_path: Path, dest_path: Path) -> tuple[int, int, int]:
    """Convert and resize image to optimized WebP. Returns (width, height, bytes)."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src_path) as im:
        im = ImageOps.exif_transpose(im)
        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        im = im.convert("RGBA" if has_alpha else "RGB")
        if im.width > MAX_WIDTH:
            ratio = MAX_WIDTH / float(im.width)
            new_h = max(1, int(round(im.height * ratio)))
            im = im.resize((MAX_WIDTH, new_h), Image.Resampling.LANCZOS)
        im.save(dest_path, format="WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)
        w, h = im.size
    return w, h, dest_path.stat().st_size


def strip_wp_thumb_suffix(rel_path: str) -> str:
    return re.sub(r"-\d+x\d+(?=\.[a-zA-Z0-9]+$)", "", rel_path)


def clean_wp_story(raw_html: str, title: str) -> str:
    """Convert WordPress post HTML into clean readable plain-text/Markdown paragraphs."""
    s = raw_html or ""
    # Remove HTML comments (Gutenberg block comments)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    # Unwrap [caption ...]...[/caption]
    s = re.sub(r"\[caption[^\]]*\](.*?)\[/caption\]", r"\1", s, flags=re.S | re.I)
    # Remove shortcodes like [gallery ...]
    s = re.sub(r"\[/?[a-zA-Z0-9_-]+(?:\s+[^\]]*)?\]", "", s)
    # Remove <a> tags that only wrap <img> tags
    s = re.sub(r"<a\b[^>]*>\s*<img\b[^>]*>\s*</a>", "", s, flags=re.S | re.I)
    # Remove remaining <img> tags
    s = re.sub(r"<img\b[^>]*>", "", s, flags=re.I)

    def repl_link(m):
        href = html.unescape(m.group(1)).strip()
        label = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if not label or "wp-content/uploads" in href:
            return ""
        return f"[{label}]({href})"

    s = re.sub(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', repl_link, s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</(?:p|div|h[1-6]|li|blockquote|figure|figcaption)>", "\n\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = s.replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")

    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    cleaned_paras = []
    buf = []
    title_norm = re.sub(r"\s+", " ", (title or "").strip().lower())
    for ln in lines:
        if not ln:
            if buf:
                cleaned_paras.append(" ".join(buf))
                buf = []
        else:
            buf.append(ln)
    if buf:
        cleaned_paras.append(" ".join(buf))

    final_paras = []
    for p in cleaned_paras:
        if title_norm and p.lower() == title_norm:
            continue
        if p not in final_paras:
            final_paras.append(p)
    return "\n\n".join(final_paras).strip()


def resolve_upload_file(uploads_dirs: list[Path], rel_upload: str) -> Path | None:
    """Find the best (full-res original) file for a wp-content/uploads relative path."""
    rel_clean = rel_upload.lstrip("/").replace("\\", "/")
    orig_clean = strip_wp_thumb_suffix(rel_clean)
    # Also try -scaled variant if WP 5.3+ created it
    stem_scaled = re.sub(r"(\.[a-zA-Z0-9]+)$", r"-scaled\1", orig_clean)
    for udir in uploads_dirs:
        if not udir.exists():
            continue
        for candidate_rel in (orig_clean, rel_clean, stem_scaled):
            p = udir / candidate_rel
            if p.is_file():
                return p
    return None


def pretty_title_from_filename(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"[-_]+(med|mid|fb|web|final|copy|scaled|\d{3,4}x\d{3,4})$", "", stem, flags=re.I)
    stem = re.sub(r"^\d+[\s\-_]*", "", stem)
    stem = re.sub(r"[-_]+", " ", stem).strip()
    return " ".join(w.capitalize() if w.islower() else w for w in stem.split()) or "Untitled Sketch"


def load_existing_data() -> dict:
    if POSTS_JSON.exists():
        return json.loads(POSTS_JSON.read_text(encoding="utf-8"))
    return {
        "blogTitle": "Loumizou — Art Journal",
        "blogSubtitle": "Illustrations, character studies, sketches & studio notes.",
        "posts": [],
    }


def save_data(data: dict) -> None:
    BLOG_DIR.mkdir(parents=True, exist_ok=True)
    data["posts"].sort(key=lambda p: (p.get("date", ""), p.get("id", "")), reverse=True)
    POSTS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def import_from_sql(sql_path: Path, uploads_dirs: list[Path], data: dict) -> tuple[int, int, set[str]]:
    sql_text = read_sql_text(sql_path)

    posts_rows = parse_sql_table(sql_text, "blog_posts")
    meta_rows = parse_sql_table(sql_text, "blog_postmeta")
    terms_rows = parse_sql_table(sql_text, "blog_terms")
    tt_rows = parse_sql_table(sql_text, "blog_term_taxonomy")
    tr_rows = parse_sql_table(sql_text, "blog_term_relationships")

    term_names = {r[0]: html.unescape(r[1]).strip() for r in terms_rows if len(r) >= 2}
    tt_to_term = {}
    for r in tt_rows:
        if len(r) >= 3 and r[2] in ("category", "post_tag"):
            name = term_names.get(r[1], "")
            if name and name.lower() not in ("uncategorized", "non classé"):
                tt_to_term[r[0]] = name

    post_tags: dict[str, list[str]] = {}
    for r in tr_rows:
        if len(r) >= 2:
            tname = tt_to_term.get(r[1])
            if tname:
                post_tags.setdefault(r[0], [])
                if tname not in post_tags[r[0]]:
                    post_tags[r[0]].append(tname)

    thumb_of: dict[str, str] = {}
    attached_file: dict[str, str] = {}
    for r in meta_rows:
        if len(r) >= 4:
            pid, mkey, mval = r[1], r[2], r[3]
            if mkey == "_thumbnail_id":
                thumb_of[pid] = mval
            elif mkey == "_wp_attached_file":
                attached_file[pid] = mval

    # Map parent post_id -> child attachment file paths
    child_attachments: dict[str, list[str]] = {}
    for r in posts_rows:
        if len(r) > 20 and r[20] == "attachment":
            att_id = r[0]
            parent_id = r[17]
            if parent_id and parent_id != "0" and att_id in attached_file:
                child_attachments.setdefault(parent_id, []).append(attached_file[att_id])

    existing_ids = {p["id"] for p in data["posts"]}
    used_upload_rels: set[str] = set()
    added_posts = 0
    total_images = 0
    total_src_bytes = 0
    total_webp_bytes = 0

    published = [
        r for r in posts_rows if len(r) > 20 and r[7] == "publish" and r[20] == "post"
    ]

    for r in sorted(published, key=lambda x: x[2], reverse=True):
        wp_id = r[0]
        date_str = r[2][:10]
        raw_content = r[4]
        raw_title = html.unescape(r[5]).strip()
        wp_slug = r[11].strip()

        img_rels: list[str] = []

        # 1. Inline wp-content/uploads/... URLs
        for m in re.finditer(r"wp-content/uploads/([^\s\"'<>?\\]+)", raw_content, flags=re.I):
            rel = strip_wp_thumb_suffix(m.group(1))
            if Path(rel).suffix.lower() in IMAGE_EXTS and rel not in img_rels:
                img_rels.append(rel)

        # 2. Featured image (_thumbnail_id)
        tid = thumb_of.get(wp_id)
        if tid and tid in attached_file:
            rel = strip_wp_thumb_suffix(attached_file[tid])
            if Path(rel).suffix.lower() in IMAGE_EXTS and rel not in img_rels:
                img_rels.insert(0, rel)

        # 3. Child attachments (if post didn't inline them)
        if not img_rels and wp_id in child_attachments:
            for raw_rel in child_attachments[wp_id]:
                rel = strip_wp_thumb_suffix(raw_rel)
                if Path(rel).suffix.lower() in IMAGE_EXTS and rel not in img_rels:
                    img_rels.append(rel)

        title = raw_title
        if not title:
            title = pretty_title_from_filename(Path(img_rels[0]).name) if img_rels else f"Studio Note ({date_str})"

        slug_base = f"{date_str}-{slugify(wp_slug or title)}"
        slug = slug_base
        counter = 2
        while slug in existing_ids:
            slug = f"{slug_base}-{counter}"
            counter += 1

        images_meta = []
        seen_src_files: set[Path] = set()
        for rel in img_rels:
            src_file = resolve_upload_file(uploads_dirs, rel)
            if not src_file or src_file in seen_src_files:
                continue
            seen_src_files.add(src_file)
            used_upload_rels.add(rel.lower())
            used_upload_rels.add(src_file.name.lower())
            webp_name = f"{slug}-{len(images_meta) + 1:02d}.webp"
            dest_file = BLOG_IMAGES_DIR / webp_name
            total_src_bytes += src_file.stat().st_size
            try:
                w, h, out_sz = optimize_to_webp(src_file, dest_file)
            except Exception as exc:
                print(f"  WARN: skipped corrupt image {src_file.name}: {exc}")
                continue
            total_webp_bytes += out_sz
            total_images += 1
            images_meta.append(
                {
                    "src": f"images/{webp_name}",
                    "alt": title,
                    "width": w,
                    "height": h,
                    "caption": "",
                }
            )

        story = clean_wp_story(raw_content, title)
        tags = post_tags.get(wp_id, [])

        if not images_meta and not story:
            continue

        data["posts"].append(
            {
                "id": slug,
                "slug": slug,
                "title": title,
                "date": date_str,
                "tags": tags,
                "story": story,
                "images": images_meta,
                "draft": False,
                "source": f"wp-db:{wp_id}",
            }
        )
        existing_ids.add(slug)
        added_posts += 1

    if total_src_bytes > 0:
        pct = (1.0 - total_webp_bytes / total_src_bytes) * 100.0
        print(
            f"SQL import: +{added_posts} posts, {total_images} WebP images "
            f"({total_src_bytes/1024/1024:.2f} MB -> {total_webp_bytes/1024/1024:.2f} MB, -{pct:.1f}%)"
        )
    return added_posts, total_images, used_upload_rels


def import_from_uploads_folder(
    uploads_dir: Path,
    data: dict,
    skip_rels: set[str] | None = None,
    min_year: int | None = None,
) -> tuple[int, int]:
    """Import non-thumbnail artwork images from a WP uploads folder."""
    if not uploads_dir.exists():
        print(f"Uploads folder not found: {uploads_dir}")
        return 0, 0

    skip_rels = skip_rels or set()
    existing_sources = {p.get("source", "") for p in data["posts"]}
    existing_ids = {p["id"] for p in data["posts"]}
    added_posts = 0
    total_images = 0

    skip_patterns = ("header", "logo", "signature", "profile-only-head", "cropped-", "favicon", "site-icon")

    candidates = sorted(
        f
        for f in uploads_dir.rglob("*")
        if f.is_file()
        and f.suffix.lower() in IMAGE_EXTS
        and not re.search(r"-\d+x\d+\.[a-zA-Z0-9]+$", f.name)
    )

    for img_file in candidates:
        low = img_file.name.lower()
        if any(tok in low for tok in skip_patterns):
            continue
        rel = img_file.relative_to(uploads_dir).as_posix()
        # Skip if already imported via SQL
        if rel.lower() in skip_rels or low in skip_rels:
            continue
        # Skip -scaled duplicate if unscaled exists
        if "-scaled." in low:
            unscaled = img_file.with_name(re.sub(r"-scaled(\.[a-zA-Z0-9]+)$", r"\1", img_file.name, flags=re.I))
            if unscaled.exists():
                continue

        m_date = re.search(r"(20\d{2})/(\d{2})/", rel)
        if not m_date:
            continue
        yr = int(m_date.group(1))
        if min_year and yr < min_year:
            continue

        source_key = f"upload:{rel}"
        if source_key in existing_sources:
            continue

        date_str = f"{m_date.group(1)}-{m_date.group(2)}-15"
        title = pretty_title_from_filename(img_file.name)

        slug_base = f"{date_str}-{slugify(title)}"
        slug = slug_base
        counter = 2
        while slug in existing_ids:
            slug = f"{slug_base}-{counter}"
            counter += 1

        webp_name = f"{slug}-01.webp"
        dest_file = BLOG_IMAGES_DIR / webp_name
        try:
            w, h, _ = optimize_to_webp(img_file, dest_file)
        except Exception as exc:
            print(f"  WARN: skipped corrupt image {img_file.name}: {exc}")
            continue
        total_images += 1

        data["posts"].append(
            {
                "id": slug,
                "slug": slug,
                "title": title,
                "date": date_str,
                "tags": [str(yr)],
                "story": "",
                "images": [
                    {
                        "src": f"images/{webp_name}",
                        "alt": title,
                        "width": w,
                        "height": h,
                        "caption": "",
                    }
                ],
                "draft": False,
                "source": source_key,
            }
        )
        existing_ids.add(slug)
        existing_sources.add(source_key)
        added_posts += 1

    print(f"Uploads folder import ({uploads_dir}, min_year={min_year}): +{added_posts} posts, {total_images} WebP images")
    return added_posts, total_images


def main():
    parser = argparse.ArgumentParser(description="Import WordPress blog content into Loumizou static blog.")
    parser.add_argument("--sql", type=Path, default=DEFAULT_SQL, help="Path to WordPress .sql or .sql.gz backup")
    parser.add_argument("--uploads", type=Path, default=DEFAULT_UPLOADS, help="Path to WP uploads matching SQL")
    parser.add_argument("--uploads-folder", type=Path, default=None, help="Extra WP uploads folder to import directly")
    parser.add_argument("--include-post-db-uploads", action="store_true", help="Also import unreferenced 2023-2024 uploads after DB dump")
    parser.add_argument("--reset", action="store_true", help="Reset posts.json and blog/images before importing")
    args = parser.parse_args()

    if args.reset:
        if POSTS_JSON.exists():
            POSTS_JSON.unlink()
        if BLOG_IMAGES_DIR.exists():
            shutil.rmtree(BLOG_IMAGES_DIR)

    data = load_existing_data()
    used_rels: set[str] = set()

    if args.sql and args.sql.exists() and not args.uploads_folder:
        upload_dirs = [args.uploads, FALLBACK_2014_UPLOADS]
        _, _, used_rels = import_from_sql(args.sql, upload_dirs, data)
        if args.include_post_db_uploads and args.uploads.exists():
            import_from_uploads_folder(args.uploads, data, skip_rels=used_rels, min_year=2023)

    if args.uploads_folder:
        import_from_uploads_folder(args.uploads_folder, data)

    save_data(data)
    print(f"Saved {len(data['posts'])} total posts to {POSTS_JSON}")


if __name__ == "__main__":
    main()
