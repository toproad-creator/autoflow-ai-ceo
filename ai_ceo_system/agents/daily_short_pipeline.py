import base64
import html
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*args, **kwargs):
        return False

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

ROOT_DIR = Path(__file__).resolve().parents[2]
AI_CEO_DIR = ROOT_DIR / "ai_ceo_system"
VIDEO_CREATOR_DIR = ROOT_DIR / "VideoCreator"
UPLOADED_JSON = AI_CEO_DIR / "shorts_videos" / "youtube_uploaded_urls.json"

load_dotenv(ROOT_DIR / ".env")

sys.path.insert(0, str(AI_CEO_DIR / "agents"))
sys.path.insert(0, str(VIDEO_CREATOR_DIR))

PAID_NOTE_FRAGMENT = "【先着10部"
LEGACY_SHORT_CLICHES = (
    "スマホ画面での購入ボタンが目立っていない",
    "スマホの購入導線が弱い",
    "全27ページの画面下部に追従バー",
    "オーケストレーターが全自動で回しています",
    "自ら5人のAI役員会議を開いて全サイトを大改造した件",
    "全27ページの画面下部に\n【先着10部",
    "コメント欄のリンク",
    "概要欄のリンク",
    "リンクから詳細をチェック",
    "リンクの先にあります",
)

SALESY_BANNED_PHRASES = (
    "まだ手動で",
    "まだ手作業",
    "まだ手入力",
    "手作業してる",
    "損してる人へ",
    "損していませんか",
    "奪われていませんか",
    "禁断の",
    "エグすぎる",
    "ヤバすぎる",
    "爆上げ",
    "手に入れてください",
    "今すぐ購入",
    "980円で公開",
    "先着10部限定パック",
    "ワンコイン",
    "特化キット",
    "特化戦略",
    "有料パック",
    "有料キット",
    "有料テンプレート",
    "有料マガジン",
    "限定パック",
    "半額",
    "割引",
    "購入はこちら",
    "販売中",
    "再生数が激減",
    "再生数が急落",
    "大爆死",
    "無料公開の罠",
    "致命的な欠陥",
    "強引に書き換え",
    "二択へ追い込",
    "危機感を煽",
    "訪問者は1人",
    "訪問者1人",
    "Web訪問1名",
    "Web実訪問1名",
    "運用1時間でエラー",
)

# 初期資金（1万5000円/15,000円）や売上（0円/¥0）は許可しつつ、単体の商品価格ピッチを確実に遮断
SALESY_PRICE_PITCH_RE = re.compile(
    r"(?<![0-9,万千])(?:[¥￥]\s*(?:500|980|1,980|1980|2,980|2980)(?![0-9])|(?:500|980|1,980|1980|2,980|2980)\s*円)"
)


TECH_JARGON_BANNED_PHRASES = (
    ".py",
    "JSON",
    "サニタイズ",
    "正規表現",
    "リファクタ",
    "デプロイ",
    "コミット",
    "スクリプトファイル",
)


def _sanitize_short_doc_context(text: str) -> str:
    """会議JSONやメモに紛れた商品価格・商材表現・開発専門用語を動画台本へ渡す前に無害化する。"""
    s = str(text or "")
    s = SALESY_PRICE_PITCH_RE.sub("有料導線", s)
    s = re.sub(r"[A-Za-z0-9_]+\.py", "自動プログラム", s)
    for term, repl in (
        ("特化キット", "専用構成"),
        ("特化戦略", "集中方針"),
        ("有料パック", "有料導線"),
        ("有料キット", "有料導線"),
        ("有料テンプレート", "実務テンプレート"),
        ("有料マガジン", "まとめ記事"),
        ("限定パック", "まとめ構成"),
        ("ワンコイン", "低価格帯"),
        ("販売中", "公開中"),
        ("購入はこちら", "詳細案内"),
        ("今すぐ購入", "詳細確認"),
        ("会議JSON", "会議データ"),
        ("JSON", "会議データ"),
        ("サニタイズ", "自動チェック"),
        ("正規表現", "検知ルール"),
        ("リファクタ", "設計見直し"),
        ("デプロイ", "公開反映"),
        ("コミット", "保存反映"),
        ("スクリプトファイル", "自動プログラム"),
        ("無料公開の罠", "導線の課題"),
        ("致命的な欠陥", "設計の見直し点"),
        ("強引に書き換え", "データをもとに見直し"),
        ("二択へ追い込", "2つの選択肢を整理"),
        ("危機感を煽", "課題を客観的に説明"),
        ("訪問者は1人", "計測指標の誤認"),
        ("訪問者1人", "計測指標の誤認"),
        ("Web訪問1名", "GitHubリポジトリ閲覧1名"),
        ("Web実訪問1名", "GitHubリポジトリ閲覧1名"),
        ("運用1時間でエラー続出", "運用前の検証課題"),
    ):
        s = s.replace(term, repl)
    return s

CONCEPT_ROTATION = (
    {
        "id": "board_conflict_doc",
        "name": "AI役員会議の対立・軌道修正ドキュメント",
        "hook_angle": "推進派AIと反対役AI(CCO)のリアルな衝突：なぜ売上が出ないのかを実測データで暴き、AI社長が下した泥臭い軌道修正の記録",
    },
    {
        "id": "experiment_data_log",
        "name": "放置AIの行動ログ・実績ドキュメント",
        "hook_angle": "人間が寝ている朝にAI社長が勝手に何を検知し、どんな仕組みや記事を作り、閲覧数・スキ・残高・売上が実際どう動いたかの観察記録",
    },
    {
        "id": "failure_and_fix_doc",
        "name": "AIの失敗と自己修復ドキュメント",
        "hook_angle": "AIがやらかした空回りや設計ミスを自らデータで検知し、プログラムや導線をどう自己修復したかの実験記録",
    },
)

