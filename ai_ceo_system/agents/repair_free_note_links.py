import html as html_lib
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*args, **kwargs):
        return False

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
load_dotenv(os.path.join(ROOT_DIR, ".env"))

DATA_DIR = os.path.join(ROOT_DIR, "ai_ceo_system", "data")
PROFILE_DIR = os.path.join(DATA_DIR, "note_browser_profile")
SPECIALIST_STATE_PATH = os.path.join(DATA_DIR, "specialist_paid_notes.json")
WRONG_SUBSIDY_URL = "https://note.com/toproad_1989/n/n26ebbea33691"
FLAGSHIP_50_URL = "https://note.com/toproad_1989/n/n5d0e28a74f91"

# 無料記事key -> テーマ完全一致の単品¥500キット (なければ None = 誤爆リンク撤去＋本命URLへ)
EXACT_MATCH_OVERRIDES = {
    "n60a203f72855": ("nc879221c3023", "Amazon・楽天の競合レビュー感情分析＆商品改善タスク抽出キット（¥500）"),
    "n129393b66060": ("nfc0f1324e42d", "採用の書類選考・候補者スコアリング＆面接質問自動化キット（¥500）"),
    "ncafc405d047e": ("n48455e1040ef", "SEO記事の構成案・見出し設計＆FAQ構造化データ量産キット（¥500）"),
    "nbbe8ff68a0a2": ("n84d9d82de3ce", "スタッフ希望シフト回収＆スプレッドシート自動編成キット（¥500）"),
    "n70171b631e61": ("n284acdc747a4", "EC・物販の在庫切れ検知・競合価格監視＆自動通知キット（¥500）"),
}


def get_autonomous_blueprint_url() -> str:
    if os.path.exists(SPECIALIST_STATE_PATH):
        try:
            with open(SPECIALIST_STATE_PATH, "r", encoding="utf-8") as f:
                items = json.load(f).get("items", [])
            for it in items:
                if it.get("slug") == "autonomous-ai-media-blueprint" and it.get("url"):
                    return it["url"]
        except Exception:
            pass
    return ""


