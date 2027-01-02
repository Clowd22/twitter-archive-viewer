#!/usr/bin/env python3
"""
X（Twitter）のいいね欄 DOM からツイート情報を抽出する共通モジュール。

ログイン済みブラウザで取得するため、鍵アカウント（protected）のツイートでも
DOM 上に見えている情報（投稿者名・@ユーザー名・アイコン・画像・動画サムネイル）を取得できる。

抽出フィールド:
  text, url, date,
  author_name, author_screen_name, author_avatar,
  images（画像URL配列）,
  videos（[{url:'', thumbnail:..., duration:None}] 形式。動画本体URLは後で fetch_videos.py が取得）,
  has_video
"""

EXTRACT_JS = r"""() => {
    const results = [];
    document.querySelectorAll('article').forEach(art => {
        // ---- 投稿者名・@ユーザー名 ----
        let authorName = '';
        let authorScreen = '';
        const userNameEl = art.querySelector('[data-testid="User-Name"]');
        if (userNameEl) {
            const lines = (userNameEl.innerText || '').split('\n').map(s => s.trim()).filter(Boolean);
            if (lines.length) authorName = lines[0];
            const handleLine = lines.find(l => l.startsWith('@'));
            if (handleLine) authorScreen = handleLine.slice(1).trim();
            if (!authorScreen) {
                const a = userNameEl.querySelector('a[href^="/"]');
                if (a) {
                    const h = (a.getAttribute('href') || '').split('/')[1] || '';
                    if (/^[A-Za-z0-9_]+$/.test(h)) authorScreen = h;
                }
            }
        }
        // ---- アイコン ----
        let authorAvatar = '';
        const avImg = art.querySelector('[data-testid="Tweet-User-Avatar"] img')
            || art.querySelector('img[src*="/profile_images/"]');
        if (avImg) {
            authorAvatar = avImg.getAttribute('src') || '';
            // 高解像度版に置換（_normal -> _400x400）
            authorAvatar = authorAvatar.replace(/_normal(\.\w+)$/, '_400x400$1');
        }
        // ---- ツイートURL（投稿者本人のstatusリンクを優先） ----
        let url = '';
        const statusLinks = [];
        art.querySelectorAll('a[href*="/status/"]').forEach(a => {
            const href = a.getAttribute('href') || '';
            const m = href.match(/^\/([A-Za-z0-9_]+)\/status\/(\d+)/);
            if (m) statusLinks.push({ screen: m[1], id: m[2] });
        });
        if (statusLinks.length) {
            const own = authorScreen
                ? statusLinks.find(s => s.screen.toLowerCase() === authorScreen.toLowerCase())
                : null;
            const chosen = own || statusLinks[0];
            url = 'https://x.com/' + chosen.screen + '/status/' + chosen.id;
        }
        if (!url) return;
        // ---- 日時 ----
        let date = '';
        const timeEl = art.querySelector('time');
        if (timeEl) date = timeEl.getAttribute('datetime') || '';
        // ---- 本文 ----
        const lines = (art.innerText || '').split('\n').map(s => s.trim()).filter(s => s);
        let start = 0;
        if (lines[0] && !lines[0].startsWith('@')) start = 1;
        if (lines[start] && lines[start].startsWith('@')) start += 1;
        if (start < lines.length && /^\d|^[0-9]{4}年|時間|分|秒|日|昨日|月|年/.test(lines[start])) start += 1;
        let end = lines.length;
        while (end > start && /^[\d.,万]+$/.test(lines[end - 1])) end -= 1;
        const text = lines.slice(start, end).join(' ');
        // ---- 画像（pbs.twimg.com/media/ のみ。動画サムネイルは videos 側へ） ----
        const images = [];
        art.querySelectorAll('img').forEach(i => {
            const src = i.getAttribute('src') || '';
            if (/pbs\.twimg\.com\/media\//.test(src)) {
                if (!images.includes(src)) images.push(src);
            }
        });
        // ---- 動画サムネイル（video要素のposterやサムネイルimgから取得） ----
        const videos = [];
        const seenThumb = new Set();
        art.querySelectorAll('video').forEach(v => {
            let thumb = v.getAttribute('poster') || '';
            if (!thumb) {
                const cont = v.closest('[data-testid="videoPlayer"]') || v.parentElement;
                const im = cont ? cont.querySelector('img') : null;
                if (im) thumb = im.getAttribute('src') || '';
            }
            if (thumb && seenThumb.has(thumb)) return;
            if (thumb) seenThumb.add(thumb);
            videos.push({ url: '', thumbnail: thumb, duration: null });
        });
        art.querySelectorAll('img').forEach(i => {
            const src = i.getAttribute('src') || '';
            if (/pbs\.twimg\.com\/(amplify_video_thumb|ext_tw_video_thumb|tweet_video_thumb)\//.test(src)) {
                if (!seenThumb.has(src)) {
                    seenThumb.add(src);
                    videos.push({ url: '', thumbnail: src, duration: null });
                }
            }
        });
        results.push({
            text,
            url,
            date,
            author_name: authorName,
            author_screen_name: authorScreen,
            author_avatar: authorAvatar,
            images,
            videos,
            has_video: videos.length > 0 || art.querySelectorAll('video').length > 0
        });
    });
    return results;
}"""


def extract_tweets(page):
    """現在の DOM からツイート情報を抽出"""
    return page.evaluate(EXTRACT_JS)


def merge_tweets(existing, scraped):
    """既存データとマージする。

    - 新規URLは先頭に追加
    - 既存URLは、欠けているフィールド（投稿者情報・アイコン・画像・動画など）を
      DOM で取得した情報で補完する
    """
    by_url = {}
    for t in existing:
        if t.get("url"):
            by_url[t["url"]] = t

    new_items = []
    for t in scraped:
        url = t.get("url")
        if not url:
            continue
        ex = by_url.get(url)
        if ex is not None:
            for k in ("author_name", "author_screen_name", "author_avatar", "date", "text"):
                if not ex.get(k) and t.get(k):
                    ex[k] = t[k]
            if not ex.get("author_id") and t.get("author_id"):
                ex["author_id"] = t["author_id"]
            if not ex.get("images") and t.get("images"):
                ex["images"] = t["images"]
            if not ex.get("videos") and t.get("videos"):
                ex["videos"] = t["videos"]
            if t.get("has_video"):
                ex["has_video"] = True
        else:
            new_items.append(t)
            by_url[url] = t

    return new_items + existing