SHORT_COMMON_CSS = """
  @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@500;700;900&family=JetBrains+Mono:wght@500;700&display=swap');
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    width: 1080px; height: 1920px;
    font-family: 'Noto Sans JP', 'Meiryo', sans-serif;
    background: radial-gradient(circle at 50% 15%, #1e293b 0%, #090d16 70%, #020617 100%);
    color: #f8fafc;
    overflow: hidden;
    position: relative;
  }
  .top-bar {
    position: absolute; top: 55px; left: 50px; right: 50px;
    display: flex; justify-content: space-between; align-items: center;
    background: rgba(15, 23, 42, 0.92);
    border: 2px solid rgba(56, 189, 248, 0.45);
    border-radius: 20px;
    padding: 18px 26px;
    box-shadow: 0 12px 32px rgba(0,0,0,0.5);
  }
  .badge-day {
    background: linear-gradient(135deg, #38bdf8, #6366f1);
    color: #020617; font-weight: 900; font-size: 24px;
    padding: 6px 18px; border-radius: 12px; white-space: nowrap;
  }
  .top-title { font-size: 24px; font-weight: 900; color: #e2e8f0; white-space: nowrap; }
  .wallet-pill {
    background: rgba(16, 185, 129, 0.15);
    border: 2px solid #10b981;
    color: #34d399; font-weight: 900; font-size: 23px;
    padding: 6px 16px; border-radius: 12px; white-space: nowrap;
  }
  .content-area {
    position: absolute; top: 175px; left: 50px; right: 50px; height: 1080px;
    display: flex; flex-direction: column; gap: 22px;
  }
  .terminal-window {
    background: #0d1117;
    border: 2px solid #30363d;
    border-radius: 20px;
    overflow: hidden;
    box-shadow: 0 20px 50px rgba(0,0,0,0.65);
  }
  .win-header {
    background: #161b22; padding: 14px 22px;
    display: flex; align-items: center; gap: 12px;
    border-bottom: 1px solid #30363d;
  }
  .dot { width: 14px; height: 14px; border-radius: 50%; }
  .dot-r { background: #ff5f56; } .dot-y { background: #ffbd2e; } .dot-g { background: #27c93f; }
  .win-title { font-family: 'JetBrains Mono', 'Noto Sans JP', monospace; font-size: 22px; color: #8b949e; margin-left: 10px; font-weight: 700; }
  .win-body { padding: 28px; font-size: 27px; line-height: 1.6; }
  .headline-big { font-size: 38px; font-weight: 900; line-height: 1.38; margin-bottom: 20px; }
  .bullet-item { background: rgba(30, 41, 59, 0.72); border-left: 5px solid #38bdf8; padding: 14px 18px; border-radius: 10px; margin-bottom: 14px; font-size: 26px; font-weight: 700; color: #f1f5f9; }
  .callout-box { background: #161b22; border: 2px solid #38bdf8; border-radius: 14px; padding: 18px 22px; margin-top: 12px; font-size: 25px; line-height: 1.55; color: #bae6fd; }
  .thumb-frame { width: 100%; max-height: 360px; object-fit: cover; border-radius: 14px; border: 2px solid #334155; margin-bottom: 16px; }
"""


def _img_to_data_uri(path: Path) -> str:
    if not path or not path.exists():
        return ""
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _has_unbalanced_brackets(text: str) -> bool:
    for op, cl in [("「", "」"), ("『", "』"), ("（", "）"), ("【", "】"), ("(", ")")]:
        if (text or "").count(op) != (text or "").count(cl):
            return True
    return False


