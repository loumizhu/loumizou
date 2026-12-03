#!/usr/bin/env python3
"""
Loumizou Local Blog Manager (`blog-manager.py`)
Lightweight local Python web UI to create, edit, delete, preview, import,
and publish posts for the static illustration blog (`blog/`).

Run:
    python blog-manager.py
Or double-click `Open-Blog-Manager.bat`.
"""

from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urlparse
import base64
import json
import mimetypes
import re
import subprocess
import threading
import webbrowser

from PIL import Image, ImageOps

SITE_DIR = Path(__file__).resolve().parent
BLOG_DIR = SITE_DIR / "blog"
BLOG_IMAGES_DIR = BLOG_DIR / "images"
POSTS_JSON = BLOG_DIR / "posts.json"
DEFAULT_2026_UPLOADS = (
    SITE_DIR.parent
    / "Backup Blog.loumizou.com"
    / "Backup Blog.loumizou.com - live from 2026"
    / "wp-content"
    / "uploads"
)

HOST = "127.0.0.1"
PORT = 8877
MAX_WIDTH = 1800
WEBP_QUALITY = 84
WEBP_METHOD = 6


def load_module(path: Path, name: str):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BUILD_MOD = load_module(SITE_DIR / "blog-build.py", "blog_build")
IMPORT_MOD = load_module(SITE_DIR / "import-wp-blog.py", "import_wp_blog")


def slugify(text: str) -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"['’\"]+", "", text)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-") or "post"


def load_posts_data() -> dict:
    if POSTS_JSON.exists():
        return json.loads(POSTS_JSON.read_text(encoding="utf-8"))
    return {
        "blogTitle": "Loumizou — Art Journal",
        "blogSubtitle": "Illustrations, character studies, sketches & studio notes.",
        "posts": [],
    }


def save_and_rebuild(data: dict) -> dict:
    BLOG_DIR.mkdir(parents=True, exist_ok=True)
    data["posts"].sort(key=lambda p: (p.get("date", ""), p.get("id", "")), reverse=True)
    POSTS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return BUILD_MOD.build_blog()


def convert_bytes_to_webp(raw_bytes: bytes, dest_path: Path) -> tuple[int, int, int]:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(BytesIO(raw_bytes)) as im:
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


