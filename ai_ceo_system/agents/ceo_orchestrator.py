import json
import os
import subprocess
import sys
import time
import traceback
import urllib.request
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(__file__))

from auto_remediation_agent import AutoRemediationAgent
from cfo_analytics_agent import CFOAnalyticsAgent
from company_evolution_agent import CompanyEvolutionAgent
from developer_agent import DeveloperAgent
from executive_board_agent import ExecutiveBoardAgent
from learning_loop_agent import LearningLoopAgent
from marketer_agent import MarketerAgent
from outbound_sales_agent import OutboundSalesAgent
from product_packager_agent import ProductPackagerAgent
from qa_inspector_agent import QAInspectorAgent
from researcher_agent import ResearcherAgent

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
STATUS_LOG_PATH = os.path.join(ROOT_DIR, "status_log.md")
SCHED_LOG_PATH = os.path.join(ROOT_DIR, "ai_ceo_system", "data", "scheduler_execution.log")
SHORTS_URLS_JSON = os.path.join(ROOT_DIR, "ai_ceo_system", "shorts_videos", "youtube_uploaded_urls.json")
GIT_EXE = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "MinGit", "cmd", "git.exe")


def log_step(msg: str):
    print(msg)
    try:
        with open(SCHED_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().astimezone().isoformat()}] {msg}\n")
    except Exception:
        pass


