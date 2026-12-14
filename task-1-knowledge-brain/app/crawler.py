from __future__ import annotations

import asyncio
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.db import db_session, utc_now
from app.llm import describe_image_from_url

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "this", "that", "it", "as", "can", "you", "your", "how", "what", "when",
}


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def token_freq(text: str) -> dict[str, int]:
    return dict(Counter(tokenize(text)))


def chunk_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[tuple[str, str]]:
    """Split article text into overlapping chunks with section headings."""
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[tuple[str, str]] = []
    current = ""
    current_heading = "Overview"

    for para in paragraphs:
        if len(para) < 90 and not para.endswith(".") and para.istitle():
            current_heading = para

        if len(current) + len(para) + 2 <= max_chars:
            current = f"{current}\n\n{para}".strip()
        else:
            if current:
                chunks.append((current_heading, current))
                tail = current[-overlap:] if len(current) > overlap else ""
                current = f"{tail}\n\n{para}".strip()
            else:
                # Single very long paragraph
                for i in range(0, len(para), max_chars - overlap):
                    chunks.append((current_heading, para[i : i + max_chars]))
                current = ""

    if current:
        chunks.append((current_heading, current))
    return chunks or [("Overview", text[:max_chars])]


@dataclass
class SitemapEntry:
    url: str
    lastmod: str


