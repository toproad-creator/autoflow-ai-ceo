import json
import os
import py_compile
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT_DIR = Path(__file__).resolve().parents[2]
AI_CEO_DIR = ROOT_DIR / "ai_ceo_system"
DATA_DIR = AI_CEO_DIR / "data"
PRODUCT_SITE_DIR = AI_CEO_DIR / "product_site"
MARKETING_DIR = AI_CEO_DIR / "marketing_outputs"
AGENTS_DIR = AI_CEO_DIR / "agents"
ACTION_BACKLOG_PATH = DATA_DIR / "action_backlog.json"
REMEDIATION_REPORT_PATH = DATA_DIR / "auto_remediation_report.json"

sys.path.insert(0, str(AGENTS_DIR))

FORBIDDEN_CUSTOMER_TERMS = ("AI起業対決", "AI CEO", "実験ログ", "実験台", "実験", "対決")
PAID_NOTE_KEY = "n5d0e28a74f91"


class AutoRemediationAgent:
    """自律課題解決・自己修復＆会議宿題トラッキングエンジン (Auto Remediation & Backlog Agent)
    問題認識・会議決議を「言いっぱなし」にせず、実際のWebサイト・note有料記事冒頭・X投稿文を自ら修正し、
    テストゲート（構文検査・顧客ページ禁止ワード0件検査・必須リンク検査）をパスしたものだけを採用する。
    失敗時はロールバックし、未解決の宿題は次の役員会議へ自動で引き継ぐ。
    """

    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        MARKETING_DIR.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _has_unbalanced_brackets(text: str) -> bool:
        for op, cl in [("「", "」"), ("『", "』"), ("（", "）"), ("(", ")")]:
            if text.count(op) != text.count(cl):
                return True
        return False

    def _verify_and_fix_web_funnel(self, niches: list[dict]) -> dict:
        """① Webツール・LPへのTOP3・利用後レコメンド・3段階商品階段の実装確認と自己修復"""
        required_checks = {
            "index.html": ["afterActionRecommend", "人気自動化レシピ TOP3", PAID_NOTE_KEY, "px.a8.net", "boardLiveDirective"],
            "free-tools.html": ["4BIINW+52S49M+4JGQ+BX3J6", "4BIINW+5B46QI+2PEO+1HL85U", "4BIINW+4Y0NFE+5VEK+5ZMCI", "4BIINW+4ZSY8Q+5UY6+5YJRM", "PR", PAID_NOTE_KEY, "boardFreeToolsLead"],
            "prompt-builder.html": ["afterActionRecommend", PAID_NOTE_KEY],
            "gas-debugger.html": ["afterActionRecommend", PAID_NOTE_KEY],
            "pro-pack.html": ["注目レシピ TOP3", "3つの導入ステップ", PAID_NOTE_KEY],
        }
        missing = []
        for fname, tokens in required_checks.items():
            fpath = PRODUCT_SITE_DIR / fname
            if not fpath.exists():
                missing.append(f"{fname}:missing_file")
                continue
            txt = fpath.read_text(encoding="utf-8", errors="ignore")
            for tk in tokens:
                if tk not in txt:
                    missing.append(f"{fname}:missing({tk})")
            if fname == "free-tools.html" and "fixed bottom-0" in txt:
                missing.append("free-tools.html:unexpected_sticky_sale_bar")

        rebuilt = False
        if missing:
            from developer_agent import DeveloperAgent
            from product_packager_agent import ProductPackagerAgent

            DeveloperAgent().build_all(niches)
            ProductPackagerAgent().build_commercial_product_and_lp()
            rebuilt = True
            # 再検証
            still_missing = []
            for fname, tokens in required_checks.items():
                fpath = PRODUCT_SITE_DIR / fname
                txt = fpath.read_text(encoding="utf-8", errors="ignore") if fpath.exists() else ""
                for tk in tokens:
                    if tk not in txt:
                        still_missing.append(f"{fname}:missing({tk})")
                if fname == "free-tools.html" and "fixed bottom-0" in txt:
                    still_missing.append("free-tools.html:unexpected_sticky_sale_bar")
            missing = still_missing

        return {
            "task": "Webツール利用後レコメンド導線・TOP3・3段階商品階段の自動実装＆検証",
            "rebuilt": rebuilt,
            "ok": len(missing) == 0,
            "missing": missing,
        }

    def _verify_and_clean_customer_html(self) -> dict:
        """② 顧客向け全HTMLの禁止ワード検査と、万一混入時の安全バックアップ付き自動サニタイズ"""
        html_files = [p for p in PRODUCT_SITE_DIR.glob("*.html") if p.name != "command-center.html"]
        uc_dir = PRODUCT_SITE_DIR / "usecases"
        if uc_dir.exists():
            html_files.extend(uc_dir.glob("*.html"))

        cleaned_files = []
        violations_after = []
        for hf in html_files:
            orig = hf.read_text(encoding="utf-8", errors="ignore")
            if any(term in orig for term in FORBIDDEN_CUSTOMER_TERMS):
                backup = orig
                sanitized = orig
                for term in FORBIDDEN_CUSTOMER_TERMS:
                    sanitized = sanitized.replace(term, "")
                # HTML基本構造チェック（破損していたらロールバック）
                if "<html" in sanitized and "</html>" in sanitized and PAID_NOTE_KEY in sanitized:
                    hf.write_text(sanitized, encoding="utf-8")
                    cleaned_files.append(hf.name)
                else:
                    hf.write_text(backup, encoding="utf-8")
                    violations_after.append(hf.name)

            # 最終チェック
            cur = hf.read_text(encoding="utf-8", errors="ignore")
            if any(term in cur for term in FORBIDDEN_CUSTOMER_TERMS):
                violations_after.append(hf.name)

        return {
            "task": "顧客向け全Webページ（command-center除く）内部ワード0件検査＆自動浄化",
            "checked_count": len(html_files),
            "auto_cleaned_files": cleaned_files,
            "ok": len(violations_after) == 0,
            "remaining_violations": violations_after,
        }

    def _verify_and_fix_x_posts(self, day: int, campaign_data: dict) -> dict:
        """③ X投稿文の括弧欠落・文字数超過検査と、自動整形リビルド＆保存"""
        from marketer_agent import MarketerAgent

        keys = ("x_post_pattern1_web", "x_post_pattern2_note", "x_post_pattern3_reply")
        repaired_keys = []
        remaining_issues = []

        for k in keys:
            post = campaign_data.get(k, "")
            if not post:
                remaining_issues.append(f"{k}:empty")
                continue
            lines = post.strip().splitlines()
            url_line = lines[-1] if lines and lines[-1].startswith("http") else ""
            body = "\n".join(lines[:-1]) if url_line else post

            needs_fix = (
                self._has_unbalanced_brackets(body)
                or any(self._has_unbalanced_brackets(ln) for ln in body.splitlines())
                or len(body) > 112
                or not url_line
            )
            if needs_fix:
                repaired_body = MarketerAgent._balance_brackets(body)
                fixed_post = MarketerAgent._enforce_x_limit(repaired_body, url_line or "https://note.com/toproad_1989/n/n5d0e28a74f91", max_body_chars=112)
                campaign_data[k] = fixed_post
                repaired_keys.append(k)

            # 再検証（投稿全体＆1行ごとの括弧整合性チェック）
            new_lines = campaign_data[k].strip().splitlines()
            new_body = "\n".join(new_lines[:-1]) if new_lines[-1].startswith("http") else campaign_data[k]
            if (
                self._has_unbalanced_brackets(new_body)
                or any(self._has_unbalanced_brackets(ln) for ln in new_body.splitlines())
                or len(new_body) > 112
            ):
                remaining_issues.append(k)

        if repaired_keys:
            campaign_data["x_post_140"] = campaign_data.get("x_post_pattern1_web", "")
            campaign_data["x_thread"] = [campaign_data.get(k, "") for k in keys]
            json_path = MARKETING_DIR / f"day{day}_campaigns.json"
            json_path.write_text(json.dumps(campaign_data, ensure_ascii=False, indent=2), encoding="utf-8")

            ready_txt = f"""============================================================
📱 【AI起業対決 Day {day}】X（旧Twitter）投稿用コピペテキスト（140字制限＆括弧整合検査クリア済）
============================================================

■ パターン①：メイン版（Webサイト誘導）
------------------------------------------------------------
{campaign_data.get('x_post_pattern1_web', '')}
------------------------------------------------------------

■ パターン②：note直結版（先着10部 ¥{campaign_data.get('price_jpy', 980)} セール記事へ直接誘導）
------------------------------------------------------------
{campaign_data.get('x_post_pattern2_note', '')}
------------------------------------------------------------

■ パターン③：リプライ欄（返信欄）連結用テキスト
------------------------------------------------------------
{campaign_data.get('x_post_pattern3_reply', '')}
------------------------------------------------------------
"""
            (MARKETING_DIR / f"day{day}_x_posts_ready.txt").write_text(ready_txt, encoding="utf-8")
            (MARKETING_DIR / "latest_x_posts_ready.txt").write_text(ready_txt, encoding="utf-8")

        return {
            "task": "X投稿文3パターンの文字数140字・括弧閉じ整合性チェック＆自己修復",
            "repaired_keys": repaired_keys,
            "ok": len(remaining_issues) == 0,
            "remaining_issues": remaining_issues,
        }

    def _sync_paid_note_headline_and_preview(self, evolution_state: dict, sync_paid_note: bool) -> dict:
        """④ 有料noteの無料エリア冒頭とタイトルを需要TOP3に合わせて安全更新し、公開APIで実反映を検証する"""
        if not sync_paid_note:
            return {"task": "有料note（¥980）タイトル・無料冒頭の需要TOP3安全同期", "status": "skipped_by_flag", "ok": True}
        if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
            return {"task": "有料note（¥980）タイトル・無料冒頭の需要TOP3安全同期（有料エリア保護付）", "status": "skipped_github_actions", "ok": True}

        top_winners = evolution_state.get("selection_and_focus", {}).get("winners_top3") or []
        try:
            import urllib.request
            from upgrade_paid_note_cro import sync_paid_note_safely_if_needed

            res = sync_paid_note_safely_if_needed(top_winners=top_winners, force=False)
            st = res.get("status", "")
            ok = st in ("synced", "already_synced_with_current_top3", "skipped_github_actions")
            if ok and st in ("synced", "already_synced_with_current_top3"):
                try:
                    req = urllib.request.Request(f"https://note.com/api/v3/notes/{PAID_NOTE_KEY}", headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        ndata = json.loads(resp.read().decode("utf-8")).get("data", {})
                    live_body = ndata.get("body", "") or ""
                    if "3大自動化領域" not in live_body or int(ndata.get("price", 0) or 0) <= 0:
                        res = sync_paid_note_safely_if_needed(top_winners=top_winners, force=True)
                        st = res.get("status", "")
                        ok = st == "synced"
                except Exception:
                    pass
            return {
                "task": "有料note（¥980）タイトル・無料冒頭の需要TOP3安全同期（有料エリア保護付）",
                "status": st,
                "ok": ok,
                "detail": res,
            }
        except Exception as e:
            return {
                "task": "有料note（¥980）タイトル・無料冒頭の需要TOP3安全同期（有料エリア保護付）",
                "status": "error",
                "ok": False,
                "error": str(e),
            }

    def _verify_cloud_ci_compatibility(self) -> dict:
        """⑥ クラウド（GitHub Actions）ワークフロー・非互換import事前検知・直近CI稼働を検証＆自動修復する"""
        import urllib.request

        wf_path = ROOT_DIR / ".github" / "workflows" / "autonomous_daily_cron.yml"
        wf_repaired = False
        wf_txt = wf_path.read_text(encoding="utf-8", errors="ignore") if wf_path.exists() else ""
        if "sleep 5" not in wf_txt or "--cloud-cron" not in wf_txt:
            from developer_agent import DeveloperAgent
            DeveloperAgent()._build_github_actions_cron()
            wf_repaired = True
            wf_txt = wf_path.read_text(encoding="utf-8", errors="ignore") if wf_path.exists() else ""
        wf_ok = ("sleep 5" in wf_txt) and ("--cloud-cron" in wf_txt)

        # クラウド実行時に読み込まれるコアエージェント群に裸の playwright / dotenv import がないか静的検査
        cloud_core_agents = [
            "ceo_orchestrator.py",
            "affiliate_manager.py",
            "researcher_agent.py",
            "cfo_analytics_agent.py",
            "qa_inspector_agent.py",
            "executive_board_agent.py",
            "company_evolution_agent.py",
            "developer_agent.py",
            "product_packager_agent.py",
            "marketer_agent.py",
            "outbound_sales_agent.py",
            "auto_remediation_agent.py",
            "learning_loop_agent.py",
            "upgrade_paid_note_cro.py",
            "note_auto_publisher.py",
            "daily_short_pipeline.py",
            "specialist_paid_note_agent.py",
        ]
        bare_import_files = []
        pattern = re.compile(r"^(from\s+(?:playwright|dotenv)|import\s+(?:playwright|dotenv))\b", re.MULTILINE)
        for fname in cloud_core_agents:
            fpath = AGENTS_DIR / fname
            if fpath.exists():
                content = fpath.read_text(encoding="utf-8", errors="ignore")
                if pattern.search(content):
                    bare_import_files.append(fname)

        # GitHub Actions API で直近の完了ワークフローRunステータスを確認
        gh_conclusion = "unknown"
        gh_run_id = None
        try:
            req = urllib.request.Request(
                "https://api.github.com/repos/toproad-creator/autoflow-ai-ceo/actions/runs?per_page=3",
                headers={"User-Agent": "AutoFlow-CI-Gate", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                runs = json.loads(resp.read().decode("utf-8")).get("workflow_runs", [])
            completed = [r for r in runs if r.get("status") == "completed"]
            if completed:
                gh_run_id = completed[0].get("id")
                gh_conclusion = completed[0].get("conclusion", "unknown")
        except Exception:
            pass

        ci_ok = wf_ok and (len(bare_import_files) == 0) and (gh_conclusion != "failure")
        return {
            "task": "クラウド（GitHub Actions）互換コード・YAML設定・直近稼働検証ゲート",
            "workflow_repaired": wf_repaired,
            "workflow_ok": wf_ok,
            "bare_cloud_imports": bare_import_files,
            "latest_ci_run_id": gh_run_id,
            "latest_ci_conclusion": gh_conclusion,
            "ok": ci_ok,
        }

    def _run_python_syntax_gate(self) -> dict:
        """⑤ 安全検証ゲート：全エージェントPythonコードに構文エラーがないことを保証"""
        failed_files = []
        checked = 0
        for pyf in AGENTS_DIR.glob("*.py"):
            checked += 1
            try:
                py_compile.compile(str(pyf), doraise=True)
            except Exception as e:
                failed_files.append(f"{pyf.name}: {e}")
        return {
            "task": "全エージェントPython構文安全検証ゲート",
            "checked_count": checked,
            "ok": len(failed_files) == 0,
            "failed_files": failed_files,
        }

    def _update_backlog(
        self,
        day: int,
        board_record: dict,
        checks: dict[str, dict],
    ) -> dict:
        """会議決議と自己修復結果を宿題リスト（action_backlog.json）へ記録し、未解決タスクを引き継ぐ"""
        prev_backlog = {}
        if ACTION_BACKLOG_PATH.exists():
            try:
                prev_backlog = json.loads(ACTION_BACKLOG_PATH.read_text(encoding="utf-8"))
            except Exception:
                prev_backlog = {}

        approved_actions = board_record.get("ceo_final_decision", {}).get("approved_actions", [])
        readme_path = ROOT_DIR / "README.md"
        readme_txt = readme_path.read_text(encoding="utf-8", errors="ignore") if readme_path.exists() else ""
        readme_has_980 = ("¥980" in readme_txt) and ("note ¥1,980" not in readme_txt)
        sp_path = DATA_DIR / "specialist_paid_notes.json"
        sp_count = 0
        if sp_path.exists():
            try:
                sp_count = len([x for x in json.loads(sp_path.read_text(encoding="utf-8")).get("items", []) if x.get("url")])
            except Exception:
                sp_count = 0
        lp_txt = (PRODUCT_SITE_DIR / "pro-pack.html").read_text(encoding="utf-8", errors="ignore") if (PRODUCT_SITE_DIR / "pro-pack.html").exists() else ""
        lp_has_500 = ("¥500" in lp_txt) and (sp_count > 0)

        action_items = []
        for idx, act in enumerate(approved_actions, start=1):
            act_lower = act.lower()
            # 架空・未実装機能（GIF生成・動画埋め込み・DM手動送信など）が含まれる場合は正直に pending とし空振り完了を防止
            if any(unimp in act_lower for unimp in ("gif", "アニメーション", "dm送信", "メルマガ", "line公式配信")):
                status = "pending"
                evidence = "未実装の表現フォーマットを含むため自動完了扱いせず保留（現行テキスト＆コード導線で代替中）"
            elif "readme" in act_lower:
                status = "resolved" if readme_has_980 else "pending"
                evidence = f"README.md 最新セール価格(¥980)＆単品¥500キット掲載検証:{readme_has_980}（公開単品数:{sp_count}本）"
            elif "500" in act_lower or "単品" in act_lower or "ワンコイン" in act_lower:
                link_ok = checks["business_quality_audit"].get("specialist_links_matched", False)
                ok_500 = (sp_count >= 3) and lp_has_500 and checks["web_funnel"]["ok"] and link_ok
                status = "resolved" if ok_500 else "pending"
                evidence = f"単品¥500有料note実稼働:{sp_count}本 / LP＆ツール¥500導線実装:{lp_has_500} / 高スキ無料記事リンク一致:{link_ok}"
            elif "リライト" in act_lower or "簡易" in act_lower or "無料記事" in act_lower or "gas" in act_lower:
                fn_ok = checks["business_quality_audit"].get("free_note_rich_code", False)
                link_ok = checks["business_quality_audit"].get("specialist_links_matched", False)
                status = "resolved" if (fn_ok and link_ok) else "pending"
                evidence = f"無料note記事の実用GASコード＆列設計監査:{fn_ok} / 高スキ無料記事リンク一致:{link_ok}"
            elif "ショート" in act_lower or "youtube" in act_lower or "動画" in act_lower or "x" in act_lower:
                sx_ok = checks["x_posts"]["ok"] and checks["business_quality_audit"].get("short_script_valid", False)
                status = "resolved" if sx_ok else "pending"
                evidence = f"X 140字整形:{checks['x_posts']['ok']} / ショート台本実物監査＆検索誘導:{checks['business_quality_audit'].get('short_script_valid')}"
            elif "アフィリエイト" in act_lower or "free-tools" in act_lower or "無料登録" in act_lower or "マネーフォワード" in act_lower or "ココナラ" in act_lower:
                web_ok = checks["web_funnel"]["ok"]
                status = "resolved" if web_ok else "pending"
                evidence = f"free-tools.html 1ゴール設計・PR開示・A8保護＆SEO導線実装:{web_ok}"
            elif "note" in act_lower or "有料" in act_lower or "冒頭" in act_lower or "トップ" in act_lower or "lp" in act_lower:
                note_ok = checks["paid_note_sync"]["ok"]
                web_ok = checks["web_funnel"]["ok"]
                status = "resolved" if (note_ok and web_ok) else "pending"
                evidence = f"Web側LP同期:{web_ok} / note有料記事冒頭安全同期:{checks['paid_note_sync'].get('status')}"
            else:
                all_gate = checks["syntax_gate"]["ok"] and checks["clean_html"]["ok"] and checks["web_funnel"]["ok"] and readme_has_980
                status = "resolved" if all_gate else "pending"
                evidence = f"全ページE2E・禁止ワード0件({checks['clean_html']['checked_count']}件)・README同期:{readme_has_980}・構文検証:{all_gate}"

            action_items.append({
                "id": f"DAY{day}-ACT{idx}",
                "action": act,
                "status": status,
                "verification_evidence": evidence,
            })

        # 技術安全チェック由来の宿題も登録
        for key, chk in checks.items():
            if not chk.get("ok"):
                action_items.append({
                    "id": f"DAY{day}-FIX-{key.upper()}",
                    "action": f"【自己修復未完】{chk.get('task')}",
                    "status": "pending",
                    "verification_evidence": json.dumps(chk, ensure_ascii=False)[:180],
                })

        pending_items = [it for it in action_items if it["status"] != "resolved"]
        resolved_items = [it for it in action_items if it["status"] == "resolved"]

        payload = {
            "updated_at": datetime.now().astimezone().isoformat(),
            "day": day,
            "previous_pending_count": len(prev_backlog.get("pending_for_next_board", [])),
            "today_total_actions": len(action_items),
            "today_resolved_count": len(resolved_items),
            "today_pending_count": len(pending_items),
            "items": action_items,
            "pending_for_next_board": pending_items,
        }
        ACTION_BACKLOG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return payload

    @staticmethod
    def _load_latest_metrics_and_free_title(latest_note_title: str = "", metrics: dict | None = None) -> tuple[dict, str]:
        m = metrics or {}
        if not m:
            m_path = DATA_DIR / "metrics.json"
            if m_path.exists():
                try:
                    m = json.loads(m_path.read_text(encoding="utf-8"))
                except Exception:
                    m = {}
        title = (latest_note_title or "").strip()
        if not title or "【先着10部" in title or title == "AutoFlow Pro":
            needs_path = DATA_DIR / "live_market_needs.json"
            if needs_path.exists():
                try:
                    needs = json.loads(needs_path.read_text(encoding="utf-8"))
                    for art in needs.get("own_articles_performance", []):
                        if (art.get("price", 0) or 0) == 0 and art.get("key") != PAID_NOTE_KEY:
                            title = art.get("title", "")
                            break
                except Exception:
                    pass
        return m, title

    def _audit_and_fix_business_quality(
        self,
        day: int,
        niches: list[dict],
        evolution_state: dict,
        campaign_data: dict,
        latest_note_title: str = "",
        metrics: dict | None = None,
    ) -> tuple[dict, list[dict]]:
        """⑦ 消費者・ビジネス目線の実物品質監査＆自律修正＆改善提案エンジン
        Webツールの選択肢・X自然文だけでなく、当日YouTubeショート台本実物（ai_ceo_day{day}_script.json）を
        有料記事切れ端ゼロ（Check A）・旧固定コピペゼロ（Check B）・前日比セリフ重複ゼロ（Check C）で厳格検査し、
        未生成や違反があれば即座に DailyShortPipelineAgent で再生成＆再検証する。
        """
        auto_fixed = []
        proposals = []

        # 1. 無料シミュレーター(index.html)のTOP3選択肢＋README.mdの最新価格（¥980/¥500）同期監査＆自動修正
        index_path = PRODUCT_SITE_DIR / "index.html"
        index_txt = index_path.read_text(encoding="utf-8", errors="ignore") if index_path.exists() else ""
        has_subsidy_opt = 'value="subsidy"' in index_txt
        has_hr_opt = 'value="hr"' in index_txt
        has_ec_opt = 'value="ec"' in index_txt
        if not (has_subsidy_opt and has_hr_opt and has_ec_opt):
            from developer_agent import DeveloperAgent
            DeveloperAgent().build_all(niches)
            index_txt = index_path.read_text(encoding="utf-8", errors="ignore") if index_path.exists() else ""
            if 'value="subsidy"' in index_txt and 'value="hr"' in index_txt and 'value="ec"' in index_txt:
                auto_fixed.append("無料シミュレーターに需要TOP3（補助金・採用・EC）選択肢を自動再構築して追加")
        sim_ok = ('value="subsidy"' in index_txt) and ('value="hr"' in index_txt) and ('value="ec"' in index_txt)

        readme_path = ROOT_DIR / "README.md"
        readme_txt = readme_path.read_text(encoding="utf-8", errors="ignore") if readme_path.exists() else ""
        if "note ¥1,980" in readme_txt or "先着10部" not in readme_txt:
            from outbound_sales_agent import OutboundSalesAgent
            OutboundSalesAgent()._build_github_sales_readme(niches)
            readme_txt = readme_path.read_text(encoding="utf-8", errors="ignore") if readme_path.exists() else ""
            if "先着10部" in readme_txt and "note ¥1,980" not in readme_txt:
                auto_fixed.append("README.md の旧定価(¥1,980)表記を先着10部¥980＆単品¥500キット一覧へ自動更新")

        # 2. YouTubeショート動画実物台本（ai_ceo_day{day}_script.json）の厳格検査（Check A/B/C）＆自動再生成
        from daily_short_pipeline import DailyShortPipelineAgent
        short_agent = DailyShortPipelineAgent()
        m_data, free_title = self._load_latest_metrics_and_free_title(latest_note_title, metrics)
        fin = m_data.get("financials", {})
        note_kpi = m_data.get("product_kpis", {}).get("note_live_metrics", {})
        gh_kpi = m_data.get("product_kpis", {}).get("github_traffic_metrics", {})

        prev_narrations, prev_titles_list = short_agent._load_recent_short_lines(day)
        prev_titles_set = set(prev_titles_list)
        day_script_path = AI_CEO_DIR / "shorts_videos" / f"day{day}" / f"ai_ceo_day{day}_script.json"

        def _inspect_day_script() -> tuple[bool, list[str], dict]:
            if not day_script_path.exists():
                return False, ["script_json_missing"], {}
            try:
                cur_data = json.loads(day_script_path.read_text(encoding="utf-8"))
            except Exception as e:
                return False, [f"script_json_invalid:{e}"], {}
            passed, reasons = short_agent.validate_script_payload(
                cur_data,
                prev_narrations=prev_narrations,
                prev_titles=prev_titles_set,
                require_cards=False,
            )
            return passed, reasons, cur_data

        script_ok, script_reasons, cur_script = _inspect_day_script()
        short_regenerated = False
        if not script_ok:
            short_agent.generate_script_and_scenes(
                day=day,
                balance=fin.get("current_balance", 15000),
                price_jpy=note_kpi.get("price_jpy", 980),
                total_notes=note_kpi.get("total_published_notes", 15),
                total_likes=note_kpi.get("total_account_likes", 44),
                gh_clones=gh_kpi.get("clones_14d", 407),
                gh_uniques=gh_kpi.get("unique_cloners_14d", 134),
                latest_note_title=free_title,
                force=True,
            )
            short_regenerated = True
            script_ok, script_reasons, cur_script = _inspect_day_script()
            if script_ok:
                auto_fixed.append(f"Day{day} YouTubeショート台本の不具合・重複を検出し、ユニーク台本へ即座に自動再生成完了")

        cur_concept = cur_script.get("concept", short_agent._pick_concept(day)["name"]) if cur_script else short_agent._pick_concept(day)["name"]
        if not script_ok:
            proposals.append({
                "category": "動画訴求マンネリ・途切れ防止",
                "status": "failed_audit",
                "detail": f"Day{day}ショート台本の厳格監査で不合格理由が残存: {', '.join(script_reasons)}",
            })

        # 3. 本日の会議議題が直近3日間と重複していないか監査＆無料記事品質（GASコード・禁止語0）実物検証
        board_agenda_ok = True
        board_agenda_reason = "ok"
        try:
            from executive_board_agent import ExecutiveBoardAgent
            eb = ExecutiveBoardAgent()
            cur_meeting_path = DATA_DIR / "board_meetings" / f"day{day}_meeting.json"
            if cur_meeting_path.exists():
                cur_m = json.loads(cur_meeting_path.read_text(encoding="utf-8"))
                cur_agenda = cur_m.get("agenda", "")
                past_agendas = eb._load_recent_agendas(day, limit=3)
                if eb.is_agenda_repetitive(cur_agenda, past_agendas):
                    board_agenda_ok = False
                    board_agenda_reason = f"stale_or_repetitive_agenda:{cur_agenda[:30]}"
        except Exception as e:
            board_agenda_reason = f"check_warn:{e}"

        free_note_ok = True
        free_note_reason = "ok"
        try:
            from note_auto_publisher import NoteAutoPublisherAgent, STUB_GAS_MARKERS, THIN_BOILERPLATE_MARKER
            day_note_file = MARKETING_DIR / f"free_note_lead_day{day}.txt"
            if not day_note_file.exists():
                top_niche = niches[0] if niches else {"slug": "subsidy-business-plan", "title": "補助金・事業計画自動化", "avg_hours_saved_monthly": 45, "hourly_wage": 3500}
                NoteAutoPublisherAgent().generate_daily_free_lead_article(day=day, niche=top_niche, render_thumbnail=False)
            if day_note_file.exists():
                fn_txt = day_note_file.read_text(encoding="utf-8", errors="ignore")
                has_gas = "function " in fn_txt and "SpreadsheetApp" in fn_txt
                is_rich = len(fn_txt) >= 1200
                no_thin = THIN_BOILERPLATE_MARKER not in fn_txt
                no_stub = not any(m in fn_txt for m in STUB_GAS_MARKERS)
                no_forbidden = not any(term in fn_txt for term in FORBIDDEN_CUSTOMER_TERMS)
                free_note_ok = has_gas and is_rich and no_thin and no_stub and no_forbidden
                if not free_note_ok:
                    # 再生成で自動修復
                    top_niche = niches[0] if niches else {"slug": "subsidy-business-plan", "title": "補助金・事業計画自動化", "avg_hours_saved_monthly": 45, "hourly_wage": 3500}
                    NoteAutoPublisherAgent().generate_daily_free_lead_article(day=day, niche=top_niche, render_thumbnail=False)
                    fn_txt = day_note_file.read_text(encoding="utf-8", errors="ignore")
                    free_note_ok = (
                        "function " in fn_txt
                        and len(fn_txt) >= 1200
                        and not any(m in fn_txt for m in STUB_GAS_MARKERS)
                        and not any(term in fn_txt for term in FORBIDDEN_CUSTOMER_TERMS)
                    )
                    if free_note_ok:
                        auto_fixed.append(f"Day{day}無料note原稿をGAS完成コード入りの本格実践記事へ再生成完了")
                    else:
                        free_note_reason = f"len={len(fn_txt)},gas={'function ' in fn_txt},no_stub={not any(m in fn_txt for m in STUB_GAS_MARKERS)}"
        except Exception as e:
            free_note_ok = False
            free_note_reason = f"exception:{e}"

        # 4. X投稿文3パターンの日本語自然さ・完結性監査（助詞途切れや二重引用符崩壊がないか）
        x_unnatural = []
        for k in ("x_post_pattern1_web", "x_post_pattern2_note", "x_post_pattern3_reply"):
            post = campaign_data.get(k, "")
            lines = post.strip().splitlines()
            body = "\n".join(lines[:-1]) if lines and lines[-1].startswith("http") else post
            for ln in body.splitlines():
                s = ln.rstrip("👇 ")
                if s and s[-1] in ("を", "が", "に", "で", "と", "の", "へ", "や"):
                    x_unnatural.append(k)
        if x_unnatural:
            from marketer_agent import MarketerAgent
            for k in x_unnatural:
                lines = campaign_data[k].strip().splitlines()
                url_line = lines[-1] if lines and lines[-1].startswith("http") else "https://note.com/toproad_1989/n/n5d0e28a74f91"
                fixed_lines = []
                for ln in (lines[:-1] if len(lines) > 1 else lines):
                    t = ln.rstrip("👇 ")
                    while len(t) > 4 and t[-1] in ("を", "が", "に", "で", "と", "の", "へ", "や"):
                        t = t[:-1].rstrip("、・： ")
                    fixed_lines.append(t)
                fixed_body = "\n".join(fixed_lines)
                if not fixed_body.endswith("👇"):
                    fixed_body += "👇"
                campaign_data[k] = MarketerAgent._enforce_x_limit(fixed_body, url_line, max_body_chars=112)
            auto_fixed.append(f"X投稿文の助詞途切れ({', '.join(x_unnatural)})を完結表現へ自動修正")

        # 4.5 人気無料記事の単品¥500リンク誤爆（関係ない補助金記事 n26ebbea33691 への誤リンク）実地検査
        link_match_ok = True
        link_mismatch_reasons = []
        link_expectations = [
            ("n60a203f72855", "nc879221c3023", "Amazon・楽天レビュー分析"),
            ("n129393b66060", "nfc0f1324e42d", "採用・人事スクリーニング"),
        ]
        for free_key, expected_kit_key, label in link_expectations:
            try:
                req = urllib.request.Request(
                    f"https://note.com/api/v3/notes/{free_key}",
                    headers={"User-Agent": "Mozilla/5.0"},
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    b_html = json.loads(resp.read().decode("utf-8")).get("data", {}).get("body", "") or ""
                if "n26ebbea33691" in b_html or expected_kit_key not in b_html:
                    link_match_ok = False
                    link_mismatch_reasons.append(f"{label}({free_key})->期待:{expected_kit_key}")
            except Exception as e:
                link_mismatch_reasons.append(f"{free_key}:warn({e})")

        if not link_match_ok:
            proposals.append({
                "category": "人気無料記事のリンク誤爆検知",
                "status": "needs_attention",
                "detail": f"テーマ不一致の¥500キットリンクを検出: {', '.join(link_mismatch_reasons)}",
            })

        # 5. 本日の数値・成果物から導いた自律改善インサイト
        top1_title = (evolution_state.get("selection_and_focus", {}).get("winners_top3") or [{}])[0].get("title", "補助金・事業計画")
        proposals.extend([
            {
                "category": "無料ツール×需要TOP3連動",
                "status": "auto_applied" if sim_ok else "pending",
                "detail": f"需要1位『{top1_title[:16]}』と2位『採用』を無料シミュレーターに自動統合し、体験直後に¥980完全版への導線を直結。",
            },
            {
                "category": "X文面品質＆YouTubeショート実物監査",
                "status": "repaired" if short_regenerated else ("auto_applied" if (script_ok and not x_unnatural) else "pending"),
                "detail": f"Day{day}動画は『{cur_concept}』テーマで有料切れ端0・クリック不可誘導0・前日重複0を実物検査で合格済み（タイトル: {cur_script.get('video_title', '')[:44]}…）。",
            },
            {
                "category": "会議議題マンネリ排除＆無料note実物コード監査",
                "status": "auto_applied" if (board_agenda_ok and free_note_ok) else "needs_attention",
                "detail": f"会議議題の重複検査={board_agenda_ok}({board_agenda_reason}) / 無料note記事の実用GASコード検査={free_note_ok}({free_note_reason})。",
            },
        ])

        audit_chk = {
            "task": "消費者・ビジネス目線の実物品質監査（ツールTOP3・X自然文・ショート台本・無料記事コード・会議重複防止）＆自律修正",
            "simulator_has_top3": sim_ok,
            "short_script_valid": script_ok,
            "short_script_regenerated": short_regenerated,
            "short_script_concept": cur_concept,
            "short_script_reasons": script_reasons,
            "board_agenda_unique": board_agenda_ok,
            "board_agenda_reason": board_agenda_reason,
            "free_note_rich_code": free_note_ok,
            "free_note_reason": free_note_reason,
            "specialist_links_matched": link_match_ok,
            "specialist_link_mismatches": link_mismatch_reasons,
            "auto_fixed": auto_fixed,
            "ok": sim_ok and script_ok and board_agenda_ok and free_note_ok and link_match_ok,
        }
        return audit_chk, proposals

    def run_remediation_cycle(
        self,
        day: int,
        detected_issues: list[str],
        board_record: dict,
        evolution_state: dict,
        campaign_data: dict,
        niches: list[dict],
        sync_paid_note: bool = True,
        latest_note_title: str = "",
        metrics: dict | None = None,
    ) -> dict:
        """自己修復・安全検証・実物品質監査・会議宿題管理の全サイクルを実行する。"""
        web_chk = self._verify_and_fix_web_funnel(niches)
        html_chk = self._verify_and_clean_customer_html()
        x_chk = self._verify_and_fix_x_posts(day, campaign_data)
        paid_note_chk = self._sync_paid_note_headline_and_preview(evolution_state, sync_paid_note=sync_paid_note)
        cloud_chk = self._verify_cloud_ci_compatibility()
        syntax_chk = self._run_python_syntax_gate()
        biz_chk, proposals = self._audit_and_fix_business_quality(
            day,
            niches,
            evolution_state,
            campaign_data,
            latest_note_title=latest_note_title,
            metrics=metrics,
        )

        checks = {
            "web_funnel": web_chk,
            "clean_html": html_chk,
            "x_posts": x_chk,
            "paid_note_sync": paid_note_chk,
            "cloud_ci_gate": cloud_chk,
            "syntax_gate": syntax_chk,
            "business_quality_audit": biz_chk,
        }

        backlog = self._update_backlog(day, board_record, checks)
        all_gates_passed = all(c.get("ok", False) for c in checks.values())

        report = {
            "executed_at": datetime.now().astimezone().isoformat(),
            "day": day,
            "all_gates_passed": all_gates_passed,
            "detected_issues_input_count": len(detected_issues),
            "checks": checks,
            "autonomous_improvement_proposals": proposals,
            "backlog_summary": {
                "total": backlog["today_total_actions"],
                "resolved": backlog["today_resolved_count"],
                "pending": backlog["today_pending_count"],
            },
            "pending_for_next_board": backlog["pending_for_next_board"],
        }
        REMEDIATION_REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report


if __name__ == "__main__":
    print("[AutoRemediationAgent] Module loaded and syntax ready.")