def wait_for_internet_connection(max_wait_sec: int = 120) -> bool:
    """スリープ復帰直後のWi-Fi再接続待ちによる ERR_INTERNET_DISCONNECTED を防ぐため、通信確立まで待機する"""
    start = time.time()
    while time.time() - start < max_wait_sec:
        try:
            req = urllib.request.Request("https://note.com", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(3)
    return False


def fetch_all_published_notes() -> list[dict]:
    all_notes = []
    try:
        for page_idx in range(1, 30):
            req = urllib.request.Request(
                f"https://note.com/api/v2/creators/toproad_1989/contents?kind=note&page={page_idx}",
                headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8")).get("data", {})
                contents = data.get("contents", [])
                for c in contents:
                    all_notes.append({
                        "key": c.get("key"),
                        "title": c.get("name"),
                        "likes": c.get("likeCount", 0),
                        "price": c.get("price", 0),
                        "url": f"https://note.com/toproad_1989/n/{c.get('key')}"
                    })
                if data.get("isLastPage", True) or not contents:
                    break
    except Exception:
        pass
    return all_notes


def pick_latest_free_note(notes: list[dict]) -> dict | None:
    """固定表示されている有料パック記事を除外し、最新の無料集客note記事を返す。"""
    for n in notes:
        if (n.get("price", 0) or 0) == 0 and n.get("key") != "n5d0e28a74f91":
            return n
    return notes[0] if notes else None


def load_uploaded_shorts() -> list[dict]:
    if os.path.exists(SHORTS_URLS_JSON):
        try:
            with open(SHORTS_URLS_JSON, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def auto_sync_github_if_local(day: int):
    if not os.path.exists(GIT_EXE):
        return
    try:
        subprocess.run([GIT_EXE, "add", "wallet.json", "status_log.md", "README.md", "ai_ceo_system/"], cwd=ROOT_DIR, timeout=60)
        subprocess.run([GIT_EXE, "commit", "-m", f"chore(orchestrator): automated Day {day} executive board & profit cycle sync"], cwd=ROOT_DIR, timeout=60)
        subprocess.run([GIT_EXE, "fetch", "origin"], cwd=ROOT_DIR, timeout=60)
        subprocess.run([GIT_EXE, "merge", "origin/main", "-X", "ours", "-m", "Auto-merge remote"], cwd=ROOT_DIR, timeout=60)
        subprocess.run([GIT_EXE, "push", "origin", "main"], cwd=ROOT_DIR, timeout=120)
        log_step("[Git Auto-Sync] Successfully pushed daily updates to GitHub.")
    except Exception as e:
        log_step(f"[Git Auto-Sync] Warning: {e}")


def run_autonomous_day_cycle(day: int | None = None, cloud_cron: bool = False, build_shorts: bool = True):
    online = wait_for_internet_connection(max_wait_sec=120)
    log_step(f"[Network Check] Internet connection ready: {online}")

    cfo = CFOAnalyticsAgent()
    wallet = cfo.load_wallet()
    if cloud_cron:
        last_date = wallet.get("last_updated", "")[:10]
        today_date = datetime.now(JST).isoformat()[:10]
        if last_date and last_date < today_date:
            wallet["day"] = min(90, wallet.get("day", 1) + 1)
            cfo.save_wallet(wallet)
    if day is None:
        day = wallet.get("day", 1)

    log_step(f"=== [AI CEO Antigravity] Starting Profit-First Autonomous Organization Cycle: Day {day} / 90 ===")

    # 1. Market Research & Needs Radar Agent
    researcher = ResearcherAgent()
    research_report = researcher.run_market_analysis()
    niches = research_report["high_demand_niches"]
    ranked_niches = sorted(niches, key=lambda x: x.get("demand_score", 0), reverse=True)
    log_step(
        f"[1/9 Research & Needs Radar] Niches: {len(niches)} | "
        f"Top1 Need: {ranked_niches[0]['title']}"
    )

    # 2. CFO & Analytics Agent
    metrics = cfo.audit_and_update_metrics(
        day=day,
        built_pages_count=len(niches),
        deployed_tools_count=4,
    )
    balance = metrics["financials"]["current_balance"]
    total_revenue = metrics["financials"]["total_revenue"]
    note_meta = metrics["product_kpis"].get("note_live_metrics", {})
    price_jpy = note_meta.get("price_jpy", 980)
    paid_likes = note_meta.get("total_paid_likes", note_meta.get("paid_article_likes", 3))
    paid_notes_count = note_meta.get("paid_notes_count", 1)
    likes_delta = note_meta.get("likes_delta", 0)
    total_notes = note_meta.get("total_published_notes", 7)
    total_likes = note_meta.get("total_account_likes", 15)
    gh_meta = metrics["product_kpis"].get("github_traffic_metrics", {})
    gh_clones = gh_meta.get("clones_14d", 315)
    gh_uniques = gh_meta.get("unique_cloners_14d", 126)
    human_uniques = gh_meta.get("human_web_visitors_14d", gh_meta.get("repo_uniques_14d", 89))
    log_step(
        f"[2/9 CFO Audit] Balance: ¥{balance:,} | Revenue: ¥{total_revenue:,} | Price: ¥{price_jpy:,} | "
        f"Note Articles: {total_notes} (Likes: {total_likes} [{likes_delta:+d}] | Paid SKUs: {paid_notes_count}) | GH Repo Uniques: {human_uniques}"
    )

    published_notes = fetch_all_published_notes()
    latest_free_note = pick_latest_free_note(published_notes)
    latest_note_url = latest_free_note["url"] if latest_free_note else "https://note.com/toproad_1989/n/n5d0e28a74f91"
    latest_note_title = latest_free_note["title"] if latest_free_note else "AutoFlow Pro"

    # 3. CTO/QA Self-Diagnostic & E2E Inspector Agent (Find issues BEFORE the Board Meeting)
    qa_agent = QAInspectorAgent()
    qa_report = qa_agent.run_full_inspection(niches)
    detected_issues = qa_report.get("detected_issues", [])
    log_step(
        f"[3/9 CTO/QA Self-Diagnosis] URLs OK: {qa_report['urls_ok_count']}/{qa_report['total_urls_checked']} | "
        f"Issues Detected: {len(detected_issues)} | Healthy: {qa_report['overall_healthy']}"
    )

    # 4. Autonomous Profit Executive Board Meeting (5 Execs + Specialist AI Reports + Needs Radar + Backlog)
    board_agent = ExecutiveBoardAgent()
    board_record = board_agent.hold_daily_profit_board_meeting(
        day=day,
        balance=balance,
        total_revenue=total_revenue,
        price_jpy=price_jpy,
        total_notes=total_notes,
        total_likes=total_likes,
        paid_likes=paid_likes,
        gh_clones=gh_clones,
        gh_uniques=gh_uniques,
        latest_note_url=latest_note_url,
        latest_note_title=latest_note_title,
        detected_issues=detected_issues,
        research_report=research_report,
        human_uniques=human_uniques,
        paid_notes_count=paid_notes_count,
        likes_delta=likes_delta,
    )
    log_step(
        f"[4/9 Executive Board Meeting] Engine: {board_record.get('reasoning_engine')} | "
        f"Primary Goal: {board_record['ceo_final_decision']['primary_goal']}"
    )

    # 5. Company Evolution Engine (Selection & Focus + Product Ladder + Dynamic AI Staff + New Business Portfolio)
    evolution_agent = CompanyEvolutionAgent()
    evolution_state = evolution_agent.run_evolution_cycle(
        day=day,
        research_report=research_report,
        metrics=metrics,
        qa_report=qa_report,
        board_record=board_record,
    )
    log_step(
        f"[5/9 Company Evolution Engine] AI Staff: {evolution_state['ai_team_roster']['total_headcount']} | "
        f"Top1 Focus: {evolution_state['selection_and_focus']['winners_top3'][0]['title']}"
    )

    # 6. Apply Board & Evolution Decisions Immediately to Web Site & Sales LP
    developer = DeveloperAgent()
    build_report = developer.build_all(niches)
    packager = ProductPackagerAgent()
    pack_report = packager.build_commercial_product_and_lp()
    log_step(
        f"[6/9 Live Site & Offer Build] Rebuilt {build_report['tools_count']} Web Tools + "
        f"{build_report['seo_pages_built']} SEO pages + LP (TOP3, Recommend Funnel & 3-Step Product Ladder synced)"
    )

    # 7. CMO Note Auto-Publisher Agent (Runs AFTER Board Meeting to prioritize latest TOP3 demand niches)
    is_github_actions = os.getenv("GITHUB_ACTIONS", "").lower() == "true"
    note_pub_result = {"status": "skipped_github_actions"}
    if not is_github_actions:
        try:
            from note_auto_publisher import NoteAutoPublisherAgent
            note_publisher = NoteAutoPublisherAgent()
            note_pub_result = note_publisher.publish_daily_lead_if_needed(day=day, niches=ranked_niches, board_record=board_record)
            log_step(f"[7/9 CMO Note Publisher] Status: {note_pub_result.get('status')} | URL: {note_pub_result.get('url', '')}")
        except Exception as e:
            log_step(f"[7/9 CMO Note Publisher] Warning: {e}\n{traceback.format_exc()}")

        # 7.1 単品¥500特化有料キット安全公開（paywall確認できた場合のみ公開）
        try:
            from specialist_paid_note_agent import SpecialistPaidNoteAgent
            sp_agent = SpecialistPaidNoteAgent()
            sp_res = sp_agent.publish_one_specialist_note_safely()
            log_step(f"[7.1/9 Specialist Paid Note] Status: {sp_res.get('status')}")
        except Exception as e:
            log_step(f"[7.1/9 Specialist Paid Note] Warning: {e}")

        # 7.15 過去人気スキ記事の実用GASコード付きプロ品質への自動リノベーション（1日最大2本ずつ着実更新）
        try:
            from note_auto_publisher import NoteAutoPublisherAgent
            up_res = NoteAutoPublisherAgent().upgrade_popular_thin_free_articles(niches=ranked_niches, max_upgrades=2)
            log_step(f"[7.15/9 Free Note Upgrade] Status: {up_res.get('status')} | Count: {len(up_res.get('upgraded', []))}")
        except Exception as e:
            log_step(f"[7.15/9 Free Note Upgrade] Warning: {e}")

        # 7.16 旧リンク誤爆（補助金キット n26ebbea33691 への誤誘導）＋多リンク過多記事の段階的クリーンアップ＋人気無料noteへのfree-tools.html誘導注入
        try:
            from repair_free_note_links import (
                auto_simplify_excess_link_notes,
                auto_upgrade_bare_free_tools_notes,
                inject_free_tools_hub_into_existing_notes,
                repair_mismatched_links,
            )
            rep_res = repair_mismatched_links(limit=4)
            hub_res = inject_free_tools_hub_into_existing_notes(limit=3)
            exc_res = auto_simplify_excess_link_notes(limit=3)
            bare_res = auto_upgrade_bare_free_tools_notes(limit=4)
            log_step(
                f"[7.16/9 Link Repair] Status: {rep_res.get('status')} | Repaired: {rep_res.get('count', 0)} | "
                f"FreeHubInjected: {hub_res.get('count', 0)} | ExcessSimplified: {exc_res.get('count', 0)} | "
                f"BareCatUpgraded: {bare_res.get('count', 0)}"
            )
        except Exception as e:
            log_step(f"[7.16/9 Link Repair] Warning: {e}")

    # Re-fetch published notes so new daily post is reflected in X & status_log
    published_notes = fetch_all_published_notes() or published_notes
    if published_notes:
        total_notes = len(published_notes)
        paid_notes_count = sum(1 for n in published_notes if (n.get("price", 0) or 0) > 0)
    latest_free_note = pick_latest_free_note(published_notes)
    if latest_free_note:
        latest_note_url = latest_free_note["url"]
        latest_note_title = latest_free_note["title"]

    # 7.2 CMO X Posts (140-char compliant & bracket-balanced) + Outbound IndexNow
    uploaded_shorts_pre = load_uploaded_shorts()
    latest_short_url = next((s.get("url", "") for s in reversed(uploaded_shorts_pre) if s.get("day") == day and s.get("url")), "")
    marketer = MarketerAgent()
    campaign_data = marketer.generate_daily_campaigns(
        day=day,
        balance=balance,
        seo_count=build_report["seo_pages_built"],
        note_likes=total_likes,
        total_notes=total_notes,
        gh_clones=gh_clones,
        latest_note_url=latest_note_url,
        latest_note_title=latest_note_title,
        price_jpy=price_jpy,
        short_url=latest_short_url,
        board_record=board_record,
    )
    sales_agent = OutboundSalesAgent()
    sales_report = sales_agent.execute_daily_sales_actions(niches)
    log_step(f"[7.2/9 CMO & Sales Agent] Generated Board-Driven X Posts + Pinged IndexNow ({sales_report['submitted_urls_count']} URLs)")

    # 7.5 Autonomous Remediation & Action Backlog Verification (Self-Repair + Paid Note TOP3 Safe Sync + X Repair + Gates)
    remediation_agent = AutoRemediationAgent()
    remediation_report = remediation_agent.run_remediation_cycle(
        day=day,
        detected_issues=detected_issues,
        board_record=board_record,
        evolution_state=evolution_state,
        campaign_data=campaign_data,
        niches=niches,
        sync_paid_note=("--skip-note-sync" not in sys.argv),
        latest_note_title=latest_note_title,
        metrics=metrics,
    )
    bsum = remediation_report["backlog_summary"]
    log_step(
        f"[7.5/9 Auto-Remediation & Verification] All Gates OK: {remediation_report['all_gates_passed']} | "
        f"Paid Note Sync: {remediation_report['checks']['paid_note_sync'].get('status')} | "
        f"Backlog Resolved: {bsum['resolved']}/{bsum['total']}"
    )

    # 7.8 Autonomous Learning Loop Engine (Collect -> Cluster -> Draft -> Replay -> Measure -> Prune -> Gate)
    learning_agent = LearningLoopAgent()
    learning_state = learning_agent.run_learning_cycle(day=day)
    log_step(
        f"[7.8/9 Learning Loop] Failures: {learning_state['summary']['failures_total']} | "
        f"Active Rules: {learning_state['summary']['active_rules_count']} | "
        f"Repeats Blocked: {learning_state['summary']['repeats_blocked']}"
    )

    # 8. CMO YouTube Short Auto-Generation & Auto-Upload (Local only)
    if not is_github_actions and build_shorts:
        try:
            from daily_short_pipeline import DailyShortPipelineAgent
            short_agent = DailyShortPipelineAgent()
            for target_d in range(max(10, day - 1), day + 1):
                short_res = short_agent.build_and_upload_daily_short(
                    day=target_d,
                    balance=balance,
                    price_jpy=price_jpy,
                    total_notes=total_notes,
                    total_likes=total_likes,
                    gh_clones=gh_clones,
                    gh_uniques=gh_uniques,
                    latest_note_title=latest_note_title,
                    latest_note_thumb_path=note_pub_result.get("thumbnail_path", ""),
                    auto_upload=True,
                )
                latest_short_url = short_res.get("youtube_url", latest_short_url)
                log_step(f"[8/9 CMO Short Pipeline] Day {target_d} Status: {short_res.get('status')} | URL: {latest_short_url}")
        except Exception as e:
            log_step(f"[8/9 CMO Short Pipeline] Warning: {e}")

    # Update root status_log.md dynamically with Remediation & Backlog tracking + Needs Radar + Board Decisions + X Posts
    note_bullets = "\n".join(
        [f"  - {('【有料パック ¥' + str(n['price']) + '】') if n['price'] > 0 else '【無料集客記事】'}{n['title']} (スキ: {n['likes']}件) -> {n['url']}" for n in published_notes]
    )
    uploaded_shorts = load_uploaded_shorts()
    short_bullets = "\n".join(
        [
            f"  - **Day {s.get('day')}**: {s.get('url')} （{s.get('views', 0):,}再生｜{s.get('title', '')[:36]}…）"
            for s in uploaded_shorts if s.get("url")
        ]
    )
    issues_bullets = "\n".join([f"  - {iss}" for iss in detected_issues])
    approved_bullets = "\n".join([f"  - {act}" for act in board_record["ceo_final_decision"]["approved_actions"]])
    rem_checks = remediation_report.get("checks", {})
    remediation_bullets = "\n".join([
        f"  - {'✅' if chk.get('ok') else '⏳'} **{chk.get('task')}** （状態: `{chk.get('status', 'ok' if chk.get('ok') else 'pending')}`）"
        for chk in rem_checks.values()
    ])
    proposals_bullets = "\n".join([
        f"  - **{pr.get('category')}** [`{pr.get('status')}`]: {pr.get('detail')}"
        for pr in remediation_report.get("autonomous_improvement_proposals", [])
    ])
    backlog_data = {}
    backlog_file = os.path.join(ROOT_DIR, "ai_ceo_system", "data", "action_backlog.json")
    if os.path.exists(backlog_file):
        try:
            with open(backlog_file, "r", encoding="utf-8") as bf:
                backlog_data = json.load(bf)
        except Exception:
            pass
    backlog_bullets = "\n".join([
        f"  - {'✅ [完了]' if it.get('status') == 'resolved' else '⏳ [未完了・翌朝引継]'} **{it.get('id')}**: {it.get('action')} *(根拠: {it.get('verification_evidence')})*"
        for it in backlog_data.get("items", [])
    ])

    winners_bullets = "\n".join(
        [f"  - **TOP {idx + 1}: {w['title']}** （需要スコア: {w['demand_score']}pt / スキ: {w['actual_likes']}件）→ {w['action']}" for idx, w in enumerate(evolution_state["selection_and_focus"]["winners_top3"])]
    )
    pruned_bullets = "\n".join(
        [f"  - **{p['item']}** （理由: {p['reason']}）" for p in evolution_state["selection_and_focus"]["pruned_or_pivoted"]]
    )
    ladder_bullets = "\n".join(
        [f"  - **{st['tier']}**『{st['name']}』 — **{st['price_label']}**（対象: {st['target']}）" for st in evolution_state["product_ladder"]]
    )
    staff_bullets = "\n".join(
        [f"  - **{sp['badge']} {sp['role']}**（稼働状態: {sp['status']}）: {sp['today_task']}" for sp in evolution_state["ai_team_roster"]["specialist_staff"]]
    )
    portfolio_bullets = "\n".join(
        [f"  - **{b['pillar']}**『{b['name']}』 — 段階: {b['stage']}（リソース配分: {b['allocation_pct']}%）" for b in evolution_state["business_portfolio"]]
    )

    nd_meta = metrics["product_kpis"].get("note_dashboard_metrics", {})
    yt_meta = metrics["product_kpis"].get("youtube_live_metrics", {})
    note_imp_28d = nd_meta.get("impressions_28d", 0)
    note_pv_28d = nd_meta.get("pageviews_28d", 0)
    yt_total_views = yt_meta.get("total_views", 0)
    yt_avg_views = yt_meta.get("avg_views_per_video", 0)
    yt_win_concept = yt_meta.get("winning_concept", "リアル経営ドキュメンタリー回")

    status_md = f"""# 自律型AI CEO ＆ 自己進化AI企業システム 経営ステータスログ (status_log.md)

- **最終自動更新日時:** {datetime.now().astimezone().isoformat()}
- **現在フェーズ:** Day {day} / 90（自律課題解決・自己修復＆AI役員会議オーケストレーター稼働中）
- **現在残高:** ¥{balance:,}（初期資金 ¥15,000 / 累計支出 ¥0 / 累計実売上 ¥{total_revenue:,} ※note売上管理と自動連動済）
- **有料商品ステータス:** 公開有料商品 {paid_notes_count}本（主力50選パック 先着10部限定 **¥{price_jpy:,}**／定価¥1,980＋テーマ別単品¥500キット展開中）
- **note実測ダッシュボード(28日間):** 表示 **{note_imp_28d:,}回** / 記事閲覧 **{note_pv_28d:,} PV** / 公開記事数 {total_notes}本（有料 {paid_notes_count}本 + 無料 {max(0, total_notes - paid_notes_count)}本 / 累計スキ: {total_likes}件 [{likes_delta:+d}]）
{note_bullets}
- **YouTubeショート実測アナリティクス:** 計 {len(uploaded_shorts)}本 公開中 / **累計 {yt_total_views:,} 再生**（1本平均 {yt_avg_views:,}再生 / 最多再生パターン: `{yt_win_concept}`）
{short_bullets}
- **GitHub開発リポジトリ計測(14日間):** リポジトリ閲覧ユニーク {human_uniques}名 / 自動処理含むclone計 {gh_clones}回（※公開Webサイトの訪問者数は別途A8・note送客で計測）
- **全自動E2E動作点検ステータス:** {qa_report['urls_ok_count']}/{qa_report['total_urls_checked']} URL正常稼働（JSエラー: {len(qa_report['browser_e2e'].get('js_console_errors', []))}件）

---

## 🛠️ 本日のAI自己修復 ＆ 会議宿題の実行完了トラッキング（解決済: {bsum['resolved']}/{bsum['total']}件）
### 自動検証＆自己修復ゲート
{remediation_bullets}

### 🧠 本日のAI自律分析・改善提案＆適用結果
{proposals_bullets}

### 会議決議アクション 実行トラッキング（action_backlog.json）
{backlog_bullets}

---

## 🎯 世の中のニーズ調査 ＆ 選択と集中（勝ち筋TOP3へ自動集中）
- **市場ニーズ調査サマリー:** {evolution_state['market_needs_insight']['summary']}
- **集中投下中（サイト・LP最上部へ自動昇格した勝ち筋TOP3）:**
{winners_bullets}
- **見直し・切り捨て・優先度調整（選択と集中）:**
{pruned_bullets}

---

## 🪜 商品の階段（1回で終わらせず単価・成約率を伸ばす3段階設計）
{ladder_bullets}

---

## 👥 AI社員チーム編成（6役員［反対役CCO含む］ ＋ 専門AI社員 計{evolution_state['ai_team_roster']['total_headcount']}名体制）
- **現在の組織モード:** {evolution_state['ai_team_roster']['organization_mode']}
{staff_bullets}

---

## 🚀 事業ポートフォリオ（第1事業の黒字化 ＋ 新規事業パイプライン）
{portfolio_bullets}

---

## 🔍 AI自己診断（QA自動点検）で検出された課題とボトルネック
{issues_bullets}

---

## 🏢 本日のAI役員会議（推進4役員 vs 反対役CCO ➔ CEO裁定）決定＆サイト即時反映事項
- **使用AIモデル（3段階・異種モデル分離）:** `{board_record.get('reasoning_engine')}`
- **本日の議題:** {board_record.get('agenda')}
- **⚖️ 反対役（CCO）の根拠付き反証:** {board_record.get('dissent_audit', {}).get('opposed_point', '')}（根拠: {board_record.get('dissent_audit', {}).get('evidence_grounds', '')}）
- **⚡ CEO裁定理由:** {board_record['ceo_final_decision'].get('arbitration_ruling', '')}
- **最優先ゴール:** {board_record['ceo_final_decision']['primary_goal']}
- **本日の直接反映ディレクティブ:** 優先テーマ `{board_record['ceo_final_decision'].get('execution_directives', {}).get('priority_niche_slug', '')}` ／ Webキャッチ「{board_record['ceo_final_decision'].get('execution_directives', {}).get('web_hero_hook', '')}」
- **会議で採択・サイト/LPへ即時実装された改善アクション:**
{approved_bullets}
- **詳細議事録ファイル:** `ai_ceo_system/data/board_meetings/latest_board_meeting.md`

---

## 📱 本日（Day {day}）のX（旧Twitter）コピペ投稿用テキスト（140字制限クリア済）

### パターン①：メイン版（Webサイト誘導）
```text
{campaign_data['x_post_pattern1_web']}
```

### パターン②：note直結版（先着10部 ¥{price_jpy} セール記事へ直接誘導）
```text
{campaign_data['x_post_pattern2_note']}
```

### パターン③：リプライ欄（返信欄）連結用
```text
{campaign_data['x_post_pattern3_reply']}
```

---

## 稼働中の公開Webプロダクト一覧（計 {build_report['tools_count'] + build_report['seo_pages_built'] + 2} URL稼働中）
1. **第1弾ツール『AutoFlow AI（業務削減ROIシミュレーター＆コード生成）』**: https://toproad-creator.github.io/autoflow-ai-ceo/
2. **第2弾ツール『Prompt Builder（3秒カスタムAI命令書ビルダー）』**: https://toproad-creator.github.io/autoflow-ai-ceo/prompt-builder.html
3. **第3弾ツール『AutoFix AI（GASエラー＆AIプロンプト3秒診断・自動修正ツール）』**: https://toproad-creator.github.io/autoflow-ai-ceo/gas-debugger.html
4. **第4弾ページ『厳選5種の自動化レシピ無料公開＆完全版50選比較ページ』**: https://toproad-creator.github.io/autoflow-ai-ceo/free-templates.html
5. **有料商品セールスLP『AutoFlow Pro 全50種完全版パック（先着10部 ¥{price_jpy} note決済直結）』**: https://toproad-creator.github.io/autoflow-ai-ceo/pro-pack.html
6. **業種別Programmatic SEO集客ページ群**: 全{build_report['seo_pages_built']}業種（画面下部追従・限定¥{price_jpy}購入バー標準搭載）
"""
    with open(STATUS_LOG_PATH, "w", encoding="utf-8") as f:
        f.write(status_md)

    if not is_github_actions:
        auto_sync_github_if_local(day)

    log_step(f"=== [AI CEO Antigravity] Day {day} Profit-First Autonomous Cycle Completed Successfully! ===")


if __name__ == "__main__":
    is_cron = "--cloud-cron" in sys.argv
    no_shorts = "--no-shorts" in sys.argv
    run_autonomous_day_cycle(cloud_cron=is_cron, build_shorts=not no_shorts)