def run_git(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        ["git"] + args,
        cwd=str(SITE_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, out.strip()


def get_git_status() -> dict:
    rc_b, branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"])
    rc_s, status = run_git(["status", "--porcelain"])
    lines = [ln for ln in status.splitlines() if ln.strip() and not ln.strip().endswith("desktop.ini")]
    return {
        "ok": rc_b == 0 and rc_s == 0,
        "branch": branch if rc_b == 0 else "main",
        "changes": lines,
        "changeCount": len(lines),
    }


ADMIN_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Loumizou — Local Blog Manager</title>
<style>
  :root {
    --bg: #011423;
    --panel: #041d31;
    --panel-2: #06253e;
    --border: rgba(53, 196, 240, 0.24);
    --border-hi: rgba(53, 196, 240, 0.6);
    --cyan: #35c4f0;
    --teal: #1592b9;
    --mint: #adffc5;
    --danger: #ff6b6b;
    --text: #dcecf6;
    --muted: #7fa7be;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    height: 100vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }
  /* Top Bar */
  .topbar {
    height: 58px;
    padding: 0 20px;
    background: #02101c;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-shrink: 0;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 700;
    font-size: 17px;
    color: var(--cyan);
    letter-spacing: 0.3px;
  }
  .brand small { color: var(--muted); font-weight: 400; font-size: 13px; }
  .top-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  button, .btn-link {
    background: var(--panel-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 7px 13px;
    font-size: 13.5px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    transition: all 0.15s ease;
  }
  button:hover, .btn-link:hover { border-color: var(--cyan); color: #fff; }
  button.primary { background: var(--teal); border-color: var(--cyan); color: #fff; }
  button.primary:hover { background: #1aa7d4; }
  button.mint { background: rgba(173, 255, 197, 0.14); border-color: rgba(173, 255, 197, 0.55); color: var(--mint); }
  button.mint:hover { background: rgba(173, 255, 197, 0.25); color: #fff; }
  button.danger { background: rgba(255, 107, 107, 0.12); border-color: rgba(255, 107, 107, 0.45); color: #ff9c9c; }
  button.danger:hover { background: rgba(255, 107, 107, 0.28); color: #fff; }
  button:disabled { opacity: 0.5; cursor: not-allowed; }

  /* Main Split */
  .workspace {
    flex: 1;
    display: grid;
    grid-template-columns: 330px 1fr;
    min-height: 0;
  }
  .sidebar {
    background: var(--panel);
    border-right: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    min-height: 0;
  }
  .sidebar-head {
    padding: 14px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .sidebar-head input {
    width: 100%;
    background: #02101c;
    border: 1px solid var(--border);
    border-radius: 6px;
    color: #fff;
    padding: 8px 10px;
    font-size: 13.5px;
    outline: none;
  }
  .sidebar-head input:focus { border-color: var(--cyan); }
  .post-list {
    flex: 1;
    overflow-y: auto;
    padding: 8px;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .post-item {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 10px;
    border-radius: 7px;
    border: 1px solid transparent;
    cursor: pointer;
    background: rgba(2, 16, 28, 0.45);
  }
  .post-item:hover { border-color: var(--border); background: rgba(21, 146, 185, 0.12); }
  .post-item.active { border-color: var(--cyan); background: rgba(21, 146, 185, 0.22); }
  .post-thumb {
    width: 48px;
    height: 48px;
    border-radius: 5px;
    object-fit: cover;
    background: #010c16;
    border: 1px solid rgba(255,255,255,0.08);
    flex-shrink: 0;
  }
  .post-meta { min-width: 0; flex: 1; }
  .post-meta .t {
    font-weight: 600;
    font-size: 14px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .post-meta .d { font-size: 12px; color: var(--muted); display: flex; gap: 6px; align-items: center; margin-top: 2px; }
  .badge-draft {
    font-size: 10px;
    padding: 1px 6px;
    border-radius: 99px;
    background: rgba(255, 196, 87, 0.2);
    color: #ffd37a;
    border: 1px solid rgba(255, 196, 87, 0.45);
  }

  /* Editor */
  .editor-pane {
    overflow-y: auto;
    padding: 24px 32px 60px;
  }
  .editor-inner { max-width: 880px; margin: 0 auto; display: flex; flex-direction: column; gap: 18px; }
  .row-2 { display: grid; grid-template-columns: 1fr 190px; gap: 14px; }
  .row-slug { display: grid; grid-template-columns: 1fr auto; gap: 14px; align-items: end; }
  label.field { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--muted); font-weight: 600; }
  label.field input[type="text"],
  label.field input[type="date"],
  label.field textarea {
    background: #031525;
    border: 1px solid var(--border);
    border-radius: 6px;
    color: #fff;
    padding: 10px 12px;
    font-size: 15px;
    font-family: inherit;
    outline: none;
  }
  label.field input:focus, label.field textarea:focus { border-color: var(--cyan); }
  label.field textarea { min-height: 150px; resize: vertical; line-height: 1.65; }
  .toggle-draft {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 9px 14px;
    background: #031525;
    border: 1px solid var(--border);
    border-radius: 6px;
    cursor: pointer;
    font-size: 13.5px;
    color: var(--text);
  }
  .tag-suggestions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }
  .tag-chip {
    font-size: 12px;
    padding: 3px 9px;
    border-radius: 99px;
    background: rgba(21, 146, 185, 0.14);
    border: 1px solid var(--border);
    color: #9ed4ea;
    cursor: pointer;
  }
  .tag-chip:hover { border-color: var(--cyan); color: #fff; }

  /* Dropzone & Image Cards */
  .dropzone {
    border: 2px dashed rgba(53, 196, 240, 0.45);
    border-radius: 10px;
    padding: 24px;
    text-align: center;
    background: rgba(3, 21, 37, 0.65);
    cursor: pointer;
    transition: all 0.18s ease;
  }
  .dropzone.dragover { background: rgba(21, 146, 185, 0.22); border-color: var(--mint); }
  .dropzone p { margin: 0; color: var(--muted); font-size: 14px; }
  .dropzone strong { color: var(--cyan); }
  .img-list { display: flex; flex-direction: column; gap: 12px; margin-top: 12px; }
  .img-card {
    display: grid;
    grid-template-columns: 140px 1fr auto;
    gap: 14px;
    align-items: center;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px;
  }
  .img-card img {
    width: 140px;
    height: 100px;
    object-fit: contain;
    background: #010c16;
    border-radius: 5px;
  }
  .img-card-fields { display: flex; flex-direction: column; gap: 6px; }
  .img-card-fields input {
    background: #02101c;
    border: 1px solid var(--border);
    border-radius: 5px;
    color: #fff;
    padding: 6px 9px;
    font-size: 13px;
  }
  .img-card-info { font-size: 12px; color: var(--muted); }
  .img-card-btns { display: flex; flex-direction: column; gap: 6px; }

  .editor-footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-top: 16px;
    border-top: 1px solid var(--border);
    gap: 12px;
  }

  /* Modal */
  .modal-bg {
    position: fixed;
    inset: 0;
    background: rgba(1, 10, 18, 0.82);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 1000;
    padding: 20px;
  }
  .modal-bg.open { display: flex; }
  .modal {
    width: 100%;
    max-width: 600px;
    background: var(--panel);
    border: 1px solid var(--border-hi);
    border-radius: 10px;
    padding: 22px;
    display: flex;
    flex-direction: column;
    gap: 14px;
    box-shadow: 0 20px 60px rgba(0,0,0,0.65);
  }
  .modal h3 { margin: 0; color: var(--cyan); }
  .modal pre {
    margin: 0;
    background: #010c16;
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 12px;
    max-height: 220px;
    overflow: auto;
    font-size: 12.5px;
    color: #bfe4f5;
    white-space: pre-wrap;
  }
  .modal-actions { display: flex; justify-content: flex-end; gap: 10px; }

  /* Toast */
  #toast {
    position: fixed;
    bottom: 20px;
    right: 20px;
    background: var(--mint);
    color: #011423;
    font-weight: 700;
    padding: 10px 18px;
    border-radius: 7px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.45);
    opacity: 0;
    transform: translateY(10px);
    transition: all 0.2s ease;
    pointer-events: none;
    z-index: 2000;
  }
  #toast.show { opacity: 1; transform: translateY(0); }
  #toast.error { background: var(--danger); color: #fff; }
</style>
</head>
<body>

<div class="topbar">
  <div class="brand">
    <span>Loumizou Art Journal</span>
    <small id="stat-pill">Loading...</small>
  </div>
  <div class="top-actions">
    <a class="btn-link" href="/preview/blog/index.html" target="_blank">Preview Blog &#8599;</a>
    <button type="button" onclick="openSettingsModal()">Blog Settings</button>
    <button type="button" onclick="openImportModal()">Import WP Uploads</button>
    <button type="button" class="mint" onclick="openGitModal()">Push to GitHub <span id="git-badge"></span></button>
  </div>
</div>

<div class="workspace">
  <aside class="sidebar">
    <div class="sidebar-head">
      <button type="button" class="primary" style="width:100%; justify-content:center;" onclick="newPost()">+ New Post</button>
      <input id="filter-input" type="search" placeholder="Filter posts..." oninput="renderSidebar()">
    </div>
    <div id="post-list" class="post-list"></div>
  </aside>

  <main class="editor-pane">
    <div class="editor-inner">
      <div class="row-2">
        <label class="field">Title
          <input id="f-title" type="text" placeholder="e.g. Desert Scout Study" oninput="autoUpdateSlug()">
        </label>
        <label class="field">Date
          <input id="f-date" type="date" onchange="autoUpdateSlug()">
        </label>
      </div>

      <div class="row-slug">
        <label class="field">URL Slug (auto-generated)
          <input id="f-slug" type="text" placeholder="2026-12-03-desert-scout-study" oninput="slugManuallyEdited=true">
        </label>
        <label class="toggle-draft">
          <input id="f-draft" type="checkbox"> Save as Draft (hidden)
        </label>
      </div>

      <label class="field">Tags (comma separated)
        <input id="f-tags" type="text" placeholder="Characters, Sketches, Digital Painting">
        <div id="tag-suggestions" class="tag-suggestions"></div>
      </label>

      <div>
        <div style="font-size:13px;color:var(--muted);font-weight:600;margin-bottom:6px;">
          Illustrations (auto-converted to optimized WebP, max 1800px)
        </div>
        <div id="dropzone" class="dropzone" onclick="document.getElementById('file-picker').click()">
          <p><strong>Drop illustrations here</strong> or click to browse (PNG, JPG, WebP, GIF)</p>
          <input id="file-picker" type="file" accept="image/*" multiple hidden onchange="handleFiles(this.files); this.value='';">
        </div>
        <div id="img-list" class="img-list"></div>
      </div>

      <label class="field">Story / Studio Note (supports **bold**, *italic*, [links](https://...))
        <textarea id="f-story" placeholder="Write a short note or story about this artwork..."></textarea>
      </label>

      <div class="editor-footer">
        <div>
          <button id="btn-delete" type="button" class="danger" onclick="deleteCurrentPost()">Delete Post</button>
        </div>
        <div style="display:flex;gap:10px;align-items:center;">
          <a id="btn-view-post" class="btn-link" href="#" target="_blank" style="display:none;">Open Post Page &#8599;</a>
          <button id="btn-save" type="button" class="primary" onclick="saveCurrentPost()">Save &amp; Rebuild Blog (Ctrl+S)</button>
        </div>
      </div>
    </div>
  </main>
</div>

<!-- Git Push Modal -->
<div id="modal-git" class="modal-bg" onclick="if(event.target===this) closeModals()">
  <div class="modal">
    <h3>Push Blog Updates to GitHub</h3>
    <div id="git-status-summary" style="font-size:13.5px;color:var(--muted);">Checking git status...</div>
    <pre id="git-status-log"></pre>
    <label class="field">Commit Message
      <input id="git-msg" type="text" value="blog: update art journal posts">
    </label>
    <div class="modal-actions">
      <button type="button" onclick="closeModals()">Close</button>
      <button id="btn-git-push" type="button" class="mint" onclick="doGitPush()">Commit &amp; Push to GitHub</button>
    </div>
  </div>
</div>

<!-- Blog Settings Modal -->
<div id="modal-settings" class="modal-bg" onclick="if(event.target===this) closeModals()">
  <div class="modal">
    <h3>Blog Settings</h3>
    <label class="field">Journal Title
      <input id="s-title" type="text">
    </label>
    <label class="field">Subtitle
      <input id="s-subtitle" type="text">
    </label>
    <div class="modal-actions">
      <button type="button" onclick="closeModals()">Cancel</button>
      <button type="button" class="primary" onclick="saveSettings()">Save &amp; Rebuild</button>
    </div>
  </div>
</div>

<!-- Import WP Uploads Modal -->
<div id="modal-import" class="modal-bg" onclick="if(event.target===this) closeModals()">
  <div class="modal">
    <h3>Import Images from WordPress Uploads Folder</h3>
    <p style="margin:0;font-size:13.5px;color:var(--muted);">
      Once your FTP backup finishes downloading <code>wp-content\uploads</code>, click Import below to convert any new artwork (2015–2021) to WebP and add them as posts without duplicates.
    </p>
    <label class="field">Uploads Folder Path
      <input id="imp-path" type="text">
    </label>
    <pre id="imp-log" style="display:none;"></pre>
    <div class="modal-actions">
      <button type="button" onclick="closeModals()">Close</button>
      <button id="btn-do-import" type="button" class="primary" onclick="doImportUploads()">Import &amp; Rebuild</button>
    </div>
  </div>
</div>

<div id="toast"></div>

<script>
let state = { blogTitle: '', blogSubtitle: '', posts: [], defaultUploadsPath: '' };
let currentId = null;
let currentImages = [];
let slugManuallyEdited = false;

function toast(msg, isErr = false) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = isErr ? 'show error' : 'show';
  clearTimeout(t._timer);
  t._timer = setTimeout(() => { t.className = ''; }, 3000);
}

function slugify(s) {
  return (s || '').toLowerCase().trim().replace(/['’"]+/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'post';
}

function todayISO() {
  const d = new Date();
  return d.toISOString().slice(0, 10);
}

async function api(url, opts = {}) {
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || 'Request failed');
  return data;
}

async function loadAll(selectId = null) {
  const data = await api('/api/data');
  state = data;
  document.getElementById('stat-pill').textContent = `${data.posts.length} posts`;
  updateGitBadge(data.git);
  renderTagSuggestions();
  renderSidebar();
  if (selectId) {
    selectPost(selectId);
  } else if (currentId && state.posts.some(p => p.id === currentId)) {
    selectPost(currentId);
  } else if (state.posts.length > 0) {
    selectPost(state.posts[0].id);
  } else {
    newPost();
  }
}

function updateGitBadge(git) {
  const el = document.getElementById('git-badge');
  if (!git) return;
  el.textContent = git.changeCount > 0 ? `(${git.changeCount})` : '';
}

function renderTagSuggestions() {
  const set = new Set();
  state.posts.forEach(p => (p.tags || []).forEach(t => set.add(t)));
  const el = document.getElementById('tag-suggestions');
  el.innerHTML = Array.from(set).sort().map(t =>
    `<span class="tag-chip" onclick="appendTag('${t.replace(/'/g, "\\'")}')">+ ${escapeHtml(t)}</span>`
  ).join('');
}

function appendTag(tag) {
  const inp = document.getElementById('f-tags');
  const cur = inp.value.split(',').map(s => s.trim()).filter(Boolean);
  if (!cur.some(x => x.toLowerCase() === tag.toLowerCase())) {
    cur.push(tag);
    inp.value = cur.join(', ');
  }
}

function escapeHtml(s) {
  return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function renderSidebar() {
  const q = (document.getElementById('filter-input').value || '').trim().toLowerCase();
  const list = document.getElementById('post-list');
  const items = state.posts.filter(p => {
    if (!q) return true;
    return `${p.title} ${p.date} ${(p.tags||[]).join(' ')} ${p.story||''}`.toLowerCase().includes(q);
  });
  list.innerHTML = items.map(p => {
    const thumb = (p.images && p.images[0]) ? `/preview/blog/${p.images[0].src}` : '';
    const imgHtml = thumb
      ? `<img class="post-thumb" src="${escapeHtml(thumb)}" alt="">`
      : `<div class="post-thumb" style="display:flex;align-items:center;justify-content:center;color:#557;font-size:11px;">TXT</div>`;
    const draft = p.draft ? `<span class="badge-draft">DRAFT</span>` : '';
    return `<div class="post-item ${p.id === currentId ? 'active' : ''}" onclick="selectPost('${escapeHtml(p.id)}')">
      ${imgHtml}
      <div class="post-meta">
        <div class="t">${escapeHtml(p.title)}</div>
        <div class="d"><span>${escapeHtml(p.date)}</span>${draft}</div>
      </div>
    </div>`;
  }).join('');
}

function selectPost(id) {
  const p = state.posts.find(x => x.id === id);
  if (!p) return;
  currentId = p.id;
  slugManuallyEdited = true;
  document.getElementById('f-title').value = p.title || '';
  document.getElementById('f-date').value = p.date || todayISO();
  document.getElementById('f-slug').value = p.slug || p.id;
  document.getElementById('f-tags').value = (p.tags || []).join(', ');
  document.getElementById('f-story').value = p.story || '';
  document.getElementById('f-draft').checked = !!p.draft;
  currentImages = JSON.parse(JSON.stringify(p.images || []));
  document.getElementById('btn-delete').style.display = '';
  const viewBtn = document.getElementById('btn-view-post');
  if (!p.draft) {
    viewBtn.href = `/preview/blog/posts/${p.slug}/index.html`;
    viewBtn.style.display = 'inline-flex';
  } else {
    viewBtn.style.display = 'none';
  }
  renderImages();
  renderSidebar();
}

function newPost() {
  currentId = null;
  slugManuallyEdited = false;
  document.getElementById('f-title').value = '';
  document.getElementById('f-date').value = todayISO();
  document.getElementById('f-slug').value = '';
  document.getElementById('f-tags').value = '';
  document.getElementById('f-story').value = '';
  document.getElementById('f-draft').checked = false;
  currentImages = [];
  document.getElementById('btn-delete').style.display = 'none';
  document.getElementById('btn-view-post').style.display = 'none';
  renderImages();
  renderSidebar();
  document.getElementById('f-title').focus();
}

function autoUpdateSlug() {
  if (slugManuallyEdited) return;
  const dt = document.getElementById('f-date').value || todayISO();
  const title = document.getElementById('f-title').value || '';
  document.getElementById('f-slug').value = title ? `${dt}-${slugify(title)}` : '';
}

function renderImages() {
  const el = document.getElementById('img-list');
  el.innerHTML = currentImages.map((img, i) => `
    <div class="img-card">
      <img src="/preview/blog/${escapeHtml(img.src)}" alt="">
      <div class="img-card-fields">
        <div class="img-card-info">${escapeHtml(img.src)} (${img.width||'?'}&times;${img.height||'?'})</div>
        <input type="text" placeholder="Optional caption..." value="${escapeHtml(img.caption||'')}" oninput="currentImages[${i}].caption=this.value">
        <input type="text" placeholder="Alt text (SEO)..." value="${escapeHtml(img.alt||'')}" oninput="currentImages[${i}].alt=this.value">
      </div>
      <div class="img-card-btns">
        <button type="button" onclick="moveImg(${i},-1)" ${i===0?'disabled':''}>&#8593;</button>
        <button type="button" onclick="moveImg(${i},1)" ${i===currentImages.length-1?'disabled':''}>&#8595;</button>
        <button type="button" class="danger" onclick="removeImg(${i})">&times;</button>
      </div>
    </div>
  `).join('');
}

function moveImg(i, dir) {
  const j = i + dir;
  if (j < 0 || j >= currentImages.length) return;
  [currentImages[i], currentImages[j]] = [currentImages[j], currentImages[i]];
  renderImages();
}

function removeImg(i) {
  currentImages.splice(i, 1);
  renderImages();
}

async function handleFiles(fileList) {
  const files = Array.from(fileList || []);
  if (!files.length) return;
  const slugHint = document.getElementById('f-slug').value.trim() || `${document.getElementById('f-date').value || todayISO()}-${slugify(document.getElementById('f-title').value || 'artwork')}`;
  for (const file of files) {
    toast(`Optimizing ${file.name} to WebP...`);
    const dataUrl = await new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(r.result);
      r.onerror = reject;
      r.readAsDataURL(file);
    });
    try {
      const res = await api('/api/upload', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: file.name, dataUrl, slug: slugHint }),
      });
      currentImages.push({
        src: res.src,
        alt: document.getElementById('f-title').value.trim() || file.name.replace(/\.[^.]+$/, ''),
        width: res.width,
        height: res.height,
        caption: '',
      });
      renderImages();
      toast(`Converted to WebP (${res.sizeKB} KB)`);
    } catch (err) {
      toast(err.message, true);
    }
  }
}

async function saveCurrentPost() {
  const title = document.getElementById('f-title').value.trim();
  const date = document.getElementById('f-date').value || todayISO();
  let slug = document.getElementById('f-slug').value.trim();
  if (!title) return toast('Please enter a title first.', true);
  if (!slug) slug = `${date}-${slugify(title)}`;
  const tags = document.getElementById('f-tags').value.split(',').map(s => s.trim()).filter(Boolean);
  const story = document.getElementById('f-story').value;
  const draft = document.getElementById('f-draft').checked;

  const btn = document.getElementById('btn-save');
  btn.disabled = true;
  try {
    const res = await api('/api/post', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        originalId: currentId,
        id: slug,
        slug,
        title,
        date,
        tags,
        story,
        images: currentImages,
        draft,
      }),
    });
    toast(`Saved & rebuilt! (${res.stats.published} published posts)`);
    await loadAll(res.post.id);
  } catch (err) {
    toast(err.message, true);
  } finally {
    btn.disabled = false;
  }
}

async function deleteCurrentPost() {
  if (!currentId) return;
  if (!confirm('Delete this post permanently?')) return;
  try {
    await api(`/api/post/${encodeURIComponent(currentId)}`, { method: 'DELETE' });
    toast('Post deleted & blog rebuilt.');
    currentId = null;
    await loadAll();
  } catch (err) {
    toast(err.message, true);
  }
}

function closeModals() {
  document.querySelectorAll('.modal-bg').forEach(m => m.classList.remove('open'));
}

async function openGitModal() {
  document.getElementById('modal-git').classList.add('open');
  document.getElementById('git-status-summary').textContent = 'Checking git status...';
  document.getElementById('git-status-log').textContent = '';
  try {
    const g = await api('/api/git-status');
    updateGitBadge(g);
    document.getElementById('git-status-summary').textContent =
      `Branch: ${g.branch} — ${g.changeCount} changed file(s)`;
    document.getElementById('git-status-log').textContent =
      g.changes.length ? g.changes.join('\n') : '(Working tree clean — nothing to push)';
    document.getElementById('btn-git-push').disabled = g.changeCount === 0;
  } catch (err) {
    document.getElementById('git-status-summary').textContent = err.message;
  }
}

async function doGitPush() {
  const btn = document.getElementById('btn-git-push');
  const log = document.getElementById('git-status-log');
  const msg = document.getElementById('git-msg').value.trim() || 'blog: update posts';
  btn.disabled = true;
  log.textContent = 'Running git add, commit & push...';
  try {
    const res = await api('/api/git-push', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: msg }),
    });
    log.textContent = res.output || 'Pushed successfully!';
    toast('Pushed to GitHub!');
    const g = await api('/api/git-status');
    updateGitBadge(g);
  } catch (err) {
    log.textContent = err.message;
    toast('Git push failed — see log.', true);
    btn.disabled = false;
  }
}

function openSettingsModal() {
  document.getElementById('s-title').value = state.blogTitle || '';
  document.getElementById('s-subtitle').value = state.blogSubtitle || '';
  document.getElementById('modal-settings').classList.add('open');
}

async function saveSettings() {
  try {
    await api('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        blogTitle: document.getElementById('s-title').value.trim(),
        blogSubtitle: document.getElementById('s-subtitle').value.trim(),
      }),
    });
    closeModals();
    toast('Blog settings updated & rebuilt!');
    await loadAll(currentId);
  } catch (err) {
    toast(err.message, true);
  }
}

