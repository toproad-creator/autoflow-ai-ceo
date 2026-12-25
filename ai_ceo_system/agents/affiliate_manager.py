import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
AFFILIATE_OFFERS_PATH = DATA_DIR / "affiliate_offers.json"
AFFILIATE_PERF_PATH = DATA_DIR / "affiliate_performance.json"

FALLBACK_AFFILIATE_PERF = {
    "synced_at": "",
    "source": "fallback",
    "period_mtd": "",
    "impressions_mtd": 0,
    "clicks_mtd": 0,
    "ctr_pct": 0.0,
    "unconfirmed_count_mtd": 0,
    "unconfirmed_revenue_jpy": 0,
    "confirmed_count_total": 0,
    "confirmed_revenue_jpy": 0,
    "qa_bot_filter_active_since": "2026-12-25",
    "diagnostic_note": "A8.net実績データが未同期のため0ベースで初期化中",
    "programs": [],
}

AFFILIATE_NOTE_CTA_LABELS = {
    "booking": "▶ 【初期費用・月額¥0〜】ネット予約受付・空き枠自動化のおすすめ公式サービスを見る（設定3分）",
    "accounting": "▶ 【無料お試し登録OK】銀行・クレカ自動連携＆確定申告の定番クラウド会計を見る",
    "ai_learning": "▶ 【参加無料】生成AIを仕事で使いこなす公式オンラインセミナー詳細を見る",
    "outsourcing": "▶ 【無料会員登録OK】実績あるプロのデザイン・動画・開発相場を比較する",
}

