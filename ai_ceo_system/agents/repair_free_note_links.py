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

from affiliate_manager import get_affiliate_note_cta_label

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
    "n0c58d0a4509d": ("n284acdc747a4", "EC・物販の在庫切れ検知・競合価格監視＆自動通知キット（¥500）"),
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
            args=["--disable-blink-features=AutomationControlled", "--window-position=-2400,-2400"],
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
AFFILIATE_PRIORITY_KEYWORDS = ("確定申告", "青色申告", "領収書", "請求書", "電子帳簿", "経費", "外注", "クレカ", "会計", "売掛金")
NON_AFFILIATE_PROTECTED_KEYS = {
    "n60a203f72855", "n45f6c425ee66", "n129393b66060",
    "ncafc405d047e", "nbbe8ff68a0a2", "n70171b631e61",
    "na1be86c95ee8", "n5479e7b81a01", "nc8b418af6a45",
    "n669e5961d89f", "n71a31cc0c37b", "nc989bdca85fc",
    "n35ed6ad3fb54", "n485e2be00532",
}


def find_notes_missing_free_tools_hub(limit: int = 5) -> list[dict]:
    """公開済みの無料note(price == 0)のうち、経理・確定申告・外注などアフィリエイト直結テーマかつ未注入の記事だけを返す（単品¥500/AIメディア直結の2出口記事は保護）。"""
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
        if not k or k == "n5d0e28a74f91" or k in NON_AFFILIATE_PROTECTED_KEYS:
            continue
        name = c.get("name") or ""
        is_acct = any(kw in name for kw in AFFILIATE_PRIORITY_KEYWORDS)
        if not is_acct:
            continue
        try:
            req = urllib.request.Request(f"https://note.com/api/v3/notes/{k}", headers={"User-Agent": "Mozilla/5.0"})
            body = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8")).get("data", {}).get("body", "") or ""
        except Exception:
            continue
        if "free-tools.html" not in body and len(body) > 400:
            targets.append({
                "key": k,
                "title": name,
                "likes": c.get("likeCount", 0) or 0,
                "is_accounting_affinity": True,
            })

    targets.sort(key=lambda x: x["likes"], reverse=True)
    return targets[:limit]