def find_mismatched_free_notes(limit: int = 8) -> list[dict]:
    notes = []
    for p in range(1, 10):
        req = urllib.request.Request(
            f"https://note.com/api/v2/creators/toproad_1989/contents?kind=note&page={p}",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            d = json.loads(resp.read().decode("utf-8")).get("data", {})
        notes.extend(d.get("contents", []))
        if d.get("isLastPage", True) or not d.get("contents"):
            break

    mismatched = []
    for c in notes:
        if (c.get("price") or 0) > 0:
            continue
        k = c.get("key")
        name = c.get("name") or ""
        if "補助金" in name.split("をAI")[0]:
            continue
        try:
            req = urllib.request.Request(f"https://note.com/api/v3/notes/{k}", headers={"User-Agent": "Mozilla/5.0"})
            body = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8")).get("data", {}).get("body", "") or ""
        except Exception:
            continue
        if "n26ebbea33691" in body:
            mismatched.append({
                "key": k,
                "title": name,
                "likes": c.get("likeCount", 0) or 0,
                "override": EXACT_MATCH_OVERRIDES.get(k),
            })

    # 一致キットを持つ上位スキ記事を最優先、それ以外はスキ数順
    mismatched.sort(key=lambda x: (1 if x["override"] else 0, x["likes"]), reverse=True)
    return mismatched[:limit]


def _rewrite_body_html(orig_html: str, override: tuple[str, str] | None, blueprint_url: str) -> str:
    new_html = orig_html
    if override:
        kit_key, kit_label = override
        correct_url = f"https://note.com/toproad_1989/n/{kit_key}"
        new_html = new_html.replace(WRONG_SUBSIDY_URL, correct_url)
    else:
        # 一致する¥500単品がないテーマは、誤爆していた補助金キット文ごと本命の案内へ安全置換する
        target_url = blueprint_url or FLAGSHIP_50_URL
        new_html = re.sub(
            r"<p[^>]*>[^<]*単品ワンコイン版[^<]*</p>\s*<p[^>]*>\s*<a[^>]*n26ebbea33691[^>]*>.*?</a>\s*</p>",
            f'<p>この仕組み自体を毎朝自動で回している「自律AIメディア構築キット（¥980）」の全設計図も公開しています👇</p>'
            f'<p><a href="{target_url}" target="_blank" rel="noopener">{target_url}</a></p>',
            new_html,
            flags=re.S,
        )
        new_html = new_html.replace(WRONG_SUBSIDY_URL, target_url)

    # 一致¥500キット置換済みの人気記事にも、重複していなければ本命blueprint導線を末尾へ1行追加
    if override and blueprint_url and blueprint_url not in new_html:
        new_html += (
            f'<p><br></p>'
            f'<p>■ 【補足】この記事やショート動画を毎朝自動で生み出している裏側の仕組み（¥980）も全公開中です👇<br>'
            f'<a href="{blueprint_url}" target="_blank" rel="noopener">{blueprint_url}</a></p>'
        )
    return new_html


def repair_mismatched_links(limit: int = 8) -> dict:
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or sync_playwright is None:
        return {"status": "skipped", "repaired": []}

    targets = find_mismatched_free_notes(limit=limit)
    if not targets:
        return {"status": "no_mismatched_links_found", "repaired": []}

    blueprint_url = get_autonomous_blueprint_url()
    email = os.getenv("NOTE_EMAIL", "").strip()
    password = os.getenv("NOTE_PASSWORD", "").strip()
    repaired = []

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            channel="chrome",
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
            no_viewport=True,
        )
        page = context.pages[0] if context.pages else context.new_page()

        for tgt in targets:
            key = tgt["key"]
            edit_url = f"https://editor.note.com/notes/{key}/edit/"
            print(f"[RepairFreeLinks] Fixing {key} (likes={tgt['likes']}): {tgt['title'][:28]}...")
            page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(4)
            if "login" in page.url and email and password:
                inputs = page.locator("input")
                if inputs.count() >= 2:
                    inputs.nth(0).click()
                    inputs.nth(0).press_sequentially(email, delay=40)
                    time.sleep(0.5)
                    inputs.nth(1).click()
                    inputs.nth(1).press_sequentially(password, delay=40)
                    time.sleep(1.0)
                    page.locator('button:has-text("ログイン")').first.click()
                    time.sleep(7)
                    page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(4)

            if "login" in page.url:
                print("[RepairFreeLinks] Not logged in, stopping.")
                break

            body_box = page.locator('.ProseMirror, div[contenteditable="true"]').first
            body_box.wait_for(state="visible", timeout=20000)
            orig_html = page.evaluate(
                """() => {
                    const ed = document.querySelector('.ProseMirror') || document.querySelector('div[contenteditable="true"]');
                    return ed ? ed.innerHTML : '';
                }"""
            )
            if "n26ebbea33691" not in orig_html:
                continue

            updated_html = _rewrite_body_html(orig_html, tgt["override"], blueprint_url)
            body_box.click()
            time.sleep(0.4)
            page.keyboard.press("Control+A")
            time.sleep(0.3)
            page.keyboard.press("Backspace")
            time.sleep(0.5)
            page.evaluate(
                """(htmlStr) => {
                    const editor = document.querySelector('.ProseMirror') || document.querySelector('div[contenteditable="true"]');
                    editor.focus();
                    const dt = new DataTransfer();
                    dt.setData('text/html', htmlStr);
                    dt.setData('text/plain', htmlStr.replace(/<[^>]+>/g, '\\n'));
                    editor.dispatchEvent(new ClipboardEvent('paste', {
                        bubbles: true,
                        cancelable: true,
                        clipboardData: dt
                    }));
                }""",
                updated_html,
            )
            time.sleep(2.5)

            page.locator('button:has-text("公開に進む")').first.click()
            time.sleep(3.5)
            final_btn = page.locator('button:has-text("更新する"), button:has-text("投稿する")').first
            if final_btn.is_visible(timeout=5000):
                final_btn.click()
                time.sleep(5)

            repaired.append({
                "key": key,
                "likes": tgt["likes"],
                "title": tgt["title"],
                "mapped_to": tgt["override"][0] if tgt["override"] else (blueprint_url or FLAGSHIP_50_URL),
            })

        context.close()

    return {
        "status": "repaired",
        "blueprint_url": blueprint_url,
        "count": len(repaired),
        "repaired": repaired,
    }


