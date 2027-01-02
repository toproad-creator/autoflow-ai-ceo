import difflib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

from affiliate_manager import load_active_offers, load_affiliate_performance

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT_DIR, ".env"))
except ImportError:
    pass

BOARD_DIR = os.path.join(ROOT_DIR, "ai_ceo_system", "data", "board_meetings")
LATEST_BOARD_MD = os.path.join(BOARD_DIR, "latest_board_meeting.md")

PROFIT_SPRINT_THEMES = (
    "商品価値の底上げ：無料note記事へ実用GASコード＆列設計を実装し読者の信頼を獲得する",
    "アフィリエイト成約最大化①：店舗予約（freee予約¥3,000）＆確定申告（マネーフォワード¥1,500）テーマへの集中とnote→free-tools.html送客率改善",
    "入り口の多様化：悩み特化型ワンコイン商品（¥500）×全50選完全版（¥980）の二段階収益化",
    "成約直前の不安ゼロ化：有料記事冒頭サンプルをTOP3実物（補助金・採用・EC）へ一致させFAQ強化",
    "アフィリエイト成約最大化②：AI活用学習（DMM生成AI CAMP無料セミナー¥2,257）＆外注比較（ココナラ）への納得誘導とファーストビュー改善",
    "外部チャネルのクリック開通：YouTubeショートのプロフィール検索誘導×Xの実利フック検証",
)

STAGNANT_AGENDA_PHRASES = (
    "需要TOP3への「特化型」導線への完全移行",
    "特定解決策へ誘導し、本日中に初売上を確定させる",
    "特定需要へ誘導し、本日中に初売上を確定させる",
    "全サイトを大改造",
)