FALLBACK_OFFERS = [
    {
        "id": "mf_tax",
        "status": "active",
        "program_id": "s00000021185002",
        "name": "マネーフォワード クラウド確定申告",
        "category": "accounting",
        "category_tags": ["accounting", "tax", "invoice", "subsidy", "ec", "backoffice"],
        "badge": "無料お試し登録OK｜確定申告・経理自動化の定番",
        "target_persona": "領収書整理・請求書発行・確定申告・収支管理の手作業をゼロにしたい個人事業主・副業の方",
        "summary": "銀行口座やクレジットカードと自動連携し、日々の仕訳から確定申告書類の作成までクラウド上で自動化。自前でコードを保守する手間なく、まずは無料会員登録から使い勝手を試せます。",
        "diy_limit_reason": "スプレッドシート集計は自作できても、『銀行口座・クレカ明細の自動取得』『インボイス・電子帳簿保存法要件』『e-Tax確定申告書類の作成』を個人コードで保守し続けるのは困難です。そこだけは最初から無料お試しできる公式クラウド会計に任せるのが最も確実です。",
        "button_caption": "▼ 公式サイトで無料会員登録して試す",
        "raw_a8_html": (
            '<a href="https://px.a8.net/svt/ejp?a8mat=4BIINW+52S49M+4JGQ+BX3J6" rel="nofollow">'
            '自動化でカンタンに書類作成 マネーフォワード クラウド確定申告</a>\n'
            '<img border="0" width="1" height="1" src="https://www19.a8.net/0.gif?a8mat=4BIINW+52S49M+4JGQ+BX3J6" alt="">'
        ),
    },
    {
        "id": "coconala_order",
        "status": "active",
        "program_id": "s00000012624009",
        "name": "ココナラ",
        "category": "outsourcing",
        "category_tags": ["outsourcing", "design", "web", "seo", "sns", "video", "hr", "sales", "gas"],
        "badge": "無料会員登録OK｜苦手作業をプロへスポット外注",
        "target_persona": "ツール構築・Web制作・動画編集・記事作成・デザインなどを専門家に任せて本業へ集中したい方",
        "summary": "日本最大級のスキルマーケット。自分で何十時間もかけて作業する代わりに、実績あるプロを検索・比較して必要な分だけ依頼できます。会員登録・プロ検索は完全無料です。",
        "diy_limit_reason": "定型文作成はAIで自動化できても、『LPデザイン・バナー制作・動画編集・複雑なシステム構築』をゼロから自作すると何十時間も本業が止まります。無料会員登録だけでプロの実績・見積もりを比較し、苦手領域だけスポット依頼する方が圧倒的に早く回収できます。",
        "button_caption": "▼ 無料で会員登録してプロの実績・相場を見る",
        "raw_a8_html": (
            '<a href="https://px.a8.net/svt/ejp?a8mat=4BIINW+5B46QI+2PEO+1HL85U" rel="nofollow">ココナラ</a>\n'
            '<img border="0" width="1" height="1" src="https://www17.a8.net/0.gif?a8mat=4BIINW+5B46QI+2PEO+1HL85U" alt="">'
        ),
    },
    {
        "id": "dmm_ai_camp",
        "status": "active",
        "program_id": "s00000027398001",
        "name": "DMM 生成AI CAMP",
        "category": "ai_learning",
        "category_tags": ["ai", "prompt", "learning", "career", "youtube", "seo", "sns"],
        "badge": "無料セミナー予約OK｜生成AIを仕事で使いこなす",
        "target_persona": "ChatGPTや生成AIを我流ではなく体系的に学び、業務効率化や副業・キャリアに活かしたい方",
        "summary": "生成AIの活用スキルを基礎から実務レベルまで学べる実践型プログラム。まずは無料のオンラインセミナーでカリキュラムや活用事例を確認できます。",
        "diy_limit_reason": "無料プロンプトをコピペするだけでは応用が効かず、AIの進化に合わせて挫折しがちです。まずは無料セミナーでプロの実務活用法と学習ロードマップを掴むのが最短です。",
        "button_caption": "▼ 無料セミナー・詳細を確認する",
        "raw_a8_html": (
            '<a href="https://px.a8.net/svt/ejp?a8mat=4BIINW+4Y0NFE+5VEK+5ZMCI" rel="nofollow">DMM 生成AI CAMP 学び放題</a>\n'
            '<img border="0" width="1" height="1" src="https://www15.a8.net/0.gif?a8mat=4BIINW+4Y0NFE+5VEK+5ZMCI" alt="">'
        ),
    },
    {
        "id": "freee_yoyaku",
        "status": "active",
        "program_id": "s00000027339001",
        "name": "freee予約",
        "category": "booking",
        "category_tags": ["booking", "store", "salon", "reservation", "clinic"],
        "badge": "無料プランあり｜最短3分で予約ページ完成",
        "target_persona": "店舗・サロン・整体院・教室などの予約受付・リマインド・顧客台帳管理を自動化したい法人・個人事業主",
        "summary": "難しい設定やコード作成なしで、最短3分でネット予約受付ページと予約管理システムを構築可能。まずは無料プランの会員登録（アプリ導入）から使い始められます。",
        "diy_limit_reason": "GoogleフォームとGASで予約システムを自作すると、二重予約防止・キャンセル変更・時間枠管理の保守が大変です。最初から無料の公式予約システムを使う方がトラブルゼロで安全です。",
        "button_caption": "▼ 無料から使える公式ページを見る",
        "raw_a8_html": (
            '<a href="https://px.a8.net/svt/ejp?a8mat=4BIINW+4ZSY8Q+5UY6+5YJRM" rel="nofollow">無料から使える予約システム【freee予約】</a>\n'
            '<img border="0" width="1" height="1" src="https://www18.a8.net/0.gif?a8mat=4BIINW+4ZSY8Q+5UY6+5YJRM" alt="">'
        ),
    },
]

BOOKING_KEYWORDS = (
    "予約",
    "サロン",
    "医院",
    "クリニック",
    "教室",
    "整体",
    "店舗",
    "来店",
    "来院",
    "通院",
    "再来",
    "空き枠",
    "キャンセル枠",
    "line公式",
    "口コミ",
    "マップ",
    "meo",
    "booking",
    "salon",
    "clinic",
    "remind",
)

