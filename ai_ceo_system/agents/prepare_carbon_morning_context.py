import json
import os
import sys
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))

sys.path.insert(0, os.path.dirname(__file__))

from cfo_analytics_agent import CFOAnalyticsAgent
from executive_board_agent import ExecutiveBoardAgent
from note_auto_publisher import NoteAutoPublisherAgent
from qa_inspector_agent import QAInspectorAgent
from researcher_agent import ResearcherAgent

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def prepare_morning_context(advance_day: bool = True) -> dict:
    """毎朝 7:45 の Carbon 役員会議向けに、日付更新＋最新実測データ（note・YouTube・GitHub・QA課題）を一括収集する。"""
    cfo = CFOAnalyticsAgent()
    wallet = cfo.load_wallet()

    if advance_day:
        last_date = (wallet.get("last_updated") or "")[:10]
        today_date = datetime.now(JST).isoformat()[:10]
        if last_date and last_date < today_date:
            wallet["day"] = min(90, int(wallet.get("day", 1) or 1) + 1)
            cfo.save_wallet(wallet)

    day = int(wallet.get("day", 1) or 1)

    researcher = ResearcherAgent()
    research_report = researcher.run_market_analysis()
    niches = research_report.get("high_demand_niches", [])
    ranked_niches = sorted(niches, key=lambda x: x.get("demand_score", 0), reverse=True)

    usecases_dir = os.path.join(ROOT_DIR, "ai_ceo_system", "product_site", "usecases")
    missing_pages = [
        n for n in niches
        if n.get("slug") and not os.path.exists(os.path.join(usecases_dir, f"{n['slug']}.html"))
    ]
    if missing_pages:
        from developer_agent import DeveloperAgent
        DeveloperAgent().build_all(niches)

    metrics = cfo.audit_and_update_metrics(
        day=day,
        built_pages_count=len(niches),
        deployed_tools_count=4,
    )

    qa_report = QAInspectorAgent().run_full_inspection(niches)

    note_pub = NoteAutoPublisherAgent()
    existing_notes = note_pub.fetch_published_titles()
    existing_titles = {it.get("title", "") for it in existing_notes}
    existing_cores = {note_pub._normalize_topic_core(it.get("title", "")) for it in existing_notes if it.get("title")}
    pub_slugs_path = os.path.join(ROOT_DIR, "ai_ceo_system", "data", "published_niche_slugs.json")
    published_slugs = set()
    if os.path.exists(pub_slugs_path):
        try:
            with open(pub_slugs_path, "r", encoding="utf-8") as sf:
                published_slugs = set(json.load(sf).get("slugs", []))
        except Exception:
            published_slugs = set()

    unposted_candidates = []
    for n in ranked_niches:
        slug_val = n.get("slug", "")
        cand_core = note_pub._normalize_topic_core(n.get("title", ""))
        cand_v1 = f"【無料コピペOK】{n.get('title', '')}をAIとGASで自動化して月{n.get('avg_hours_saved_monthly', 30)}時間浮かす実践レシピ"
        if slug_val not in published_slugs and cand_core not in existing_cores and cand_v1 not in existing_titles:
            unposted_candidates.append({
                "slug": slug_val,
                "title": n.get("title"),
                "demand_score": n.get("demand_score"),
                "avg_hours_saved_monthly": n.get("avg_hours_saved_monthly"),
            })
        if len(unposted_candidates) >= 8:
            break

    board_agent = ExecutiveBoardAgent()
    recent_agendas = board_agent._load_recent_agendas(day, limit=5)

    p_kpis = metrics.get("product_kpis", {})
    note_live = p_kpis.get("note_live_metrics", {})

    summary = {
        "day": day,
        "today_date": datetime.now().astimezone().isoformat(),
        "financials": metrics.get("financials", {}),
        "note_live_summary": {
            "total_published_notes": note_live.get("total_published_notes", 0),
            "total_account_likes": note_live.get("total_account_likes", 0),
            "likes_delta": note_live.get("likes_delta", 0),
            "paid_notes_count": note_live.get("paid_notes_count", 0),
            "total_paid_likes": note_live.get("total_paid_likes", 0),
            "paid_notes_list": note_live.get("paid_notes_list", []),
            "top_liked_free_notes": note_live.get("top_liked_free_notes", [])[:3],
        },
        "note_dashboard_metrics": p_kpis.get("note_dashboard_metrics", {}),
        "youtube_live_metrics": {
            "videos_count": p_kpis.get("youtube_live_metrics", {}).get("videos_count", 0),
            "total_views": p_kpis.get("youtube_live_metrics", {}).get("total_views", 0),
            "total_likes": p_kpis.get("youtube_live_metrics", {}).get("total_likes", 0),
            "avg_views_per_video": p_kpis.get("youtube_live_metrics", {}).get("avg_views_per_video", 0),
            "winning_concept": p_kpis.get("youtube_live_metrics", {}).get("winning_concept", ""),
            "latest_3_videos": [
                v for v in (p_kpis.get("youtube_live_metrics", {}).get("top_videos") or [])[:3]
            ],
        },
        "github_traffic_metrics": p_kpis.get("github_traffic_metrics", {}),
        "market_summary": (research_report.get("live_needs_radar") or {}).get("market_summary", ""),
        "detected_issues": qa_report.get("detected_issues", []),
        "recent_agendas": recent_agendas,
        "unposted_candidate_niches_top8": unposted_candidates,
    }
    return summary


if __name__ == "__main__":
    no_adv = "--no-day-advance" in sys.argv
    res = prepare_morning_context(advance_day=not no_adv)
    print(json.dumps(res, ensure_ascii=False, indent=2))