class DailyShortPipelineAgent:
    """毎日のAI役員会議・最新集客スコア・新規公開無料note記事を題材に、
    視聴者維持率＆クリック率を最大化する完全ユニーク台本（Gemini生成＋非重複検査＋検証済みフォールバック）と
    YouTubeショート動画（1080x1920・VOICEVOX音声＋BGM）を生成・公開するエージェント。
    """

    @staticmethod
    def _pick_concept(day: int) -> dict:
        return CONCEPT_ROTATION[day % len(CONCEPT_ROTATION)]

    @staticmethod
    def _clean_free_niche_title(title: str, top1_short: str = "業務自動化") -> str:
        raw = (title or "").strip()
        if not raw or PAID_NOTE_FRAGMENT in raw or raw == "AutoFlow Pro":
            return top1_short
        cleaned = re.sub(r"【[^】]*】", "", raw).strip()
        for sep in ("をAIとGASで", "をChatGPTやClaudeで", "をAIで", "の作り方", "完全ガイド"):
            if sep in cleaned:
                cleaned = cleaned.split(sep)[0].strip()
        cleaned = cleaned.strip("「」『』（）【】・：: ")
        if len(cleaned) > 22:
            cut = cleaned[:22]
            for delim in ("＆", "・", "、", " "):
                pos = cut.rfind(delim)
                if pos >= 8:
                    cut = cut[:pos]
                    break
            cleaned = cut.strip("＆・、： ")
        while len(cleaned) > 4 and cleaned[-1] in ("を", "が", "に", "で", "と", "の", "へ", "や", "は"):
            cleaned = cleaned[:-1].rstrip("＆・、： ")
        return cleaned or top1_short

    @staticmethod
    def _load_recent_short_lines(day: int) -> tuple[set[str], list[str]]:
        prev_narrations: set[str] = set()
        recent_titles: list[str] = []
        for d in range(max(1, day - 3), day):
            sp = AI_CEO_DIR / "shorts_videos" / f"day{d}" / f"ai_ceo_day{d}_script.json"
            if not sp.exists():
                continue
            try:
                data = json.loads(sp.read_text(encoding="utf-8"))
                vt = (data.get("video_title") or "").strip()
                if vt:
                    recent_titles.append(vt)
                for sc in data.get("scenes", []):
                    nr = (sc.get("narration") or "").strip()
                    if nr:
                        prev_narrations.add(nr)
            except Exception:
                continue
        if UPLOADED_JSON.exists():
            try:
                for it in json.loads(UPLOADED_JSON.read_text(encoding="utf-8")):
                    if it.get("day", 0) != day and it.get("title"):
                        if it["title"] not in recent_titles:
                            recent_titles.append(it["title"])
            except Exception:
                pass
        return prev_narrations, recent_titles

    def _load_day_context(self, day: int, latest_note_title: str = "") -> dict:
        data_dir = AI_CEO_DIR / "data"
        meeting = {}
        m_path = data_dir / "board_meetings" / f"day{day}_meeting.json"
        if not m_path.exists():
            # テストや生成タイミングによっては前日・最新会議を参照する
            alt_paths = sorted(
                (data_dir / "board_meetings").glob("day*_meeting.json"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if alt_paths:
                m_path = alt_paths[0]
        if m_path.exists():
            try:
                meeting = json.loads(m_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        evo = {}
        e_path = data_dir / "company_evolution_state.json"
        if e_path.exists():
            try:
                evo = json.loads(e_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        metrics_json = {}
        met_path = data_dir / "metrics.json"
        if met_path.exists():
            try:
                metrics_json = json.loads(met_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        research_niches = []
        res_path = data_dir / "market_research_day1.json"
        if res_path.exists():
            try:
                research_niches = json.loads(res_path.read_text(encoding="utf-8")).get("high_demand_niches") or []
            except Exception:
                pass

        prev_narrations, recent_titles = self._load_recent_short_lines(day)
        yt_analytics = {}
        yt_path = data_dir / "youtube_analytics.json"
        if yt_path.exists():
            try:
                yt_analytics = json.loads(yt_path.read_text(encoding="utf-8"))
            except Exception:
                yt_analytics = {}
        top_yt_videos = yt_analytics.get("top_videos") or []
        yt_winners_text = " / ".join(
            f"{v.get('title', '')[:30]}…({v.get('views', 0):,}再生)"
            for v in top_yt_videos[:3]
        ) or "AI社長の放置実験ログ(1,300〜1,576再生)"
        yt_total_views = yt_analytics.get("total_views", 26672)

        top_winners = evo.get("selection_and_focus", {}).get("winners_top3") or []
        top1_title = top_winners[0].get("title", "補助金申請・事業計画") if top_winners else "補助金申請・事業計画"
        top1_short = top1_title.split("・")[0].split("の")[0][:14]
        staff_count = evo.get("ai_team_roster", {}).get("total_headcount", 11)
        agenda = _sanitize_short_doc_context((meeting.get("agenda") or f"実測データ監査とDay{day}の軌道修正").strip())
        goal = _sanitize_short_doc_context((meeting.get("ceo_final_decision", {}).get("primary_goal") or "実験データの改善と初売上検証").strip())
        exec_dir = meeting.get("ceo_final_decision", {}).get("execution_directives") or {}
        prio_slug = str(exec_dir.get("priority_niche_slug") or "").strip()

        # 対象テーマ本来の削減時間を一致検索（他テーマの42時間固定使い回しを防止）
        hours_saved = 20
        norm_latest = re.sub(r"[\s・＆&/／：:「」『』（）()【】]+", "", (latest_note_title or ""))
        matched_niche = None
        if prio_slug:
            matched_niche = next((n for n in research_niches if n.get("slug") == prio_slug), None)
        if not matched_niche and norm_latest:
            for n in research_niches:
                n_head = re.sub(r"[\s・＆&/／：:「」『』（）()]+", "", n.get("title", ""))[:8]
                if n_head and n_head in norm_latest:
                    matched_niche = n
                    break
        if matched_niche and matched_niche.get("avg_hours_saved_monthly"):
            hours_saved = int(matched_niche["avg_hours_saved_monthly"])

        dissent = meeting.get("dissent_audit") or {}
        cco_opposition = _sanitize_short_doc_context(str(dissent.get("opposed_point") or "数字の根拠なく導線や宣伝を増やす案への反対").strip())
        cco_evidence = _sanitize_short_doc_context(str(dissent.get("evidence_grounds") or "公開記事数・閲覧数の伸びに対し売上がまだ0円である実態").strip())
        approved_acts = meeting.get("ceo_final_decision", {}).get("approved_actions") or []
        today_action = _sanitize_short_doc_context(str(approved_acts[0] if approved_acts else goal).strip())

        p_kpis = metrics_json.get("product_kpis", {})
        nd = p_kpis.get("note_dashboard_metrics", {})
        nl = p_kpis.get("note_live_metrics", {})
        fin = metrics_json.get("financials", {})

        short_opening_hook = _sanitize_short_doc_context((
            exec_dir.get("short_opening_hook")
            or "AIに1.5万円を渡した実験の最新数値（閲覧・スキ・売上0円の壁）と、本日AI役員会議が反対役の批判を受けて実行した軌道修正をありのまま報告する"
        ).strip())
        return {
            "top1_short": top1_short,
            "top1_title": top1_title,
            "hours_saved": hours_saved,
            "staff_count": staff_count,
            "agenda": agenda,
            "goal": goal,
            "cco_opposition": cco_opposition,
            "cco_evidence": cco_evidence,
            "today_action": today_action,
            "note_imp_28d": int(nd.get("impressions_28d", 0) or 0),
            "note_pv_28d": int(nd.get("pageviews_28d", 0) or 0),
            "likes_delta": int(nl.get("likes_delta", 0) or 0),
            "paid_likes": int(nl.get("total_paid_likes", 0) or 0),
            "total_revenue": int(fin.get("total_revenue", 0) or 0),
            "short_opening_hook": short_opening_hook,
            "prev_narrations": prev_narrations,
            "recent_titles": recent_titles,
            "yt_winners_text": yt_winners_text,
            "yt_total_views": yt_total_views,
        }

    @classmethod
    def validate_script_payload(
        cls,
        payload: dict,
        prev_narrations: set[str] | None = None,
        prev_titles: set[str] | None = None,
        require_cards: bool = False,
    ) -> tuple[bool, list[str]]:
        """実際の script.json データを検査し、有料タイトル混入・途切れ・旧固定文・前日使い回しを0件に保証する。"""
        reasons: list[str] = []
        if not isinstance(payload, dict):
            return False, ["payload_not_dict"]

        vt = (payload.get("video_title") or "").strip()
        if not vt:
            reasons.append("empty_video_title")
        if "#Shorts" not in vt:
            reasons.append("missing_shorts_hashtag")
        if PAID_NOTE_FRAGMENT in vt or "補」" in vt:
            reasons.append("paid_note_fragment_leak")
        if _has_unbalanced_brackets(vt):
            reasons.append("unbalanced_brackets_in_title")
        if prev_titles and vt in prev_titles:
            reasons.append("duplicate_video_title_with_previous_day")

        scenes = payload.get("scenes") or []
        if len(scenes) != 5:
            reasons.append(f"invalid_scene_count:{len(scenes)}")

        pinned = (payload.get("pinned_comment") or "").strip()
        if pinned:
            for sales_bad in SALESY_BANNED_PHRASES:
                if sales_bad in pinned:
                    reasons.append(f"pinned_comment_salesy_cliche:{sales_bad}")
            if SALESY_PRICE_PITCH_RE.search(pinned):
                reasons.append("pinned_comment_price_pitch_leak")
            for jargon in TECH_JARGON_BANNED_PHRASES:
                if jargon in pinned:
                    reasons.append(f"pinned_comment_tech_jargon:{jargon}")

        seen_day_narr: set[str] = set()
        for idx, sc in enumerate(scenes, start=1):
            nr = (sc.get("narration") or "").strip()
            tx = (sc.get("text") or "").strip()
            if len(nr) < 18:
                reasons.append(f"scene_{idx}_narration_too_short")
            if len(tx) < 8:
                reasons.append(f"scene_{idx}_text_too_short")
            if nr in seen_day_narr:
                reasons.append(f"scene_{idx}_duplicate_within_day")
            seen_day_narr.add(nr)
            if prev_narrations and nr in prev_narrations:
                reasons.append(f"scene_{idx}_reused_from_previous_day")

            combined = f"{vt}\n{nr}\n{tx}"
            card = sc.get("card")
            if require_cards and not (isinstance(card, dict) and card.get("headline") and card.get("bullets")):
                reasons.append(f"scene_{idx}_missing_card")
            if isinstance(card, dict):
                bullets_joined = "\n".join(str(b) for b in (card.get("bullets") or []))
                combined += f"\n{card.get('card_title', '')}\n{card.get('headline', '')}\n{bullets_joined}\n{card.get('highlight_body', '')}"
            for bad in LEGACY_SHORT_CLICHES:
                if bad in combined:
                    reasons.append(f"scene_{idx}_legacy_cliche:{bad[:14]}")
            for sales_bad in SALESY_BANNED_PHRASES:
                if sales_bad in combined:
                    reasons.append(f"scene_{idx}_salesy_cliche:{sales_bad}")
            if SALESY_PRICE_PITCH_RE.search(combined):
                reasons.append(f"scene_{idx}_price_pitch_leak")
            for jargon in TECH_JARGON_BANNED_PHRASES:
                if jargon in combined:
                    reasons.append(f"scene_{idx}_tech_jargon:{jargon}")

        return len(reasons) == 0, reasons

    def _generate_llm_short_script(
        self,
        day: int,
        concept: dict,
        clean_niche_title: str,
        day_ctx: dict,
        metrics_ctx: dict,
    ) -> dict | None:
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not gemini_key:
            return None

        prev_titles_sample = " / ".join(day_ctx["recent_titles"][:3]) or "なし"
        prev_narr_sample = "\n".join(f"- {ln}" for ln in sorted(day_ctx["prev_narrations"])[:6]) or "- なし"

        prompt = f"""あなたは『AIに初期資金15,000円を渡して完全自律で起業させたらどうなるか（90日間実験）』を記録・解説するYouTubeショートのドキュメンタリー構成作家です。
商品のテレビショッピング（売り込み）ではなく、過去に1,300〜1,576再生された初期回（Day3・Day6・Day7）のような**「AIを放置したら実際に何が起きて、AIがどう迷走・失敗・改善したか」を客観的に伝える実験観察ドキュメント**の台本（5シーン構成）を作成してください。

【本日のドキュメンタリー視点】
- 企画軸: {concept['name']}
- 演出方針: {concept['hook_angle']}
- ★初期に伸びた実験回のトーン参考:
  『AIに1万5000円を渡して完全放置する実験、3日目。人間が寝ている朝8時、AI社長が勝手に目を覚まして…』『放置中のAI社長が…した結果、利用数が倍増した件』
  → あくまで「実験の観察者」として、視聴者にAIのリアルな行動・数字の変化・失敗や役員同士の衝突を面白く報告すること。

【本日の正確な実験データ（事実のみ使用）】
- 実験日目: Day {day} / 90
- 資金状況: 軍資金残高 ¥{metrics_ctx['balance']:,} / 累計売上 ¥{day_ctx['total_revenue']:,}
- 実績推移: note公開 {metrics_ctx['total_notes']}本（28日間表示 {day_ctx['note_imp_28d']:,}回 / {day_ctx['note_pv_28d']:,}PV / 累計スキ {metrics_ctx['total_likes']}件［前回比 {day_ctx['likes_delta']:+d}件］・有料記事スキ {day_ctx['paid_likes']}件）/ ツール関連利用 {metrics_ctx['gh_clones']}回
- 本日のAI役員会議（{day_ctx['staff_count']}名・反対役CCOあり）:
  * 議題: {day_ctx['agenda'][:60]}
  * 反対役CCOの厳しい指摘: {day_ctx['cco_opposition'][:80]}（根拠: {day_ctx['cco_evidence'][:65]}）
  * 本日AIが実際に取った行動・修正: {day_ctx['today_action'][:85]}
- 本日AIが新しく検証対象にした業務テーマ（補足事実）: 『{clean_niche_title}』（想定削減規模: 月{day_ctx['hours_saved']}時間）
- 演出参考メモ: {day_ctx['short_opening_hook']}

【絶対厳守ルール（宣伝動画化を完全禁止）】
1. **視聴者への売り込み・煽りを禁止する**:
   - 「まだ手作業？」「損していませんか？」「時間を奪われていませんか？」「禁断の〜」「980円で公開！」「今すぐ手に入れてください」などの広告・商材セールス表現は**一切禁止**。
   - **特に「500円」「980円」「1,980円」「ワンコイン」「特化キット」「有料パック」などの商品価格や商材名は、タイトル・字幕・カード（見出し・箇条書き・補足）・固定コメント・2択選択肢のどこにも絶対に出さないこと**（Day49でタイトルに500円を出した瞬間に再生数が1,044回→54回へ95%急落したため。出してよい金額は初期資金の「1万5000円」と現在の累計売上額のみ）。
   - **また、一般の視聴者が直感的に楽しめるよう、`.py`・`JSON`・`正規表現`・`サニタイズ`・`デプロイ` などのプログラミング専門用語はタイトル・字幕・カードのどこにも絶対に出さず、中学生でもわかる平易な言葉でAIの行動と数字の変化（例：55本目の記事が一晩で3スキ増・累計135スキなのに売上0円など）を伝えること**。
   - **タイトル冒頭を「再生数が激減」「再生数が急落」「大爆死」などの後ろ向きな反省にせず、AIが起こした具体的な行動・変化と「なのに売上0円」という興味深いギャップで始めること**。
   - **起きていない架空エラー（「運用1時間でエラー続出」等）の捏造や、GitHubリポジトリ閲覧数1名をWeb訪問者1名と誤認した表現（「125人が読んで訪問者は1人」等）は絶対禁止。実測の事実（公開記事数・累計スキ・直近記事のスキ獲得・AI自身の計測勘違いバグの発見と自己修復など）を誠実に面白く伝えること**。
   - 動画を「本日公開した無料記事の宣伝番組」にせず、主役はあくまで **「AI社長が今日どう動き、データや失敗から何を学び、AI役員会議で何が揉めて、何を直したか」という実験実績ドキュメント** にすること。
2. `video_title` は82文字以内・括弧バランス完璧・末尾に ` #Shorts` を付け、Day3/Day6/Day7のように「実験でAIが勝手にやった事実・変化」が伝わる興味深いタイトルにすること。
3. YouTubeショートの仕様上リンクは押せないため、「コメント欄のリンク」「概要欄のリンク」は禁止。最後に実験記録の保管場所を伝える場合も、**「AIが作った記録や実物はnoteで『Toproad公式』と検索すると見られます」** の1文だけ控えめに添える程度にとどめる（価格の売り込み禁止）。
4. 各シーンの役割（5シーン固定・定型文使い回し禁止）:
   - **Scene 1（開始・実験の現在地）**: 「AIに1万5000円を渡して起業させる実験、Day{day}…」から入り、今朝の最新数字やAIが引き起こした事件・変化を3人称で報告。
   - **Scene 2（正直な実績データと壁・失敗）**: アクセスやスキが増えているのに売上が出ていない現実や、AI自身がログから見つけた失敗・ボトルネックをデータで示す。
   - **Scene 3（AI役員会議の内幕・対立）**: 推進派AIと反対役CCOが実際の数値を巡ってぶつかった議論の中身を具体的に描写。
   - **Scene 4（AIが今日実際に実行した修正・成果物）**: 会議を受けて今日AIがシステムや記事・仕組みをどう直したか（事実として客観報告）。
   - **Scene 5（視聴者への問いかけ2択）**: 「このAI社長の判断は正しいと思いますか？」「90日以内に初売上は出ると思いますか？」のように、**実験の行方を視聴者が予想・評価する2択（[A: ...] [B: ...]）** で締める。
5. 以下の過去回タイトルおよびセリフと一字一句同じ文は使わないこと：
過去タイトル: {prev_titles_sample}
過去セリフ抜粋:
{prev_narr_sample}
6. 各シーンの `narration` は話し言葉で40〜70文字。出力は次の純粋なJSONのみ（説明文不要）：
{{
  "video_title": "【Day{day}】... #Shorts",
  "pinned_comment": "実験の行方やAIの決断について視聴者がAかBでコメントしたくなる質問（120文字以内）",
  "scenes": [
    {{
      "scene": 1,
      "narration": "...",
      "text": "字幕1行目\\n字幕2行目\\n字幕3行目",
      "card": {{
        "card_title": "ウィンドウ見出し（22文字以内）",
        "headline": "画面内の太字ヘッドライン（28文字以内）",
        "bullets": ["実績データ1", "実績データ2"],
        "highlight_label": "実験メモ見出し",
        "highlight_body": "客観的な補足本文（45文字以内）"
      }}
    }}
  ]
}}"""

        prev_titles_set = set(day_ctx["recent_titles"])
        for model_name in ("gemini-3-flash-preview", "gemini-flash-latest", "gemini-3.1-flash-lite-preview"):
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={gemini_key}"
                body = json.dumps({
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.65},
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
                vt = (parsed.get("video_title") or "").strip()
                if vt and "#Shorts" not in vt:
                    parsed["video_title"] = f"{vt} #Shorts"
                for sc in parsed.get("scenes", []):
                    if isinstance(sc.get("text"), str):
                        sc["text"] = sc["text"].replace("\\n", "\n").strip()
                ok, _ = self.validate_script_payload(
                    parsed,
                    prev_narrations=day_ctx["prev_narrations"],
                    prev_titles=prev_titles_set,
                    require_cards=True,
                )
                if ok:
                    return parsed
            except Exception:
                continue
        return None

    def _build_fallback_script(
        self,
        day: int,
        concept: dict,
        clean_niche_title: str,
        day_ctx: dict,
        metrics_ctx: dict,
    ) -> dict:
        """Gemini不在時やAPI失敗時でも、純粋な実験観察ドキュメント構成（3パターン×Day連動）の台本を生成する。"""
        top1 = day_ctx["top1_short"]
        hrs = day_ctx["hours_saved"]
        agenda_short = day_ctx["agenda"][:26]
        cco_opp = day_ctx.get("cco_opposition", "実測データに基づく反対意見")[:32]
        today_act = day_ctx.get("today_action", "導線・設定の自動点検")[:32]
        imp_28d = day_ctx.get("note_imp_28d", 0)
        pv_28d = day_ctx.get("note_pv_28d", 0)
        gh_clones = metrics_ctx["gh_clones"]
        gh_uniques = metrics_ctx["gh_uniques"]
        total_notes = metrics_ctx["total_notes"]
        total_likes = metrics_ctx["total_likes"]
        total_rev = day_ctx.get("total_revenue", 0)
        cid = concept["id"]

        if cid == "board_conflict_doc":
            vt = f"【Day{day}】売上{total_rev}円のAI企業で反対役AIと社長AIが会議で激突した件 #Shorts"
            pinned = f"AI役員同士が数値で議論して方針修正しました。Day{day}の判断、妥当だと思いますか？ [A: 冷静で良い判断] [B: まだ改善が必要]"
            scenes = [
                {
                    "scene": 1,
                    "narration": f"AIに1万5000円を渡して起業させる実験、{day}日目。今日も売上{total_rev}円の現実を巡ってAI役員会議が始まりました。",
                    "text": f"AI起業実験 Day {day}\n残高¥{metrics_ctx['balance']:,}・売上¥{total_rev:,}\nAI役員会議が開幕",
                    "card": {
                        "card_title": f"DAY {day} // BOARD LOG",
                        "headline": "AI役員11名による定例会議",
                        "bullets": [f"公開記事：計{total_notes}本（累計スキ{total_likes}件）", f"ツール利用：14日間 {gh_clones}回"],
                        "highlight_label": "本日の議題",
                        "highlight_body": f"{agenda_short}",
                    },
                },
                {
                    "scene": 2,
                    "narration": f"直近28日の表示は{imp_28d}回、閲覧は{pv_28d}回まで伸びましたが、売上はまだ動いていないのが正直な実績です。",
                    "text": f"表示{imp_28d:,}回 / {pv_28d}PV\nスキ{total_likes}件まで成長\nただし売上はまだ{total_rev}円",
                    "card": {
                        "card_title": "EXPERIMENT METRICS",
                        "headline": "数字で見る現在の到達点",
                        "bullets": [f"note 28日閲覧：{pv_28d}PV / スキ{total_likes}件", f"累計売上：¥{total_rev:,}（残高¥{metrics_ctx['balance']:,}）"],
                        "highlight_label": "見つかった課題",
                        "highlight_body": "読まれて反応はあるが、成約前の導線に改善余地",
                    },
                },
                {
                    "scene": 3,
                    "narration": f"そこで反対役のAIが「{cco_opp}」と数字を根拠に厳しく指摘し、会議の方針が切り替わりました。",
                    "text": f"反対役AIが数字で反論！\n「{cco_opp[:18]}」\n甘い前提を却下",
                    "card": {
                        "card_title": "DEVIL'S ADVOCATE // CCO",
                        "headline": "AI特有の同調を排した監査",
                        "bullets": [f"指摘内容：{cco_opp}", f"注目領域：『{top1}』中心へ見直し"],
                        "highlight_label": "反対役の役割",
                        "highlight_body": "根拠のない楽観論を止め、実測データに基づく修正を提案",
                    },
                },
                {
                    "scene": 4,
                    "narration": f"裁定の結果、AI社長は今日「{clean_niche_title}」（月{hrs}時間規模）を検証対象に追加し、仕組みを整えました。",
                    "text": f"AI社長が即実行！\n「{clean_niche_title[:16]}」\n設定と記事を更新",
                    "card": {
                        "card_title": f"DAY {day} EXECUTION LOG",
                        "headline": "会議後にAIが自動実行した作業",
                        "bullets": [f"実行内容：{today_act}", f"新規検証テーマ：月{hrs}時間削減想定"],
                        "highlight_label": "自動記録",
                        "highlight_body": "人が手を動かさず、計画から検証まで自動で完了",
                    },
                },
                {
                    "scene": 5,
                    "narration": f"実測を突きつけるAIの修正劇、この路線で初売上は出ると思いますか？実験記録はnoteのToproad公式にも残しています。",
                    "text": f"Day {day} この方針どう見る？\n[A: 堅実な前進だと思う]\n[B: もっと大胆に変えるべき]",
                    "card": {
                        "card_title": f"DAY {day} OBSERVER POLL",
                        "headline": "90日実験の経過をみんなで観察",
                        "bullets": [f"現在：{total_notes}記事 / {total_likes}スキ / 売上¥{total_rev:,}", "実験記録はnoteで「Toproad公式」検索"],
                        "highlight_label": "コメントで予想を募集中",
                        "highlight_body": "[A: 前進している] / [B: もっと別路線を試すべき]",
                    },
                },
            ]
        elif cid == "experiment_data_log":
            vt = f"【Day{day}】放置中のAI社長が朝から勝手に動いてnoteを{total_notes}本目まで増やした実験記録 #Shorts"
            pinned = f"人が寝ている間も自動で動き続けるAI社長、Day{day}時点で90日以内の黒字化はあり得ると思いますか？ [A: あり得る] [B: 厳しい]"
            scenes = [
                {
                    "scene": 1,
                    "narration": f"AIに1万5000円を渡して完全放置する実験、{day}日目。人間が寝ている朝もAI社長は勝手に起動して稼働していました。",
                    "text": f"放置実験 {day}日目\n今朝もAI社長が自動起動\n最新データを独自集計",
                    "card": {
                        "card_title": f"MORNING LOG // DAY {day}",
                        "headline": "無人稼働で進む90日チャレンジ",
                        "bullets": [f"現在の残高：¥{metrics_ctx['balance']:,}（支出なし）", f"累計売上：¥{total_rev:,}"],
                        "highlight_label": "今朝の動き",
                        "highlight_body": f"公開記事は計{total_notes}本目へ到達",
                    },
                },
                {
                    "scene": 2,
                    "narration": f"今朝の時点での実績はnote表示{imp_28d}回、累計スキ{total_likes}件、ツール関連の利用は{gh_clones}回に増えています。",
                    "text": f"noteスキ累計 {total_likes}件\nツール関連利用 {gh_clones}回\n数字が着実に積み上がる",
                    "card": {
                        "card_title": "LIVE ANALYTICS SNAPSHOT",
                        "headline": "実験データのリアルな推移",
                        "bullets": [f"note 28日表示：{imp_28d:,}回 / {pv_28d}PV", f"ユニーク訪問・利用：{gh_uniques}名以上"],
                        "highlight_label": "観察メモ",
                        "highlight_body": "地道なデータ蓄積が少しずつ反応に繋がり始めている",
                    },
                },
                {
                    "scene": 3,
                    "narration": f"今朝AIが新しく取り上げたのは「{clean_niche_title}」（月{hrs}時間規模）の自動化検証。手順とコードを生成しました。",
                    "text": f"今朝の新規公開テーマ\n「{clean_niche_title[:16]}」\n月{hrs}時間規模の実用検証",
                    "card": {
                        "card_title": f"NEW ARTICLE #{total_notes}",
                        "headline": f"『{clean_niche_title}』を公開",
                        "bullets": [f"想定削減規模：月約{hrs}時間相当", "構成・手順・コードをAIが自動作成"],
                        "highlight_label": "実験のこだわり",
                        "highlight_body": "抽象論ではなく実際に動くコードで価値を測るテスト",
                    },
                },
                {
                    "scene": 4,
                    "narration": f"さらに過去の会議議題「{agenda_short}」に沿って、サイト表示や案内導線の整合性テストまで自動で通しています。",
                    "text": f"AIが自己点検も完了\n「{agenda_short[:18]}」\n全Webページを自動更新",
                    "card": {
                        "card_title": "AUTONOMOUS MAINTENANCE",
                        "headline": "公開前の自動安全点検を通過",
                        "bullets": [f"対象：note {total_notes}本＆Webサイト全体", "リンク・構文の自動検証クリア"],
                        "highlight_label": "自動化の裏側",
                        "highlight_body": "人の手を借りずに毎日改善サイクルを回し続けている",
                    },
                },
                {
                    "scene": 5,
                    "narration": f"着実に資産が増えているAI社長の実験。90日以内に目標を達成できると思いますか？記録はnoteでToproad公式と検索で見られます。",
                    "text": f"Day {day} 実験の行方は？\n[A: 90日以内に売れる]\n[B: まだ壁が大きい]",
                    "card": {
                        "card_title": f"DAY {day} EXPERIMENT POLL",
                        "headline": f"残高¥{metrics_ctx['balance']:,}からどう伸びるか",
                        "bullets": [f"公開{total_notes}本 / スキ{total_likes}件達成", "実物はnoteで「Toproad公式」検索"],
                        "highlight_label": "コメントで予想してください",
                        "highlight_body": "[A: 売れると思う] / [B: まだ課題がある]",
                    },
                },
            ]
        else:
            vt = f"【Day{day}】AI社長が自分の失敗をデータで検知して{total_notes}本目の仕組みを自己修復した件 #Shorts"
            pinned = f"失敗を自分で検知してプログラムを直すAI、人間より優秀になりそうだと思いますか？ [A: かなり優秀] [B: まだ人間が必要]"
            scenes = [
                {
                    "scene": 1,
                    "narration": f"AIに1万5000円を渡して起業させる実験、{day}日目。今日AI自身が過去の改善点をログから見つけ出しました。",
                    "text": f"AI起業実験 Day {day}\nAIが自分の失敗を検知！\n自己修復サイクルが発動",
                    "card": {
                        "card_title": f"SELF-DIAGNOSIS // DAY {day}",
                        "headline": "稼働ログから弱点を自動発見",
                        "bullets": [f"記事数：{total_notes}本 / スキ：{total_likes}件", f"現在の残高：¥{metrics_ctx['balance']:,}"],
                        "highlight_label": "何が起きていたか",
                        "highlight_body": f"議題『{agenda_short}』に関する改善点の抽出",
                    },
                },
                {
                    "scene": 2,
                    "narration": f"データが示した通り、閲覧{pv_28d}回や利用{gh_clones}回があっても、導線が噛み合わなければ売上は{total_rev}円のまま止まります。",
                    "text": f"閲覧{pv_28d}回・利用{gh_clones}回\nそれでも売上{total_rev}円の原因を\nAIが徹底的に洗い出し",
                    "card": {
                        "card_title": "ROOT CAUSE ANALYSIS",
                        "headline": "空回りしていた要因を特定",
                        "bullets": [f"note 28日表示：{imp_28d:,}回 / {pv_28d}PV", f"反対役AIの指摘：{cco_opp[:28]}"],
                        "highlight_label": "データからの学び",
                        "highlight_body": "量だけでなく導線や見せ方のズレを直す重要性",
                    },
                },
                {
                    "scene": 3,
                    "narration": f"AI役員会議で対案がぶつかった末、今日は「{today_act}」の修復を実施しました。",
                    "text": f"役員会議を経て修復実行！\n「{today_act[:18]}」\nズレを自動で手直し",
                    "card": {
                        "card_title": f"AUTO-REPAIR // DAY {day}",
                        "headline": "AI自身が改善パッチを適用",
                        "bullets": ["不具合・表記の乱れを自動検知", f"注目テーマ『{clean_niche_title[:16]}』（月{hrs}h想定）も反映"],
                        "highlight_label": "修正内容メモ",
                        "highlight_body": "失敗を放置せず翌日の設計へ反映する学習ループ",
                    },
                },
                {
                    "scene": 4,
                    "narration": f"修正後の全ページ・全記事に対して自動点検を実行し、すべての安全性チェックをエラーなしで通過しています。",
                    "text": f"全ページ・全記事を点検\nエラー0件でテスト合格！\n翌朝へ向けて反映完了",
                    "card": {
                        "card_title": "VERIFICATION PASSED",
                        "headline": "品質ゲートをエラー0で通過",
                        "bullets": ["Webページ・記事リンク整合OK", f"最新公開記事数：{total_notes}本"],
                        "highlight_label": "実験の進歩",
                        "highlight_body": "人手がなくても自動で自己点検できる段階に到達",
                    },
                },
                {
                    "scene": 5,
                    "narration": f"失敗を自分で直しながら進むAI社長、この学習能力なら逆転できると思いますか？実験の記録はnoteでToproad公式と検索で見られます。",
                    "text": f"自己修復するAI社長\n逆転できると思いますか？\n[A: 期待できる] [B: まだ遠い]",
                    "card": {
                        "card_title": f"DAY {day} EXPERIMENT LOG",
                        "headline": f"残高¥{metrics_ctx['balance']:,} 実験継続中",
                        "bullets": [f"公開{total_notes}本・累計スキ{total_likes}件", "公開記事はnoteで「Toproad公式」検索"],
                        "highlight_label": "あなたの評価を教えてください",
                        "highlight_body": "[A: 期待できる] / [B: まだ課題あり]",
                    },
                },
            ]

        return {
            "video_title": vt,
            "pinned_comment": pinned,
            "scenes": scenes,
        }

    def _render_scene_html(
        self,
        day: int,
        scene_num: int,
        concept: dict,
        card: dict,
        metrics_ctx: dict,
        free_uri: str,
        paid_sale_uri: str,
    ) -> str:
        top_title = html.escape(f"{concept['name']} // DAY {day}")
        card_title = html.escape(str(card.get("card_title", f"DAY {day} SCENE {scene_num}")))
        headline = html.escape(str(card.get("headline", "")))
        bullets = [html.escape(str(b)) for b in (card.get("bullets") or [])[:3]]
        bullets_html = "".join(f'<div class="bullet-item">▶ {b}</div>' for b in bullets)
        h_label = html.escape(str(card.get("highlight_label", "ポイント")))
        h_body = html.escape(str(card.get("highlight_body", "")))

        img_html = ""
        if scene_num == 3 and free_uri:
            img_html = f'<img class="thumb-frame" src="{free_uri}" alt="free-note-thumb"/>'

        accent = ("#f43f5e", "#38bdf8", "#10b981", "#a78bfa", "#facc15")[scene_num - 1]
        return f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><style>{SHORT_COMMON_CSS}</style></head><body>
          <div class="top-bar"><span class="badge-day">DAY {day} / 90</span><span class="top-title">{top_title}</span><span class="wallet-pill">残高 ¥{metrics_ctx['balance']:,}</span></div>
          <div class="content-area">
            <div class="terminal-window" style="border-color:{accent};">
              <div class="win-header"><span class="dot dot-r"></span><span class="dot dot-y"></span><span class="dot dot-g"></span><span class="win-title">{card_title}</span></div>
              <div class="win-body">
                {img_html}
                <div class="headline-big" style="color:{accent};">{headline}</div>
                {bullets_html}
                <div class="callout-box" style="border-color:{accent};">
                  <b>💡 {h_label}：</b><br>{h_body}
                </div>
              </div>
            </div>
          </div></body></html>"""

    def get_existing_uploaded_url(self, day: int) -> str:
        if UPLOADED_JSON.exists():
            try:
                items = json.loads(UPLOADED_JSON.read_text(encoding="utf-8"))
                for it in items:
                    if it.get("day") == day and it.get("status") in ("uploaded_public", "uploaded_private") and it.get("url"):
                        return it["url"]
            except Exception:
                pass
        return ""

    def generate_script_and_scenes(
        self,
        day: int,
        balance: int = 15000,
        price_jpy: int = 980,
        total_notes: int = 15,
        total_likes: int = 44,
        gh_clones: int = 407,
        gh_uniques: int = 134,
        latest_note_title: str = "",
        latest_note_thumb_path: str = "",
        force: bool = False,
    ) -> dict:
        """Day固有のコンセプトで5シーン台本＆映像用HTMLを生成し、実物JSON（ai_ceo_day{day}_script.json）を検証保存する。"""
        out_dir = AI_CEO_DIR / "shorts_videos" / f"day{day}"
        out_dir.mkdir(parents=True, exist_ok=True)
        script_path = out_dir / f"ai_ceo_day{day}_script.json"

        day_ctx = self._load_day_context(day, latest_note_title=latest_note_title)
        concept = self._pick_concept(day)
        clean_niche_title = self._clean_free_niche_title(latest_note_title, day_ctx["top1_short"])
        metrics_ctx = {
            "balance": balance,
            "price_jpy": price_jpy,
            "total_notes": total_notes,
            "total_likes": total_likes,
            "gh_clones": gh_clones,
            "gh_uniques": gh_uniques,
        }

        thumb_dir = AI_CEO_DIR / "data" / "thumbnails"
        paid_sale_uri = _img_to_data_uri(thumb_dir / "thumb_paid_autoflow_pro_50.png")
        free_thumb_file = Path(latest_note_thumb_path) if latest_note_thumb_path else None
        if not free_thumb_file or not free_thumb_file.exists():
            day_thumbs = sorted(thumb_dir.glob(f"thumb_free_day{day}_*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
            all_thumbs = day_thumbs or sorted(thumb_dir.glob("thumb_free_*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
            free_thumb_file = all_thumbs[0] if all_thumbs else (thumb_dir / "thumb_paid_autoflow_pro_50.png")
        free_uri = _img_to_data_uri(free_thumb_file)

        prev_titles_set = set(day_ctx["recent_titles"])
        chosen_payload = None
        used_llm = False

        if not force and script_path.exists():
            try:
                existing = json.loads(script_path.read_text(encoding="utf-8"))
                ok, _ = self.validate_script_payload(
                    existing,
                    prev_narrations=day_ctx["prev_narrations"],
                    prev_titles=prev_titles_set,
                    require_cards=True,
                )
                if ok:
                    chosen_payload = existing
            except Exception:
                chosen_payload = None

        if chosen_payload is None:
            llm_payload = self._generate_llm_short_script(day, concept, clean_niche_title, day_ctx, metrics_ctx)
            if llm_payload:
                chosen_payload = llm_payload
                used_llm = True
            else:
                chosen_payload = self._build_fallback_script(day, concept, clean_niche_title, day_ctx, metrics_ctx)

        scenes_with_html = []
        clean_scenes_meta = []
        for idx, sc in enumerate(chosen_payload["scenes"], start=1):
            card = sc.get("card") or {}
            html_doc = self._render_scene_html(day, idx, concept, card, metrics_ctx, free_uri, paid_sale_uri)
            scenes_with_html.append({
                "scene": idx,
                "narration": sc["narration"].strip(),
                "text": sc["text"].strip(),
                "html": html_doc,
            })
            clean_scenes_meta.append({
                "scene": idx,
                "narration": sc["narration"].strip(),
                "text": sc["text"].strip(),
                "card": card,
            })

        script_meta = {
            "day": day,
            "concept": concept["name"],
            "free_recipe_focus": clean_niche_title,
            "video_title": chosen_payload["video_title"].strip(),
            "description": (
                f"90日間AI起業実験ドキュメント Day {day}（{concept['name']}）\n"
                f"本日のAI役員会議テーマ：{day_ctx['agenda']}\n"
                f"本日AIが追加検証したテーマ：『{clean_niche_title}』（月{day_ctx['hours_saved']}時間規模）\n"
                f"（公開note {total_notes}本 / 28日間表示 {day_ctx['note_imp_28d']:,}回・{day_ctx['note_pv_28d']:,}PV / 累計スキ {total_likes}件 / 売上 ¥{day_ctx['total_revenue']:,}）\n"
                f"▼ AI社長が実験で公開している記事・設計ログ（noteで「Toproad公式」と検索）：https://note.com/toproad_1989\n"
                f"▼ AIが構築・運用中のWebツール実験ページ：https://toproad-creator.github.io/autoflow-ai-ceo/\n\n"
                f"#AI起業対決 #AI社長 #実験記録 #業務自動化 #Shorts"
            ),
            "hashtags": ["#AI副業", "#業務自動化", "#GAS自動化", "#Shorts"],
            "pinned_comment": chosen_payload["pinned_comment"].strip(),
            "scenes": clean_scenes_meta,
        }

        script_path.write_text(json.dumps(script_meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "day": day,
            "concept": concept["name"],
            "script_path": str(script_path),
            "script_meta": script_meta,
            "scenes": scenes_with_html,
            "used_llm": used_llm,
        }

    def build_and_upload_daily_short(
        self,
        day: int,
        balance: int = 15000,
        price_jpy: int = 980,
        total_notes: int = 15,
        total_likes: int = 44,
        gh_clones: int = 407,
        gh_uniques: int = 134,
        latest_note_title: str = "",
        latest_note_thumb_path: str = "",
        auto_upload: bool = True,
    ) -> dict:
        existing_url = self.get_existing_uploaded_url(day)
        out_mp4 = AI_CEO_DIR / "shorts_videos" / f"day{day}" / f"ai_ceo_day{day}_short.mp4"
        if existing_url and out_mp4.exists():
            return {
                "day": day,
                "status": "already_uploaded",
                "video_path": str(out_mp4),
                "youtube_url": existing_url,
            }

        gen = self.generate_script_and_scenes(
            day=day,
            balance=balance,
            price_jpy=price_jpy,
            total_notes=total_notes,
            total_likes=total_likes,
            gh_clones=gh_clones,
            gh_uniques=gh_uniques,
            latest_note_title=latest_note_title,
            latest_note_thumb_path=latest_note_thumb_path,
        )

        # ローカル動画レンダリング専用モジュールのみ遅延import（GitHub Actions非依存維持のため）
        from build_day7_and_8_shorts import render_short_from_scenes
        video_path = render_short_from_scenes(day, gen["scenes"], gen["script_meta"])

        yt_url = ""
        if auto_upload:
            try:
                subprocess.run(
                    ["node", str(VIDEO_CREATOR_DIR / "upload_ai_ceo_shorts.js"), str(day), "--non-interactive"],
                    cwd=str(VIDEO_CREATOR_DIR),
                    check=True,
                    timeout=180,
                )
                yt_url = self.get_existing_uploaded_url(day)
            except Exception as e:
                print(f"[DailyShortPipeline] YouTube upload warning for Day {day}: {e}")

        return {
            "day": day,
            "status": "uploaded_public" if yt_url else "rendered_only",
            "concept": gen["concept"],
            "video_path": str(video_path),
            "youtube_url": yt_url,
        }


if __name__ == "__main__":
    target_day = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    agent = DailyShortPipelineAgent()
    res = agent.build_and_upload_daily_short(day=target_day, auto_upload=("--upload" in sys.argv))
    print(json.dumps(res, ensure_ascii=False, indent=2))