FREE_TOOLS_HUB_URL = "https://toproad-creator.github.io/autoflow-ai-ceo/free-tools.html"
AFFILIATE_PRIORITY_KEYWORDS = ("確定申告", "青色申告", "領収書", "請求書", "電子帳簿", "補助金", "経費", "EC", "外注", "クレカ", "会計")


def find_notes_missing_free_tools_hub(limit: int = 5) -> list[dict]:
    """公開済みの無料note(price == 0)から、まだ free-tools.html 誘導が入っていない記事を高親和性＆スキ数順で返す。"""
    notes = []
    for p in range(1, 30):
        req = urllib.request.Request(
            f"https://note.com/api/v2/creators/toproad_1989/contents?kind=note&page={p}",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            d = json.loads(resp.read().decode("utf-8")).get("data", {})
        notes.extend(d.get("contents", []))
        if d.get("isLastPage", True) or not d.get("contents"):
            break

    targets = []
    for c in notes:
        if (c.get("price") or 0) > 0:
            continue
        k = c.get("key")
        if not k or k == "n5d0e28a74f91":
            continue
        name = c.get("name") or ""
        try:
            req = urllib.request.Request(f"https://note.com/api/v3/notes/{k}", headers={"User-Agent": "Mozilla/5.0"})
            body = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8")).get("data", {}).get("body", "") or ""
        except Exception:
            continue
        if "free-tools.html" not in body and len(body) > 400:
            is_acct = any(kw in name for kw in AFFILIATE_PRIORITY_KEYWORDS)
            targets.append({
                "key": k,
                "title": name,
                "likes": c.get("likeCount", 0) or 0,
                "is_accounting_affinity": is_acct,
            })

    targets.sort(key=lambda x: (1 if x["is_accounting_affinity"] else 0, x["likes"]), reverse=True)
    return targets[:limit]


def _inject_hub_block_html(orig_html: str, is_accounting: bool) -> str:
    if "free-tools.html" in orig_html:
        return orig_html

    if is_accounting:
        bridge_html = (
            '<p>※正直にお伝えすると、手元シート内の集計は上のGASで十分自動化できますが、'
            '「銀行口座・クレカ明細の自動取り込み」「電子帳簿保存法対応」「e-Tax向けの確定申告書類作成」までを個人コードで保守するのは現実的ではありません。'
            '外部連携まで丸ごと自動化したい場合は、無料会員登録から試せる公式クラウド会計サービスと使い分けるのが一番失敗しません👇</p>'
            f'<p><a href="{FREE_TOOLS_HUB_URL}" target="_blank" rel="noopener">{FREE_TOOLS_HUB_URL}</a></p>'
        )
    else:
        bridge_html = (
            '<p>※正直にお伝えすると、定型作業の自動化スクリプトは自作できても、'
            '「LP・画像デザイン・動画編集・複雑なツール構築」までゼロから自分で作ろうとすると本業の時間が大きく削られてしまいます。'
            '苦手な専門作業だけは、無料会員登録で実績と相場を比較できるプロ外注窓口と上手に使い分けるのが近道です👇</p>'
            f'<p><a href="{FREE_TOOLS_HUB_URL}" target="_blank" rel="noopener">{FREE_TOOLS_HUB_URL}</a></p>'
        )

    m = re.search(r"<h2[^>]*>■\s*5\.", orig_html)
    if m:
        idx = m.start()
        return orig_html[:idx] + bridge_html + "<p><br></p>" + orig_html[idx:]
    return orig_html + "<p><br></p>" + bridge_html


def inject_free_tools_hub_into_existing_notes(limit: int = 5) -> dict:
    """公開済みの人気無料note(price == 0)へ、自作の限界から free-tools.html への納得誘導を安全に追加する。"""
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or sync_playwright is None:
        return {"status": "skipped", "updated": []}

    targets = find_notes_missing_free_tools_hub(limit=limit)
    if not targets:
        return {"status": "all_free_notes_already_have_hub", "count": 0, "updated": []}

    email = os.getenv("NOTE_EMAIL", "").strip()
    password = os.getenv("NOTE_PASSWORD", "").strip()
    updated = []

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            channel="chrome",
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
            no_viewport=True,
        )
        page = context.pages[0] if context.pages else context.new_page()

        for tgt in targets:
            key = tgt["key"]
            edit_url = f"https://editor.note.com/notes/{key}/edit/"
            print(f"[InjectFreeToolsHub] Updating {key} (likes={tgt['likes']}): {tgt['title'][:28]}...")
            page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(4)
            if "login" in page.url and email and password:
                inputs = page.locator("input")
                if inputs.count() >= 2:
                    inputs.nth(0).click()
                    inputs.nth(0).press_sequentially(email, delay=40)
                    time.sleep(0.5)
                    inputs.nth(1).click()
                    inputs.nth(1).press_sequentially(password, delay=40)
                    time.sleep(1.0)
                    page.locator('button:has-text("ログイン")').first.click()
                    time.sleep(7)
                    page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(4)

            if "login" in page.url:
                print("[InjectFreeToolsHub] Not logged in, stopping.")
                break

            body_box = page.locator('.ProseMirror, div[contenteditable="true"]').first
            body_box.wait_for(state="visible", timeout=20000)
            orig_html = page.evaluate(
                """() => {
                    const ed = document.querySelector('.ProseMirror') || document.querySelector('div[contenteditable="true"]');
                    return ed ? ed.innerHTML : '';
                }"""
            )
            if len(orig_html) <= 500 or "free-tools.html" in orig_html:
                continue

            updated_html = _inject_hub_block_html(orig_html, tgt["is_accounting_affinity"])
            body_box.click()
            time.sleep(0.4)
            page.keyboard.press("Control+A")
            time.sleep(0.3)
            page.keyboard.press("Backspace")
            time.sleep(0.5)
            page.evaluate(
                """(htmlStr) => {
                    const editor = document.querySelector('.ProseMirror') || document.querySelector('div[contenteditable="true"]');
                    editor.focus();
                    const dt = new DataTransfer();
                    dt.setData('text/html', htmlStr);
                    dt.setData('text/plain', htmlStr.replace(/<[^>]+>/g, '\\n'));
                    editor.dispatchEvent(new ClipboardEvent('paste', {
                        bubbles: true,
                        cancelable: true,
                        clipboardData: dt
                    }));
                }""",
                updated_html,
            )
            time.sleep(2.5)

            page.locator('button:has-text("公開に進む")').first.click()
            time.sleep(3.5)
            final_btn = page.locator('button:has-text("更新する"), button:has-text("投稿する")').first
            if final_btn.is_visible(timeout=5000):
                final_btn.click()
                time.sleep(5)

            updated.append({
                "key": key,
                "likes": tgt["likes"],
                "title": tgt["title"],
                "url": f"https://note.com/toproad_1989/n/{key}",
            })

        context.close()

    return {
        "status": "updated" if updated else "no_updates_applied",
        "count": len(updated),
        "updated": updated,
    }