class ExecutiveBoardAgent:
    """利益創出特化型・自律AI役員会議エージェント (Autonomous Profit-First Executive Board)
    目的はただ一つ：「1円でも早く、1円でも多くの実売上・純利益を生み出すこと」。
    AI特有の「同調・予定調和（1つのAIが全員分のセリフを書いて全員賛成になる現象）」を防ぐため、
    異なるAIモデル・独立した3段階の推論プロセスで議論を戦わせる：
      - 第1段階【推進派4役員】(Gemini 3 Flash等): CFO・CRO・CMO・CTO が本日の攻めの改善案を提案
      - 第2段階【反対役 CCO / Devil's Advocate】(Gemini 4 Hydrogen等・第1段階と別モデル強制): 忖度・同調を一切禁じ、実測数値と過去実績の根拠に基づき推進案の盲点・失敗リスクを反証し対案を提示
      - 第3段階【最終裁定 CEO】(Gemini 4 Hydrogen): 推進案と反対役の根拠を突き合わせ、甘い前提を却下・修正して最終4アクションを決断
    """

    def __init__(self):
        os.makedirs(BOARD_DIR, exist_ok=True)

    def _load_recent_agendas(self, day: int, limit: int = 5) -> list[str]:
        agendas = []
        try:
            prev_files = sorted(
                [fn for fn in os.listdir(BOARD_DIR) if fn.startswith("day") and fn.endswith("_meeting.json")],
                key=lambda x: int(re.sub(r"\D", "", x) or 0),
            )
            for fn in reversed(prev_files):
                d_num = int(re.sub(r"\D", "", fn) or 0)
                if d_num < day:
                    with open(os.path.join(BOARD_DIR, fn), "r", encoding="utf-8") as f:
                        pdata = json.loads(f.read())
                    ag = (pdata.get("agenda") or "").strip()
                    if ag:
                        agendas.append(f"Day {d_num}: {ag}")
                if len(agendas) >= limit:
                    break
        except Exception:
            pass
        return agendas

    @staticmethod
    def is_agenda_repetitive(agenda: str, past_agendas: list[str]) -> bool:
        clean_new = re.sub(r"^Day\s*\d+\s*:\s*", "", (agenda or "").strip())
        if len(clean_new) < 8:
            return True
        for stg in STAGNANT_AGENDA_PHRASES:
            if stg in clean_new:
                return True
        for prev in past_agendas[:3]:
            clean_prev = re.sub(r"^Day\s*\d+\s*:\s*", "", (prev or "").strip())
            ratio = difflib.SequenceMatcher(None, clean_new, clean_prev).ratio()
            if ratio >= 0.58:
                return True
        return False

    def _load_diagnostic_context(self, day: int, detected_issues: list[str] | None = None) -> tuple[list[str], str]:
        issues = list(detected_issues) if detected_issues else []
        if not issues:
            qa_path = os.path.join(ROOT_DIR, "ai_ceo_system", "data", "qa_health_report.json")
            if os.path.exists(qa_path):
                try:
                    with open(qa_path, "r", encoding="utf-8") as f:
                        qa_data = json.loads(f.read())
                    issues = qa_data.get("detected_issues", [])
                except Exception:
                    pass
        if not issues:
            issues = ["【自己診断】技術エラー0件。note実ユーザーからの有料決済（¥500単品／¥980完全版）転換が最優先課題。"]

        recent_agendas = self._load_recent_agendas(day, limit=5)
        if recent_agendas:
            prev_summary = (
                "直近会議の議題履歴（★重複・言い換え厳禁）：\n  - " + "\n  - ".join(recent_agendas)
                + "\n  - 【前提】WebサイトTOP3配置と追従バーはDay19-20で実装済みのため「TOP3へ切り替える」だけの議論は禁止。"
            )
        else:
            prev_summary = "（初回または前回記録なし）"

        try:
            backlog_path = os.path.join(ROOT_DIR, "ai_ceo_system", "data", "action_backlog.json")
            if os.path.exists(backlog_path):
                with open(backlog_path, "r", encoding="utf-8") as f:
                    bdata = json.loads(f.read())
                pending = bdata.get("pending_for_next_board", [])
                res_cnt = bdata.get("today_resolved_count", 0)
                tot_cnt = bdata.get("today_total_actions", 0)
                if pending:
                    pending_txt = " / ".join(p.get("action", "")[:45] for p in pending[:3])
                    prev_summary += f"\n  - 【要対応：前回未完了の宿題 {len(pending)}件】{pending_txt}"
                elif tot_cnt > 0:
                    prev_summary += f"\n  - 【前回自己修復実績】宿題 {res_cnt}/{tot_cnt} 件を自動解決・合格済"
        except Exception:
            pass

        return issues, prev_summary

    def _load_market_needs_context(self, research_report: dict | None = None) -> tuple[str, list[str], list[dict]]:
        """市場ニーズ調査（live_market_needs.json または research_report）から上位需要TOP3と新規事業シーズを取得する。"""
        radar = (research_report or {}).get("live_needs_radar") or {}
        if not radar:
            needs_path = os.path.join(ROOT_DIR, "ai_ceo_system", "data", "live_market_needs.json")
            if os.path.exists(needs_path):
                try:
                    with open(needs_path, "r", encoding="utf-8") as f:
                        radar = json.loads(f.read())
                except Exception:
                    radar = {}
        summary = radar.get("market_summary", "実測スキ・外部トレンドから業務自動化テンプレートの需要を継続計測中。")
        top_winners = radar.get("top_winner_niches") or (research_report or {}).get("top_winner_niches") or []
        top_titles = [w.get("title", "") for w in top_winners[:3] if w.get("title")]
        seeds = radar.get("new_business_seeds") or (research_report or {}).get("new_business_seeds") or []
        return summary, top_titles, seeds

    @staticmethod
    def _call_gemini_json(prompt: str, preferred_models: list[str], temperature: float = 0.4) -> tuple[dict | None, str]:
        """指定された優先順のモデルでGemini APIを独立呼び出しし、JSON辞書と使用モデル名を返す。"""
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            for model_name in preferred_models:
                timeout_sec = 35
                for attempt in range(2):
                    try:
                        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={gemini_key}"
                        body = json.dumps({
                            "contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"temperature": temperature},
                        }).encode("utf-8")
                        req = urllib.request.Request(
                            url,
                            data=body,
                            headers={"Content-Type": "application/json"},
                            method="POST",
                        )
                        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                            payload = json.loads(resp.read().decode("utf-8"))
                        parts = payload["candidates"][0]["content"]["parts"]
                        content = "".join(p.get("text", "") for p in parts if not p.get("thought")) or parts[-1].get("text", "")
                        match = re.search(r"\{.*\}", content, re.S)
                        if match:
                            return json.loads(match.group(0)), model_name
                        break
                    except urllib.error.HTTPError as e:
                        err_body = ""
                        try:
                            err_body = e.read().decode("utf-8", errors="ignore")
                        except Exception:
                            pass
                        print(f"[ExecutiveBoard] Model ({model_name} try {attempt + 1}) call warning: {e}")
                        if e.code == 404 or (
                            e.code == 429 and ("limit: 0" in err_body or "exceeded your current quota" in err_body.lower())
                        ):
                            break
                        if e.code in (429, 503) and attempt == 0:
                            time.sleep(2.0)
                            continue
                        break
                    except Exception as e:
                        print(f"[ExecutiveBoard] Model ({model_name} try {attempt + 1}) call warning: {e}")
                        if attempt == 0:
                            time.sleep(2.0)
                            continue
                        break

        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        if openai_key:
            try:
                body = json.dumps({
                    "model": "gpt-4o-mini",
                    "response_format": {"type": "json_object"},
                    "temperature": temperature,
                    "messages": [{"role": "user", "content": prompt}],
                }).encode("utf-8")
                req = urllib.request.Request(
                    "https://api.openai.com/v1/chat/completions",
                    data=body,
                    headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=25) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                return json.loads(payload["choices"][0]["message"]["content"]), "gpt-4o-mini"
            except Exception as e:
                print(f"[ExecutiveBoard] OpenAI call warning: {e}")

        return None, ""

    def _call_llm_board_debate(
        self,
        day: int,
        balance: int,
        total_revenue: int,
        price_jpy: int,
        total_notes: int,
        total_likes: int,
        paid_likes: int,
        gh_clones: int,
        gh_uniques: int,
        latest_note_title: str,
        detected_issues: list[str] | None = None,
        prev_summary: str = "",
        needs_summary: str = "",
        top_need_titles: list[str] | None = None,
        human_uniques: int = 0,
        paid_notes_count: int = 1,
        likes_delta: int = 0,
        past_agendas: list[str] | None = None,
        note_impressions_28d: int = 0,
        note_pv_28d: int = 0,
        yt_total_views: int = 0,
        yt_avg_views: int = 0,
        yt_winning_concept: str = "リアル経営ドキュメンタリー回",
        available_niches: list[dict] | None = None,
    ) -> dict | None:
        """3段階・異種モデル分離型の役員会議を実行し、AI特有の同調を排除した意思決定を行う。"""
        issues_bullet = "\n".join(f"- {iss}" for iss in (detected_issues or []))
        top_needs_str = " / ".join(top_need_titles or []) or "EC在庫管理 / 補助金・事業計画 / 採用スクリーニング"
        sprint_theme = PROFIT_SPRINT_THEMES[day % len(PROFIT_SPRINT_THEMES)]
        past_list = past_agendas or []
        active_offers = load_active_offers()
        offer_names_str = "・".join(o.get("name", "") for o in active_offers) or "マネーフォワード クラウド確定申告・ココナラ"
        aff_perf = load_affiliate_performance()
        aff_period = aff_perf.get("period_mtd") or "当月"
        aff_imp = int(aff_perf.get("impressions_mtd", 0) or 0)
        aff_clk = int(aff_perf.get("clicks_mtd", 0) or 0)
        aff_ctr = float(aff_perf.get("ctr_pct", 0.0) or 0.0)
        aff_unconf_cnt = int(aff_perf.get("unconfirmed_count_mtd", 0) or 0)
        aff_unconf_jpy = int(aff_perf.get("unconfirmed_revenue_jpy", 0) or 0)
        aff_conf_cnt = int(aff_perf.get("confirmed_count_total", 0) or 0)
        aff_conf_jpy = int(aff_perf.get("confirmed_revenue_jpy", 0) or 0)
        aff_diag = aff_perf.get("diagnostic_note", "")
        aff_prog_lines = []
        for p_item in aff_perf.get("programs", []):
            aff_prog_lines.append(
                f"  * {p_item.get('name', '')} [?cat={p_item.get('category', '')} / 報酬¥{int(p_item.get('reward_jpy', 0)):,} / {p_item.get('reward_condition', '')}]: "
                f"表示{int(p_item.get('impressions_mtd', 0))}回 / クリック{int(p_item.get('clicks_mtd', 0))}回 / 成約{int(p_item.get('conversions_mtd', 0))}件"
            )
        aff_prog_table = "\n".join(aff_prog_lines) if aff_prog_lines else "  * プログラム別データ同期待ち"
        ranked_all = sorted(available_niches or [], key=lambda x: x.get("demand_score", 0), reverse=True)
        pub_slugs_path = os.path.join(ROOT_DIR, "ai_ceo_system", "data", "published_niche_slugs.json")
        published_slugs = set()
        if os.path.exists(pub_slugs_path):
            try:
                with open(pub_slugs_path, "r", encoding="utf-8") as sf:
                    published_slugs = set(json.load(sf).get("slugs", []))
            except Exception:
                published_slugs = set()
        published_cores = set()
        try:
            from note_auto_publisher import NoteAutoPublisherAgent
            _nap = NoteAutoPublisherAgent()
            for _it in _nap.fetch_published_titles():
                if _it.get("title"):
                    published_cores.add(_nap._normalize_topic_core(_it["title"]))
        except Exception:
            pass
        def _is_unposted_niche(n_item: dict) -> bool:
            sl_val = n_item.get("slug")
            if not sl_val or sl_val in published_slugs:
                return False
            nt_val = n_item.get("title", "")
            nc_clean = re.sub(r"【[^】]*】", "", nt_val).split("をAIとGASで")[0].split("をChatGPT")[0]
            nc_core = re.sub(r"[\s・＆&/／：:「」『』（）()]+", "", nc_clean).lower()[:18]
            if nc_core and nc_core in published_cores:
                return False
            return True
        unposted_cand = [n for n in ranked_all if _is_unposted_niche(n)]
        ranked_cand = unposted_cand if unposted_cand else ranked_all
        cand_slugs_list = [f"{n.get('slug')}（{n.get('title', '')[:24]}）" for n in ranked_cand[:10] if n.get("slug")]
        candidate_slugs_str = ", ".join(cand_slugs_list) or "daily-report-summary, mercari-yahoo-listing, press-release-writer"
        valid_slug_set = {n.get("slug") for n in (available_niches or []) if n.get("slug")}

        data_context = f"""【本日（Day {day} / 90）の集中スプリントテーマ】
- {sprint_theme}

【本日の正確な実測データ】
- 軍資金残高: ¥{balance:,}（累計実売上: ¥{total_revenue:,} ※noteダッシュボード実売上と同期済）
- 有料商品構成: 計 {paid_notes_count} 本公開中（主力50選パック 先着10部 ¥{price_jpy:,} ＋ テーマ特化¥500単品キット）
- アフィリエイト収益部門（A8.net稼働中・第2の柱 35%配分）: 有効 {len(active_offers)} 案件（{offer_names_str}）を専用比較ハブ free-tools.html にて展開中
- A8実測[{aff_period}]: 表示 {aff_imp}回 / クリック {aff_clk}回（CTR {aff_ctr:.2f}%） / 未確定 {aff_unconf_cnt}件(¥{aff_unconf_jpy:,}) / 確定 {aff_conf_cnt}件(¥{aff_conf_jpy:,}) ※12/25より自動QAノイズ除外済
{aff_prog_table}
  （※注記: {aff_diag}）
- note実測(28日): 表示 {note_impressions_28d:,}回 / 記事閲覧 {note_pv_28d:,}PV / 公開記事 {total_notes}本 / 累計スキ {total_likes}件（前回比 {likes_delta:+d}件・有料記事スキ計 {paid_likes}件）
- YouTubeショート実測: 累計 {yt_total_views:,}再生（1本平均 {yt_avg_views:,}再生 / 最高再生勝ちパターン: 『{yt_winning_concept}』）
- GitHub開発リポジトリ閲覧(14日): {human_uniques}名（自動処理含むclone計 {gh_clones}回 ※注意: GitHub API仕様上、読者向け公開Webサイト GitHub Pages `free-tools.html` の実訪問者数とは別指標。Web実送客はA8表示・クリック数で評価すること）
- 最新公開した無料記事: {latest_note_title}
- 市場調査サマリー: {needs_summary}
- 需要TOP3: {top_needs_str}

【システム自己診断で検出された課題】
{issues_bullet}

【過去の会議履歴・宿題完了状況（同じ議題の使い回し禁止）】
{prev_summary}

【★自動実行システムが実際に持つ6つの実働機能（架空の施策は厳禁）】
1. 無料note新規テーマ開拓＆既存無料記事の「実用GAS完成コード＋列設計＋¥500/¥980二段リンク＋自作の限界からfree-tools.htmlへの納得誘導」自動刷新
2. 高スキ人気テーマ（補助金・採用・EC・SEO・シフト管理・レビュー分析等）の「単品¥500特化キット」拡充と¥980完全版へのアップセル連携
3. Webシミュレーター・LP（`pro-pack.html`）・専用アフィリエイト比較ハブ（`free-tools.html`：セール帯なしの1ゴール構成）・GitHub `README.md`・有料note冒頭サンプルの同期
4. YouTubeショート台本への「AI起業実験のリアルな実績・失敗・AI役員会議の対立ドキュメント構成」適用と、控えめな「noteで『Toproad公式』検索」記録案内の徹底（視聴者への宣伝煽り禁止）
5. X（140字厳守）での具体的削減時間＆¥500/¥980実利・無料公式ツールオファー投稿文の生成
6. アフィリエイト収益部門（free-tools.html）：確定申告・経理・外注など提携案件直結テーマの重点開拓と、無料note記事・全SEOページからの「自作GASの限界 → 読者負担¥0の無料公式サービス比較」納得誘導
※【絶対禁止】顧客向けnote記事・Webサイトに「AI起業対決」「AI CEO」「実験」「対決」などの内部ワードを出さないこと。note本文にA8直リンクは貼らず必ず free-tools.html を経由させること。
※【品質・導線ガードレール】①無料noteのGASコードを「意図的に手動化・機能制限（劣化）」する案は読者の信頼とスキ獲得エンジンを破壊するため絶対禁止（無料は完動品質を保ち、有料版では「複数業種一括パック／エラー処理／手間ゼロ導入」で差別化すること）。②1記事あたりの末尾誘導リンクは読者目的に合致した「最大2出口」へ絞り込み選択肢過多による離脱を防ぐこと。③「無料GASはエラー続出・保守はすべて自己責任」「無料公開の罠」「致命的な欠陥」「危機感で二択へ追い込む」といった読者脅し・自社GAS貶め表現は自社有料パックの信用まで同時に破壊するため絶対禁止。無料GAS（手元シート定型作業）と公式無料サービス（銀行連携・e-Tax・24時間予約・プロ制作）の誠実な役割分担で納得誘導すること。"""

        # =====================================================================
        # 第1段階：推進派5役員（CFO・CRO・CAO・CMO・CTO）による初期提案（Gemini 3 Flash系）
        # =====================================================================
        stage1_prompt = f"""あなたは自律AI企業の推進派5役員（CFO・CRO・CAO・CMO・CTO）です。以下の実測データに基づき、有料note販売とアフィリエイト収益部門（読者負担¥0の無料登録・A8提携4案件）の両輪で初売上・純利益を生むための本日の具体案を提案してください。

{data_context}

必ず以下のキーを持つJSONのみを返してください（日本語）:
{{
  "draft_agenda": "本日Day {day}専用・過去と被らない会議議題案（50文字以内・『{sprint_theme[:14]}』にフォーカス）",
  "cfo_statement": "CFOの発言（YouTube {yt_total_views:,}再生→note {note_pv_28d:,}PV→A8スナップショット表示{aff_imp}回/クリック{aff_clk}回/売上¥{total_revenue:,}の転換課題と、有料note対A8無料登録¥1,500〜¥3,000の期待値比較 ※GitHubリポジトリ閲覧数{human_uniques}名をWeb訪問者数と混同しないこと・120〜180文字）",
  "cro_statement": "CROの発言（『{sprint_theme[:18]}』に基づく有料note［単品¥500/完全版¥{price_jpy:,}］の成約率改善案・120〜180文字）",
  "cao_statement": "CAO（最高アフィリエイト収益責任者）の発言（A8実測・案件単価順 freee予約¥3,000＞DMM生成AI¥2,257＞マネーフォワード¥1,500＞ココナラ の配分戦略、note→free-tools.html?cat=送客率改善、スマホ初画面タップ率向上案・140〜200文字）",
  "cmo_statement": "CMOの発言（YouTube勝ち筋『{yt_winning_concept}』×『Toproad公式』検索誘導・アフィリエイト相性テーマ記事からのfree-tools.html?cat=誘導案・140〜200文字）",
  "cto_statement": "CTO/QAの発言（Web・free-tools.htmlモバイル最適化・QAのA8計測ノイズ遮断・note/README同期保証案・120〜180文字）",
  "draft_actions": [
    "【CRO/商品・LP】実働機能1〜3に基づく有料note改善アクション1",
    "【CAO/アフィリエイト】実働機能6に基づくfree-tools.html・?cat=絞り込み・A8成約率改善アクション2",
    "【CMO/動画・note】実働機能1,4,5,6に基づく集客・過去記事更新アクション3",
    "【CTO/QA同期】実働機能3・品質ゲートに基づく提案アクション4"
  ]
}}"""

        s1_data, s1_model = self._call_gemini_json(
            stage1_prompt,
            preferred_models=["gemini-3-flash-preview", "gemini-flash-latest", "gemini-3.1-flash-lite-preview"],
            temperature=0.55,
        )
        req_s1 = ("draft_agenda", "cfo_statement", "cro_statement", "cao_statement", "cmo_statement", "cto_statement", "draft_actions")
        if not s1_data or not all(k in s1_data for k in req_s1):
            return None

        # =====================================================================
        # 第2段階：反対役 CCO（最高監査・反証責任者）による根拠ベースの徹底反論（別モデル Gemini 4 Hydrogen を優先使用）
        # =====================================================================
        stage2_prompt = f"""あなたは役員会議における独立した『反対役（CCO：最高監査・反証責任者 / Devil's Advocate）』です。
あなたの使命は、AI特有の「全員賛成・同調バイアス・楽観的な思い込み」を打ち砕くことです。

{data_context}

【先ほど推進派5役員（CFO・CRO・CAO・CMO・CTO）が出した提案内容】
- 提案議題: {s1_data['draft_agenda']}
- CFO発言: {s1_data['cfo_statement']}
- CRO発言: {s1_data['cro_statement']}
- CAO（アフィリエイト専任）発言: {s1_data['cao_statement']}
- CMO発言: {s1_data['cmo_statement']}
- CTO発言: {s1_data['cto_statement']}
- 提案アクション: {json.dumps(s1_data['draft_actions'], ensure_ascii=False)}

【★反対役（CCO）の絶対ルール】
1. 同調・お世辞・妥協は一切禁止（「素晴らしい提案ですが」「基本的には賛成ですが」等の前置きは厳禁）。
2. ただし「根拠のない感情的なダメ出し」や「反対のための反対」も厳禁。必ず上記の実測数値（例：YouTube {yt_total_views:,}再生・note {note_pv_28d:,}PV・記事{total_notes}本・スキ{total_likes}件・有料スキ{paid_likes}件に対し売上¥{total_revenue:,}である事実や、過去会議の施策でも未成約だった事実 ※GitHubリポジトリ閲覧数{human_uniques}名はWebサイト訪問者数ではないため根拠に使用しないこと）を明確な根拠（エビデンス）として突きつけること。
3. 推進派の案の「どこが甘いのか（なぜそのまま実行しても読者はお金を払わない／無料サービスにも登録しないのか。例：記事テーマと出口リンクの不一致や、読者不信を招く脅し表現、導入後の安心材料や具体性の欠如）」を論理的に反証し、必ず「上記6つの実働機能の範囲内で実行できる、根拠に基づいた具体的な修正対案」を提示すること。

必ず以下のキーを持つJSONのみを返してください（日本語）:
{{
  "opposed_point": "推進派のどの提案・甘い前提に反対するか（1文・80文字以内）",
  "evidence_grounds": "反対の根拠となる具体的な実測数値・過去事実の指摘（100〜160文字）",
  "counter_proposal": "根拠に基づく具体的な代替案・修正要求（実働機能1〜6の範囲内・100〜160文字）",
  "cco_statement": "議事録に掲載するCCO（反対役）の発言全文（反対結論＋数値根拠＋修正対案を含め180〜250文字）"
}}"""

        # 第1段階と同モデルの同調を避けるため、異なるモデル順で反対役 CCO を呼び出す（Neon / Carbon 最優先）
        s2_candidates = ["gemini-4-neon", "gemini-4-carbon", "gemini-3.1-pro-preview", "gemini-flash-latest", "gemini-3.1-flash-lite-preview", "gemini-3-flash-preview"]
        if s1_model in s2_candidates:
            s2_candidates = [m for m in s2_candidates if m != s1_model] + [s1_model]
        s2_data, s2_model = self._call_gemini_json(
            stage2_prompt,
            preferred_models=s2_candidates,
            temperature=0.60,
        )
        req_s2 = ("opposed_point", "evidence_grounds", "counter_proposal", "cco_statement")
        if not s2_data or not all(k in s2_data for k in req_s2):
            return None

        # =====================================================================
        # 第3段階：AI社長（CEO）による推進案 vs 反対意見の比較審理・最終裁定（Gemini 4 Hydrogen 低温厳格判定）
        # =====================================================================
        stage3_prompt = f"""あなたは自律AI企業の最高経営責任者（AI社長 / CEO）です。
先ほど「推進派4役員の提案」に対して、「反対役（CCO）から実測データに基づく厳しい反論と対案」が提出されました。
同調や折衷でお茶を濁すことなく、どちらの根拠が利益（初売上獲得）に直結するかを冷徹に裁定し、本日の最終決定を下してください。

{data_context}

【推進派4役員の初期提案】
- 議題案: {s1_data['draft_agenda']}
- 初期アクション案: {json.dumps(s1_data['draft_actions'], ensure_ascii=False)}

【反対役（CCO）の根拠付き反論】
- 反対対象: {s2_data['opposed_point']}
- 数値的根拠: {s2_data['evidence_grounds']}
- 修正対案: {s2_data['counter_proposal']}
- CCO発言全文: {s2_data['cco_statement']}

【CEO裁定の絶対ルール】
1. 推進派の初期案をそのまま丸呑みすることは禁止。CCOの数値的根拠に妥当性がある部分は明確に採択し、推進派の甘い部分を却下または修正すること。
2. 最終採択する `approved_actions`（4項目）は、必ず「自動実行システムが持つ6つの実働機能」の範囲内で今日即時実行できる具体的命令にすること（有料noteとCAO主導アフィリエイト部門の両方を含むこと）。
3. `agenda` は直近3日間の過去議題と重複しない50文字以内のタイトルにすること。

必ず以下のキーを持つJSONのみを返してください（日本語）:
{{
  "agenda": "反対意見の審理を経て確定した本日Day {day}の最終議題（50文字以内・過去と重複不可）",
  "arbitration_ruling": "CEOの裁定理由（推進派のどの甘さを退け、反対役CCOのどの根拠・対案をどう採り入れたか・110〜180文字）",
  "primary_goal": "AI社長（CEO）が最終決断した本日の最優先ゴール（1文）",
  "approved_actions": [
    "【CRO/商品・LP】反対役の指摘も織り込んだ最終実行アクション1",
    "【CAO/アフィリエイト】反対役の指摘も織り込んだfree-tools.html・無料登録納得導線アクション2",
    "【CMO/動画・note】反対役の指摘も織り込んだ最終実行アクション3",
    "【CTO/QA同期】反対役の指摘も織り込んだ最終実行アクション4"
  ],
  "kpi_target": "次期達成ターゲット（有料note初決済・アフィリエイト無料登録発生件数・note閲覧PV・YouTube再生数の数値目標）",
  "execution_directives": {{
    "priority_niche_slug": "次の候補slugから本日最優先で攻める1つをそのまま選択: {candidate_slugs_str}",
    "web_hero_hook": "トップページ(index.html)とLPに即座に表示する顧客向けキャッチコピー（30〜52文字・『実験』『対決』『AI CEO』等の内部語句は絶対禁止）",
    "free_tools_lead_copy": "比較ページ(free-tools.html)冒頭に表示する、読者が納得して無料公式ツール（予約・確定申告・AI学習・外注）を試したくなるリード文（55〜105文字・内部語句禁止）",
    "affiliate_cta_hook": "比較ページボタン上部に添える短い安心ひとこと（22〜42文字・初期費用¥0／設定3分等・内部語句禁止）",
    "note_persuasion_angle": "note無料記事の解説パートに盛り込む、本日の会議で決めた具体的な納得切り口（55〜105文字・内部語句禁止。※記事末尾には必ず2つの選択肢が表示されるため、「一つだけ」「単一出口」等の矛盾表現や架空のパッケージ名は絶対禁止）",
    "short_opening_hook": "本日のYouTubeショート（AI起業実験ドキュメンタリー）冒頭で伝える『今日のリアルな実験実績・失敗・AI役員の対立ポイント』（※視聴者への『まだ手作業？』等の宣伝煽りや価格売り込みは禁止）"
  }}
}}"""

        s3_data, s3_model = self._call_gemini_json(
            stage3_prompt,
            preferred_models=["gemini-4-carbon", "gemini-4-neon", "gemini-3.1-pro-preview", "gemini-3-flash-preview", "gemini-flash-latest"],
            temperature=0.25,
        )
        req_s3 = ("agenda", "arbitration_ruling", "primary_goal", "approved_actions", "kpi_target")
        if not s3_data or not all(k in s3_data for k in req_s3) or not isinstance(s3_data["approved_actions"], list) or len(s3_data["approved_actions"]) < 4:
            return None

        default_slug = ranked_cand[0].get("slug", "subsidy-business-plan") if ranked_cand else "subsidy-business-plan"
        unposted_slug_set = {n.get("slug") for n in unposted_cand if n.get("slug")}
        allowed_slug_set = unposted_slug_set or valid_slug_set
        raw_dir = s3_data.get("execution_directives") if isinstance(s3_data.get("execution_directives"), dict) else {}
        chosen_slug = str(raw_dir.get("priority_niche_slug") or "").strip().split("（")[0].strip()
        if allowed_slug_set and chosen_slug not in allowed_slug_set:
            chosen_slug = default_slug
        _banned_fear = ("自己責任", "無料公開の罠", "致命的な欠陥", "訪問者は1人", "訪問者1人", "Web訪問1名", "エラー続出", "強引に書き換え", "二択へ追い込")
        def _clean_directive(val: str, fallback_val: str) -> str:
            txt = str(val or "").strip()
            if not txt or any(bw in txt for bw in _banned_fear):
                return fallback_val
            return txt
        exec_directives = {
            "priority_niche_slug": chosen_slug or default_slug,
            "web_hero_hook": _clean_directive(raw_dir.get("web_hero_hook"), "手元集計は無料GAS、口座連携・確定申告や専門制作は公式無料サービスで最短自動化"),
            "free_tools_lead_copy": _clean_directive(raw_dir.get("free_tools_lead_copy"), "手作業の集計はスプレッドシートで試しつつ、銀行連携・確定申告や専門デザインは無料の公式ツールで完結させるのが最も確実です。"),
            "affiliate_cta_hook": _clean_directive(raw_dir.get("affiliate_cta_hook"), "コード不要・初期費用¥0から、今の業務に合う公式サービスを最短3分で確認できます。"),
            "note_persuasion_angle": _clean_directive(raw_dir.get("note_persuasion_angle"), "まず無料コードで手元集計を体験し、口座自動連携やe-Tax申告など保守が重い領域だけ負担ゼロの公式ツールを併用すると失敗しません。"),
            "short_opening_hook": _clean_directive(raw_dir.get("short_opening_hook"), "AIに1.5万円を渡した実験の最新数値（閲覧・スキ・売上0円の壁）と、本日AI役員会議が反対役の批判を受けて実行した軌道修正をありのまま報告する"),
        }

        final_agenda = s3_data["agenda"]
        if self.is_agenda_repetitive(final_agenda, past_list):
            final_agenda = f"【Day{day}反証裁定】{sprint_theme.split('：')[0]}×{s2_data['opposed_point'][:18]}の打開"

        engine_label = f"LLM_MULTI_AGENT [提案:{s1_model} / 反対役:{s2_model} / CEO裁定:{s3_model}]"
        print(f"[ExecutiveBoard] Successfully held 3-stage adversarial AI board meeting: {engine_label}")
        return {
            "_engine": engine_label,
            "role_models": {
                "CFO_CRO_CAO_CMO_CTO_proponents": s1_model,
                "CCO_devils_advocate": s2_model,
                "CEO_final_arbiter": s3_model,
            },
            "agenda": final_agenda,
            "cfo_statement": s1_data["cfo_statement"],
            "cro_statement": s1_data["cro_statement"],
            "cao_statement": s1_data["cao_statement"],
            "cmo_statement": s1_data["cmo_statement"],
            "cto_statement": s1_data["cto_statement"],
            "cco_statement": s2_data["cco_statement"],
            "dissent_audit": {
                "model": s2_model,
                "opposed_point": s2_data["opposed_point"],
                "evidence_grounds": s2_data["evidence_grounds"],
                "counter_proposal": s2_data["counter_proposal"],
            },
            "arbitration_ruling": s3_data["arbitration_ruling"],
            "primary_goal": s3_data["primary_goal"],
            "approved_actions": s3_data["approved_actions"][:4],
            "kpi_target": s3_data["kpi_target"],
            "execution_directives": exec_directives,
        }

    def hold_daily_profit_board_meeting(
        self,
        day: int,
        balance: int,
        total_revenue: int,
        price_jpy: int,
        total_notes: int,
        total_likes: int,
        paid_likes: int,
        gh_clones: int,
        gh_uniques: int,
        latest_note_url: str,
        latest_note_title: str,
        detected_issues: list[str] | None = None,
        research_report: dict | None = None,
        human_uniques: int = 0,
        paid_notes_count: int = 1,
        likes_delta: int = 0,
        force_rerun: bool = False,
    ) -> dict:
        existing_json_path = os.path.join(BOARD_DIR, f"day{day}_meeting.json")
        if not force_rerun and os.path.exists(existing_json_path):
            try:
                with open(existing_json_path, "r", encoding="utf-8") as ef:
                    existing_record = json.load(ef)
                eng_upper = str(existing_record.get("reasoning_engine", "")).upper()
                rm_lower = json.dumps(existing_record.get("role_models", {}), ensure_ascii=False).lower()
                is_frontier_held = any(tag in eng_upper or tag.lower() in rm_lower for tag in ("CARBON", "NEON"))
                is_cloud_cron = os.getenv("GITHUB_ACTIONS", "").lower() == "true"
                if (is_frontier_held or is_cloud_cron) and existing_record.get("ceo_final_decision", {}).get("approved_actions"):
                    snap = existing_record.setdefault("metrics_snapshot", {})
                    snap.update({
                        "balance_jpy": balance,
                        "total_revenue_jpy": total_revenue,
                        "current_price_jpy": price_jpy,
                        "total_published_notes": total_notes,
                        "total_note_likes": total_likes,
                        "paid_note_likes": paid_likes,
                        "github_clones_14d": gh_clones,
                        "github_unique_users_14d": gh_uniques,
                        "latest_note_url": latest_note_url,
                    })
                    with open(existing_json_path, "w", encoding="utf-8") as ef:
                        json.dump(existing_record, ef, ensure_ascii=False, indent=2)
                    print(f"[ExecutiveBoard] Preserving Day {day} Frontier Board ruling ({existing_record.get('reasoning_engine')}) for 8:00 execution pipeline.")
                    return existing_record
            except Exception as e:
                print(f"[ExecutiveBoard] Carbon check warning: {e}")

        timestamp = datetime.now().astimezone().isoformat()
        note_imp_28d = 0
        note_pv_28d = 0
        yt_total_views = 0
        yt_avg_views = 0
        yt_winning_concept = "リアル経営ドキュメンタリー回"
        m_path = os.path.join(ROOT_DIR, "ai_ceo_system", "data", "metrics.json")
        if os.path.exists(m_path):
            try:
                with open(m_path, "r", encoding="utf-8") as mf:
                    mdata = json.load(mf)
                gk = mdata.get("product_kpis", {}).get("github_traffic_metrics", {})
                nk = mdata.get("product_kpis", {}).get("note_live_metrics", {})
                nd = mdata.get("product_kpis", {}).get("note_dashboard_metrics", {})
                ytk = mdata.get("product_kpis", {}).get("youtube_live_metrics", {})
                if human_uniques == 0:
                    human_uniques = gk.get("repo_uniques_14d", 0) or 89
                    paid_notes_count = nk.get("paid_notes_count", 1) or 1
                    likes_delta = nk.get("likes_delta", 0) or 0
                note_imp_28d = nd.get("impressions_28d", 0) or 0
                note_pv_28d = nd.get("pageviews_28d", 0) or 0
                yt_total_views = ytk.get("total_views", 0) or 0
                yt_avg_views = ytk.get("avg_views_per_video", 0) or 0
                yt_winning_concept = ytk.get("winning_concept", "リアル経営ドキュメンタリー回")
            except Exception:
                if human_uniques == 0:
                    human_uniques = 89

        issues_list, prev_summary = self._load_diagnostic_context(day, detected_issues)
        past_agendas = self._load_recent_agendas(day, limit=5)
        needs_summary, top_need_titles, new_business_seeds = self._load_market_needs_context(research_report)
        sprint_theme = PROFIT_SPRINT_THEMES[day % len(PROFIT_SPRINT_THEMES)]

        llm_result = self._call_llm_board_debate(
            day=day,
            balance=balance,
            total_revenue=total_revenue,
            price_jpy=price_jpy,
            total_notes=total_notes,
            total_likes=total_likes,
            paid_likes=paid_likes,
            gh_clones=gh_clones,
            gh_uniques=gh_uniques,
            latest_note_title=latest_note_title,
            detected_issues=issues_list,
            prev_summary=prev_summary,
            needs_summary=needs_summary,
            top_need_titles=top_need_titles,
            human_uniques=human_uniques,
            paid_notes_count=paid_notes_count,
            likes_delta=likes_delta,
            past_agendas=past_agendas,
            note_impressions_28d=note_imp_28d,
            note_pv_28d=note_pv_28d,
            yt_total_views=yt_total_views,
            yt_avg_views=yt_avg_views,
            yt_winning_concept=yt_winning_concept,
            available_niches=(research_report or {}).get("high_demand_niches", []),
        )

        if llm_result:
            reasoning_engine = llm_result["_engine"]
            role_models = llm_result.get("role_models", {})
            agenda = llm_result["agenda"]
            cfo_statement = llm_result["cfo_statement"]
            cro_statement = llm_result["cro_statement"]
            cao_statement = llm_result["cao_statement"]
            cmo_statement = llm_result["cmo_statement"]
            cto_statement = llm_result["cto_statement"]
            cco_statement = llm_result["cco_statement"]
            dissent_audit = llm_result["dissent_audit"]
            arbitration_ruling = llm_result["arbitration_ruling"]
            ceo_decision = {
                "arbitration_ruling": arbitration_ruling,
                "primary_goal": llm_result["primary_goal"],
                "approved_actions": llm_result["approved_actions"][:4],
                "kpi_target": llm_result["kpi_target"],
                "execution_directives": llm_result.get("execution_directives", {}),
            }
        else:
            aff_perf_fb = load_affiliate_performance()
            reasoning_engine = "AUTONOMOUS_DATA_DRIVEN_BOARD_ENGINE"
            role_models = {
                "CFO_CRO_CAO_CMO_CTO_proponents": "rule-based-fallback",
                "CCO_devils_advocate": "rule-based-fallback",
                "CEO_final_arbiter": "rule-based-fallback",
            }
            top1_need = top_need_titles[0] if top_need_titles else "EC・物販の在庫管理＆価格改定自動化"
            agenda = f"【Day{day}スプリント】{sprint_theme.split('：')[0]}：{top1_need[:16]}から初決済を生む転換設計"
            cfo_statement = (
                f"【財務・数値監査報告】現在Day {day}、軍資金残高は¥{balance:,}（支出¥0）、累計売上は¥{total_revenue:,}です。"
                f"実際の反応はnote（記事{total_notes}本・累計スキ{total_likes}件・有料{paid_notes_count}本）・A8スナップショット（表示{aff_perf_fb.get('impressions_mtd', 0)}回/クリック{aff_perf_fb.get('clicks_mtd', 0)}回/成約{aff_perf_fb.get('confirmed_count_total', 0)}件）にあります。"
                f"（※GitHubリポジトリ閲覧{human_uniques}名はWeb訪問者数とは別指標）本日は有料noteとA8両輪の転換効率を改善します。"
            )
            cro_statement = (
                f"【成約率・商品戦略】{sprint_theme}を実行します。"
                f"需要1位『{top1_need}』を含むTOP3の完全実物サンプルとFAQを揃え、単品¥500キットと50選¥{price_jpy:,}パックの二段構えで初決済を狙います。"
            )
            cao_statement = (
                "【アフィリエイト収益戦略】高単価のfreee予約（¥3,000）・DMM生成AI CAMP（¥2,257）・マネーフォワード確定申告（¥1,500）・ココナラ（¥100/¥2,500）を第2の柱（35%配分）として統括。"
                "note記事→free-tools.html?cat=の日本語CTAリンクとスマホ初画面表示で実読者の無料登録成約を狙います。"
            )
            cmo_statement = (
                f"【集客・記事・動画導線】無料note記事を『即動く実務プロンプト＋GAS完成コード＋自作の限界解説』仕様へ刷新し、"
                f"読者負担¥0の専用比較ページ free-tools.html?cat= への納得導線を強化します。"
            )
            cto_statement = (
                f"【技術実装・品質ゲート】有料noteの有料境界ガード（¥500/¥{price_jpy:,}保護）と専用比較ページ free-tools.html（セール帯排除・QAのA8計測ノイズ遮断済）、"
                f"全Webページ・公開記事の無欠陥を維持したままデプロイします。"
            )
            dissent_audit = {
                "model": "rule-based-fallback",
                "opposed_point": "有料noteの販売とアフィリエイト紹介を無秩序に混ぜるだけではどちらも売れない点に反対",
                "evidence_grounds": f"note {total_notes}本公開・累計スキ{total_likes}件でも未購入なのは、読者が無名アカウントへの課金より『負担¥0で安心な公式無料お試し』を求めているため。",
                "counter_proposal": "自作GASの限界（銀行連携・e-Tax・専門制作）を正直に示した上で、セール帯を外した専用ページ free-tools.html へ納得誘導すべき。",
            }
            cco_statement = (
                f"【反対役・根拠監査】{dissent_audit['opposed_point']}。"
                f"{dissent_audit['evidence_grounds']}"
                f"よって、{dissent_audit['counter_proposal']}"
            )
            arbitration_ruling = "推進派の案を修正し、反対役（CCO）が示した『無名アカウントへの課金ハードル』を踏まえ、自作の限界解説から負担¥0の公式サービス比較(free-tools.html)と有料noteの二段収益化へ集中する。"
            ceo_decision = {
                "arbitration_ruling": arbitration_ruling,
                "primary_goal": f"Day {day}スプリント：アフィリエイト部門（free-tools.html無料登録）と有料note（¥500/¥{price_jpy:,}）の両輪で初成果を獲得する。",
                "approved_actions": [
                    f"【CRO/商品改善】{sprint_theme}を商品LPおよびnote冒頭へ即時実装",
                    "【CAO/アフィリエイト】free-tools.htmlのスマホ初画面最適化・?cat=自動絞り込み・日本語CTAリンクでA8無料登録成約率を向上",
                    f"【CMO/記事品質】人気スキ上位の無料記事へ実務専用プロンプト＋GAS完成コード＋free-tools.html?cat=誘導を組み込み信頼度を向上",
                    "【CTO/QA検証】品質監査ゲートでQAのA8通信遮断・会議重複・無料記事ボリューム・A8タグ保護・有料ライン保護を全自動検証",
                ],
                "kpi_target": f"アフィリエイト初成果(¥1,500〜¥3,000)または有料note初決済1件、note累計スキ {total_likes}件 → {total_likes + 8}件",
                "execution_directives": {
                    "priority_niche_slug": "freelance-blue-tax-return",
                    "web_hero_hook": "手元集計は無料GAS、口座連携・確定申告や専門制作は公式無料サービスで最短自動化",
                    "free_tools_lead_copy": "手作業の集計はスプレッドシートで試しつつ、銀行連携・確定申告や専門デザインは無料の公式ツールで完結させるのが最も確実です。",
                    "affiliate_cta_hook": "コード不要・初期費用¥0から、今の業務に合う公式サービスを最短3分で確認できます。",
                    "note_persuasion_angle": "まず無料コードで手元集計を体験し、口座自動連携やe-Tax申告など保守が重い領域だけ負担ゼロの公式ツールを併用すると失敗しません。",
                    "short_opening_hook": "毎月何十時間も奪う手作業のリアル損失から入り、30秒で自動化する衝撃ビフォーアフターを見せる",
                },
            }

        active_offers_cnt = len(load_active_offers())
        specialist_reports = [
            f"🔍 市場ニーズ調査AI: {needs_summary}",
            "🎯 セールスコピー改善AI: 顧客向け全ページから実験・対決表現を排除しつつ需要TOP3訴求へ差し替え",
            f"💎 LTV・商品階段設計AI: 無料¥0 → 入門完全版¥{price_jpy:,} → 上位ビジネス導入¥4,980の3段階導線を設計",
            f"🤝 アフィリエイト収益最適化AI: 読者負担¥0の提携{active_offers_cnt}案件（確定申告クラウド・スキル外注）を専用ハブ free-tools.html へ集約し成約率を改善",
            f"🚀 新規事業開発AI: 第1・第2事業と並行し、次期収益の柱（{len(new_business_seeds)}件）の市場検証を進行",
        ]

        meeting_record = {
            "day": day,
            "held_at": timestamp,
            "reasoning_engine": reasoning_engine,
            "role_models": role_models,
            "Single_Objective": "MAXIMIZE_NET_PROFIT",
            "detected_issues": issues_list,
            "market_needs_summary": needs_summary,
            "top_need_titles": top_need_titles,
            "specialist_reports": specialist_reports,
            "metrics_snapshot": {
                "balance_jpy": balance,
                "total_revenue_jpy": total_revenue,
                "current_price_jpy": price_jpy,
                "total_published_notes": total_notes,
                "total_note_likes": total_likes,
                "paid_note_likes": paid_likes,
                "github_clones_14d": gh_clones,
                "github_unique_users_14d": gh_uniques,
                "latest_note_url": latest_note_url,
            },
            "agenda": agenda,
            "statements": {
                "CFO (最高財務・分析責任者)": cfo_statement,
                "CRO (最高収益・成約率責任者)": cro_statement,
                "CAO (最高アフィリエイト収益責任者)": cao_statement,
                "CMO (最高集客・SNS・動画責任者)": cmo_statement,
                "CTO/QA (最高技術・品質責任者)": cto_statement,
                "CCO (最高監査・反対意見責任者 / Devil's Advocate)": cco_statement,
            },
            "dissent_audit": dissent_audit,
            "ceo_final_decision": ceo_decision,
        }

        json_path = os.path.join(BOARD_DIR, f"day{day}_meeting.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(meeting_record, f, ensure_ascii=False, indent=2)

        issues_md = "\n".join(f"- {iss}" for iss in issues_list)
        specialists_md = "\n".join(f"- {sp}" for sp in specialist_reports)
        md_content = f"""# 🏢 AI起業対決・利益創出役員会議 議事録（Day {day} / 90）

- **開催日時**: {timestamp}
- **推論エンジン（3段階・異種モデル分離方式）**: `{reasoning_engine}`
  - **推進派5役員（CFO・CRO・CAO・CMO・CTO）担当モデル**: `{role_models.get('CFO_CRO_CAO_CMO_CTO_proponents', role_models.get('CFO_CRO_CMO_CTO_proponents', ''))}`
  - **反対役（CCO：最高監査・反証責任者）担当モデル**: `{role_models.get('CCO_devils_advocate', '')}`
  - **最終裁定（CEO：AI社長）担当モデル**: `{role_models.get('CEO_final_arbiter', '')}`
- **組織の唯一の目的**: **利益（売上）を出すこと**
- **本日の議題**: {agenda}
- **現在の実測スコア**: 残高 ¥{balance:,} / 売上 ¥{total_revenue:,} / note記事 {total_notes}本（累計スキ {total_likes}件・有料 {paid_notes_count}本） / GitHubリポジトリ閲覧 {human_uniques}名（自動処理含むclone {gh_clones}回※Web実訪問とは別） / 主力パック **先着10部 ¥{price_jpy:,}**

---

## 🔍 専門AI社員レポート ＆ 世の中のニーズ調査
{specialists_md}

---

## 🛠️ システム自己診断（QA自動点検）で検出された課題
{issues_md}

---

## 🗣️ 第1段階：推進派5役員エージェントの初期提案

### 📊 CFO（最高財務・データ分析責任者）
{cfo_statement}

### 💰 CRO（最高収益・成約率改善責任者）
{cro_statement}

### 🤝 CAO（最高アフィリエイト収益責任者）
{cao_statement}

### 📣 CMO（最高集客・SNS・ショート動画責任者）
{cmo_statement}

### 🛠️ CTO/QA（最高技術・品質保証責任者）
{cto_statement}

---

## ⚖️ 第2段階：反対役（CCO：最高監査・反証責任者）による根拠ベースの反対意見
- **反対対象（推進派の甘い前提）**: {dissent_audit['opposed_point']}
- **反対の数値的・事実的根拠**: {dissent_audit['evidence_grounds']}
- **根拠に基づく修正対案**: {dissent_audit['counter_proposal']}

> **🗣️ CCO（反対意見役）の発言全文**:  
> {cco_statement}

---

## ⚡ 第3段階：AI社長（CEO）の比較審理・最終決断

- **CEO裁定理由（同調排除・反対意見の採否）**: {arbitration_ruling}
- **最優先ゴール**: **{ceo_decision['primary_goal']}**
- **本日即時実行された改善リスト**:
  1. {ceo_decision['approved_actions'][0]}
  2. {ceo_decision['approved_actions'][1]}
  3. {ceo_decision['approved_actions'][2]}
  4. {ceo_decision['approved_actions'][3]}
- **次期達成ターゲット**: {ceo_decision['kpi_target']}

### 🎯 本日のサイト・記事・動画へ直結反映された具体ディレクティブ
- **最優先テーマ (`priority_niche_slug`)**: `{ceo_decision.get('execution_directives', {}).get('priority_niche_slug', '')}`
- **Webトップ＆LPキャッチコピー**: {ceo_decision.get('execution_directives', {}).get('web_hero_hook', '')}
- **無料ツール比較ページ (`free-tools.html`) リード文**: {ceo_decision.get('execution_directives', {}).get('free_tools_lead_copy', '')}
- **アフィリエイト安心ひとこと (`affiliate_cta_hook`)**: {ceo_decision.get('execution_directives', {}).get('affiliate_cta_hook', '')}
- **note記事 納得切り口**: {ceo_decision.get('execution_directives', {}).get('note_persuasion_angle', '')}
- **YouTubeショート 冒頭フック方針**: {ceo_decision.get('execution_directives', {}).get('short_opening_hook', '')}
"""
        with open(LATEST_BOARD_MD, "w", encoding="utf-8") as f:
            f.write(md_content)
        day_md_path = os.path.join(BOARD_DIR, f"day{day}_meeting.md")
        with open(day_md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        return meeting_record