def parse_sitemap_xml(xml_text: str) -> list[SitemapEntry]:
    root = ET.fromstring(xml_text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    entries: list[SitemapEntry] = []
    for url_el in root.findall("sm:url", ns):
        loc_el = url_el.find("sm:loc", ns)
        if loc_el is None or not loc_el.text:
            continue
        loc = loc_el.text.strip()
        if "/support/solutions/articles/" not in loc:
            continue
        lastmod_el = url_el.find("sm:lastmod", ns)
        lastmod = lastmod_el.text.strip() if lastmod_el is not None and lastmod_el.text else ""
        entries.append(SitemapEntry(url=loc, lastmod=lastmod))
    return entries


def parse_article_html(html: str, url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")

    # Title
    title_el = soup.select_one("h2.heading, h1.article-title, h1, title")
    title = title_el.get_text(" ", strip=True) if title_el else url.split("/")[-1]
    title = re.sub(r"\s*:\s*Brilliant Directories.*$", "", title).strip()

    # Breadcrumbs: Home > Solutions > Category > Folder
    crumbs = [
        a.get_text(" ", strip=True)
        for a in soup.select(".breadcrumb a, nav.breadcrumb a, ol.breadcrumb li a")
        if a.get_text(" ", strip=True)
    ]
    filtered = [c for c in crumbs if c.lower() not in ("home", "solutions", "solution home")]
    category = filtered[0] if len(filtered) >= 1 else "General"
    folder = filtered[1] if len(filtered) >= 2 else "General"

    # Body container
    body_el = (
        soup.select_one("article.article-body, div.article-body, #article-body, .solution-article")
        or soup.body
    )

    images: list[dict[str, str]] = []
    if body_el:
        for img in body_el.select("img"):
            src = (img.get("src") or img.get("data-src") or "").strip()
            if not src or src.startswith("data:") or "avatar" in src.lower() or "icon" in src.lower():
                continue
            if src.startswith("//"):
                src = f"https:{src}"
            elif src.startswith("/"):
                src = f"https://support.brilliantdirectories.com{src}"
            alt = (img.get("alt") or img.get("title") or "").strip()
            images.append({"url": src, "alt": alt})

        for tag in body_el.select("script, style, nav, footer, .article-vote"):
            tag.decompose()
        text = body_el.get_text("\n\n", strip=True)
    else:
        text = ""

    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return {
        "title": title,
        "category": category,
        "folder": folder,
        "text": text,
        "images": images[:6],  # cap per article to avoid noise
    }


def index_article(
    url: str,
    title: str,
    category: str,
    folder: str,
    content_text: str,
    lastmod: str = "",
    source_type: str = "help_center",
    images: list[dict[str, str]] | None = None,
) -> int:
    """Upsert an article, its screenshot descriptions, and its FTS5 + token chunks."""
    full_text = content_text.strip()
    if images:
        img_notes = "\n".join(
            f"[Screenshot: {img.get('vision_description') or img.get('alt') or img['url']}]"
            for img in images
        )
        full_text = f"{full_text}\n\n{img_notes}".strip()

    content_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
    now = utc_now()

    with db_session() as conn:
        existing = conn.execute(
            "SELECT id, content_hash FROM articles WHERE url = ?", (url,)
        ).fetchone()

        if existing:
            article_id = int(existing["id"])
            # Delete old FTS rows for this article's chunks
            old_chunk_ids = [
                r["id"]
                for r in conn.execute(
                    "SELECT id FROM chunks WHERE article_id = ?", (article_id,)
                ).fetchall()
            ]
            for cid in old_chunk_ids:
                conn.execute("DELETE FROM chunks_fts WHERE rowid = ?", (cid,))
            conn.execute("DELETE FROM chunks WHERE article_id = ?", (article_id,))
            conn.execute("DELETE FROM article_images WHERE article_id = ?", (article_id,))
            conn.execute(
                """
                UPDATE articles
                SET title = ?, category = ?, folder = ?, content_text = ?,
                    content_hash = ?, lastmod = ?, source_type = ?,
                    status = 'active', updated_at = ?
                WHERE id = ?
                """,
                (title, category, folder, full_text, content_hash, lastmod, source_type, now, article_id),
            )
        else:
            cur = conn.execute(
                """
                INSERT INTO articles (
                    url, title, category, folder, content_text, content_hash,
                    lastmod, source_type, status, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (url, title, category, folder, full_text, content_hash, lastmod, source_type, now),
            )
            article_id = int(cur.lastrowid)

        if images:
            for img in images:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO article_images (
                        article_id, image_url, alt_text, vision_description, processed_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        article_id,
                        img["url"],
                        img.get("alt", ""),
                        img.get("vision_description", ""),
                        now,
                    ),
                )

        for idx, (heading, ctext) in enumerate(chunk_text(full_text)):
            freqs = token_freq(f"{title} {category} {folder} {heading} {ctext}")
            cur = conn.execute(
                """
                INSERT INTO chunks (article_id, chunk_index, heading, text, token_freq_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (article_id, idx, heading, ctext, json.dumps(freqs)),
            )
            chunk_id = int(cur.lastrowid)
            conn.execute(
                """
                INSERT INTO chunks_fts (rowid, title, category, folder, heading, text)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (chunk_id, title, category, folder, heading, ctext),
            )

    return article_id


def remove_article_by_url(url: str) -> bool:
    """Mark an article removed and purge its searchable chunks so it stops appearing in answers."""
    with db_session() as conn:
        row = conn.execute("SELECT id FROM articles WHERE url = ?", (url,)).fetchone()
        if not row:
            return False
        article_id = int(row["id"])
        chunk_ids = [
            r["id"]
            for r in conn.execute("SELECT id FROM chunks WHERE article_id = ?", (article_id,)).fetchall()
        ]
        for cid in chunk_ids:
            conn.execute("DELETE FROM chunks_fts WHERE rowid = ?", (cid,))
        conn.execute("DELETE FROM chunks WHERE article_id = ?", (article_id,))
        conn.execute(
            "UPDATE articles SET status = 'removed', updated_at = ? WHERE id = ?",
            (utc_now(), article_id),
        )
    return True


async def fetch_sitemap(sitemap_url: str | None = None) -> list[SitemapEntry]:
    target = sitemap_url or settings.sitemap_url
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        resp = await client.get(target, headers={"User-Agent": "BusinessLabs-KnowledgeBrain/1.0"})
        resp.raise_for_status()
        return parse_sitemap_xml(resp.text)


async def crawl_single_article(
    client: httpx.AsyncClient,
    entry: SitemapEntry,
    analyze_images: bool = True,
) -> bool:
    for attempt in range(3):
        try:
            resp = await client.get(
                entry.url,
                headers={"User-Agent": "BusinessLabs-KnowledgeBrain/1.0 (polite-indexer)"},
            )
            if resp.status_code in (429, 500, 502, 503, 504):
                await asyncio.sleep(2.0 * (attempt + 1))
                continue
            resp.raise_for_status()
            parsed = parse_article_html(resp.text, entry.url)

            enriched_images: list[dict[str, str]] = []
            for img in parsed["images"]:
                desc = (
                    await describe_image_from_url(img["url"], parsed["title"], img["alt"])
                    if analyze_images
                    else img["alt"]
                )
                enriched_images.append(
                    {"url": img["url"], "alt": img["alt"], "vision_description": desc}
                )

            index_article(
                url=entry.url,
                title=parsed["title"],
                category=parsed["category"],
                folder=parsed["folder"],
                content_text=parsed["text"],
                lastmod=entry.lastmod,
                source_type="help_center",
                images=enriched_images,
            )
            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO crawl_state (url, lastmod, status, attempts, last_error, updated_at)
                    VALUES (?, ?, 'done', ?, '', ?)
                    ON CONFLICT(url) DO UPDATE SET
                        lastmod=excluded.lastmod, status='done',
                        attempts=excluded.attempts, last_error='', updated_at=excluded.updated_at
                    """,
                    (entry.url, entry.lastmod, attempt + 1, utc_now()),
                )
            return True
        except Exception as exc:
            if attempt == 2:
                with db_session() as conn:
                    conn.execute(
                        """
                        INSERT INTO crawl_state (url, lastmod, status, attempts, last_error, updated_at)
                        VALUES (?, ?, 'failed', ?, ?, ?)
                        ON CONFLICT(url) DO UPDATE SET
                            status='failed', attempts=attempts+1,
                            last_error=excluded.last_error, updated_at=excluded.updated_at
                        """,
                        (entry.url, entry.lastmod, attempt + 1, str(exc)[:300], utc_now()),
                    )
                return False
            await asyncio.sleep(1.5 * (attempt + 1))
    return False


async def run_polite_crawl(
    max_articles: int = 30,
    resume: bool = True,
    analyze_images: bool = True,
) -> dict[str, Any]:
    """Polite, batched, resumable crawl of Brilliant Directories sitemap."""
    entries = await fetch_sitemap()

    with db_session() as conn:
        now = utc_now()
        for e in entries:
            conn.execute(
                """
                INSERT OR IGNORE INTO crawl_state (url, lastmod, status, attempts, last_error, updated_at)
                VALUES (?, ?, 'pending', 0, '', ?)
                """,
                (e.url, e.lastmod, now),
            )
        if resume:
            rows = conn.execute(
                "SELECT url, lastmod FROM crawl_state WHERE status IN ('pending', 'failed') LIMIT ?",
                (max_articles,),
            ).fetchall()
            to_crawl = [SitemapEntry(url=r["url"], lastmod=r["lastmod"]) for r in rows]
        else:
            to_crawl = entries[:max_articles]

    succeeded = 0
    failed = 0
    batch_size = max(1, settings.crawl_batch_size)

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        for i in range(0, len(to_crawl), batch_size):
            batch = to_crawl[i : i + batch_size]
            for entry in batch:
                ok = await crawl_single_article(client, entry, analyze_images=analyze_images)
                if ok:
                    succeeded += 1
                else:
                    failed += 1
                await asyncio.sleep(settings.crawl_delay_seconds)

    return {
        "sitemap_total": len(entries),
        "attempted": len(to_crawl),
        "succeeded": succeeded,
        "failed": failed,
    }


async def run_daily_sync(max_updates: int = 30, analyze_images: bool = True) -> dict[str, Any]:
    """Compare live sitemap against local DB: add new, update changed, remove deleted."""
    entries = await fetch_sitemap()
    live_map = {e.url: e.lastmod for e in entries}

    with db_session() as conn:
        existing_rows = conn.execute(
            "SELECT url, lastmod, status FROM articles WHERE source_type = 'help_center'"
        ).fetchall()
    existing_map = {r["url"]: (r["lastmod"], r["status"]) for r in existing_rows}

    added = [SitemapEntry(u, lm) for u, lm in live_map.items() if u not in existing_map]
    updated = [
        SitemapEntry(u, lm)
        for u, lm in live_map.items()
        if u in existing_map and existing_map[u][0] != lm and lm != ""
    ]
    removed_urls = [
        u for u, (_, st) in existing_map.items() if u not in live_map and st == "active"
    ]

    for url in removed_urls:
        remove_article_by_url(url)

    work = (added + updated)[:max_updates]
    processed = 0
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        for entry in work:
            if await crawl_single_article(client, entry, analyze_images=analyze_images):
                processed += 1
            await asyncio.sleep(settings.crawl_delay_seconds)

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO sync_history (added_count, updated_count, removed_count, details_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                len(added),
                len(updated),
                len(removed_urls),
                json.dumps({"processed_now": processed, "removed_urls": removed_urls[:20]}),
                utc_now(),
            ),
        )

    return {
        "added_detected": len(added),
        "updated_detected": len(updated),
        "removed_purged": len(removed_urls),
        "processed_now": processed,
    }