def _load_board_note_angle() -> str:
    evo_path = os.path.join(DATA_DIR, "company_evolution_state.json")
    if os.path.exists(evo_path):
        try:
            with open(evo_path, "r", encoding="utf-8") as f:
                raw = json.load(f).get("dynamic_offer_config", {}).get("board_directives", {}).get("note_persuasion_angle", "")
            for src, dst in (("実証実験", "導入検証"), ("実験", "検証"), ("対決", "比較")):
                raw = raw.replace(src, dst)
            for term in ("AI起業対決", "AI CEO", "実験ログ", "実験台"):
                raw = raw.replace(term, "")
            return raw.strip()
        except Exception:
            pass
    return ""


def apply_board_angle_to_note(note_key: str, angle_text: str = "") -> dict:
    """公開済みの指定無料note(price == 0)へ、本日の会議が定めた導入判断ポイント(angle)を安全に反映する。"""
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or sync_playwright is None:
        return {"status": "skipped", "note_key": note_key}

    resolved_angle = (angle_text or _load_board_note_angle()).strip()
    if not resolved_angle:
        return {"status": "no_angle_provided", "note_key": note_key}

    try:
        req = urllib.request.Request(f"https://note.com/api/v3/notes/{note_key}", headers={"User-Agent": "Mozilla/5.0"})
        ndata = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8")).get("data", {})
        if (ndata.get("price") or 0) > 0:
            return {"status": "aborted_paid_note", "note_key": note_key}
    except Exception:
        pass

    escaped_angle = html_lib.escape(resolved_angle)
    angle_p = f"<p><strong>📌 実務導入のポイント：</strong>{escaped_angle}</p>"
    email = os.getenv("NOTE_EMAIL", "").strip()
    password = os.getenv("NOTE_PASSWORD", "").strip()

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            channel="chrome",
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
            no_viewport=True,
        )
        page = context.pages[0] if context.pages else context.new_page()
        edit_url = f"https://editor.note.com/notes/{note_key}/edit/"
        page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
        time.sleep(4)
        if "login" in page.url and email and password:
            inputs = page.locator("input")
            if inputs.count() >= 2:
                inputs.nth(0).click()
                inputs.nth(0).press_sequentially(email, delay=40)
                time.sleep(0.5)
                inputs.nth(1).click()
                inputs.nth(1).press_sequentially(password, delay=40)
                time.sleep(1.0)
                page.locator('button:has-text("ログイン")').first.click()
                time.sleep(7)
                page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
                time.sleep(4)

        if "login" in page.url:
            context.close()
            return {"status": "not_logged_in", "note_key": note_key}

        body_box = page.locator('.ProseMirror, div[contenteditable="true"]').first
        body_box.wait_for(state="visible", timeout=20000)
        orig_html = page.evaluate(
            """() => {
                const ed = document.querySelector('.ProseMirror') || document.querySelector('div[contenteditable="true"]');
                return ed ? ed.innerHTML : '';
            }"""
        )
        if len(orig_html) <= 500:
            context.close()
            return {"status": "aborted_short_body", "note_key": note_key}

        if "📌 実務導入のポイント：" in orig_html:
            updated_html = re.sub(r"<p[^>]*>.*?📌 実務導入のポイント：.*?</p>", angle_p, orig_html, count=1, flags=re.S)
        else:
            m_hub = re.search(r"<p[^>]*>[^<]*※正直にお伝えすると", orig_html)
            if m_hub:
                idx = m_hub.start()
                updated_html = orig_html[:idx] + angle_p + orig_html[idx:]
            else:
                updated_html = orig_html + "<p><br></p>" + angle_p

        body_box.click()
        time.sleep(0.4)
        page.keyboard.press("Control+A")
        time.sleep(0.3)
        page.keyboard.press("Backspace")
        time.sleep(0.5)
        page.evaluate(
            """(htmlStr) => {
                const editor = document.querySelector('.ProseMirror') || document.querySelector('div[contenteditable="true"]');
                editor.focus();
                const dt = new DataTransfer();
                dt.setData('text/html', htmlStr);
                dt.setData('text/plain', htmlStr.replace(/<[^>]+>/g, '\\n'));
                editor.dispatchEvent(new ClipboardEvent('paste', {
                    bubbles: true,
                    cancelable: true,
                    clipboardData: dt
                }));
            }""",
            updated_html,
        )
        time.sleep(2.5)
        page.locator('button:has-text("公開に進む")').first.click()
        time.sleep(3.5)
        final_btn = page.locator('button:has-text("更新する"), button:has-text("投稿する")').first
        if final_btn.is_visible(timeout=5000):
            final_btn.click()
            time.sleep(5)
        context.close()

    return {
        "status": "angle_applied",
        "note_key": note_key,
        "url": f"https://note.com/toproad_1989/n/{note_key}",
        "angle": resolved_angle,
    }


if __name__ == "__main__":
    lim = 8
    target_key = ""
    for i, a in enumerate(sys.argv[1:], start=1):
        if a.startswith("--limit="):
            lim = int(a.split("=", 1)[1])
        elif a == "--apply-angle" and i < len(sys.argv) - 1:
            target_key = sys.argv[i + 1]
    if target_key:
        res = apply_board_angle_to_note(target_key)
    elif "--inject-hub" in sys.argv:
        res = inject_free_tools_hub_into_existing_notes(limit=lim if lim != 8 else 5)
    else:
        res = repair_mismatched_links(limit=lim)
    print(json.dumps(res, ensure_ascii=False, indent=2))