def _inject_hub_block_html(orig_html: str, is_accounting: bool) -> str:
    if "free-tools.html" in orig_html:
        return orig_html

    if is_accounting:
        cta_label = html_lib.escape(get_affiliate_note_cta_label("accounting"))
        bridge_html = (
            '<p>※正直にお伝えすると、手元シート内の集計は上のGASで十分自動化できますが、'
            '「銀行口座・クレカ明細の自動取り込み」「電子帳簿保存法対応」「e-Tax向けの確定申告書類作成」までを個人コードで保守するのは現実的ではありません。'
            '外部連携まで丸ごと自動化したい場合は、無料会員登録から試せる公式クラウド会計サービスと使い分けるのが一番失敗しません👇</p>'
            f'<p><a href="{FREE_TOOLS_HUB_URL}?cat=accounting" target="_blank" rel="noopener">{cta_label}</a></p>'
        )
    else:
        cta_label = html_lib.escape(get_affiliate_note_cta_label("outsourcing"))
        bridge_html = (
            '<p>※正直にお伝えすると、定型作業の自動化スクリプトは自作できても、'
            '「LP・画像デザイン・動画編集・複雑なツール構築」までゼロから自分で作ろうとすると本業の時間が大きく削られてしまいます。'
            '苦手な専門作業だけは、無料会員登録で実績と相場を比較できるプロ外注窓口と上手に使い分けるのが近道です👇</p>'
            f'<p><a href="{FREE_TOOLS_HUB_URL}?cat=outsourcing" target="_blank" rel="noopener">{cta_label}</a></p>'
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
            args=["--disable-blink-features=AutomationControlled", "--window-position=-2400,-2400"],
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
            args=["--disable-blink-features=AutomationControlled", "--window-position=-2400,-2400"],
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


def _resolve_clean_footer_angle(mode: str, note_angle: str = "") -> str:
    defaults = {
        "specialist": "まずは上の無料プロンプト＆GASで手元シートの自動化を試し、運用をさらに広げるならエラー監視・通知まで揃った専用キットまたは全50選完全版を選ぶのが最短です。",
        "outsourcing": "進行管理や依頼シート作成・納品チェックはこの無料GASで効率化し、デザイン・動画編集・専門開発の制作実行は無料登録で相場比較できる公式サービスを併用するのが最短です。",
        "accounting": "手元シートの集計・突合はこの無料GASで効率化し、銀行口座・クレカ明細の自動連携や電子帳簿対応・e-Tax確定申告は初期費用¥0の公式クラウド会計を併用するのが最も確実です。",
        "booking": "既存台帳からの確認・声かけ文作成はこの無料GASで自動化し、24時間のネット予約受付・空き枠更新・二重予約防止は初期費用¥0の公式Web予約システムと併用するのが最も確実です。",
        "ai_learning": "定型データの整理・下書きは上の無料GASでそのまま活用し、我流を卒業して実務応用を体系的に身につけたい場合は無料オンラインセミナーを併用するのが最も近道です。",
        "ai_media": "ネタ収集・台本整理は上の無料GASで即効率化し、記事生成〜動画公開まで毎朝自動で回す実働環境や他業種展開は下の2つから目的に合わせて選べます。",
        "business_general": "手元の単一シート集計は上の無料GASで今日からそのまま動かし、複数業種への一括展開や外部連携・専門制作が必要な領域だけ公式無料サービスを併用すると無理なく効率化できます。",
    }
    raw = str(note_angle or "").strip()
    if not raw:
        return defaults.get(mode, defaults["business_general"])
    fear_words = ("自己責任", "エラー続出", "致命的", "無料公開の罠", "追い込", "強引に")
    if any(w in raw for w in fear_words):
        return defaults.get(mode, defaults["business_general"])
    if mode != "specialist" and ("500" in raw or "ワンコイン" in raw):
        return defaults.get(mode, defaults["business_general"])
    cross_mismatch = (
        (mode == "accounting" and any(w in raw for w in ("外注", "デザイン", "予約", "セミナー")))
        or (mode == "outsourcing" and any(w in raw for w in ("確定申告", "e-Tax", "法規制", "口座連携", "予約")))
        or (mode == "booking" and any(w in raw for w in ("確定申告", "e-Tax", "法規制", "外注", "口座連携")))
        or (mode == "ai_learning" and any(w in raw for w in ("確定申告", "e-Tax", "法規制", "予約")))
    )
    if cross_mismatch:
        return defaults.get(mode, defaults["business_general"])
    return raw


def _build_clean_two_exit_footer_html(mode: str, note_angle: str = "", specialist_url: str = "", specialist_label: str = "") -> str:
    safe_angle = _resolve_clean_footer_angle(mode, note_angle)
    angle_block = (
        f"<p><strong>📌 導入判断のポイント：</strong>{html_lib.escape(safe_angle)}</p><p><br></p>"
        if safe_angle
        else ""
    )
    paid_50_label = "▶ 【先着10部限定 ¥980】全10業種50業務の完成GAS＆プロンプト完全版を見る"
    if mode == "specialist" and specialist_url:
        label = html_lib.escape(specialist_label or "この業務の単品特化AI×GASキット（¥500）")
        return (
            f"{angle_block}"
            "<p>※定型作業の効率化は上のプロンプト＆GASコードで今日からそのまま自動化できます。</p>"
            "<p><br></p>"
            "<h2>■ 5. この業務を今日から完全自動化する2つの選択肢</h2>"
            f"<p><strong>① {label}</strong>（専用プロンプト5本＋本番監視GAS3本を買い切りワンコイン ¥500 で即導入）👇<br>"
            f'<a href="{specialist_url}" target="_blank" rel="noopener">▶ {label}を見る</a></p>'
            "<p><br></p>"
            "<p><strong>② 補助金・採用・EC・経理まで全10業種50選を1本あたり約19円でまとめて導入したい方</strong>（先着10部限定 ¥980・通常¥1,980）👇<br>"
            f'<a href="{FLAGSHIP_50_URL}" target="_blank" rel="noopener">{paid_50_label}</a></p>'
        )
    if mode == "outsourcing":
        cta_label = html_lib.escape(get_affiliate_note_cta_label("outsourcing"))
        return (
            f"{angle_block}"
            "<p>※定型チェックや進行管理表の自動化は上のプロンプト＆GASコードで今日からそのまま効率化できます。一方で、LP・バナーデザイン・動画編集・専門システム開発そのものまで自作で抱えると何十時間も本業が止まります。</p>"
            "<p><br></p>"
            "<h2>■ 5. この業務をさらに加速させる2つの選択肢（無料プロ相場比較 or 全50選パック）</h2>"
            "<p><strong>① 制作・デザイン・専門作業を実績あるプロへ無料会員登録だけで相場比較・相談したい方</strong>👇<br>"
            f'<a href="{FREE_TOOLS_HUB_URL}?cat=outsourcing" target="_blank" rel="noopener">{cta_label}</a></p>'
            "<p><br></p>"
            "<p><strong>② 外注管理だけでなく集客・経理・EC・採用まで全10業種50業務をGASで一括自動化したい方</strong>（先着10部限定 ¥980・通常¥1,980）👇<br>"
            f'<a href="{FLAGSHIP_50_URL}" target="_blank" rel="noopener">{paid_50_label}</a></p>'
        )
    if mode == "business_general":
        cta_label = html_lib.escape(get_affiliate_note_cta_label("outsourcing"))
        return (
            f"{angle_block}"
            "<p>※定型データの整理・下書きは上のプロンプト＆GASコードで今日からそのまま自動化できます。</p>"
            "<p><br></p>"
            "<h2>■ 5. この自動化をさらに広げる2つの選択肢（全50選¥980 or ¥0公式サービス比較）</h2>"
            "<p><strong>① 全10業種50業務の完成GAS＆プロンプトを1本あたり約19円でまとめて導入したい方</strong>（先着10部限定 ¥980・通常¥1,980）👇<br>"
            f'<a href="{FLAGSHIP_50_URL}" target="_blank" rel="noopener">{paid_50_label}</a></p>'
            "<p><br></p>"
            "<p><strong>② 制作・開発や経理申告・予約など、プロや公式ツールに負担¥0で頼める無料サービスを比較したい方</strong>👇<br>"
            f'<a href="{FREE_TOOLS_HUB_URL}?cat=outsourcing" target="_blank" rel="noopener">{cta_label}</a></p>'
        )
    if mode == "accounting":
        cta_label = html_lib.escape(get_affiliate_note_cta_label("accounting"))
        return (
            f"{angle_block}"
            "<p>※正直にお伝えすると、上のGASは「手元シート内の集計やチェック」には非常に有効ですが、"
            "銀行口座・クレジットカード明細の自動取り込み、電子帳簿保存法の要件対応、e-Tax向けの確定申告書作成までを個人コードで保守し続けるのは現実的ではありません。</p>"
            "<p><br></p>"
            "<h2>■ 5. 次に取るべき2つの選択肢（無料公式連携 or 全50選パック）</h2>"
            "<p><strong>① 外部口座連携・確定申告まで負担ゼロで完結させたい方</strong>（初期費用¥0の公式クラウド確定申告を比較）👇<br>"
            f'<a href="{FREE_TOOLS_HUB_URL}?cat=accounting" target="_blank" rel="noopener">{cta_label}</a></p>'
            "<p><br></p>"
            "<p><strong>② 経理だけでなく見積・請求・補助金・採用まで全10業種50業務をGASで一括自動化したい方</strong>（先着10部限定 ¥980・通常¥1,980）👇<br>"
            f'<a href="{FLAGSHIP_50_URL}" target="_blank" rel="noopener">{paid_50_label}</a></p>'
        )
    if mode == "booking":
        cta_label = html_lib.escape(get_affiliate_note_cta_label("booking"))
        return (
            f"{angle_block}"
            "<p>※正直にお伝えすると、上のGASは「既存台帳からの顧客抽出・提案メモ作成や個別連絡の自動化」には非常に有効ですが、"
            "新規お客様向けのネット予約受付、空き枠のリアルタイム更新、二重予約防止やキャンセル変更までを自前コードで保守し続けるのはリスクが高くなります。</p>"
            "<p><br></p>"
            "<h2>■ 5. 次に取るべき2つの選択肢（¥0公式予約システム or 全50選パック）</h2>"
            "<p><strong>① ネット予約受付・空き枠管理・自動リマインドまで初期費用・月額¥0プランから安全に始めたい方</strong>（公式の無料予約システムを見る）👇<br>"
            f'<a href="{FREE_TOOLS_HUB_URL}?cat=booking" target="_blank" rel="noopener">{cta_label}</a></p>'
            "<p><br></p>"
            "<p><strong>② 予約フォローだけでなく集客・経理・採用・シフト管理まで全10業種50業務をGASで一括自動化したい方</strong>（先着10部限定 ¥980・通常¥1,980）👇<br>"
            f'<a href="{FLAGSHIP_50_URL}" target="_blank" rel="noopener">{paid_50_label}</a></p>'
        )
    if mode == "ai_learning":
        cta_label = html_lib.escape(get_affiliate_note_cta_label("ai_learning"))
        return (
            f"{angle_block}"
            "<p>※定型データの整理・下書きは上のプロンプト＆GASコードで今日からそのまま自動化できます。一方で、我流のコピペだけでは応用が効きにくいため、体系的な実務活用法もあわせて押さえておくと時短効果が一気に高まります。</p>"
            "<p><br></p>"
            "<h2>■ 5. この自動化をさらに広げる2つの選択肢（無料AIセミナー or 全50選パック）</h2>"
            "<p><strong>① 生成AIの実務活用・最新事例を無料オンラインセミナーから体系的に学びたい方</strong>👇<br>"
            f'<a href="{FREE_TOOLS_HUB_URL}?cat=ai_learning" target="_blank" rel="noopener">{cta_label}</a></p>'
            "<p><br></p>"
            "<p><strong>② 集客・経理・予約・採用・営業まで全10業種50業務をGASで一括自動化したい方</strong>（先着10部限定 ¥980・通常¥1,980）👇<br>"
            f'<a href="{FLAGSHIP_50_URL}" target="_blank" rel="noopener">{paid_50_label}</a></p>'
        )
    blueprint_url = get_autonomous_blueprint_url() or "https://note.com/toproad_1989/n/n4a80f91b6198"
    return (
        f"{angle_block}"
        "<p>※定型データの収集・整理は上のプロンプト＆GASコードで今日からそのまま自動化できます。</p>"
        "<p><br></p>"
        "<h2>■ 5. さらに記事執筆〜ショート動画公開まで自動化する2つの選択肢</h2>"
        "<p><strong>① 毎朝8時に市場調査・note記事・VOICEVOXショート動画を固定費0円で自動生成・公開している実働設計図一式（¥980）</strong>👇<br>"
        f'<a href="{blueprint_url}" target="_blank" rel="noopener">▶ 毎朝全自動投稿する実働設計図一式（¥980）を見る</a></p>'
        "<p><br></p>"
        "<p><strong>② YouTube/SNSだけでなく確定申告・EC・採用・営業まで全10業種50選をまとめて手に入れたい方</strong>（先着10部限定 ¥980）👇<br>"
        f'<a href="{FLAGSHIP_50_URL}" target="_blank" rel="noopener">{paid_50_label}</a></p>'
    )


def simplify_recent_free_note_exits(targets: list[tuple] | None = None) -> dict:
    """直近または人気の無料note(price == 0)の末尾リンク乱立を『読者目的に合わせた最大2出口』へ整理する。"""
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or sync_playwright is None:
        return {"status": "skipped", "updated": []}

    note_targets = targets or [
        ("n9c6b2e2621ec", "accounting", "", ""),
        ("n571aa0d8c3aa", "accounting", "", ""),
        ("nacc2c55e681a", "accounting", "", ""),
        ("na1be86c95ee8", "ai_media", "", ""),
    ]
    note_angle = _load_board_note_angle()
    email = os.getenv("NOTE_EMAIL", "").strip()
    password = os.getenv("NOTE_PASSWORD", "").strip()
    updated = []

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            channel="chrome",
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--window-position=-2400,-2400"],
            no_viewport=True,
        )
        try:
            page = context.pages[0] if context.pages else context.new_page()
            for item in note_targets:
                key = item[0]
                mode = item[1]
                sp_url = item[2] if len(item) > 2 else ""
                sp_label = item[3] if len(item) > 3 else ""
                custom_title = item[4] if len(item) > 4 else ""
                try:
                    req = urllib.request.Request(f"https://note.com/api/v3/notes/{key}", headers={"User-Agent": "Mozilla/5.0"})
                    ndata = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8")).get("data", {})
                    if (ndata.get("price") or 0) > 0:
                        continue
                except Exception:
                    pass

                edit_url = f"https://editor.note.com/notes/{key}/edit/"
                print(f"[SimplifyExits] Updating {key} (mode={mode})...")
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
                    break

                body_box = page.locator('.ProseMirror, div[contenteditable="true"]').first
                body_box.wait_for(state="visible", timeout=20000)
                try:
                    title_box = page.locator('textarea[placeholder*="タイトル"], [placeholder*="タイトル"], [data-placeholder*="タイトル"]').first
                    if title_box.is_visible(timeout=2500):
                        cur_title = (title_box.input_value(timeout=2000) or "").strip()
                        if custom_title and len(custom_title) >= 10:
                            title_box.click()
                            title_box.fill(custom_title)
                            time.sleep(0.5)
                        elif "AutoFlow" in cur_title or "autoflow" in cur_title.lower():
                            clean_title = re.sub(r"\s*【\s*AutoFlow\s*】\s*", "", cur_title, flags=re.IGNORECASE)
                            clean_title = re.sub(r"\s*AutoFlow\s*", "", clean_title, flags=re.IGNORECASE).strip()
                            if len(clean_title) >= 10:
                                title_box.click()
                                title_box.fill(clean_title)
                                time.sleep(0.5)
                except Exception:
                    pass
                orig_html = page.evaluate(
                    """() => {
                        const ed = document.querySelector('.ProseMirror') || document.querySelector('div[contenteditable="true"]');
                        return ed ? ed.innerHTML : '';
                    }"""
                )
                cut_patterns = (
                    r"<p[^>]*>[^<]*自分の職場だと年間いくら",
                    r"<h2[^>]*>■\s*あわせて読まれている",
                    r"<p[^>]*>[^<]*※正直にお伝えすると",
                    r"<p[^>]*>[^<]*※定型データの収集",
                    r"<p[^>]*>[^<]*※定型データの整理",
                    r"<p[^>]*>[^<]*※定型作業の効率化",
                    r"<p[^>]*>(?:<[^>]+>)*\s*📌\s*導入判断のポイント",
                    r"<h2[^>]*>■\s*5\.",
                )
                cut_candidates = [m.start() for pat in cut_patterns for m in [re.search(pat, orig_html)] if m]
                cut_pos = min(cut_candidates) if cut_candidates else -1
                if cut_pos < 0 or len(orig_html) < 2000:
                    if mode in ("booking", "accounting", "outsourcing", "ai_learning") and re.search(r'free-tools\.html(?!\?cat=)', orig_html):
                        target_cat_url = f"https://toproad-creator.github.io/autoflow-ai-ceo/free-tools.html?cat={mode}"
                        updated_html = re.sub(
                            r'https://toproad-creator\.github\.io/autoflow-ai-ceo/free-tools\.html(?!\?cat=)',
                            target_cat_url,
                            orig_html,
                        )
                    else:
                        print(f"[SimplifyExits] Skipped {key}: boundary not found or too short ({len(orig_html)})")
                        continue
                else:
                    prefix_html = orig_html[:cut_pos]
                    prefix_html = re.sub(
                        r"(■\s*4\.\s*現場導入でつまずかない)2つのポイント＆無料診断ツール",
                        r"\1ポイント",
                        prefix_html,
                    )
                    footer_html = _build_clean_two_exit_footer_html(
                        mode=mode,
                        note_angle=note_angle,
                        specialist_url=sp_url,
                        specialist_label=sp_label,
                    )
                    updated_html = prefix_html + footer_html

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
                updated.append({"key": key, "mode": mode, "url": f"https://note.com/toproad_1989/n/{key}"})
        finally:
            try:
                context.close()
            except Exception:
                pass
    return {"status": "simplified" if updated else "no_updates", "count": len(updated), "updated": updated}