function openImportModal() {
  document.getElementById('imp-path').value = state.defaultUploadsPath || '';
  document.getElementById('imp-log').style.display = 'none';
  document.getElementById('modal-import').classList.add('open');
}

async function doImportUploads() {
  const folder = document.getElementById('imp-path').value.trim();
  const btn = document.getElementById('btn-do-import');
  const log = document.getElementById('imp-log');
  btn.disabled = true;
  log.style.display = 'block';
  log.textContent = 'Scanning folder & converting new images to WebP...';
  try {
    const res = await api('/api/import-uploads', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ folder }),
    });
    log.textContent = `Imported ${res.addedPosts} new post(s) (${res.addedImages} WebP images). Total posts: ${res.stats.total}.`;
    toast(`Imported ${res.addedPosts} posts!`);
    await loadAll();
  } catch (err) {
    log.textContent = err.message;
    toast(err.message, true);
  } finally {
    btn.disabled = false;
  }
}

// Drag & drop + Ctrl+S
const dz = document.getElementById('dropzone');
['dragenter','dragover'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('dragover'); }));
['dragleave','drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('dragover'); }));
dz.addEventListener('drop', e => handleFiles(e.dataTransfer.files));

document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault();
    saveCurrentPost();
  }
});

loadAll();
</script>
</body>
</html>
"""


class BlogManagerHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Keep console output clean
        pass

    def send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def serve_static_preview(self, rel_path: str):
        rel_clean = unquote(rel_path).lstrip("/")
        if not rel_clean or rel_clean.endswith("/"):
            rel_clean += "index.html"
        target = (SITE_DIR / rel_clean).resolve()
        if not str(target).startswith(str(SITE_DIR.resolve())) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        ctype, _ = mimetypes.guess_type(str(target))
        if target.suffix.lower() == ".webp":
            ctype = "image/webp"
        elif target.suffix.lower() == ".woff2":
            ctype = "font/woff2"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            body = ADMIN_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path.startswith("/preview/"):
            self.serve_static_preview(path[len("/preview/") :])
            return

        if path == "/api/data":
            data = load_posts_data()
            data["git"] = get_git_status()
            data["defaultUploadsPath"] = str(DEFAULT_2026_UPLOADS)
            self.send_json(data)
            return

        if path == "/api/git-status":
            self.send_json(get_git_status())
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            if path == "/api/upload":
                body = self.read_json()
                data_url = body.get("dataUrl", "")
                if "," not in data_url:
                    return self.send_json({"error": "Invalid image data"}, 400)
                raw = base64.b64decode(data_url.split(",", 1)[1])
                slug = slugify(body.get("slug") or "artwork")
                stamp = datetime.now().strftime("%H%M%S")
                base_name = f"{slug}-{stamp}"
                idx = 1
                dest = BLOG_IMAGES_DIR / f"{base_name}.webp"
                while dest.exists():
                    idx += 1
                    dest = BLOG_IMAGES_DIR / f"{base_name}-{idx}.webp"
                w, h, sz = convert_bytes_to_webp(raw, dest)
                return self.send_json(
                    {
                        "src": f"images/{dest.name}",
                        "width": w,
                        "height": h,
                        "sizeKB": round(sz / 1024.0, 1),
                    }
                )

            if path == "/api/post":
                body = self.read_json()
                data = load_posts_data()
                orig_id = body.get("originalId")
                slug = slugify(body.get("slug") or f"{body.get('date', '')}-{body.get('title', '')}")

                # Ensure unique slug
                other_ids = {p["id"] for p in data["posts"] if p["id"] != orig_id}
                final_slug = slug
                c = 2
                while final_slug in other_ids:
                    final_slug = f"{slug}-{c}"
                    c += 1

                post_obj = {
                    "id": final_slug,
                    "slug": final_slug,
                    "title": (body.get("title") or "Untitled").strip(),
                    "date": (body.get("date") or datetime.now().strftime("%Y-%m-%d"))[:10],
                    "tags": [t.strip() for t in (body.get("tags") or []) if t.strip()],
                    "story": (body.get("story") or "").strip(),
                    "images": body.get("images") or [],
                    "draft": bool(body.get("draft", False)),
                }

                updated = False
                if orig_id:
                    for i, p in enumerate(data["posts"]):
                        if p["id"] == orig_id:
                            data["posts"][i] = post_obj
                            updated = True
                            break
                if not updated:
                    data["posts"].insert(0, post_obj)

                stats = save_and_rebuild(data)
                return self.send_json({"ok": True, "post": post_obj, "stats": stats})

            if path == "/api/settings":
                body = self.read_json()
                data = load_posts_data()
                if body.get("blogTitle"):
                    data["blogTitle"] = body["blogTitle"]
                if "blogSubtitle" in body:
                    data["blogSubtitle"] = body["blogSubtitle"]
                stats = save_and_rebuild(data)
                return self.send_json({"ok": True, "stats": stats})

            if path == "/api/import-uploads":
                body = self.read_json()
                folder = Path(body.get("folder") or str(DEFAULT_2026_UPLOADS))
                if not folder.exists():
                    return self.send_json({"error": f"Folder not found: {folder}"}, 404)
                data = load_posts_data()
                added_posts, added_imgs = IMPORT_MOD.import_from_uploads_folder(folder, data)
                stats = save_and_rebuild(data)
                return self.send_json(
                    {
                        "ok": True,
                        "addedPosts": added_posts,
                        "addedImages": added_imgs,
                        "stats": stats,
                    }
                )

            if path == "/api/git-push":
                body = self.read_json()
                msg = (body.get("message") or "blog: update posts").strip()
                logs = []
                rc, out = run_git(["add", "blog", "sitemap.xml", "index.html", "characters/index.html", "environments/index.html", "storyboard/index.html", "about/index.html", "blog-build.py", "blog-manager.py", "import-wp-blog.py", "Open-Blog-Manager.bat"])
                logs.append(f"$ git add ...\n{out}")
                if rc != 0:
                    return self.send_json({"error": "\n".join(logs)}, 500)

                rc, out = run_git(["commit", "-m", msg])
                logs.append(f'$ git commit -m "{msg}"\n{out}')
                if rc != 0 and "nothing to commit" not in out.lower():
                    return self.send_json({"error": "\n".join(logs)}, 500)

                rc, out = run_git(["push"])
                logs.append(f"$ git push\n{out}")
                if rc != 0:
                    return self.send_json({"error": "\n".join(logs)}, 500)

                return self.send_json({"ok": True, "output": "\n\n".join(logs)})

            self.send_error(HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self.send_json({"error": str(exc)}, 500)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/post/"):
            post_id = unquote(path[len("/api/post/") :])
            data = load_posts_data()
            before = len(data["posts"])
            data["posts"] = [p for p in data["posts"] if p["id"] != post_id]
            if len(data["posts"]) == before:
                return self.send_json({"error": "Post not found"}, 404)
            stats = save_and_rebuild(data)
            return self.send_json({"ok": True, "stats": stats})
        self.send_error(HTTPStatus.NOT_FOUND)


def main():
    server = None
    bound_port = PORT
    for candidate in range(PORT, PORT + 50):
        try:
            server = ThreadingHTTPServer((HOST, candidate), BlogManagerHandler)
            bound_port = candidate
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError(f"Could not bind any port in range {PORT}-{PORT + 49}")
    url = f"http://{HOST}:{bound_port}/"
    print(f"Loumizou Blog Manager running at {url}")
    print("Press Ctrl+C to stop.")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
        server.server_close()


if __name__ == "__main__":
    main()