OUTSOURCING_KEYWORDS = (
    "外注",
    "クリエイター",
    "デザイン",
    "バナー",
    "動画編集",
    "発注",
    "検収",
    "相見積もり",
    "制作",
    "契約書",
    "秘密保持",
    "著作権",
    "フリーランス",
    "freelancer",
    "テロップ",
    "文字起こし",
    "ランディングページ",
    "lp制作",
    "lpデザイン",
    "競合lp",
    "-lp-",
    "広告",
    "提案書",
    "業務委託",
    "マニュアル",
    "outsourcing",
    "vendor",
)

AI_LEARNING_KEYWORDS = (
    "生成ai",
    "chatgpt",
    "プロンプト",
    "youtube",
    "動画",
    "リール",
    "sns",
    "threads",
    "seo",
    "記事",
    "日報",
    "会議",
    "議事録",
    "文字起こし",
    "要約",
    "よくある質問",
    "faq",
    "ウェビナー",
    "勉強会",
    "問い合わせ",
    "解約予兆",
    "prompt",
    "script",
)

ACCOUNTING_KEYWORDS = (
    "経理",
    "会計",
    "確定申告",
    "請求書",
    "領収書",
    "電子帳簿",
    "インボイス",
    "補助金",
    "融資",
    "収支",
    "経費",
    "仕訳",
    "交通費",
    "精算",
    "銀行",
    "振込",
    "棚卸",
    "原価",
    "accounting",
    "tax",
    "invoice",
    "subsidy",
    "receipt",
    "finance",
    "backoffice",
)


def classify_affiliate_category(slug: str = "", title: str = "") -> str:
    """テーマ(slug/title)から最適なアフィリエイトカテゴリを単一ルールで分類する。"""
    haystack = f"{slug} {title}".lower()
    if any(kw in haystack for kw in BOOKING_KEYWORDS):
        return "booking"
    if any(kw in haystack for kw in OUTSOURCING_KEYWORDS):
        return "outsourcing"
    if any(kw in haystack for kw in ACCOUNTING_KEYWORDS):
        return "accounting"
    if any(kw in haystack for kw in AI_LEARNING_KEYWORDS):
        return "ai_learning"
    return "outsourcing"