def auto_simplify_excess_link_notes(limit: int = 3) -> dict:
    """公開済み無料noteを自動点検し、リンク数が3件以上の記事を2出口へ整理する。"""
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or sync_playwright is None:
        return {"status": "skipped", "count": 0, "updated": []}

    notes = []
    try:
        for p in range(1, 15):
            req = urllib.request.Request(
                f"https://note.com/api/v2/creators/toproad_1989/contents?kind=note&page={p}",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                d = json.loads(resp.read().decode("utf-8")).get("data", {})
            notes.extend(d.get("contents", []))
            if d.get("isLastPage", True) or not d.get("contents"):
                break
    except Exception:
        return {"status": "fetch_failed", "count": 0, "updated": []}

    from affiliate_manager import classify_affiliate_category
    media_kws = ("youtube", "sns", "ショート", "動画", "tiktok", "instagram", "リール", "x/", "threads", "コメント", "note")
    candidates = []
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
        links = re.findall(r'href="https?://[^"]+"', body)
        if len(links) > 2:
            low = name.lower()
            cat = classify_affiliate_category(slug="", title=name)
            if k in EXACT_MATCH_OVERRIDES:
                kit_key, kit_label = EXACT_MATCH_OVERRIDES[k]
                mode, sp_url, sp_label = "specialist", f"https://note.com/toproad_1989/n/{kit_key}", kit_label
            elif cat == "booking":
                mode, sp_url, sp_label = "booking", "", ""
            elif cat == "accounting":
                mode, sp_url, sp_label = "accounting", "", ""
            elif any(w in low for w in media_kws):
                mode, sp_url, sp_label = "ai_media", "", ""
            elif cat == "outsourcing" and any(w in name for w in ("外注", "デザイン", "動画編集", "発注", "検収", "契約書", "相見積もり")):
                mode, sp_url, sp_label = "outsourcing", "", ""
            else:
                mode, sp_url, sp_label = "business_general", "", ""
            candidates.append((c.get("likeCount", 0) or 0, (k, mode, sp_url, sp_label)))

    if not candidates:
        return {"status": "all_free_notes_clean", "count": 0, "updated": []}

    candidates.sort(key=lambda x: x[0], reverse=True)
    selected = [t for _, t in candidates[:limit]]
    res = simplify_recent_free_note_exits(targets=selected)
    res["remaining_excess"] = max(0, len(candidates) - len(res.get("updated", [])))
    return res


def auto_upgrade_bare_free_tools_notes(limit: int = 25) -> dict:
    """絞り込みなし(bare)の free-tools.html を含む公開済み無料noteを自動検出し、?cat= 付き2出口へ昇格する。"""
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or sync_playwright is None:
        return {"status": "skipped", "count": 0, "updated": []}

    notes = []
    try:
        for p in range(1, 15):
            req = urllib.request.Request(
                f"https://note.com/api/v2/creators/toproad_1989/contents?kind=note&page={p}",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                d = json.loads(resp.read().decode("utf-8")).get("data", {})
            notes.extend(d.get("contents", []))
            if d.get("isLastPage", True) or not d.get("contents"):
                break
    except Exception:
        return {"status": "fetch_failed", "count": 0, "updated": []}

    from affiliate_manager import classify_affiliate_category
    candidates = []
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
        if re.search(r'free-tools\.html(?!\?cat=)', body):
            cat = classify_affiliate_category(slug="", title=name)
            if cat not in ("booking", "accounting", "outsourcing", "ai_learning"):
                cat = "outsourcing"
            candidates.append((c.get("likeCount", 0) or 0, (k, cat, "", "")))

    if not candidates:
        return {"status": "no_bare_free_tools_found", "count": 0, "updated": []}

    candidates.sort(key=lambda x: x[0], reverse=True)
    selected = [t for _, t in candidates[:limit]]
    res = simplify_recent_free_note_exits(targets=selected)
    res["remaining_bare"] = max(0, len(candidates) - len(res.get("updated", [])))
    return res


if __name__ == "__main__":
    lim = 8
    target_key = ""
    for i, a in enumerate(sys.argv[1:], start=1):
        if a.startswith("--limit="):
            lim = int(a.split("=", 1)[1])
        elif a == "--apply-angle" and i < len(sys.argv) - 1:
            target_key = sys.argv[i + 1]
    if "--clean-high-pv-and-autoflow" in sys.argv:
        carbon_targets = [
            ("n5479e7b81a01", "accounting", "", ""),
            ("n23ac73e21cb7", "accounting", "", ""),
            ("n23077d6945ea", "accounting", "", ""),
            ("nc8b418af6a45", "business_general", "", ""),
            ("n71a31cc0c37b", "business_general", "", ""),
            ("nc989bdca85fc", "business_general", "", ""),
            ("n35ed6ad3fb54", "business_general", "", ""),
            ("n669e5961d89f", "specialist", "https://note.com/toproad_1989/n/n26ebbea33691", "補助金申請・融資の事業計画書＆5カ年収支表自動作成キット（¥500）"),
            ("n485e2be00532", "business_general", "", ""),
        ]
        res = simplify_recent_free_note_exits(targets=carbon_targets)
    elif "--simplify-next3" in sys.argv:
        next3_targets = [
            ("ncafc405d047e", "specialist", "https://note.com/toproad_1989/n/n48455e1040ef", "SEO記事の構成案・見出し設計＆FAQ構造化データ量産キット（¥500）"),
            ("nbbe8ff68a0a2", "specialist", "https://note.com/toproad_1989/n/n84d9d82de3ce", "スタッフ希望シフト回収＆スプレッドシート自動編成キット（¥500）"),
            ("n70171b631e61", "specialist", "https://note.com/toproad_1989/n/n284acdc747a4", "EC・物販の在庫切れ検知・競合価格監視＆自動通知キット（¥500）"),
        ]
        res = simplify_recent_free_note_exits(targets=next3_targets)
    elif "--fix-recontaminated" in sys.argv:
        recontam_targets = [
            ("n60a203f72855", "specialist", "https://note.com/toproad_1989/n/nc879221c3023", "Amazon・楽天の競合レビュー感情分析＆商品改善タスク抽出キット（¥500）"),
            ("n45f6c425ee66", "specialist", "https://note.com/toproad_1989/n/n26ebbea33691", "補助金申請・融資の事業計画書＆5カ年収支表自動作成キット（¥500）"),
            ("na1be86c95ee8", "ai_media", "", ""),
        ]
        res = simplify_recent_free_note_exits(targets=recontam_targets)
    elif "--simplify-top3" in sys.argv:
        top3_targets = [
            ("n60a203f72855", "specialist", "https://note.com/toproad_1989/n/nc879221c3023", "Amazon・楽天の競合レビュー感情分析＆商品改善タスク抽出キット（¥500）"),
            ("n45f6c425ee66", "specialist", "https://note.com/toproad_1989/n/n26ebbea33691", "補助金申請・融資の事業計画書＆5カ年収支表自動作成キット（¥500）"),
            ("n129393b66060", "specialist", "https://note.com/toproad_1989/n/nfc0f1324e42d", "採用の書類選考・候補者スコアリング＆面接質問自動化キット（¥500）"),
        ]
        res = simplify_recent_free_note_exits(targets=top3_targets)
    elif "--simplify-exits" in sys.argv:
        res = simplify_recent_free_note_exits()
    elif target_key:
        res = apply_board_angle_to_note(target_key)
    elif "--upgrade-bare-hub" in sys.argv:
        res = auto_upgrade_bare_free_tools_notes(limit=lim if lim != 8 else 25)
    elif "--inject-hub" in sys.argv:
        res = inject_free_tools_hub_into_existing_notes(limit=lim if lim != 8 else 5)
    else:
        res = repair_mismatched_links(limit=lim)
    print(json.dumps(res, ensure_ascii=False, indent=2))
