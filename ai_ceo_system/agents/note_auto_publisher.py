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

try:
    from thumbnail_generator import NoteThumbnailGenerator
except ImportError:
    NoteThumbnailGenerator = None

from affiliate_manager import (
    ACCOUNTING_KEYWORDS,
    AI_LEARNING_KEYWORDS,
    BOOKING_KEYWORDS,
    OUTSOURCING_KEYWORDS,
    classify_affiliate_category,
    get_affiliate_note_cta_label,
)

STUB_GAS_MARKERS = (
    "今回は簡易的",
    "ここにUrlFetchApp",
    "ここにAPI",
    "解析待機",
    "プロンプトに貼り付けて確認",
    "TODO:",
    "処理を記述",
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
load_dotenv(os.path.join(ROOT_DIR, ".env"))

DATA_DIR = os.path.join(ROOT_DIR, "ai_ceo_system", "data")
MARKETING_DIR = os.path.join(ROOT_DIR, "ai_ceo_system", "marketing_outputs")
PROFILE_DIR = os.path.join(DATA_DIR, "note_browser_profile")
SCREENSHOT_PATH = os.path.join(DATA_DIR, "note_autopost_latest.png")
UPGRADED_STATE_PATH = os.path.join(DATA_DIR, "upgraded_free_notes_state.json")
SPECIALIST_STATE_PATH = os.path.join(DATA_DIR, "specialist_paid_notes.json")
PUBLISHED_SLUGS_PATH = os.path.join(DATA_DIR, "published_niche_slugs.json")
PAID_NOTE_URL = "https://note.com/toproad_1989/n/n5d0e28a74f91"
BLUEPRINT_NOTE_URL = "https://note.com/toproad_1989/n/n4a80f91b6198"
WEB_TOOL_URL = "https://toproad-creator.github.io/autoflow-ai-ceo/"
FREE_TOOLS_HUB_URL = "https://toproad-creator.github.io/autoflow-ai-ceo/free-tools.html"
NOTE_CREATOR_API_URL = "https://note.com/api/v2/creators/toproad_1989/contents?kind=note&page=1"
THIN_BOILERPLATE_MARKER = "スプレッドシートへそのまま貼り付け可能なタブ区切り（TSV）形式で構造化して出力してください"


def _sanitize_customer_note(text: str) -> str:
    cleaned = text or ""
    for src, dst in (
        ("AI起業対決", ""),
        ("AI CEO", ""),
        ("実証実験", "導入検証"),
        ("実験ログ", "運用記録"),
        ("実験台", "検証環境"),
        ("実験", "検証"),
        ("対決", "比較"),
    ):
        cleaned = cleaned.replace(src, dst)
    return cleaned.strip()


def _safe_screenshot(page, path: str, timeout: int = 5000) -> None:
    """診断用スクリーンショット撮影のタイムアウトで記事公開・更新処理を落とさない。"""
    try:
        page.screenshot(path=path, timeout=timeout)
    except Exception as e:
        print(f"[Note Auto-Publisher] Screenshot skipped ({timeout}ms limit): {e}")


class NoteAutoPublisherAgent:
    """noteタイムライン集客用・本格実践レシピ記事＆1280x670サムネイル画像の自動生成・自動投稿・過去人気記事リノベーションエージェント"""

    def __init__(self):
        os.makedirs(MARKETING_DIR, exist_ok=True)
        os.makedirs(PROFILE_DIR, exist_ok=True)
        self.thumb_gen = NoteThumbnailGenerator() if NoteThumbnailGenerator else None

    def fetch_published_titles(self) -> list[dict]:
        all_items = []
        try:
            for page_idx in range(1, 30):
                req = urllib.request.Request(
                    f"https://note.com/api/v2/creators/toproad_1989/contents?kind=note&page={page_idx}",
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8")).get("data", {})
                contents = data.get("contents", [])
                for c in contents:
                    all_items.append({
                        "key": c.get("key"),
                        "title": c.get("name"),
                        "eyecatch": c.get("eyecatch"),
                        "price": c.get("price", 0) or 0,
                        "likes": c.get("likeCount", 0) or 0,
                        "created_at": c.get("publishAt", ""),
                        "url": f"https://note.com/toproad_1989/n/{c.get('key')}"
                    })
                if data.get("isLastPage", True) or not contents:
                    break
        except Exception:
            pass
        return all_items

    @staticmethod
    def _load_specialist_match(slug: str) -> dict | None:
        """記事のslugと完全一致（または同一EC領域）する単品¥500キットのみを返す。無関係な補助金キットへの誤フォールバックを厳禁とする。"""
        alias_map = {
            "ec-customer-support": "ec-inventory",
            "mercari-yahoo-listing": "ec-inventory",
        }
        target_slug = alias_map.get(slug, slug)
        if os.path.exists(SPECIALIST_STATE_PATH):
            try:
                with open(SPECIALIST_STATE_PATH, "r", encoding="utf-8") as f:
                    items = json.load(f).get("items", [])
                for it in items:
                    if it.get("url") and it.get("slug") == target_slug:
                        return it
            except Exception:
                pass
        return None

    @staticmethod
    def _load_board_directives() -> dict:
        evo_path = os.path.join(DATA_DIR, "company_evolution_state.json")
        if os.path.exists(evo_path):
            try:
                with open(evo_path, "r", encoding="utf-8") as f:
                    return json.load(f).get("dynamic_offer_config", {}).get("board_directives", {}) or {}
            except Exception:
                pass
        return {}

    @staticmethod
    def _generate_llm_practitioner_article(niche: dict, note_angle: str = "") -> dict | None:
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not gemini_key:
            return None

        n_title = _sanitize_customer_note(niche.get("title", "業務自動化"))
        hrs = niche.get("avg_hours_saved_monthly", 30)
        angle_block = f"\n【本日の重点解説切り口（必ずこの視点と具体性を本文・失敗罠へ活かすこと）】\n{note_angle}\n" if note_angle else ""
        prompt = f"""あなたは業務自動化コンサルタント兼Google Apps Scriptエンジニアです。
note読者が無料で読んで「ここまで具体的で即動くなら、有料パックも間違いなく価値がある」と感動する実務解説コンテンツをJSONで出力してください。

【テーマ】{n_title}（想定削減：月{hrs}時間）{angle_block}

【禁止事項】
- 「AI起業対決」「AI CEO」「実験」という語は一切使わないこと。
- 中身の薄い汎用文ではなく、このテーマ固有の列名・チェック基準・エラー対策が入ったコードを書くこと。
- 「今回は簡易的なステータス更新を実装」「ここにUrlFetchAppを記述」「解析待機」「プロンプトに貼り付けて確認」「TODO:」等の未実装コメント・スタブ処理は絶対禁止。正規表現・数値比較・差額計算など、実際にスプレッドシート上で判定が完結する完動GASコードを書くこと。また既に処理完了ステータス（例：[完全一致]/[対象外]/DONE）の行はスキップし、毎日トリガー実行しても人間の確認結果を上書きしないこと。

【出力JSON仕様（これのみ出力）】
{{
  "human_title": "スマホ一覧で思わず開きたくなる自然な疑問形または現場課題タイトル（26〜38文字・『BOOTHの売上・手数料・入金額、収支表には何を記録する？』のように具体的な現場の困りごとから入り、末尾に【GASコード付】等を添える。『無料コピペOK』『月◯時間浮かす実践レシピ』『AutoFlow』等の量産テンプレ語は禁止）",
  "pain_points": ["現場の具体的な悩み1", "悩み2", "悩み3"],
  "sheet_columns": ["A列見出し", "B列見出し", "C列見出し", "D列見出し", "E列見出し", "F列見出し"],
  "expert_prompt": "18行以上の実務特化プロンプト全文（前提役割・厳守判定基準・出力列・例外時の[要確認]ルール・入力例を含む）",
  "gas_code": "22行以上の実用Google Apps Script完成コード（function runAutoWorkflow() で始まり、SpreadsheetApp.getActiveSpreadsheet().getActiveSheet().getDataRange().getValues()、行ループ処理、ステータス更新、try-catch、MailApp.sendEmailを含む有効なJavaScript）",
  "pitfalls": ["実運用でハマりやすい罠と解決策1", "罠と解決策2"],
  "domain_hashtags": ["AI活用", "業務効率化", "GAS", "スプレッドシート自動化", "テーマ別タグ"]
}}"""

        for model_name in ("gemini-3-flash-preview", "gemini-flash-latest", "gemini-3.1-flash-lite-preview"):
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={gemini_key}"
                body = json.dumps({
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.45},
                }).encode("utf-8")
                req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
                req_timeout = 35
                with urllib.request.urlopen(req, timeout=req_timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                parts = payload["candidates"][0]["content"]["parts"]
                content = "".join(p.get("text", "") for p in parts if not p.get("thought")) or parts[-1].get("text", "")
                match = re.search(r"\{.*\}", content, re.S)
                if not match:
                    continue
                parsed = json.loads(match.group(0))
                ep = parsed.get("expert_prompt", "")
                gc = parsed.get("gas_code", "")
                if (
                    isinstance(parsed.get("pain_points"), list) and len(parsed["pain_points"]) >= 2
                    and isinstance(parsed.get("sheet_columns"), list) and len(parsed["sheet_columns"]) >= 4
                    and len(ep) >= 220 and THIN_BOILERPLATE_MARKER not in ep
                    and "function " in gc and "SpreadsheetApp" in gc and len(gc) >= 260
                    and not any(stub in gc for stub in STUB_GAS_MARKERS)
                ):
                    return parsed
            except Exception:
                continue
        return None

    @staticmethod
    def _build_rich_fallback_article_parts(niche: dict) -> dict:
        n_title = _sanitize_customer_note(niche.get("title", "定型業務の自動化"))
        slug = niche.get("slug", "workflow")
        cols_map = {
            "subsidy-business-plan": ["年度/施策名", "対象投資額", "期待売上増", "粗利率(%)", "要確認メモ", "監査ステータス"],
            "hr-resume-screening": ["応募者名", "応募職種", "AIマッチ度", "判定ランク", "深掘り質問メモ", "通知ステータス"],
            "ec-inventory": ["SKUコード", "商品名", "現在庫数", "自社価格", "競合最安価格", "対応ステータス"],
            "seo-article-outline": ["対策KW", "想定検索意図", "記事ステータス", "構造化要約メモ", "公開URL", "リライト判定"],
            "accounting-invoice": ["取引日", "支払先名", "登録番号(T13桁)", "税込金額", "勘定科目", "記帳ステータス"],
        }
        cols = cols_map.get(slug, ["管理ID", "対象業務データ", "重要度判定", "AIチェック要約", "処理日時", "完了ステータス"])
        fn_slug = re.sub(r"[^a-zA-Z0-9]", "", slug.title()) or "Workflow"

        expert_prompt = (
            f"# 命令書（{n_title} 実務専用アナリスト）\n"
            f"あなたは「{n_title}」を長年担当する熟練マネージャー兼業務設計の専門家です。\n"
            f"以下の【入力データ】をもとに、実務上の抜け漏れ・判断ミスをゼロにする構造化レビューと処理結果を作成してください。\n\n"
            f"# 絶対厳守ルール\n"
            f"1. 推測で数値を埋めず、根拠不足や例外パターンには必ず `[要確認：理由]` タグを先頭に付与すること。\n"
            f"2. Googleスプレッドシートへそのまま貼れるタブ区切り（TSV）形式で以下の列を出力すること：\n"
            f"   列構成：{' / '.join(cols)}\n"
            f"3. 確認工数を減らすため、最優先で対応すべき上位3件の具体アクションを末尾に箇条書きすること。\n\n"
            f"# 入力データ\n"
            f"（ここに処理対象のテキスト・箇条書き・CSVデータをそのまま貼り付けてください）"
        )
        gas_code = (
            f"// {n_title} 自動仕分け＆完了通知スクリプト\n"
            f"function runAutoFlow_{fn_slug}() {{\n"
            f"  const ss = SpreadsheetApp.getActiveSpreadsheet();\n"
            f"  const sheet = ss.getActiveSheet();\n"
            f"  const rows = sheet.getDataRange().getValues();\n"
            f"  const alerts = [];\n"
            f"  try {{\n"
            f"    for (let i = 1; i < rows.length; i++) {{\n"
            f"      const [colA, colB, colC, colD, colE, status] = rows[i];\n"
            f"      if (!colA || status === 'DONE') continue;\n"
            f"      const summary = colA + '｜' + String(colB || '').slice(0, 40);\n"
            f"      if (String(colC).indexOf('要確認') !== -1 || !colD) {{\n"
            f"        alerts.push('[要確認] ' + summary);\n"
            f"      }} else {{\n"
            f"        alerts.push('[処理済] ' + summary);\n"
            f"      }}\n"
            f"      sheet.getRange(i + 1, 5).setValue(new Date().toLocaleString('ja-JP'));\n"
            f"      sheet.getRange(i + 1, 6).setValue('DONE');\n"
            f"    }}\n"
            f"    if (alerts.length > 0) {{\n"
            f"      MailApp.sendEmail(\n"
            f"        Session.getActiveUser().getEmail(),\n"
            f"        '【自動処理レポート】{n_title}（' + alerts.length + '件）',\n"
            f"        alerts.join('\\n')\n"
            f"      );\n"
            f"    }}\n"
            f"  }} catch (err) {{\n"
            f"    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【エラー通知】{n_title}', err.message);\n"
            f"    throw err;\n"
            f"  }}\n"
            f"}}"
        )
        return {
            "pain_points": [
                "毎回ゼロから文章や確認事項を考えてしまい、担当者によって品質がバラつく",
                "ChatGPTの回答をコピーしてスプレッドシートへ手作業転記する時間が積み重なっている",
                "見落とし・記入漏れが発生したとき、確認連絡が遅れて後工程が止まってしまう",
            ],
            "sheet_columns": cols,
            "expert_prompt": expert_prompt,
            "gas_code": gas_code,
            "pitfalls": [
                "AIに丸投げして「要確認フラグ」を指定しないと、もっともらしく誤った箇所を見落としやすくなります。必ずルールで `[要確認]` を出させてください。",
                "GASのトリガーを「毎日午前8時」に1回設定するだけで、毎回スクリプトを開く手間自体がゼロになります。",
            ],
            "domain_hashtags": ["AI活用", "業務効率化", "GAS", "スプレッドシート", "ChatGPT"],
        }

    @staticmethod
    def _resolve_coherent_note_angle(niche: dict, specialist_note: dict | None, b_dir: dict) -> str:
        """ボード指示の説得切り口がテーマ・出口リンク・信頼方針と整合しているか検査し、不整合なら誠実な役割分担文へ置換する。"""
        n_title = _sanitize_customer_note(niche.get("title", ""))
        slug = niche.get("slug", "")
        haystack = f"{slug} {n_title}".lower()
        is_booking = any(kw in haystack for kw in BOOKING_KEYWORDS)
        is_outsourcing = any(kw in haystack for kw in OUTSOURCING_KEYWORDS)
        is_accounting = any(kw in haystack for kw in ACCOUNTING_KEYWORDS)
        is_ai_media = any(kw in haystack for kw in ("ショート動画", "youtube", "自動投稿", "チャンネル", "tiktok", "リール"))
        is_ai_learning = any(kw in haystack for kw in AI_LEARNING_KEYWORDS)

        default_angles = {
            "specialist": "まずは下の無料プロンプト＆GASで手元シートの自動化を試し、運用をさらに広げるならエラー監視・通知まで揃った専用キットまたは全50選完全版を選ぶのが最短です。",
            "booking": "既存台帳からの確認・声かけ文作成はこの無料GASで自動化し、24時間のネット予約受付・空き枠更新・二重予約防止は初期費用¥0の公式Web予約システムと併用するのが最も確実です。",
            "outsourcing": "進行管理や依頼シート作成・納品チェックはこの無料GASで効率化し、デザイン・動画編集・専門開発の制作実行は無料登録で相場比較できる公式サービスを併用するのが最短です。",
            "accounting": "手元シートの集計・突合はこの無料GASで効率化し、銀行口座・クレカ明細の自動連携や電子帳簿対応・e-Tax確定申告は初期費用¥0の公式クラウド会計を併用するのが最も確実です。",
            "ai_media": "ネタ収集・台本整理は上の無料GASで即効率化し、記事生成〜動画公開まで毎朝自動で回す実働環境や他業種展開は下の2つから目的に合わせて選べます。",
            "ai_learning": "定型データの整理・下書きは上の無料GASでそのまま活用し、我流を卒業して実務応用を体系的に身につけたい場合は無料オンラインセミナーを併用するのが最も近道です。",
            "general": "手元の単一シート集計は下の無料GASで今日からそのまま動かし、複数業種への一括展開や外部連携・専門制作が必要な領域だけ公式無料サービスを併用すると無理なく効率化できます。",
        }
        if specialist_note and specialist_note.get("url"):
            cat_key = "specialist"
        elif is_booking:
            cat_key = "booking"
        elif is_outsourcing:
            cat_key = "outsourcing"
        elif is_accounting:
            cat_key = "accounting"
        elif is_ai_media:
            cat_key = "ai_media"
        elif is_ai_learning:
            cat_key = "ai_learning"
        else:
            cat_key = "general"

        raw_angle = _sanitize_customer_note(b_dir.get("note_persuasion_angle", "")).strip()
        if not raw_angle:
            return default_angles[cat_key]

        fear_words = ("自己責任", "エラー続出", "致命的", "無料公開の罠", "追い込", "強引に")
        if any(w in raw_angle for w in fear_words):
            return default_angles[cat_key]
        if cat_key != "specialist" and ("500" in raw_angle or "ワンコイン" in raw_angle):
            return default_angles[cat_key]

        prio_slug = str(b_dir.get("priority_niche_slug") or "").strip()
        if prio_slug and prio_slug != slug:
            cross_mismatch = (
                (cat_key == "accounting" and any(w in raw_angle for w in ("外注", "デザイン", "予約", "セミナー")))
                or (cat_key == "outsourcing" and any(w in raw_angle for w in ("確定申告", "e-Tax", "法規制", "口座連携", "予約")))
                or (cat_key == "booking" and any(w in raw_angle for w in ("確定申告", "e-Tax", "法規制", "外注", "口座連携")))
                or (cat_key == "ai_learning" and any(w in raw_angle for w in ("確定申告", "e-Tax", "法規制", "予約")))
            )
            if cross_mismatch:
                return default_angles[cat_key]
        return raw_angle

    def generate_daily_free_lead_article(
        self,
        day: int,
        niche: dict,
        render_thumbnail: bool = True,
    ) -> dict:
        n_title = _sanitize_customer_note(niche["title"])
        hrs = niche.get("avg_hours_saved_monthly", 30)
        wage = niche.get("hourly_wage", 2500)
        yearly_yen = hrs * 12 * wage

        specialist_note = self._load_specialist_match(niche.get("slug", ""))
        b_dir = self._load_board_directives()
        note_angle = self._resolve_coherent_note_angle(niche, specialist_note, b_dir)
        parts = self._generate_llm_practitioner_article(niche, note_angle=note_angle) or self._build_rich_fallback_article_parts(niche)
        raw_human_title = (
            _sanitize_customer_note(str(parts.get("human_title") or ""))
            .replace("【AutoFlow】", "")
            .replace("AutoFlow", "")
            .replace("【無料コピペOK】", "")
            .strip()
        )
        # 無料記事が「AutoFlow」「Toproad」検索結果を独占して有料商品を埋没させず、かつスマホ一覧でクリックされる自然な疑問形タイトルにする
        if 18 <= len(raw_human_title) <= 68:
            title = raw_human_title
        else:
            clean_topic = re.split(r"[＆・（(]", n_title)[0].strip()
            if len(clean_topic) < 8:
                clean_topic = n_title
            if len(clean_topic) > 26:
                clean_topic = re.split(r"[のをにで]", clean_topic)[0].strip() or clean_topic[:24]
            title = _sanitize_customer_note(f"{clean_topic}、手作業のミスや手間をなくすには？【GASコード付】")
        pains_md = "\n".join(f"・{_sanitize_customer_note(p)}" for p in parts["pain_points"][:3])
        cols_str = " ｜ ".join(_sanitize_customer_note(c) for c in parts["sheet_columns"][:6])
        pitfalls_md = "\n".join(f"・{_sanitize_customer_note(p)}" for p in parts["pitfalls"][:3])
        expert_prompt = _sanitize_customer_note(parts["expert_prompt"].strip())
        gas_code = _sanitize_customer_note(parts["gas_code"].strip())

        haystack = f"{niche.get('slug', '')} {n_title}".lower()
        is_booking = any(kw in haystack for kw in BOOKING_KEYWORDS)
        is_outsourcing = any(kw in haystack for kw in OUTSOURCING_KEYWORDS)
        is_accounting = any(kw in haystack for kw in ACCOUNTING_KEYWORDS)
        is_ai_media = any(kw in haystack for kw in ("ショート動画", "youtube", "自動投稿", "チャンネル", "tiktok", "リール"))
        is_ai_learning = any(kw in haystack for kw in AI_LEARNING_KEYWORDS)
        angle_prefix = f"📌 導入判断のポイント：{note_angle}\n\n" if note_angle else ""

        paid_50_label = "▶ 【先着10部限定 ¥980】全10業種50業務の完成GAS＆プロンプト完全版を見る"
        top_guide_block = ""

        # 無料記事の読者離脱（「7リンク選択肢過多による比較疲れ」）を防ぐため、出口は目的に合致した最大2つに絞る
        # 優先順: 単品¥500一致 > 予約(¥3,000) > 外注(ココナラ) > 経理(¥1,500) > AI自動化メディア(設計図) > 生成AI学習(¥2,257) > 汎用(?cat=付与)
        if specialist_note and specialist_note.get("url"):
            bridge_section = (
                f"{angle_prefix}"
                "■ 5. この業務を今日から完全自動化する2つの選択肢\n"
                f"① まずは今回の領域だけを専用プロンプト5本＋エラー通知付きGAS3本で即導入したい方（単品ワンコイン ¥{int(specialist_note.get('price', 500)):,}）👇\n"
                f"[▶ 今回のテーマ特化キット（単品 ¥{int(specialist_note.get('price', 500)):,}）を見る]({specialist_note['url']})\n\n"
                "② 補助金・採用・EC・経理まで全10業種50選すべてを1本あたり約19円でまとめて手に入れたい方（先着10部限定 ¥980・通常¥1,980）👇\n"
                f"[{paid_50_label}]({PAID_NOTE_URL})\n"
            )
        elif is_booking:
            top_guide_block = (
                "💡 読む前の30秒ガイド：既存台帳からの連絡作成は下の無料GASで完結します。"
                "「コード不要で24時間のネット予約受付・空き枠更新を初期費用¥0から始めたい方」は記事末尾「■ 5」に公式サービス比較をまとめています。\n\n"
            )
            bridge_section = (
                f"{angle_prefix}"
                "※正直にお伝えすると、上のGASは「既存台帳からの顧客抽出・提案メモ作成や個別連絡の自動化」には非常に有効ですが、"
                "新規お客様向けのネット予約受付、空き枠のリアルタイム更新、二重予約防止やキャンセル変更までを自前コードで保守し続けるのはリスクが高くなります。\n\n"
                "■ 5. 次に取るべき2つの選択肢（¥0公式予約システム or 全50選パック）\n"
                "① ネット予約受付・空き枠管理・自動リマインドまで初期費用・月額¥0プランから安全に始めたい方👇\n"
                f"[{get_affiliate_note_cta_label('booking')}]({FREE_TOOLS_HUB_URL}?cat=booking)\n\n"
                "② 予約フォローだけでなく集客・経理・採用・シフト管理まで全10業種50業務をGASで一括自動化したい方（先着10部限定 ¥980・通常¥1,980）👇\n"
                f"[{paid_50_label}]({PAID_NOTE_URL})\n"
            )
        elif is_outsourcing:
            top_guide_block = (
                "💡 読む前の30秒ガイド：進行管理や依頼シート作成は下の無料GASで完結します。"
                "「デザイン・動画編集・専門開発をプロへ無料会員登録だけで相場比較したい方」は記事末尾「■ 5」に公式窓口をまとめています。\n\n"
            )
            bridge_section = (
                f"{angle_prefix}"
                "※定型チェックや進行管理表の自動化は上のプロンプト＆GASコードで今日からそのまま効率化できます。一方で、LP・バナーデザイン・動画編集・専門システム開発そのものまで自作で抱えると何十時間も本業が止まります。\n\n"
                "■ 5. この業務をさらに加速させる2つの選択肢（無料プロ相場比較 or 全50選パック）\n"
                "① 制作・デザイン・専門作業を実績あるプロへ無料会員登録だけで相場比較・相談したい方👇\n"
                f"[{get_affiliate_note_cta_label('outsourcing')}]({FREE_TOOLS_HUB_URL}?cat=outsourcing)\n\n"
                "② 外注管理だけでなく集客・経理・EC・採用まで全10業種50業務をGASで一括自動化したい方（先着10部限定 ¥980・通常¥1,980）👇\n"
                f"[{paid_50_label}]({PAID_NOTE_URL})\n"
            )
        elif is_accounting:
            top_guide_block = (
                "💡 読む前の30秒ガイド：手元シートの集計・突合は下の無料GASで完結します。"
                "「銀行口座・クレカ明細の自動取得やe-Tax確定申告まで初期費用¥0で試したい方」は記事末尾「■ 5」に公式クラウド会計比較をまとめています。\n\n"
            )
            bridge_section = (
                f"{angle_prefix}"
                "※正直にお伝えすると、上のGASは「手元シート内の集計やチェック」には非常に有効ですが、"
                "銀行口座・クレジットカード明細の自動取り込み、電子帳簿保存法の要件対応、e-Tax向けの確定申告書作成までを個人コードで保守し続けるのは現実的ではありません。\n\n"
                "■ 5. 次に取るべき2つの選択肢（無料公式連携 or 全50選パック）\n"
                "① 外部口座連携・確定申告まで負担ゼロで完結させたい方（初期費用¥0の公式クラウド確定申告を比較）👇\n"
                f"[{get_affiliate_note_cta_label('accounting')}]({FREE_TOOLS_HUB_URL}?cat=accounting)\n\n"
                "② 経理だけでなく見積・請求・補助金・採用まで全10業種50業務をGASで一括自動化したい方（先着10部限定 ¥980・通常¥1,980）👇\n"
                f"[{paid_50_label}]({PAID_NOTE_URL})\n"
            )
        elif is_ai_media:
            bridge_section = (
                f"{angle_prefix}"
                "※定型データの収集・整理は上のプロンプト＆GASコードで即自動化できます。\n\n"
                "■ 5. さらに記事執筆〜ショート動画公開まで自動化する2つの選択肢\n"
                "① 毎朝8時に市場調査・note記事・VOICEVOXショート動画を固定費0円で自動生成・公開している実働設計図一式（¥980）👇\n"
                f"[▶ 毎朝全自動投稿する実働設計図一式（¥980）を見る]({BLUEPRINT_NOTE_URL})\n\n"
                "② YouTube/SNSだけでなく確定申告・EC・採用・営業まで全10業種50選をまとめて手に入れたい方（先着10部限定 ¥980）👇\n"
                f"[{paid_50_label}]({PAID_NOTE_URL})\n"
            )
        elif is_ai_learning:
            top_guide_block = (
                "💡 読む前の30秒ガイド：定型プロンプトとGASコードは下でそのまま無料公開しています。"
                "「我流のコピペではなく生成AIの仕事活用を無料セミナーで体系的に学びたい方」は記事末尾「■ 5」に公式案内をまとめています。\n\n"
            )
            bridge_section = (
                f"{angle_prefix}"
                "※定型データの整理・下書きは上のプロンプト＆GASコードで今日からそのまま自動化できます。一方で、我流のコピペだけでは応用が効きにくいため、体系的な実務活用法もあわせて押さえておくと時短効果が一気に高まります。\n\n"
                "■ 5. この自動化をさらに広げる2つの選択肢（無料AIセミナー or 全50選パック）\n"
                "① 生成AIの実務活用・最新事例を無料オンラインセミナーから体系的に学びたい方👇\n"
                f"[{get_affiliate_note_cta_label('ai_learning')}]({FREE_TOOLS_HUB_URL}?cat=ai_learning)\n\n"
                "② 集客・経理・予約・採用・営業まで全10業種50業務をGASで一括自動化したい方（先着10部限定 ¥980・通常¥1,980）👇\n"
                f"[{paid_50_label}]({PAID_NOTE_URL})\n"
            )
        else:
            fallback_cat = classify_affiliate_category(niche.get("slug", ""), n_title)
            if fallback_cat not in ("booking", "accounting", "ai_learning", "outsourcing"):
                fallback_cat = "outsourcing"
            bridge_section = (
                f"{angle_prefix}"
                "※定型データの整理・下書きは上のプロンプト＆GASコードで今日からそのまま自動化できます。\n\n"
                "■ 5. この自動化をさらに広げる2つの選択肢（全50選¥980 or ¥0公式サービス比較）\n"
                "① 全10業種50業務の完成GAS＆プロンプトを1本あたり約19円でまとめて導入したい方（先着10部限定 ¥980・通常¥1,980）👇\n"
                f"[{paid_50_label}]({PAID_NOTE_URL})\n\n"
                "② 制作・開発や経理申告・予約など、プロや公式ツールに負担¥0で頼める無料サービスを比較したい方👇\n"
                f"[{get_affiliate_note_cta_label(fallback_cat)}]({FREE_TOOLS_HUB_URL}?cat={fallback_cat})\n"
            )

        body = f"""「{n_title}」に毎月どれくらいの時間を使っていますか？

実務の現場では、次のようなロスが起きやすい業務です。
{pains_md}

1つひとつの確認作業は15分でも、積み重なると月平均で約{hrs}時間（時給{wage:,}円換算で【年間 約{yearly_yen:,}円相当】）を消費します。この記事では、ChatGPT・Geminiなどで即使える専用プロンプトだけでなく、Googleスプレッドシート上で通知・記録まで自動化するGAS完成コードもそのまま無料公開します。

{top_guide_block}■ 1. まず準備するスプレッドシート列設計（これだけで動きます）
Googleスプレッドシートの1行目（A〜F列）に以下の見出しを用意します。
【列構成】{cols_str}

■ 2. コピペで使える！「{n_title}」専用・実務プロンプト
以下をそのままコピーして、対象データを貼り付けて実行してください（[要確認]フラグで人の目チェックが必要な行だけを浮き彫りにします）。

```text
{expert_prompt}
```

■ 3. スプレッドシート自動処理＆メール通知 GAS 完成コード
スプレッドシート上部メニューの「拡張機能」＞「Apps Script」を開き、下記のコードを貼り付けて保存してください。トリガー（毎日午前8時など）を設定すれば、確認漏れ・処理完了が自動でメール通知されます。

```javascript
{gas_code}
```

■ 4. 現場導入でつまずかないポイント
{pitfalls_md}

{bridge_section}"""

        raw_tags = parts.get("domain_hashtags") or ["AI活用", "業務効率化", "GAS", "スプレッドシート"]
        hashtags = [
            _sanitize_customer_note(str(h)).replace("#", "").strip()
            for h in raw_tags[:5]
            if str(h).strip() and "autoflow" not in str(h).lower()
        ][:4]
        for must_tag in ("GAS", "業務効率化"):
            if must_tag not in hashtags:
                hashtags.append(must_tag)

        out_file = os.path.join(MARKETING_DIR, f"free_note_lead_day{day}.txt")
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(f"【タイトル】\n{title}\n\n【ハッシュタグ】\n{' '.join('#'+h for h in hashtags)}\n\n【本文】\n{body}")

        thumb_path = ""
        if render_thumbnail and self.thumb_gen and sync_playwright is not None:
            thumb_path = self.thumb_gen.generate_free_article_thumbnail(niche, day=day)

        return {
            "day": day,
            "title": title,
            "hashtags": hashtags,
            "file_path": out_file,
            "thumbnail_path": thumb_path,
            "body": body,
        }

    def _body_to_rich_html(self, body_text: str) -> str:
        """トリプルバッククォートのコードブロックを <pre><code> に、URLをクリック可能リンクに変換する。"""
        blocks = []
        lines = body_text.strip().split("\n")
        in_code = False
        code_buf = []

        for raw_ln in lines:
            stripped = raw_ln.strip()
            if stripped.startswith("```"):
                if in_code:
                    blocks.append(f"<pre><code>{html_lib.escape(chr(10).join(code_buf))}</code></pre>")
                    code_buf = []
                    in_code = False
                else:
                    in_code = True
                continue

            if in_code:
                code_buf.append(raw_ln.rstrip())
                continue

            if not stripped:
                blocks.append("<p><br></p>")
            elif stripped.startswith("■ "):
                blocks.append(f"<h2>{html_lib.escape(stripped)}</h2>")
            else:
                md_links = []
                def _stash_md_link(m):
                    label = html_lib.escape(m.group(1))
                    url = html_lib.escape(m.group(2), quote=True)
                    token = f"__MDLINK_{len(md_links)}__"
                    md_links.append(f'<a href="{url}" target="_blank" rel="noopener">{label}</a>')
                    return token
                temp = re.sub(r"\[([^\]]+)\]\((https://[^\s)]+)\)", _stash_md_link, stripped)
                escaped = html_lib.escape(temp)
                linked = re.sub(
                    r"(https://[^\s<]+)",
                    r'<a href="\1" target="_blank" rel="noopener">\1</a>',
                    escaped,
                )
                for idx_ml, anchor_html in enumerate(md_links):
                    linked = linked.replace(f"__MDLINK_{idx_ml}__", anchor_html)
                blocks.append(f"<p>{linked}</p>")

        if in_code and code_buf:
            blocks.append(f"<pre><code>{html_lib.escape(chr(10).join(code_buf))}</code></pre>")
        return "".join(blocks)

    def _insert_rich_body(self, page, body_text: str, replace_existing: bool = False):
        body_box = page.locator('.ProseMirror, div[contenteditable="true"]').first
        body_box.click()
        time.sleep(0.5)
        if replace_existing:
            page.keyboard.press("Control+A")
            time.sleep(0.3)
            page.keyboard.press("Backspace")
            time.sleep(0.5)

        rich_html = self._body_to_rich_html(body_text)
        page.evaluate(
            """([htmlStr, plainStr]) => {
                const editor = document.querySelector('.ProseMirror') || document.querySelector('div[contenteditable="true"]');
                editor.focus();
                const dt = new DataTransfer();
                dt.setData('text/html', htmlStr);
                dt.setData('text/plain', plainStr);
                const pasteEvent = new ClipboardEvent('paste', {
                    bubbles: true,
                    cancelable: true,
                    clipboardData: dt
                });
                editor.dispatchEvent(pasteEvent);
            }""",
            [rich_html, body_text]
        )
        time.sleep(2)

    def _upload_eyecatch(self, page, thumbnail_path: str) -> bool:
        if not thumbnail_path or not os.path.exists(thumbnail_path):
            return False
        for attempt in range(2):
            try:
                page.wait_for_selector('button[data-id="ButtonIcon"]', timeout=8000)
                btns = page.locator('button[data-id="ButtonIcon"]')
                for i in range(btns.count()):
                    b = btns.nth(i)
                    box = b.bounding_box()
                    if box and 40 < box["y"] < 260:
                        b.click()
                        break
                time.sleep(2.0)
                upload_btn = page.locator('button:has-text("画像をアップロード")').first
                if upload_btn.is_visible(timeout=5000):
                    with page.expect_file_chooser(timeout=10000) as fc_info:
                        upload_btn.click()
                    fc_info.value.set_files(thumbnail_path)
                    time.sleep(3.5)
                    save_crop_btn = page.locator('button:has-text("保存")').last
                    if save_crop_btn.is_visible(timeout=8000):
                        save_crop_btn.click()
                        time.sleep(6)
                    return True
            except Exception as e:
                print(f"[Note Auto-Publisher] Eyecatch upload attempt {attempt + 1} warning: {e}")
                time.sleep(2)
        return False

    def fix_existing_free_article_links(self, note_key: str, niche: dict, day: int) -> dict:
        art = self.generate_daily_free_lead_article(day=day, niche=niche)
        print(f"[Note Auto-Publisher] Upgrading links & thumbnail in {note_key} ({art['title'][:25]}...)...")
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
                no_viewport=True
            )
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(f"https://editor.note.com/notes/{note_key}/edit/", wait_until="domcontentloaded", timeout=30000)
            time.sleep(5)
            if art.get("thumbnail_path"):
                self._upload_eyecatch(page, art["thumbnail_path"])
            self._insert_rich_body(page, art["body"], replace_existing=True)
            _safe_screenshot(page, SCREENSHOT_PATH)

            pub_step = page.locator('button:has-text("公開に進む")').first
            if pub_step.is_visible():
                pub_step.click()
                time.sleep(4)
                final_btn = page.locator('button:has-text("更新する"), button:has-text("投稿する")').first
                if final_btn.is_visible():
                    final_btn.click()
                    time.sleep(6)
            _safe_screenshot(page, SCREENSHOT_PATH)
            context.close()
            return {"note_key": note_key, "url": f"https://note.com/toproad_1989/n/{note_key}"}

    def _dismiss_any_modals(self, page):
        for _ in range(3):
            modal = page.locator('[data-name="modal"]').last
            if modal.is_visible(timeout=1500):
                close_btn = modal.locator('button:has-text("閉じる"), button:has-text("OK"), button[aria-label*="閉じる"]').first
                if close_btn.is_visible(timeout=1000):
                    close_btn.click()
                    time.sleep(1.5)
                else:
                    page.keyboard.press("Escape")
                    time.sleep(1.5)
            else:
                break

    def _pin_note_in_session(self, page, note_key: str = "n5d0e28a74f91") -> dict:
        """ログイン済みセッションを使って指定記事をクリエイターページの先頭に固定表示（ピン留め）する。"""
        # 方法A: クリエイターページ (https://note.com/toproad_1989) の記事一覧から対象記事の「…」メニューを開く
        page.goto("https://note.com/toproad_1989", wait_until="domcontentloaded", timeout=30000)
        time.sleep(4)
        self._dismiss_any_modals(page)

        for _ in range(3):
            if page.locator(f'a[href*="{note_key}"]').count() > 0:
                break
            more_btn = page.locator('button:has-text("もっとみる"), a:has-text("もっとみる")').first
            if more_btn.is_visible(timeout=2000):
                more_btn.scroll_into_view_if_needed()
                more_btn.click()
                time.sleep(3)
            else:
                break

        btn_info = page.evaluate(
            """(key) => {
                const links = Array.from(document.querySelectorAll(`a[href*="${key}"]`));
                for (const a of links) {
                    let card = a.closest('article, li, section, div');
                    for (let hop = 0; hop < 6 && card; hop++) {
                        const btns = Array.from(card.querySelectorAll('button'));
                        const validBtns = btns.filter(b => {
                            const rect = b.getBoundingClientRect();
                            const aria = (b.getAttribute('aria-label') || '').trim();
                            return rect.width > 0 && rect.height > 0 && !aria.includes('スキ');
                        });
                        for (const b of validBtns) {
                            const aria = (b.getAttribute('aria-label') || '').trim();
                            const hasPopup = b.getAttribute('aria-haspopup') === 'true';
                            if (hasPopup || aria.includes('その他') || aria.includes('メニュー')) {
                                b.setAttribute('data-pin-menu', '1');
                                return { found: true, aria, hasPopup, hop };
                            }
                        }
                        if (validBtns.length > 0 && card.querySelectorAll(`a[href*="/n/"]`).length <= 2) {
                            const lastBtn = validBtns[validBtns.length - 1];
                            lastBtn.setAttribute('data-pin-menu', '1');
                            return { found: true, fallbackLastBtn: true, hop, count: validBtns.length };
                        }
                        card = card.parentElement;
                    }
                }
                return { found: false };
            }""",
            note_key,
        )
        print(f"[Note Pin] Search on creator page: {btn_info}")
        if btn_info.get("found"):
            menu_btn = page.locator('[data-pin-menu="1"]').first
            menu_btn.scroll_into_view_if_needed()
            menu_btn.click()
            time.sleep(2)
            pin_item = page.locator('button:has-text("固定"), a:has-text("固定"), li:has-text("固定"), [role="menuitem"]:has-text("固定")').first
            if pin_item.is_visible(timeout=3000):
                pin_item.click()
                time.sleep(2)
                ok_btn = page.locator('[data-name="modal"] button:has-text("OK"), button:has-text("OK")').last
                if ok_btn.is_visible(timeout=4000):
                    ok_btn.click()
                    time.sleep(4)
                _safe_screenshot(page, os.path.join(ROOT_DIR, "ai_ceo_system", "data", "note_pin_result.png"))
                return {"status": "pinned_via_creator_page", "note_key": note_key}
            page.keyboard.press("Escape")
            time.sleep(1)

        # 方法B: 記事詳細ページ (y > 120 にあるポップアップメニューのみ順番に試す)
        page.goto(f"https://note.com/toproad_1989/n/{note_key}", wait_until="domcontentloaded", timeout=30000)
        time.sleep(4)
        self._dismiss_any_modals(page)
        candidate_indices = page.evaluate(
            """() => {
                const btns = Array.from(document.querySelectorAll('button[aria-haspopup="true"], button[aria-label*="その他"], button[aria-label*="メニュー"]'));
                const idxs = [];
                btns.forEach((b, i) => {
                    const r = b.getBoundingClientRect();
                    if (r.y > 120 && r.width > 0 && r.height > 0) {
                        b.setAttribute('data-pin-cand', String(i));
                        idxs.push(i);
                    }
                });
                return idxs;
            }"""
        )
        print(f"[Note Pin] Article page candidates (y > 120): {candidate_indices}")
        for idx in candidate_indices:
            cand = page.locator(f'[data-pin-cand="{idx}"]').first
            try:
                cand.scroll_into_view_if_needed()
                cand.click()
                time.sleep(1.5)
                pin_item = page.locator('button:has-text("固定"), a:has-text("固定"), li:has-text("固定"), [role="menuitem"]:has-text("固定")').first
                if pin_item.is_visible(timeout=2000):
                    pin_item.click()
                    time.sleep(2)
                    ok_btn = page.locator('[data-name="modal"] button:has-text("OK"), button:has-text("OK")').last
                    if ok_btn.is_visible(timeout=4000):
                        ok_btn.click()
                        time.sleep(4)
                    _safe_screenshot(page, os.path.join(ROOT_DIR, "ai_ceo_system", "data", "note_pin_result.png"))
                    return {"status": "pinned_via_article_page", "note_key": note_key}
                page.keyboard.press("Escape")
                time.sleep(0.5)
            except Exception as e:
                print(f"[Note Pin] Candidate {idx} warning: {e}")

        _safe_screenshot(page, os.path.join(ROOT_DIR, "ai_ceo_system", "data", "note_pin_debug.png"))
        return {"status": "pin_menu_not_found", "note_key": note_key}

    def pin_paid_article(self, note_key: str = "n5d0e28a74f91") -> dict:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
                no_viewport=True,
            )
            page = context.pages[0] if context.pages else context.new_page()
            res = self._pin_note_in_session(page, note_key=note_key)
            context.close()
            return res

    def upgrade_all_existing_free_articles(self, niches: list[dict], pin_paid_key: str = "n5d0e28a74f91") -> list[dict]:
        """既存の公開済み無料note記事7本すべてをクリーンな文面へ一括更新し、必要に応じて有料記事を先頭固定する。"""
        targets = [
            ("n70171b631e61", niches[0], 5),
            ("n9a7bd90cf282", niches[1], 7),
            ("n2b36747c935d", niches[2], 8),
            ("n49963f8d62b9", niches[3], 9),
            ("n1c4995075b64", niches[4], 10),
            ("n7ecd98d031ad", niches[5], 11),
            ("n129393b66060", niches[6], 12),
        ]
        email = os.getenv("NOTE_EMAIL", "").strip()
        password = os.getenv("NOTE_PASSWORD", "").strip()
        results = []
        prepared = [
            (note_key, day_num, self.generate_daily_free_lead_article(day=day_num, niche=niche))
            for note_key, niche, day_num in targets
        ]

        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
                no_viewport=True
            )
            page = context.pages[0] if context.pages else context.new_page()

            for note_key, day_num, art in prepared:
                edit_url = f"https://editor.note.com/notes/{note_key}/edit/"
                print(f"[Note Auto-Publisher] Upgrading existing free article {note_key} (Day {day_num}: {art['title'][:25]}...)...")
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

                body_box = page.locator('.ProseMirror, div[contenteditable="true"]').first
                body_box.wait_for(state="visible", timeout=20000)
                self._insert_rich_body(page, art["body"], replace_existing=True)

                pub_step = page.locator('button:has-text("公開に進む")').first
                pub_step.click()
                time.sleep(3.5)

                final_btn = page.locator('button:has-text("更新する"), button:has-text("投稿する")').first
                final_btn.click()
                time.sleep(5)
                _safe_screenshot(page, SCREENSHOT_PATH)

                results.append({
                    "note_key": note_key,
                    "day": day_num,
                    "title": art["title"],
                    "url": f"https://note.com/toproad_1989/n/{note_key}",
                    "status": "upgraded"
                })

            if pin_paid_key:
                pin_res = self._pin_note_in_session(page, note_key=pin_paid_key)
                print(f"[Note Auto-Publisher] Pin result: {pin_res}")

            context.close()
        return results

    def auto_publish_headless(self, article: dict) -> dict:
        existing = self.fetch_published_titles()
        for item in existing:
            if item["title"] == article["title"]:
                return {
                    "status": "already_published",
                    "url": item["url"],
                    "title": item["title"],
                    "thumbnail_path": article.get("thumbnail_path")
                }

        email = os.getenv("NOTE_EMAIL", "").strip()
        password = os.getenv("NOTE_PASSWORD", "").strip()
        if not email or not password:
            return {"status": "waiting_for_credentials", "message": ".env に NOTE_EMAIL と NOTE_PASSWORD が未設定です"}

        print("[Note Auto-Publisher] Starting automated Chrome login & publish...")
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
                no_viewport=True
            )
            try:
                page = context.pages[0] if context.pages else context.new_page()

                # 1. 直接新規記事エディタへ移動し、未ログインならログイン画面で認証する
                try:
                    page.goto("https://editor.note.com/new", wait_until="domcontentloaded", timeout=60000)
                except Exception:
                    time.sleep(3)
                    page.goto("https://editor.note.com/new", wait_until="domcontentloaded", timeout=60000)
                time.sleep(4)
                if "login" in page.url:
                    inputs = page.locator("input")
                    if inputs.count() >= 2:
                        inputs.nth(0).click()
                        inputs.nth(0).press_sequentially(email, delay=40)
                        time.sleep(0.5)
                        inputs.nth(1).click()
                        inputs.nth(1).press_sequentially(password, delay=40)
                        time.sleep(1.0)
                        btn = page.locator('button:has-text("ログイン")').first
                        btn.click()
                        time.sleep(7)
                        page.goto("https://editor.note.com/new", wait_until="domcontentloaded", timeout=60000)
                        time.sleep(5)

                _safe_screenshot(page, SCREENSHOT_PATH)

                # 2. アイキャッチ（サムネイル画像 1280x670px）を自動アップロード
                if article.get("thumbnail_path"):
                    self._upload_eyecatch(page, article["thumbnail_path"])

                # 3. タイトル入力
                title_box = page.locator('textarea[placeholder*="タイトル"], [placeholder*="タイトル"], [data-placeholder*="タイトル"]').first
                title_box.wait_for(state="visible", timeout=30000)
                title_box.click()
                title_box.fill(article["title"])
                time.sleep(1)

                # 4. 本文入力（クリック可能なHTMLリンク付きでペースト）
                self._insert_rich_body(page, article["body"], replace_existing=False)

                # 5. 公開に進む
                page.locator('button:has-text("公開に進む")').first.click()
                time.sleep(4)

                # 6. ハッシュタグ入力
                try:
                    tag_input = page.locator('input[placeholder*="ハッシュタグ"], input[placeholder*="タグ"]').first
                    if tag_input.is_visible(timeout=5000):
                        for tag in article["hashtags"]:
                            tag_input.click()
                            tag_input.fill(tag)
                            page.keyboard.press("Enter")
                            time.sleep(0.5)
                except Exception:
                    pass

                time.sleep(1)
                _safe_screenshot(page, SCREENSHOT_PATH)

                # 7. 投稿するボタンをクリック（タグ候補の「#公開」ではなく右上の「投稿する / 更新する」を指定）
                final_btn = page.locator('button:has-text("投稿する"), button:has-text("更新する")').first
                final_btn.click()
                time.sleep(7)
                _safe_screenshot(page, SCREENSHOT_PATH)
                final_url = page.url
            finally:
                try:
                    context.close()
                except Exception:
                    pass

            m = re.search(r"/notes/(n[a-z0-9]+)", final_url)
            if m:
                public_url = f"https://note.com/toproad_1989/n/{m.group(1)}"
            else:
                latest_notes = self.fetch_published_titles()
                public_url = latest_notes[0]["url"] if latest_notes else final_url
            return {
                "status": "published",
                "url": public_url,
                "title": article["title"],
                "thumbnail_path": article.get("thumbnail_path"),
                "screenshot": SCREENSHOT_PATH
            }

    @staticmethod
    def _normalize_topic_core(title: str) -> str:
        t = re.sub(r"【[^】]*】", "", title or "")
        t = t.split("をAIとGASで")[0].split("をChatGPT")[0]
        return re.sub(r"[\s・＆&/／：:「」『』（）()]+", "", t).lower()[:18]

    def publish_daily_lead_if_needed(self, day: int, niches: list[dict], board_record: dict | None = None) -> dict:
        existing = self.fetch_published_titles()
        today_str = datetime.now().astimezone().strftime("%Y-%m-%d")
        for item in existing:
            if item.get("created_at", "").startswith(today_str) and (item.get("price", 0) or 0) == 0 and item.get("key") != "n5d0e28a74f91":
                return {
                    "status": "already_published_today",
                    "url": item["url"],
                    "title": item["title"],
                }

        existing_titles = {item["title"] for item in existing}
        existing_cores = {self._normalize_topic_core(item["title"]) for item in existing if item.get("title")}
        published_slugs = set()
        if os.path.exists(PUBLISHED_SLUGS_PATH):
            try:
                with open(PUBLISHED_SLUGS_PATH, "r", encoding="utf-8") as sf:
                    published_slugs = set(json.load(sf).get("slugs", []))
            except Exception:
                published_slugs = set()

        prio_slug = (
            ((board_record or {}).get("ceo_final_decision", {}).get("execution_directives") or {}).get("priority_niche_slug")
            or self._load_board_directives().get("priority_niche_slug", "")
        )
        ordered_niches = sorted(niches, key=lambda x: 0 if x.get("slug") == prio_slug else 1)

        target_niche = None
        for n in ordered_niches:
            slug_val = n.get("slug", "")
            cand_core = self._normalize_topic_core(n["title"])
            cand_title_v1 = f"【無料コピペOK】{n['title']}をAIとGASで自動化して月{n['avg_hours_saved_monthly']}時間浮かす実践レシピ"
            cand_title_v2 = f"{cand_title_v1}【AutoFlow】"
            if (
                slug_val not in published_slugs
                and cand_core not in existing_cores
                and cand_title_v1 not in existing_titles
                and cand_title_v2 not in existing_titles
            ):
                target_niche = n
                break

        if target_niche is None:
            return {
                "status": "all_topics_published_awaiting_expansion",
                "published_count": len(existing),
            }

        art = self.generate_daily_free_lead_article(day=day, niche=target_niche)
        res = self.auto_publish_headless(art)
        if res.get("status") == "published" and target_niche.get("slug"):
            published_slugs.add(target_niche["slug"])
            try:
                with open(PUBLISHED_SLUGS_PATH, "w", encoding="utf-8") as sf:
                    json.dump({"slugs": sorted(published_slugs)}, sf, ensure_ascii=False, indent=2)
            except Exception:
                pass
        return res

    def repurpose_duplicate_article(self, note_key: str, new_niche: dict, day: int = 26) -> dict:
        """誤って重複投稿された無料記事のタイトル・サムネイル・本文を未公開の新テーマ記事へ安全に差し替える。"""
        if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or sync_playwright is None:
            return {"status": "skipped"}
        art = self.generate_daily_free_lead_article(day=day, niche=new_niche, render_thumbnail=True)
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

            if art.get("thumbnail_path"):
                self._upload_eyecatch(page, art["thumbnail_path"])
            title_box = page.locator('textarea[placeholder*="タイトル"], [placeholder*="タイトル"], [data-placeholder*="タイトル"]').first
            if title_box.is_visible(timeout=10000):
                title_box.click()
                title_box.fill(art["title"])
                time.sleep(0.8)
            self._insert_rich_body(page, art["body"], replace_existing=True)

            pub_step = page.locator('button:has-text("公開に進む")').first
            pub_step.click()
            time.sleep(3.5)
            final_btn = page.locator('button:has-text("更新する"), button:has-text("投稿する")').first
            if final_btn.is_visible(timeout=5000):
                final_btn.click()
                time.sleep(6)
            context.close()
        return {"status": "repurposed", "note_key": note_key, "new_title": art["title"], "url": f"https://note.com/toproad_1989/n/{note_key}"}

    @staticmethod
    def _match_niche_for_article(title: str, niches: list[dict]) -> dict:
        clean = re.sub(r"【[^】]*】", "", title or "").split("をAIとGASで")[0].strip()
        for n in niches:
            nt = n.get("title", "")
            if clean and (clean in nt or nt in clean or clean[:10] in nt):
                return n
        hrs_m = re.search(r"月(\d+)時間", title or "")
        hrs = int(hrs_m.group(1)) if hrs_m else 30
        return {
            "slug": "custom-workflow",
            "title": clean or "定型業務のAI自動化",
            "avg_hours_saved_monthly": hrs,
            "hourly_wage": 2500,
        }

    def upgrade_popular_thin_free_articles(self, niches: list[dict], max_upgrades: int = 5) -> dict:
        """スキが多い人気記事や直近公開済みの旧短文無料記事を特定し、本格GAS＆プロンプト記事へアップグレードする。"""
        if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
            return {"status": "skipped_github_actions", "upgraded": []}
        if sync_playwright is None:
            return {"status": "skipped_no_playwright", "upgraded": []}

        upgraded_state = {}
        if os.path.exists(UPGRADED_STATE_PATH):
            try:
                with open(UPGRADED_STATE_PATH, "r", encoding="utf-8") as f:
                    upgraded_state = json.load(f)
            except Exception:
                upgraded_state = {}
        done_keys = set(upgraded_state.get("upgraded_keys", []))

        items = self.fetch_published_titles()
        free_items = [it for it in items if (it.get("price", 0) or 0) == 0 and it.get("key") != "n5d0e28a74f91"]
        # 高スキ順 + 未アップグレードかつ実本文に薄型マーカーが残る記事を優先
        candidates = []
        for it in sorted(free_items, key=lambda x: (x.get("likes", 0), x.get("created_at", "")), reverse=True):
            key = it.get("key")
            if not key or key in done_keys:
                continue
            try:
                req = urllib.request.Request(f"https://note.com/api/v3/notes/{key}", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    body_html = json.loads(resp.read().decode("utf-8")).get("data", {}).get("body", "") or ""
                if THIN_BOILERPLATE_MARKER in body_html or "SpreadsheetApp" not in body_html:
                    candidates.append(it)
            except Exception:
                continue
            if len(candidates) >= max_upgrades:
                break

        if not candidates:
            return {"status": "all_free_articles_already_rich", "upgraded": []}

        email = os.getenv("NOTE_EMAIL", "").strip()
        password = os.getenv("NOTE_PASSWORD", "").strip()
        prepared = []
        for idx, it in enumerate(candidates, start=101):
            niche = self._match_niche_for_article(it.get("title", ""), niches)
            art = self.generate_daily_free_lead_article(day=idx, niche=niche, render_thumbnail=False)
            prepared.append((it["key"], it.get("title", ""), art))

        upgraded_results = []
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
                no_viewport=True,
            )
            page = context.pages[0] if context.pages else context.new_page()

            for note_key, orig_title, art in prepared:
                edit_url = f"https://editor.note.com/notes/{note_key}/edit/"
                print(f"[Note Upgrade] Upgrading thin free note {note_key} ({orig_title[:24]}...)...")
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
                    print("[Note Upgrade] Not logged in, stopping batch.")
                    break

                body_box = page.locator('.ProseMirror, div[contenteditable="true"]').first
                body_box.wait_for(state="visible", timeout=20000)
                self._insert_rich_body(page, art["body"], replace_existing=True)

                pub_step = page.locator('button:has-text("公開に進む")').first
                pub_step.click()
                time.sleep(3.5)
                final_btn = page.locator('button:has-text("更新する"), button:has-text("投稿する")').first
                if final_btn.is_visible(timeout=5000):
                    final_btn.click()
                    time.sleep(5)

                done_keys.add(note_key)
                upgraded_results.append({
                    "key": note_key,
                    "title": orig_title,
                    "url": f"https://note.com/toproad_1989/n/{note_key}",
                    "body_chars": len(art["body"]),
                })

            context.close()

        upgraded_state["upgraded_keys"] = sorted(done_keys)
        upgraded_state["last_updated"] = datetime.now().astimezone().isoformat()
        with open(UPGRADED_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(upgraded_state, f, ensure_ascii=False, indent=2)

        return {"status": "upgraded", "upgraded": upgraded_results}


if __name__ == "__main__":
    from researcher_agent import ResearcherAgent
    niches = ResearcherAgent().run_market_analysis()["high_demand_niches"]
    agent = NoteAutoPublisherAgent()
    if "--auto-post" in sys.argv:
        res = agent.publish_daily_lead_if_needed(day=8, niches=niches)
        print(json.dumps(res, ensure_ascii=False))
    elif "--upgrade-all-free" in sys.argv:
        upgraded = agent.upgrade_all_existing_free_articles(niches)
        print(json.dumps({"upgraded": upgraded}, ensure_ascii=False, indent=2))
    elif "--fix-all-links" in sys.argv:
        r1 = agent.fix_existing_free_article_links("n70171b631e61", niches[0], day=5)
        r2 = agent.fix_existing_free_article_links("n9a7bd90cf282", niches[1], day=7)
        r3 = agent.fix_existing_free_article_links("n2b36747c935d", niches[2], day=8)
        print(json.dumps({"fixed": [r1, r2, r3]}, ensure_ascii=False))
    else:
        art = agent.generate_daily_free_lead_article(day=8, niche=niches[2])
        print("Generated:", art["file_path"], art["thumbnail_path"])