def load_affiliate_performance() -> dict:
    """保存済みのA8.net実測レポート（affiliate_performance.json）を安全に読み込む。"""
    if AFFILIATE_PERF_PATH.exists():
        try:
            data = json.loads(AFFILIATE_PERF_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                merged = dict(FALLBACK_AFFILIATE_PERF)
                merged.update(data)
                return merged
        except Exception:
            pass
    return dict(FALLBACK_AFFILIATE_PERF)


def update_affiliate_performance(
    impressions_mtd: int,
    clicks_mtd: int,
    unconfirmed_count_mtd: int,
    unconfirmed_revenue_jpy: int,
    confirmed_count_total: int,
    confirmed_revenue_jpy: int,
    programs: list[dict] | None = None,
    period_mtd: str = "",
    diagnostic_note: str = "",
    source: str = "a8_media_console_verified",
) -> dict:
    """A8.net管理画面から取得した最新の実測レポートを保存して返す。"""
    from datetime import datetime

    cur = load_affiliate_performance()
    ctr_pct = round((clicks_mtd / impressions_mtd) * 100, 2) if impressions_mtd > 0 else 0.0
    updated = dict(cur)
    updated.update({
        "synced_at": datetime.now().astimezone().isoformat(),
        "source": source,
        "period_mtd": period_mtd or cur.get("period_mtd", ""),
        "impressions_mtd": int(impressions_mtd),
        "clicks_mtd": int(clicks_mtd),
        "ctr_pct": ctr_pct,
        "unconfirmed_count_mtd": int(unconfirmed_count_mtd),
        "unconfirmed_revenue_jpy": int(unconfirmed_revenue_jpy),
        "confirmed_count_total": int(confirmed_count_total),
        "confirmed_revenue_jpy": int(confirmed_revenue_jpy),
        "diagnostic_note": diagnostic_note or cur.get("diagnostic_note", ""),
    })
    if programs is not None:
        updated["programs"] = programs
    AFFILIATE_PERF_PATH.parent.mkdir(parents=True, exist_ok=True)
    AFFILIATE_PERF_PATH.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
    return updated


def get_affiliate_note_cta_label(cat: str = "outsourcing") -> str:
    """note記事末尾で使用する、信頼感のある日本語CTAリンク文言を返す。"""
    return AFFILIATE_NOTE_CTA_LABELS.get(cat, AFFILIATE_NOTE_CTA_LABELS["outsourcing"])


def load_active_offers() -> list[dict]:
    """有効かつ広告HTMLコードが登録済みのA8.net提携案件一覧を返す。"""
    offers = []
    if AFFILIATE_OFFERS_PATH.exists():
        try:
            data = json.loads(AFFILIATE_OFFERS_PATH.read_text(encoding="utf-8"))
            offers = data.get("offers", [])
        except Exception:
            offers = []
    if not offers:
        offers = FALLBACK_OFFERS
    return [
        o for o in offers
        if o.get("status") == "active" and isinstance(o.get("raw_a8_html"), str) and o["raw_a8_html"].strip()
    ]


def a8_button_styles_css() -> str:
    """A8広告タグ自体を一切改変せずに、外側のラッパー経由で高視認ボタンとして装飾するCSS。"""
    return """
    .a8-cta-wrap { display: block; width: 100%; }
    .a8-cta-wrap a {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 100%;
      background: linear-gradient(90deg, #10b981, #34d399);
      color: #020617;
      font-weight: 900;
      font-size: 0.95rem;
      padding: 0.95rem 1.25rem;
      min-height: 3.1rem;
      border-radius: 0.75rem;
      text-decoration: none;
      text-align: center;
      line-height: 1.4;
      box-shadow: 0 4px 14px rgba(16, 185, 129, 0.3);
      transition: transform 0.15s ease, filter 0.15s ease;
    }
    .a8-cta-wrap a::after {
      content: " →";
      font-weight: 900;
    }
    .a8-cta-wrap a:hover {
      filter: brightness(1.08);
      transform: translateY(-1px);
    }
    .a8-cta-wrap img {
      width: 1px;
      height: 1px;
      border: 0;
      display: inline;
    }
"""


def pick_offers_for_topic(slug: str = "", title: str = "") -> list[dict]:
    """テーマ(slug/title)に合わせて最適な案件が先頭に来るように並び替えて返す。"""
    offers = load_active_offers()
    if len(offers) <= 1:
        return offers

    cat = classify_affiliate_category(slug=slug, title=title)
    cat_to_offer = {
        "booking": "freee_yoyaku",
        "accounting": "mf_tax",
        "ai_learning": "dmm_ai_camp",
        "outsourcing": "coconala_order",
    }
    preferred_id = cat_to_offer.get(cat, "coconala_order")

    ordered = sorted(offers, key=lambda o: 0 if o.get("id") == preferred_id else 1)
    return ordered


def render_dual_affiliate_section_html(free_tools_href: str = "free-tools.html") -> str:
    """トップページやLP向けの2列おすすめ提携サービス比較セクションを返す。"""
    offers = load_active_offers()
    if not offers:
        return ""

    cards_html = ""
    for offer in offers[:4]:
        diy_reason = offer.get("diy_limit_reason", "")
        diy_box = (
            f'<div class="bg-slate-950/80 border border-slate-800 rounded-xl p-3 mb-4">'
            f'<div class="text-[11px] font-bold text-amber-300 mb-1">💡 なぜ自作ではなく公式の無料登録がおすすめ？</div>'
            f'<p class="text-[11px] text-slate-300 leading-relaxed">{diy_reason}</p>'
            f'</div>'
            if diy_reason else ""
        )
        cards_html += f"""
        <div class="bg-slate-900/90 border border-emerald-500/35 rounded-2xl p-6 flex flex-col justify-between shadow-xl">
          <div>
            <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
              <span class="bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 text-[11px] font-bold px-2.5 py-0.5 rounded-full">{offer.get('badge', '')}</span>
              <span class="text-[10px] font-bold text-slate-400 border border-slate-700 px-2 py-0.5 rounded">PR</span>
            </div>
            <h3 class="text-lg font-extrabold text-white mb-2">{offer.get('name', '')}</h3>
            <p class="text-xs text-sky-300 font-bold mb-2">おすすめ：{offer.get('target_persona', '')}</p>
            <p class="text-xs text-slate-300 leading-relaxed mb-3">{offer.get('summary', '')}</p>
            {diy_box}
          </div>
          <div>
            <div class="text-[11px] font-bold text-emerald-300 mb-1.5">{offer.get('button_caption', '▼ 無料で試す')}</div>
            <div class="a8-cta-wrap">
              {offer['raw_a8_html']}
            </div>
          </div>
        </div>"""

    return f"""
    <!-- Affiliate Official Tools Recommendation (PR) -->
    <section class="mb-12 bg-gradient-to-br from-slate-900 via-emerald-950/25 to-slate-950 border border-emerald-500/35 rounded-2xl p-6 md:p-8 shadow-2xl">
      <div class="flex flex-wrap justify-between items-end mb-5 gap-3">
        <div>
          <span class="inline-block bg-slate-800 text-slate-200 border border-slate-600 text-[11px] font-bold px-2.5 py-0.5 rounded mb-2">【PR】提携サービスのご案内（広告を含みます）</span>
          <h2 class="text-xl md:text-2xl font-extrabold text-white">🆓 設定・プログラミング不要！無料登録からすぐ使える定番サービス</h2>
          <p class="text-xs text-slate-300 mt-1">「自分でコードを書くより、まずは無料アカウントで今日から業務をラクにしたい」という方向けの公式ツール・外注窓口です。</p>
        </div>
        <a href="{free_tools_href}" class="text-xs font-bold text-emerald-300 hover:underline shrink-0">🎯 用途別おすすめツール診断ページを見る →</a>
      </div>
      <div class="grid md:grid-cols-2 gap-5">
        {cards_html}
      </div>
    </section>"""


def render_single_topic_affiliate_card_html(
    slug: str,
    title: str,
    free_tools_href: str = "../free-tools.html",
) -> str:
    """職種別SEOページ(usecases/*.html)向けの1カードPR導線を返す。"""
    ordered = pick_offers_for_topic(slug=slug, title=title)
    if not ordered:
        return ""
    offer = ordered[0]
    cat = offer.get("category", "")
    cat_suffix = f"?cat={cat}" if cat in ("accounting", "booking", "outsourcing", "ai_learning") and "?" not in free_tools_href else ""
    diy_reason = offer.get("diy_limit_reason", "")
    diy_note = (
        f'<p class="text-[11px] text-amber-200/90 bg-slate-950/80 border border-slate-800 rounded-lg p-3 mb-4 leading-relaxed">'
        f'<strong class="text-amber-300">💡 なぜ自作ではなく公式の無料登録がおすすめ？：</strong>{diy_reason}</p>'
        if diy_reason else ""
    )
    return f"""
  <div class="bg-gradient-to-br from-slate-900 to-emerald-950/30 border border-emerald-500/40 rounded-2xl p-6 mb-6">
    <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
      <span class="bg-slate-800 text-slate-200 border border-slate-600 text-[11px] font-bold px-2.5 py-0.5 rounded">【PR】広告・提携サービスのご案内</span>
      <span class="text-xs font-bold text-emerald-300">{offer.get('badge', '')}</span>
    </div>
    <h2 class="text-lg font-extrabold text-white mt-2 mb-2">🆓 コード設定なしで今すぐ無料から使える定番サービス：{offer.get('name', '')}</h2>
    <p class="text-xs text-slate-300 leading-relaxed mb-3">{offer.get('summary', '')}</p>
    {diy_note}
    <div class="max-w-md mb-3">
      <div class="text-[11px] font-bold text-emerald-300 mb-1.5">{offer.get('button_caption', '▼ 無料で試す')}</div>
      <div class="a8-cta-wrap">
        {offer['raw_a8_html']}
      </div>
    </div>
    <div class="pt-2 border-t border-slate-800/80">
      <a href="{free_tools_href}{cat_suffix}" class="text-xs font-bold text-sky-400 hover:underline">→ 無料登録で使える他のおすすめサービスも比較してみる</a>
    </div>
  </div>"""
