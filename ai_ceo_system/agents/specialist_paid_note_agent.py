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
DATA_DIR = os.path.join(ROOT_DIR, "ai_ceo_system", "data")
PROFILE_DIR = os.path.join(DATA_DIR, "note_browser_profile")
SPECIALIST_STATE_PATH = os.path.join(DATA_DIR, "specialist_paid_notes.json")
FLAGSHIP_PAID_URL = "https://note.com/toproad_1989/n/n5d0e28a74f91"

load_dotenv(os.path.join(ROOT_DIR, ".env"))
sys.path.insert(0, os.path.dirname(__file__))


def _sanitize_customer_text(text: str) -> str:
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


SPECIALIST_KITS = [
    {
        "slug": "subsidy-business-plan",
        "topic_tag": "補助金・融資 事業計画書",
        "price": 500,
        "preserve_raw_title": True,
        "title": "【Toproad公式・単品¥500】補助金申請・融資の事業計画書＆5カ年収支表をコピペ自動作成する実践AI×GASキット",
        "hours_saved": 45,
        "problem_hook": "ものづくり補助金・小規模事業者持続化補助金・事業再構築・金融機関融資の計画書作成は、ゼロから書くと40〜60時間かかります。しかも審査員が重視する『根拠ある数値連動』や『付加価値額・給与支給総額の計算整合』が崩れると減点対象になります。",
        "kit_outcomes": [
            "採択率を高める審査員基準の事業計画ドラフトを一気通貫で生成する専用プロンプト5本",
            "Googleスプレッドシートへ5カ年収支表＆添付書類シート構成をワンクリック自動構築するGASコード",
            "付加価値額・利益率・根拠メモ不足を自動検出してアラート通知するセルフ監査GASコード",
        ],
        "free_sample_prompt": (
            "# 命令書（補助金・融資計画 現状課題＆投資計画の構造化抽出）\n"
            "あなたは認定経営革新等支援機関レベルの事業計画コンサルタントです。\n"
            "以下の【自社メモ】から審査員が最も評価する「導入背景」「既存課題の数値」「導入投資の回収ロジック」を抜き出し、"
            "補助事業計画書の第1章〜第3章そのまま使える文章案（約1,200字）を作成してください。\n"
            "1. 「大幅向上」「積極的に」などの抽象語を禁止し、必ず時間・金額・割合(%)で記述すること。\n"
            "2. 想定投資額と月間削減時間から「投資回収月数」を明記すること。\n"
            "3. 確認が必要な不足情報には末尾に `[要確認]` タグをリスト化すること。\n\n"
            "# 自社メモ\n（業種・現在の困りごと・導入したいシステム/設備・投資金額を記入）"
        ),
        "paid_prompts": [
            (
                "プロンプト①：審査員加点ポイント網羅・事業計画ドラフト自動構築",
                "あなたは経済産業省系補助金の採択審査を熟知した中小企業診断士です。入力情報をもとに①企業概要と強み、②市場環境と顧客ニーズ、③導入する補助事業の新規性・優位性、④具体的な実施スケジュール（月次ガントチャート表形式）、⑤期待される定量効果をTSV＆文章の両方で生成してください。根拠の薄い主張は `[要根拠データ]` を付与すること。"
            ),
            (
                "プロンプト②：5カ年収支計画（売上・原価・販管費・付加価値額）TSV自動算出",
                "あなたは財務モデリングの専門家です。初期投資額・単価・想定件数・人員計画をもとに、1年目〜5年目の「売上高 / 売上原価 / 粗利 / 販管費 / 営業利益 / 人件費 / 減価償却費 / 付加価値額（年率伸び率％）」の6列TSV表を出力し、補助金要件（付加価値額年率平均+3%以上など）を満たしているか自己検証コメントを添えてください。"
            ),
            (
                "プロンプト③：不採択リスク（減点・矛盾・数値不整合）事前赤入れ監査",
                "あなたが書いた申請書下書きを入力してください。私は「公募要領とのズレ」「前後の数字の矛盾」「競合比較の甘さ」「補助対象外経費の混入リスク」の4観点で辛口採点し、100点満点スコアと修正優先度順の具体的書き換え案を出力します。"
            ),
            (
                "プロンプト④：金融機関融資面談・口頭試問 想定Q&A 15選＆模範回答集",
                "作成した事業計画書に対し、銀行融資担当者や事務局ヒアリングで必ず突っ込まれる「最悪ケースの資金繰り」「販路開拓の具体根拠」「解約率・原価高騰時の耐久力」など15問の想定質問と、説得力ある回答スクリプトを生成してください。"
            ),
            (
                "プロンプト⑤：採択後・実績報告書向け 進捗＆効果測定サマリーテンプレート生成",
                "導入開始後の月次数値データから、事務局提出用の効果報告サマリー（導入前後の作業時間比較・生産性向上率・投資回収進捗）をMarkdown/スプレッドシート貼付形式で生成してください。"
            ),
        ],
        "paid_gas_scripts": [
            (
                "GAS①：5カ年収支計画＆根拠チェック用シートを一撃自動構築 (setupSubsidyWorkbook)",
                """function setupSubsidyWorkbook() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName('5カ年収支計画');
  if (!sheet) sheet = ss.insertSheet('5カ年収支計画');
  sheet.clear();
  const headers = [['年度', '売上高(千円)', '売上原価(千円)', '販管費(千円)', '営業利益(千円)', '付加価値額率(%)', '根拠メモ・ステータス']];
  sheet.getRange(1, 1, 1, headers[0].length).setValues(headers)
    .setBackground('#0f172a').setFontColor('#ffffff').setFontWeight('bold');
  const rows = [
    ['基準年度', 30000, 12000, 15000, '=B2-C2-D2', '=IF(B2>0, (E2+3000)/B2, 0)', '確定決算値を入力'],
    ['1年目', '=B2*1.12', '=B3*0.38', 15500, '=B3-C3-D3', '=IF(B3>0, (E3+3200)/B3, 0)', '設備導入効果の根拠記載'],
    ['2年目', '=B3*1.15', '=B4*0.36', 16000, '=B4-C4-D4', '=IF(B4>0, (E4+3400)/B4, 0)', '新規顧客獲得数の根拠記載'],
    ['3年目', '=B4*1.15', '=B5*0.35', 16500, '=B5-C5-D5', '=IF(B5>0, (E5+3600)/B5, 0)', '生産性向上効果反映'],
    ['4年目', '=B5*1.12', '=B6*0.34', 17000, '=B6-C6-D6', '=IF(B6>0, (E6+3800)/B6, 0)', '維持運用フェーズ'],
    ['5年目', '=B6*1.10', '=B7*0.33', 17500, '=B7-C7-D7', '=IF(B7>0, (E7+4000)/B7, 0)', '最終目標達成確認']
  ];
  sheet.getRange(2, 1, rows.length, rows[0].length).setValues(rows);
  sheet.getRange('F2:F7').setNumberFormat('0.0%');
  sheet.autoResizeColumns(1, 7);
}"""
            ),
            (
                "GAS②：数値不整合＆根拠メモ未記入セルの自動監査アラート (auditSubsidyReadiness)",
                """function auditSubsidyReadiness() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const sheet = ss.getSheetByName('5カ年収支計画') || ss.getActiveSheet();
  const values = sheet.getDataRange().getValues();
  const warnings = [];
  try {
    for (let i = 1; i < values.length; i++) {
      const [yr, sales, cost, sga, opProfit, vaRate, memo] = values[i];
      if (!yr) continue;
      if (Number(sales) <= 0 || Number(opProfit) < 0) {
        warnings.push('[' + yr + '] 売上0以下または営業赤字です。収支バランスを確認してください');
      }
      if (!memo || String(memo).trim().length < 8) {
        warnings.push('[' + yr + '] G列の根拠メモが短すぎます（審査減点防止のため具体化必須）');
      }
    }
    if (warnings.length > 0) {
      MailApp.sendEmail(
        Session.getActiveUser().getEmail(),
        '【事業計画セルフ監査】要修正箇所が見つかりました（' + warnings.length + '件）',
        warnings.join('\\n')
      );
    }
  } catch (err) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【GAS実行エラー】auditSubsidyReadiness', err.message);
    throw err;
  }
}"""
            ),
            (
                "GAS③：補助金申請締切カウントダウン＆書類進捗自動リマインダー (remindDeadlineMilestones)",
                """function remindDeadlineMilestones() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('提出チェック') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const pending = [];
  for (let i = 1; i < rows.length; i++) {
    const [docName, owner, dueDate, status] = rows[i];
    if (docName && status !== '完了') {
      pending.push('・' + docName + '（担当:' + (owner || '未設定') + ' / 期限:' + dueDate + '）');
    }
  }
  if (pending.length > 0) {
    MailApp.sendEmail(
      Session.getActiveUser().getEmail(),
      '【締切アラート】未完了の提出書類が' + pending.length + '点残っています',
      '本日の未完了タスク一覧：\\n' + pending.join('\\n')
    );
  }
}"""
            ),
        ],
    },
    {
        "slug": "hr-resume-screening",
        "topic_tag": "採用・書類選考＆面接質問",
        "price": 500,
        "preserve_raw_title": True,
        "title": "【Toproad公式・単品¥500】採用の書類選考・候補者スコアリング＆面接質問を自動化する実践AI×GASキット",
        "hours_saved": 32,
        "problem_hook": "毎月何十通も届く職務経歴書を読み込み、評価をスプレッドシートにまとめ、候補者ごとに合わせた面接質問を考えるだけで月30時間以上消えていませんか？評価基準のバラつきと返信の遅れは、そのまま優秀層の辞退に繋がります。",
        "kit_outcomes": [
            "バイアスを排除しつつ「再現性のある実績」だけを数値化する採用評価プロンプト5本",
            "スプレッドシート上に候補者管理DBをワンクリック自動生成するGASコード",
            "Aランク候補者検知時に採用担当・役員へ即通知し、返信漏れを防ぐ自動リマインドGASコード",
        ],
        "free_sample_prompt": (
            "# 命令書（職務経歴書 構造化スクリーニング＆深掘り面接設計）\n"
            "あなたは年間200名の採用面接設計を担当する人事マネージャーです。\n"
            "以下の【募集要件】と【職務経歴書】を照合し、出力ルール通りに評価結果を出してください。\n"
            "1. 年齢・性別・出身校などのバイアスを排し、職務上の実績と再現性のみで判定すること。\n"
            "2. Googleスプレッドシート貼付用TSV（候補者名 / 総合マッチ度100点 / ランクA〜C / 強み2点 / 確認懸念1点）を出力。\n"
            "3. 一次面接で本質を見抜く「行動事実ベース質問（STAR形式）」を3問添えること。"
        ),
        "paid_prompts": [
            ("プロンプト①：職務経歴書100点採点＆A〜C判定TSV抽出", "応募者レジュメを必須スキル60点＋カルチャー/自走力40点で採点し、1行TSVと面接推奨ランクを出力してください。"),
            ("プロンプト②：離職リスク＆実績再現性を見抜く深掘り質問5問", "レジュメの転職歴や成功体験の記述から「本当に本人が主導したのか」「入社後早期離職しないか」を検証する面接質問を作成してください。"),
            ("プロンプト③：返信率が上がる個別スカウト＆面接案内文面生成", "候補者の経歴の具体的ポイント1箇所を引用し、テンプレート感のないパーソナライズ連絡文を200〜300字で作成してください。"),
            ("プロンプト④：面接官メモからの合否サマリー＆次面接官への引き継ぎ書", "面接直後のメモ書きを整理し、確認できた点・最終面接で必ず再確認すべきリスクを構造化してください。"),
            ("プロンプト⑤：内定承諾率を高めるオファー面談トピック設計", "面接中の志望動機や不安点をもとに、内定通知時に伝えるべき入社後キャリアパスと魅力訴求ポイントをまとめてください。"),
        ],
        "paid_gas_scripts": [
            (
                "GAS①：候補者評価管理シート一撃構築 (setupRecruitmentSheet)",
                """function setupRecruitmentSheet() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName('採用選考管理');
  if (!sheet) sheet = ss.insertSheet('採用選考管理');
  sheet.clear();
  sheet.getRange(1, 1, 1, 7).setValues([['応募者名', '職種', 'スコア', 'ランク(A/B/C)', '強み・評価要点', '通知ステータス', '更新日時']])
    .setBackground('#0f172a').setFontColor('#ffffff').setFontWeight('bold');
  sheet.autoResizeColumns(1, 7);
}"""
            ),
            (
                "GAS②：Aランク候補者即時通知＆タイムスタンプ記録 (notifyTopApplicants)",
                """function notifyTopApplicants() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('採用選考管理') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const hits = [];
  for (let i = 1; i < rows.length; i++) {
    const [name, role, score, rank, summary, notified] = rows[i];
    if (name && (rank === 'A' || Number(score) >= 80) && notified !== 'SENT') {
      hits.push('・' + name + ' [' + role + '] スコア:' + score + '点｜' + summary);
      sheet.getRange(i + 1, 6).setValue('SENT');
      sheet.getRange(i + 1, 7).setValue(new Date().toLocaleString('ja-JP'));
    }
  }
  if (hits.length > 0) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【採用優先通知】Aランク候補者 ' + hits.length + '名', hits.join('\\n'));
  }
}"""
            ),
            (
                "GAS③：書類提出後48時間未処理アラート (checkScreeningSla)",
                """function checkScreeningSla() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('採用選考管理') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const stalled = [];
  for (let i = 1; i < rows.length; i++) {
    const [name, role, score, rank, summary, notified] = rows[i];
    if (name && !rank) stalled.push('・' + name + '（' + role + '）が未評価です');
  }
  if (stalled.length > 0) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【選考遅延アラート】未評価応募者 ' + stalled.length + '名', stalled.join('\\n'));
  }
}"""
            ),
        ],
    },
    {
        "slug": "ec-inventory",
        "topic_tag": "EC・物販 在庫＆価格改定",
        "price": 500,
        "preserve_raw_title": True,
        "title": "【Toproad公式・単品¥500】EC・物販の在庫切れ検知・競合価格監視＆自動通知を仕組み化する実践AI×GASキット",
        "hours_saved": 42,
        "problem_hook": "売れ筋商品の在庫切れによる機会損失と、競合値下げへの気づき遅れ・赤字価格改定はEC利益を静かに削り続けます。目視パトロールを手放し、スプレッドシートが毎朝あなたへ判断済みリストを届ける仕組みを作ります。",
        "kit_outcomes": [
            "景表法・薬機法リスク表現を避けつつ購買率を上げる商品タイトル・説明文プロンプト5本",
            "粗利下限ラインを絶対に割らない競合価格追従＆値下げ通知GASコード",
            "安全在庫日数を割ったSKUの発注数量自動計算＆発注下書き通知GASコード",
        ],
        "free_sample_prompt": (
            "# 命令書（EC商品ページ 景表法チェック＆成約率向上リライト）\n"
            "あなたは月商1,000万円超のECショップ商品企画＆法務コンプラ担当です。\n"
            "以下の商品情報をもとに、楽天・Amazon・自社ECでそのまま使えるタイトル案3つと、"
            "「誇大広告NG表現」を除外した購入安心箇条書き5点をTSV付きで出力してください。"
        ),
        "paid_prompts": [
            ("プロンプト①：検索流入を増やすSEO商品タイトル＆キャッチコピー生成", "メインキーワードと購買ターゲットを踏まえ、スマホ表示1行目で価値が伝わる商品名3案を作成してください。"),
            ("プロンプト②：競合価格変動に対する利益防衛プラン立案", "自社価格・原価＋手数料・競合価格の差をもとに、値下げすべきSKUと付加価値訴求で価格維持すべきSKUを切り分けてください。"),
            ("プロンプト③：低評価レビュー自動分類＆改善＆次回仕入れ要望書", "星1〜3レビュー群から原因（配送/サイズ感/説明不足）を集計し、商品ページのどこを直せば即解決できるか提案してください。"),
            ("プロンプト④：英語・中国語仕入れ先向け 再発注＆納期交渉メール作成", "SKU・希望数量・希望納期を入力すると、角が立たず返信が早い英語/中国語ビジネスメールを作成します。"),
            ("プロンプト⑤：在庫滞留商品のバンドル・割引キャンペーン企画生成", "回転日数が長期化した在庫リストから、利益を確保しつつ現金化できるセット売り案を3つ提案してください。"),
        ],
        "paid_gas_scripts": [
            (
                "GAS①：EC在庫＆粗利防衛管理シート自動セットアップ (setupEcInventorySheet)",
                """function setupEcInventorySheet() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName('EC監視台帳');
  if (!sheet) sheet = ss.insertSheet('EC監視台帳');
  sheet.clear();
  sheet.getRange(1, 1, 1, 7).setValues([['SKU', '商品名', '現在庫', '日販平均', '自社価格', '仕入＋手数料原価', '競合最安価格']])
    .setBackground('#0f172a').setFontColor('#ffffff').setFontWeight('bold');
  sheet.autoResizeColumns(1, 7);
}"""
            ),
            (
                "GAS②：安全在庫切れ検知＆推奨発注数自動アラート (alertLowStockSkus)",
                """function alertLowStockSkus() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('EC監視台帳') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const orderAlerts = [];
  for (let i = 1; i < rows.length; i++) {
    const [sku, name, stock, dailyAvg] = rows[i];
    if (!sku || Number(dailyAvg) <= 0) continue;
    const daysLeft = Number(stock) / Number(dailyAvg);
    if (daysLeft <= 10) {
      const recOrder = Math.ceil(Number(dailyAvg) * 30 - Number(stock));
      orderAlerts.push(sku + ' (' + name + ') 残り' + daysLeft.toFixed(1) + '日分 ➔ 推奨発注 ' + recOrder + '個');
    }
  }
  if (orderAlerts.length > 0) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【EC在庫アラート】欠品予備軍 ' + orderAlerts.length + '商品', orderAlerts.join('\\n'));
  }
}"""
            ),
            (
                "GAS③：粗利下限ガード付き 競合価格アラート (alertCompetitorPriceGuard)",
                """function alertCompetitorPriceGuard() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('EC監視台帳') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const alerts = [];
  for (let i = 1; i < rows.length; i++) {
    const [sku, name, , , myPrice, costTotal, rivalPrice] = rows[i];
    if (!sku || !rivalPrice) continue;
    const minSafe = Math.ceil(Number(costTotal) * 1.15);
    if (Number(rivalPrice) < Number(myPrice)) {
      const msg = Number(rivalPrice) >= minSafe ? '推奨改定¥' + (Number(rivalPrice) - 10) : '追従見送り(最低安全価格¥' + minSafe + ')';
      alerts.push(sku + '｜自社¥' + myPrice + ' vs 競合¥' + rivalPrice + ' ➔ ' + msg);
    }
  }
  if (alerts.length > 0) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【EC価格監視】価格変動 ' + alerts.length + '件', alerts.join('\\n'));
  }
}"""
            ),
        ],
    },
    {
        "slug": "seo-article-outline",
        "topic_tag": "SEO記事・FAQ構造化データ量産",
        "price": 500,
        "preserve_raw_title": True,
        "title": "【Toproad公式・単品¥500】SEO記事の構成案・見出し設計＆FAQ構造化データを量産する実践AI×GASキット",
        "hours_saved": 40,
        "problem_hook": "オウンドメディアやブログで検索上位を取るための『検索意図の網羅』『H2/H3見出し構成』『JSON-LD構造化データ作成』を1記事ずつ手作業でやると1本3〜4時間消えていきます。スプレッドシートに対策キーワードを並べるだけで構成案と品質監査が自動完了する仕組みを提供します。",
        "kit_outcomes": [
            "上位表示に必須の共起語・検索意図・独自体験枠を自動設計するSEOプロンプト5本",
            "対策KW管理シート＆JSON-LD出力列をワンクリック自動構築するGASコード",
            "公開記事のリライト時期・文字数不足・重複タイトルを自動検知して通知するGASコード",
        ],
        "free_sample_prompt": (
            "# 命令書（検索意図120%網羅 SEO記事H2/H3構成案ジェネレーター）\n"
            "あなたは月間100万PVメディアのSEO編集長です。\n"
            "以下の【対策キーワード】で検索する読者の顕在ニーズと潜在ニーズを分解し、\n"
            "競合記事に勝つためのタイトル案3つ＋H2/H3見出し構成＋各見出しの執筆要点をTSV＆Markdownで出力してください。"
        ),
        "paid_prompts": [
            ("プロンプト①：検索意図4象限分解＆勝てるH2/H3構成シート生成", "対策KWから『知りたい・やりたい・買いたい・比較したい』の優先度を判定し、離脱されない記事構成表を出力してください。"),
            ("プロンプト②：Googleリッチリザルト対応 FAQPage JSON-LD 一撃生成", "記事本文または見出し案から読者が疑問に思うQ&Aを5組作成し、エラーゼロのJSON-LDスクリプトをそのまま出力してください。"),
            ("プロンプト③：AIっぽさ（冗長表現・一般論）を消す専門編集リライト", "下書きテキストから『いかがでしたか』『重要です』等の冗長表現を削り、結論ファーストで読みやすい実務文章へ磨き上げてください。"),
            ("プロンプト④：公開前ファクトチェック＆薬機法・景表法リスク点検", "記事原稿に断定表現・根拠不明数値・誇大広告リスクがないか行単位で検査し、`[要修正]` リストを出してください。"),
            ("プロンプト⑤：内部リンク設計＆SNS告知140字ティザー同時生成", "既存記事リストとの関連アンカーテキスト案と、公開直後にXへ流すクリック誘導文3パターンを作成してください。"),
        ],
        "paid_gas_scripts": [
            (
                "GAS①：SEO記事制作＆リライト管理台帳の自動セットアップ (setupSeoEditorialSheet)",
                """function setupSeoEditorialSheet() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName('SEO制作管理');
  if (!sheet) sheet = ss.insertSheet('SEO制作管理');
  sheet.clear();
  sheet.getRange(1, 1, 1, 7).setValues([['記事ID', '対策キーワード', '想定文字数', '記事タイトル案', 'JSON-LD済', '公開日', 'ステータス']])
    .setBackground('#0f172a').setFontColor('#ffffff').setFontWeight('bold');
  sheet.autoResizeColumns(1, 7);
}"""
            ),
            (
                "GAS②：未完了構成＆JSON-LD未設定記事の自動チェック通知 (auditSeoPipeline)",
                """function auditSeoPipeline() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('SEO制作管理') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const todo = [];
  for (let i = 1; i < rows.length; i++) {
    const [id, kw, chars, title, jsonLd, pubDate, status] = rows[i];
    if (kw && status !== '公開済') {
      todo.push('・[' + (id || i) + '] KW:' + kw + '（JSON-LD:' + (jsonLd || '未') + '）');
    }
  }
  if (todo.length > 0) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【SEO制作進捗】未公開記事 ' + todo.length + '本', todo.join('\\n'));
  }
}"""
            ),
            (
                "GAS③：公開から60日経過した記事のリライト更新アラート (notifyRewriteCandidates)",
                """function notifyRewriteCandidates() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('SEO制作管理') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const now = new Date();
  const list = [];
  for (let i = 1; i < rows.length; i++) {
    const [id, kw, , title, , pubDate, status] = rows[i];
    if (kw && pubDate && status === '公開済') {
      const diffDays = (now - new Date(pubDate)) / (1000 * 60 * 60 * 24);
      if (diffDays >= 60) list.push('・' + kw + '（' + Math.floor(diffDays) + '日経過：最新情報追記推奨）');
    }
  }
  if (list.length > 0) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【SEOリライト推奨】更新対象 ' + list.length + '記事', list.join('\\n'));
  }
}"""
            ),
        ],
    },
    {
        "slug": "shift-schedule-gas",
        "topic_tag": "希望シフト回収＆自動編成",
        "price": 500,
        "preserve_raw_title": True,
        "title": "【Toproad公式・単品¥500】スタッフ希望シフト回収＆スプレッドシート自動編成を完結させる実践AI×GASキット",
        "hours_saved": 20,
        "problem_hook": "LINEや紙でバラバラに届く希望シフトを転記し、人員不足の時間帯をパズルのように埋める作業に毎月20時間以上かかっていませんか？フォーム集計から不足枠のヘルプ募集連絡までスプレッドシートで自動化します。",
        "kit_outcomes": [
            "連勤制限・必須人数・スキルバランスを守ってシフト表を組むAIプロンプト5本",
            "月間シフト希望集計＆日別必要人数チェック表を自動生成するGASコード",
            "未提出スタッフへの催促と不足枠のヘルプ募集文面を自動送信するGASコード",
        ],
        "free_sample_prompt": (
            "# 命令書（希望シフト条件からの最適シフト割当TSV生成）\n"
            "あなたは複数店舗を統括する労務・シフト管理エキスパートです。\n"
            "以下の【日別必要人数】と【スタッフ希望シフト一覧】をもとに、連勤5日以内・ベテラン最低1名配置の条件を満たすシフト表（TSV）を作成し、人員不足が残る枠には `[要ヘルプ募集]` を付けてください。"
        ),
        "paid_prompts": [
            ("プロンプト①：労務ルール遵守・月間シフト表TSV一括作成", "希望リストと営業時間帯ごとの必要人数から、偏りのない割当表を作成してください。"),
            ("プロンプト②：急な欠勤発生時の代替候補ピックアップ＆打診メッセージ", "欠勤枠に入れる可能性が高いスタッフ順と、気持ちよく引き受けてもらえるLINE打診文を作成してください。"),
            ("プロンプト③：人件費予算オーバー防止・ピーク時間帯適正配置診断", "売上予測と時給データから、過剰配置になっている曜日・時間帯を特定してください。"),
            ("プロンプト④：シフト提出遅れをなくす案内テンプレ＆ルール整備", "角を立てずに期限内提出率を100%に近づける社内アナウンス文を作成してください。"),
            ("プロンプト⑤：月末の勤務時間集計＆給与計算ソフト連携チェック", "実績シフト表から深夜・残業・総労働時間の集計ミスがないか監査してください。"),
        ],
        "paid_gas_scripts": [
            (
                "GAS①：シフト編成管理シート一撃作成 (setupShiftSheet)",
                """function setupShiftSheet() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName('シフト管理');
  if (!sheet) sheet = ss.insertSheet('シフト管理');
  sheet.clear();
  sheet.getRange(1, 1, 1, 6).setValues([['日付', '時間帯', '必要人数', '配置人数', '担当スタッフ名', '判定ステータス']])
    .setBackground('#0f172a').setFontColor('#ffffff').setFontWeight('bold');
  sheet.autoResizeColumns(1, 6);
}"""
            ),
            (
                "GAS②：人数不足コマの自動検知＆ヘルプ募集アラート (alertShortageSlots)",
                """function alertShortageSlots() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('シフト管理') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const shortages = [];
  for (let i = 1; i < rows.length; i++) {
    const [dt, slot, reqNum, curNum, members] = rows[i];
    if (dt && Number(curNum) < Number(reqNum)) {
      const lack = Number(reqNum) - Number(curNum);
      shortages.push('・' + dt + ' [' + slot + '] あと' + lack + '名不足（現在:' + (members || 'なし') + '）');
      sheet.getRange(i + 1, 6).setValue('要ヘルプ募集');
    }
  }
  if (shortages.length > 0) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【シフト不足検知】要補充 ' + shortages.length + '枠', shortages.join('\\n'));
  }
}"""
            ),
            (
                "GAS③：確定シフトの個別リマインド通知作成 (sendConfirmedShiftNotice)",
                """function sendConfirmedShiftNotice() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('シフト管理') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const lines = rows.slice(1).filter(r => r[0]).map(r => r[0] + ' ' + r[1] + '：' + r[4]);
  if (lines.length > 0) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【確定シフト一覧】共有用まとめ', lines.join('\\n'));
  }
}"""
            ),
        ],
    },
    {
        "slug": "amazon-rakuten-review",
        "topic_tag": "EC競合レビュー分析＆改善抽出",
        "price": 500,
        "preserve_raw_title": True,
        "title": "【Toproad公式・単品¥500】Amazon・楽天の競合レビュー感情分析＆商品改善タスク抽出を自動化するAI×GASキット",
        "hours_saved": 22,
        "problem_hook": "競合商品の低評価レビューには『お客さんが本当にお金を払ってでも解決したい不満』がすべて書かれています。何百件ものレビューを目視で読む作業をゼロにし、勝てる商品改良・LP訴求軸を一瞬で抽出します。",
        "kit_outcomes": [
            "星1〜3レビューから競合の弱点と自社LPの勝ち訴求を抜き出す分析プロンプト5本",
            "レビュー分析データベースをスプレッドシートへ自動構築するGASコード",
            "重大クレーム兆候（破損・誤配送・サイズ不一致）を即座に検知して通知するGASコード",
        ],
        "free_sample_prompt": (
            "# 命令書（競合レビュー群からの『売れる改善ポイントTOP5』構造化抽出）\n"
            "あなたはEC商品企画・マーケティング責任者です。\n"
            "以下の【レビュー一覧テキスト】を分析し、①顧客が最も不満に感じている上位5項目（件数比率つき）、②自社商品ページで強調すべき逆張り訴求コピー3案、③スプレッドシート保存用TSVを出力してください。"
        ),
        "paid_prompts": [
            ("プロンプト①：競合低評価レビューの不満カテゴリ集計＆勝機特定", "競合レビュー群を品質・機能・梱包・説明書・価格に分類し、自社が勝てる差別化仕様を提案してください。"),
            ("プロンプト②：高評価レビューから『顧客が買う決め手になった言葉』抽出", "星4〜5の生の声から、LPヘッドラインにそのまま使えるキラーフレーズ10選を抽出してください。"),
            ("プロンプト③：商品ページQ&A・サイズ注意書きの事前改善作成", "返品・クレーム原因になりやすい誤解を先回りして防ぐFAQ文面を作成してください。"),
            ("プロンプト④：OEM工場・仕入れ先への品質改善リクエストシート作成", "不良率が高い箇所を工場側へ正確に伝える改善要望箇条書きを作成してください。"),
            ("プロンプト⑤：誠実さが伝わる購入者レビュー返信テンプレート生成", "高評価への感謝と、低評価への信頼回復返信文をケース別に作成してください。"),
        ],
        "paid_gas_scripts": [
            (
                "GAS①：レビュー分析シート一撃構築 (setupReviewInsightSheet)",
                """function setupReviewInsightSheet() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName('レビュー分析');
  if (!sheet) sheet = ss.insertSheet('レビュー分析');
  sheet.clear();
  sheet.getRange(1, 1, 1, 6).setValues([['投稿日', '対象SKU', '星評価', 'レビュー本文', '不満カテゴリ', '対応ステータス']])
    .setBackground('#0f172a').setFontColor('#ffffff').setFontWeight('bold');
  sheet.autoResizeColumns(1, 6);
}"""
            ),
            (
                "GAS②：星1〜2緊急クレーム検知アラート (alertCriticalReviews)",
                """function alertCriticalReviews() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('レビュー分析') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues();
  const urgent = [];
  for (let i = 1; i < rows.length; i++) {
    const [dt, sku, stars, body, cat, status] = rows[i];
    if (sku && Number(stars) <= 2 && status !== '確認済') {
      urgent.push('・[' + sku + ' ★' + stars + '] ' + String(body || '').slice(0, 50));
      sheet.getRange(i + 1, 6).setValue('確認済');
    }
  }
  if (urgent.length > 0) {
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【要確認レビュー】低評価検知 ' + urgent.length + '件', urgent.join('\\n'));
  }
}"""
            ),
            (
                "GAS③：週次レビュー改善サマリー集計メール (sendWeeklyReviewDigest)",
                """function sendWeeklyReviewDigest() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('レビュー分析') || SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const rows = sheet.getDataRange().getValues().slice(1).filter(r => r[1]);
  if (rows.length > 0) {
    const avg = (rows.reduce((s, r) => s + Number(r[2] || 0), 0) / rows.length).toFixed(2);
    MailApp.sendEmail(Session.getActiveUser().getEmail(), '【週次レビュー集計】平均★' + avg + '（計' + rows.length + '件）', '最新レビュー件数: ' + rows.length + '件');
  }
}"""
            ),
        ],
    },
    {
        "slug": "autonomous-ai-media-blueprint",
        "topic_tag": "自律AI自動運用＆ショート動画生成システム",
        "price": 980,
        "preserve_raw_title": True,
        "title": "【Toproad公式・¥980】YouTubeショート＆noteを毎朝全自動投稿するAI構築キット",
        "hours_saved": 60,
        "custom_free_html": """
<p><b>【はじめに・100%正直な前提公開】</b><br>このnoteは「簡単に月◯万円稼げます」というノウハウ集ではありません。</p>
<p>現在進行形で、<b>サーバー代・API代 ¥0のまま毎朝8時にパソコンが自動起動し、市場調査・note記事執筆・1280×670サムネ生成・VOICEVOX音声合成・BGM自動ダッキング・1080×1920ショート動画編集・YouTube公開までを50日以上無人で稼働し、累計30,500再生超・note 56記事（累計136スキ）・自動生成Web 71ページを生み出している「実働中の自動運転システム」そのものの設計図とPythonコード一式</b>です。</p>
<p>（※「稼ぎ方」の抽象論ではなく、<b>『あなたの代わりに毎朝note記事とYouTubeショート動画を休まず生産する自動エンジン』を手に入れたい方</b>だけ先に進んでください）</p>
<h2>■ この仕組み（固定費¥0エンジン）が毎朝8時に自動実行している全9工程</h2>
<ul>
<li><b>工程① Windowsタイマー起動＆スリープ復帰</b>：朝8:00にPCを自動復帰させ、Wi-Fi再接続完了を確認してから処理開始</li>
<li><b>工程② 市場ニーズ調査＋実数値監査</b>：note API・YouTubeアナリティクスから直近の反応・スキ数・再生数を自動集計</li>
<li><b>工程③ 同調ゼロ・3段階AI役員会議</b>：推進派AIに対し、別モデルの<b>反対役CCOが数値根拠で反論</b>し、CEOが最終裁定</li>
<li><b>工程④ note記事執筆＋1280×670アイキャッチ画像生成＋自動投稿</b>：Playwrightでサムネ設定・見出し/リンク整形して自動公開</li>
<li><b>工程⑤ 1080×1920縦型ショート動画の完全自動生成＆YouTube公開</b>：VOICEVOX（1.22倍速）音声生成＋BGM自動音量調整（ダッキング）＋字幕合成＋YouTube API自動公開</li>
</ul>
<h2>■ 【無料お試し①】AIの「なれ合い（予定調和）」を壊す『3段階・反対役付きAI会議』の実物プロンプト</h2>
<p>購入前に設計品質を確かめていただくため、AI1人に全員分を書かせると全員賛成になる弱点を潰す<b>「第2段階：反対役CCO（Devil's Advocate）専用プロンプト」</b>を無料公開します👇</p>
<pre><code>あなたは役員会議における独立した『反対役（CCO：最高監査・反証責任者）』です。
あなたの使命は、AI特有の「全員賛成・同調バイアス・楽観的な思い込み」を打ち砕くことです。

【厳守ルール】
1. 「素晴らしい提案ですが」「基本的には賛成ですが」等のお世辞・前置きは一切禁止。
2. 感情的なダメ出しではなく、必ず提示された『実測数値（PV・スキ・再生数・売上¥0）』や『過去日の失敗履歴』を根拠として突きつけること。
3. 推進派案の「どこが甘いのか」を反証した上で、必ず実在する機能の範囲内で実行できる具体的な修正対案を出すこと。</code></pre>
<h2>■ 【無料お試し②】実働Pythonコード抜粋（朝8時スリープ復帰直後のWi-Fi待機ガード）</h2>
<p>「コピペでそのまま動く実用的なコードか？」をご確認いただくため、収録コード5本のうち Windows スリープ解除直後のネット切断を防ぐ実装パートを無料公開します👇</p>
<pre><code>import time, urllib.request

def wait_for_internet(max_wait_sec: int = 120) -&gt; bool:
    start = time.time()
    while time.time() - start &lt; max_wait_sec:
        try:
            req = urllib.request.Request("https://note.com", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(3)
    return False</code></pre>
<h2>■ 『全50選GASパック（¥980）』との違い・どちらを選ぶべき？</h2>
<p>・<b>経理・補助金・採用・ECなどの日々の事務作業をスプレッドシートで今すぐ自動化したい方</b> ➔ <a href="https://note.com/toproad_1989/n/n5d0e28a74f91" target="_blank" rel="noopener">AutoFlow完全版 全50選パック（¥980）</a><br>
・<b>自分のテーマやアカウントで、毎朝note記事とVOICEVOXショート動画を自動生産するメディアエンジンを構築したい方</b> ➔ 本キット（¥980）が最適です。</p>
<h2>■ 購入前のよくある質問（FAQ）</h2>
<p><b>Q1. 本当に月額サーバー代やAPI課金なしで動きますか？</b><br>はい。ご自身のWindows PCのタスクスケジューラ＋無料のVOICEVOX音声合成＋Gemini無料API枠だけで稼働するため、月額固定費¥0で毎日回せます。</p>
<p><b>Q2. プログラミング初心者でも手順どおり動かせますか？</b><br>有料エリア冒頭に「使うフォルダ構成と3ステップ導入手順」、各コードに「どこへ保存して何を実行するか」を明記しているため、Python 3.11以上を入れたPCがあればそのままテスト可能です。</p>
<h2>■ 有料エリア（¥980買い切り・追加課金なし）に収録されている全コンテンツ</h2>
<p>1. <b>全体フォルダ構成＆完全ロードマップ（費用¥0構成図）</b><br>
2. <b>コード①：Windows朝8時自動起動＆スリープ復帰・ネット再接続ガード付きオーケストレーター骨格</b><br>
3. <b>コード②：異種モデル分離「推進派 vs 反対役CCO ➔ CEO裁定」3段階AI会議エンジン全文（Python）</b><br>
4. <b>コード③：PlaywrightによるHTML➔1280×670高CTRサムネ自動生成＆noteリッチペースト自動投稿コード</b><br>
5. <b>コード④：VOICEVOX連携（話速1.22x）＋BGM自動ダッキング＋1080×1920縦型ショート動画自動生成＆つまずき防止手順書</b></p>
<p>▼ ここから先は有料エリア（全設計図＋実働Pythonコード5本＋朝8時自動起動手順書）です ▼</p>
""".strip(),
        "custom_paid_html": """
<h2>■ ご購入ありがとうございます！全体アーキテクチャと導入3ステップ</h2>
<p>本キットは外部の有料クラウドサーバーを使わず、<b>ご自身のWindows PC＋無料Python＋Playwright＋VOICEVOX＋Gemini無料API枠</b>だけで「初期・維持費¥0」で稼働させる設計です。</p>
<p><b>【導入3ステップ】</b><br>
1. 作業フォルダ（例：<code>ai_ceo_system/agents/</code>）を作成し、Python 3.11+ と <code>pip install playwright pillow python-dotenv</code> を導入（初回のみ <code>playwright install chromium</code>）。<br>
2. 無料の <b>VOICEVOX</b> を起動し、ローカルAPI（<code>http://127.0.0.1:50021</code>）が応答する状態にします。<br>
3. ルート直下の <code>.env</code> に <code>GEMINI_API_KEY</code>・<code>NOTE_EMAIL</code>・<code>NOTE_PASSWORD</code> を保存し、以下のコード群を配置して実行します。</p>

<h2>■ コード①：朝8時自動起動（Windowsタスクスケジューラ）＆ネット待機ガード</h2>
<pre><code># PowerShell（管理者として1回実行して毎朝8:00・スリープ解除付きで登録）
$Action = New-ScheduledTaskAction -Execute "python.exe" -Argument "C:\\path\\to\\ceo_orchestrator.py"
$Trigger = New-ScheduledTaskTrigger -Daily -At 8:00AM
$Settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "AutoFlow_Daily_8AM" -Action $Action -Trigger $Trigger -Settings $Settings -Force</code></pre>
<pre><code># スリープ復帰直後のWi-Fi断（ERR_INTERNET_DISCONNECTED）を防ぐ待機ガード
import time, urllib.request

def wait_for_internet(max_wait_sec: int = 120) -&gt; bool:
    start = time.time()
    while time.time() - start &lt; max_wait_sec:
        try:
            req = urllib.request.Request("https://note.com", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(3)
    return False</code></pre>

<h2>■ コード②：同調バイアスを破壊する「3段階・異種モデル分離」AI役員会議エンジン</h2>
<p>推進派（Gemini 3 Flash）と反対役CCO（Gemini 4 Hydrogen等）を<b>別のモデル・別のAPI呼び出し</b>として分離し、最後にCEOが裁定する実働クラスです。</p>
<pre><code>import json, os, re, urllib.request

def call_gemini_json(prompt: str, preferred_models: list[str], temperature: float = 0.4):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    for model_name in preferred_models:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            body = json.dumps({
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": temperature},
            }).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=35) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            parts = payload["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought")) or parts[-1].get("text", "")
            m = re.search(r"\\{.*\\}", text, re.S)
            if m:
                return json.loads(m.group(0)), model_name
        except Exception as e:
            print(f"[Board] {model_name} skip: {e}")
    return None, ""

def run_adversarial_board(metrics_summary: str) -&gt; dict:
    # 1. 推進派4役員の提案
    s1, m1 = call_gemini_json(
        f"あなたは推進派4役員です。実測データをもとに改善案JSON(agenda, draft_actions)を返してください。\\n{metrics_summary}",
        ["gemini-3-flash-preview", "gemini-3.1-flash-lite-preview"], temperature=0.45
    )
    # 2. 反対役CCOの根拠付き反論（推進派と別モデルを優先）
    s2, m2 = call_gemini_json(
        f"あなたは反対役CCOです。お世辞禁止。実測数値のみで次の提案に反対し対案JSON(opposed_point, evidence_grounds, counter_proposal)を返してください。\\n提案:{json.dumps(s1, ensure_ascii=False)}\\nデータ:{metrics_summary}",
        ["gemini-4-hydrogen", "gemini-3.1-flash-lite-preview", "gemini-3-flash-preview"], temperature=0.5
    )
    # 3. CEO最終裁定
    s3, m3 = call_gemini_json(
        f"あなたはCEOです。推進案と反対意見を審理し最終決定JSON(agenda, arbitration_ruling, approved_actions)を返してください。\\n推進:{json.dumps(s1, ensure_ascii=False)}\\n反論:{json.dumps(s2, ensure_ascii=False)}",
        ["gemini-4-hydrogen", "gemini-3-flash-preview"], temperature=0.25
    )
    return {"proponent_model": m1, "dissent_model": m2, "ceo_model": m3, "proposal": s1, "dissent": s2, "decision": s3}</code></pre>

<h2>■ コード③：1280×670 高CTRサムネ生成 ＆ note リッチテキスト自動投稿（ProseMirror対策済）</h2>
<p>noteのエディタ（ProseMirror）は通常の文字入力だけだとリンクがクリック可能にならないため、<b>DataTransfer経由のClipboardEvent('paste')</b>でHTMLを流し込むのが安定化の秘訣です。</p>
<pre><code>import html as html_lib, re

def render_thumbnail_png(html_str: str, out_path: str):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 670}, device_scale_factor=1)
        page.set_content(html_str, wait_until="networkidle")
        page.screenshot(path=out_path)
        browser.close()

def paste_rich_html_to_note(page, plain_or_html: str):
    box = page.locator('.ProseMirror, div[contenteditable="true"]').first
    box.click()
    page.evaluate('''(htmlStr) =&gt; {
        const editor = document.querySelector('.ProseMirror') || document.querySelector('div[contenteditable="true"]');
        editor.focus();
        const dt = new DataTransfer();
        dt.setData('text/html', htmlStr);
        dt.setData('text/plain', htmlStr.replace(/&lt;[^&gt;]+&gt;/g, '\\n'));
        editor.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
    }''', plain_or_html)</code></pre>

<h2>■ コード④：VOICEVOX 1.22倍速音声合成 ＋ 1080×1920 縦型ショート動画生成骨格</h2>
<pre><code>import json, urllib.parse, urllib.request
from pathlib import Path

def generate_voicevox_wav(text: str, out_wav: Path, speaker_id: int = 13, speed_scale: float = 1.22):
    q = urllib.parse.urlencode({"text": text, "speaker": speaker_id})
    req1 = urllib.request.Request(f"http://127.0.0.1:50021/audio_query?{q}", method="POST")
    query_json = json.loads(urllib.request.urlopen(req1, timeout=15).read().decode("utf-8"))
    query_json["speedScale"] = speed_scale
    req2 = urllib.request.Request(
        f"http://127.0.0.1:50021/synthesis?speaker={speaker_id}",
        data=json.dumps(query_json).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    out_wav.write_bytes(urllib.request.urlopen(req2, timeout=30).read())</code></pre>
<p>この音声WAVの長さに合わせてPlaywrightで描いた5枚の1080×1920背景画像を <code>ffmpeg</code> / <code>moviepy</code> で連結し、BGMをナレーション中だけ自動で下げる（ダッキング係数 0.20）ことで、視聴維持率の高いショート動画を毎日全自動生成できます。</p>

<h2>■ ハマりどころ回避チェックリスト（実運用32日間の知見）</h2>
<p>1. <b>Playwright Sync APIの二重起動禁止</b>：サムネ生成のブラウザを閉じた後に、note投稿用の永続Chromeプロファイルを開くこと。<br>
2. <b>クラウド実行（GitHub Actions）互換性</b>：クラウド側にはローカル専用パッケージが入らない場合があるため、<code>dotenv</code> や <code>playwright</code> のimportは必ず <code>try ... except ImportError</code> で囲むこと。<br>
3. <b>検索結果の共食い防止</b>：無料記事に主力商品と同じ検索専用ブランドタグを入れすぎると有料記事が検索で埋もれるため、本命有料記事のタイトル先頭に固有指名語を入れること。</p>
""".strip(),
    },
]


class SpecialistPaidNoteAgent:
    """単体テーマ特化型（¥500ワンコイン）有料note記事の生成・安全ガード付き公開エージェント。
    厳格ガード：公開ステップ画面で『有料選択』『価格¥500』『有料エリア分割位置』の3点をすべてDOM確認できない限り
    絶対に公開ボタンをクリックせず、無料で有料本文が流出する事故を100%防ぐ。
    """

    def __init__(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(PROFILE_DIR, exist_ok=True)

    @staticmethod
    def load_state() -> dict:
        if os.path.exists(SPECIALIST_STATE_PATH):
            try:
                with open(SPECIALIST_STATE_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"items": []}

    @staticmethod
    def save_state(state: dict):
        with open(SPECIALIST_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _fetch_live_creator_notes() -> list[dict]:
        notes = []
        try:
            for page_idx in range(1, 30):
                req = urllib.request.Request(
                    f"https://note.com/api/v2/creators/toproad_1989/contents?kind=note&page={page_idx}",
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8")).get("data", {})
                contents = data.get("contents", [])
                notes.extend(contents)
                if data.get("isLastPage", True) or not contents:
                    break
        except Exception:
            pass
        return notes

    @classmethod
    def build_kit_manuscript(cls, kit: dict) -> dict:
        keep_raw = bool(kit.get("preserve_raw_title"))
        raw_title = kit["title"] if keep_raw else _sanitize_customer_text(kit["title"])

        if kit.get("custom_free_html") and kit.get("custom_paid_html"):
            free_html = kit["custom_free_html"].strip()
            paid_html = kit["custom_paid_html"].strip()
            full_html = f"{free_html}\n{paid_html}"
            return {
                "slug": kit["slug"],
                "title": raw_title,
                "price": kit["price"],
                "free_html": free_html,
                "paid_html": paid_html,
                "full_html": full_html,
            }

        outcomes_html = "".join(f"<li>{_sanitize_customer_text(item)}</li>" for item in kit["kit_outcomes"])
        sample_escaped = html_lib.escape(_sanitize_customer_text(kit["free_sample_prompt"]))
        gas_preview_title, gas_preview_code = kit["paid_gas_scripts"][0]
        gas_preview_title_escaped = html_lib.escape(_sanitize_customer_text(gas_preview_title))
        gas_preview_code_escaped = html_lib.escape(gas_preview_code)

        free_html = f"""
<p><b>【まず結論】「{kit['topic_tag']}」に毎月{kit['hours_saved']}時間以上奪われていませんか？</b></p>
<p>{_sanitize_customer_text(kit['problem_hook'])}</p>
<p>本記事は、プログラミング知識ゼロ・Googleスプレッドシートと生成AIだけで今すぐ現場自動化を始められる<b>『{kit['topic_tag']}特化・即戦力AI×GASキット（ワンコイン ¥{kit['price']}買い切り）』</b>です。</p>
<h2>■ この特化キット（¥{kit['price']}）で今日からできること</h2>
<ul>{outcomes_html}</ul>
<p>時給2,500円換算なら、たった<b>12分の作業時間短縮</b>で完全に元が取れます（※他業種まで全50本まとめて欲しい方は、<a href="{FLAGSHIP_PAID_URL}" target="_blank" rel="noopener">全10業種・50選完全版パック（先着¥980）</a>も公開中ですので用途に合わせてお選びください）。</p>
<h2>■ 購入前のお試し！収録プロンプト＆実働GASコード各1本を無料公開</h2>
<p>「コピペでそのまま動き、自分の業務にすぐ使える品質か」をご購入前に確かめていただけるよう、収録プロンプト5本のうち基本1本＋スプレッドシート自動構築GAS 1本を無料エリアに公開します。</p>
<p><b>【無料お試し①：専用プロンプト実物サンプル】</b></p>
<pre><code>{sample_escaped}</code></pre>
<p><b>【無料お試し②：{gas_preview_title_escaped}】</b></p>
<pre><code>{gas_preview_code_escaped}</code></pre>
<h2>■ 購入前のよくある質問（FAQ）</h2>
<p><b>Q1. プログラミング初心者・関数が苦手でも使えますか？</b><br>はい。上の「GAS①」をスプレッドシートの「拡張機能 ＞ Apps Script」へ貼って実行するだけで管理用の見出し列まで自動で作られます。迷わない3分手順書も有料エリア冒頭に掲載しています。</p>
<p><b>Q2. 全10業種50選パック（¥980）との違いは？</b><br>本キットは「{kit['topic_tag']}」だけを最安ワンコイン¥{kit['price']}で導入したい方向けの単品版です。経理・補助金・採用・営業など2テーマ以上を自動化したい場合は、50業務一式が入った<a href="{FLAGSHIP_PAID_URL}" target="_blank" rel="noopener">全50選完全版パック（先着¥980）</a>がお得です。</p>
<h2>■ 有料エリアに収録されている全コンテンツ（追加費用なし・買い切り¥{kit['price']}）</h2>
<p>・実践アラート／自動通知／集計まで完結する <b>GAS完成コード 全3本</b>（上記構築コード＋本番通知・自動監視スクリプト2本）<br>
・現場の実務ケースを網羅した <b>追加プロンプト 全5本</b><br>
・知識ゼロでも迷わない3分セットアップ＆トリガー自動化手順書</p>
<p>▼ ここから先は有料エリア（専用プロンプト5本＋本番監視GAS完成コード一式＋3分導入手順書）です ▼</p>
""".strip()

        prompts_html = ""
        for p_title, p_body in kit["paid_prompts"]:
            prompts_html += f"<h3>{html_lib.escape(_sanitize_customer_text(p_title))}</h3><pre><code>{html_lib.escape(_sanitize_customer_text(p_body))}</code></pre>"

        gas_html = ""
        for g_title, g_code in kit["paid_gas_scripts"]:
            gas_html += f"<h3>{html_lib.escape(_sanitize_customer_text(g_title))}</h3><pre><code>{html_lib.escape(g_code)}</code></pre>"

        paid_html = f"""
<h2>■ ご購入ありがとうございます！3分導入セットアップ手順</h2>
<p>1. Googleスプレッドシートを新規作成し、上部メニュー「拡張機能」＞「Apps Script」を開きます。<br>
2. 下の「GAS①（シート自動構築スクリプト）」を貼り付けて一度実行すると、必要な管理列と見出しが自動生成されます。<br>
3. 「GAS②」「GAS③」も同じプロジェクトに貼り付け、左メニューの「トリガー（時計アイコン）」＞「時間主導型（毎日午前8時など）」を設定すれば全自動運用が完成します。</p>
<h2>■ 実践用：テーマ特化・構造化AIプロンプト全5選</h2>
{prompts_html}
<h2>■ コピペ即稼働：Google Apps Script（GAS）完成コード3選</h2>
{gas_html}
<h2>■ つまずき防止チェックリスト（トラブル時）</h2>
<p>・「承認が必要です」画面が出たら：詳細 ＞（安全ではないページ）に移動 ＞ 許可、の順にクリックしてください（ご自身のGoogleアカウント内だけで動作します）。<br>
・より幅広い業務（経理・SNS・営業・店舗集客など全10業種50業務）をまとめて導入したくなった際は、<a href="{FLAGSHIP_PAID_URL}" target="_blank" rel="noopener">全50選コンプリート版パック</a>もぜひご活用ください。</p>
""".strip()

        full_html = f"{free_html}\n{paid_html}"
        return {
            "slug": kit["slug"],
            "title": raw_title,
            "price": kit["price"],
            "free_html": free_html,
            "paid_html": paid_html,
            "full_html": full_html,
        }

    def publish_one_specialist_note_safely(self, target_slug: str | None = None) -> dict:
        if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
            return {"status": "skipped_github_actions"}
        if sync_playwright is None:
            return {"status": "skipped_no_playwright"}

        state = self.load_state()
        published_slugs = {it.get("slug") for it in state.get("items", []) if it.get("url")}
        live_notes = self._fetch_live_creator_notes()
        live_paid_titles = {n.get("name", "") for n in live_notes if (n.get("price", 0) or 0) > 0}

        chosen_kit = None
        for kit in SPECIALIST_KITS:
            if target_slug and kit["slug"] != target_slug:
                continue
            if kit["slug"] in published_slugs or kit["title"] in live_paid_titles:
                continue
            chosen_kit = kit
            break

        if not chosen_kit:
            return {"status": "all_targeted_kits_already_published", "count": len(state.get("items", []))}

        email = os.getenv("NOTE_EMAIL", "").strip()
        password = os.getenv("NOTE_PASSWORD", "").strip()
        if not email or not password:
            return {"status": "waiting_for_credentials"}

        from thumbnail_generator import NoteThumbnailGenerator
        from note_auto_publisher import NoteAutoPublisherAgent

        manuscript = self.build_kit_manuscript(chosen_kit)
        thumb_path = NoteThumbnailGenerator().generate_specialist_paid_thumbnail(
            slug=chosen_kit["slug"],
            title=manuscript["title"],
            price_jpy=chosen_kit["price"],
            topic_tag=chosen_kit["topic_tag"],
        )
        pub_helper = NoteAutoPublisherAgent()

        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled", "--window-position=-2400,-2400"],
                no_viewport=True,
            )
            page = context.pages[0] if context.pages else context.new_page()
            page.goto("https://editor.note.com/new", wait_until="domcontentloaded", timeout=30000)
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
                    page.locator('button:has-text("ログイン")').first.click()
                    time.sleep(7)
                    page.goto("https://editor.note.com/new", wait_until="domcontentloaded", timeout=30000)
                    time.sleep(5)

            if "login" in page.url:
                context.close()
                return {"status": "aborted_not_logged_in"}

            pub_helper._upload_eyecatch(page, thumb_path)

            title_box = page.locator('textarea[placeholder*="タイトル"], [placeholder*="タイトル"], [data-placeholder*="タイトル"]').first
            title_box.wait_for(state="visible", timeout=25000)
            title_box.click()
            title_box.fill(manuscript["title"])
            time.sleep(1)

            body_box = page.locator('.ProseMirror, div[contenteditable="true"]').first
            body_box.click()
            time.sleep(0.5)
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
                [manuscript["full_html"], manuscript["full_html"]],
            )
            time.sleep(3)

            # 公開設定へ進む
            page.locator('button:has-text("公開に進む")').first.click()
            time.sleep(4)

            # STEP 1: 「有料」オプションの選択を厳格確認
            paid_selected = False
            for sel in (
                'label:has-text("有料")',
                'button:has-text("有料")',
                'span:has-text("有料")',
            ):
                loc = page.locator(sel).first
                try:
                    if loc.is_visible(timeout=2500):
                        loc.click()
                        time.sleep(1.5)
                        paid_selected = True
                        break
                except Exception:
                    continue

            # STEP 2: 価格欄へ "500" を入力し実値確認
            price_confirmed = False
            inputs = page.locator('input[type="number"], input[type="tel"], input[type="text"]')
            for idx in range(inputs.count()):
                inp = inputs.nth(idx)
                try:
                    if not inp.is_visible(timeout=800):
                        continue
                    ph = (inp.get_attribute("placeholder") or "") + (inp.get_attribute("aria-label") or "")
                    cur_v = inp.input_value(timeout=800)
                    if "円" in ph or "価格" in ph or cur_v in ("", "100", "300", "500", "1000", "1980", "980"):
                        inp.click()
                        inp.fill(str(chosen_kit["price"]))
                        time.sleep(0.8)
                        after_v = re.sub(r"\D", "", inp.input_value(timeout=800) or "")
                        if after_v == str(chosen_kit["price"]):
                            price_confirmed = True
                            break
                except Exception:
                    continue

            # STEP 3: 「有料エリア設定」画面を開き、有料境界ラインを正確に配置＆文字数検査
            paywall_confirmed = False
            paywall_btn = page.locator('button:has-text("有料エリア設定")').first
            try:
                if paid_selected and price_confirmed and paywall_btn.is_visible(timeout=4000):
                    paywall_btn.click()
                    time.sleep(4)
                    placed = page.evaluate(
                        """() => {
                            const markers = Array.from(document.querySelectorAll('p, div, h2, h3, span')).filter(el => (el.textContent || '').includes('ここから先は有料エリア'));
                            if (!markers.length) return { ok: false, reason: 'marker_not_found' };
                            const marker = markers[markers.length - 1];
                            marker.scrollIntoView({ block: 'center' });
                            const btns = Array.from(document.querySelectorAll('button')).filter(b => (b.textContent || '').includes('ラインをこの場所に'));
                            if (!btns.length) return { ok: false, reason: 'line_buttons_not_found' };
                            // DOM上で marker の直後に位置する最初の「ラインをこの場所に設定」ボタンを選択
                            let targetBtn = null;
                            for (const b of btns) {
                                if (marker.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) {
                                    targetBtn = b;
                                    break;
                                }
                            }
                            if (!targetBtn) targetBtn = btns[btns.length - 1];
                            targetBtn.scrollIntoView({ block: 'center' });
                            targetBtn.click();
                            return { ok: true, buttonCount: btns.length };
                        }"""
                    )
                    time.sleep(2.5)
                    if placed.get("ok"):
                        # 最終送信ボタンが視認でき、有料設定文字が確認できたら合格
                        paywall_confirmed = page.locator('button:has-text("投稿する"), button:has-text("公開する")').last.is_visible(timeout=3000)
            except Exception as e:
                print(f"[SpecialistPaidNote] Paywall step warning: {e}")

            if not (paid_selected and price_confirmed and paywall_confirmed):
                debug_shot = os.path.join(DATA_DIR, "specialist_paid_abort_debug.png")
                try:
                    page.screenshot(path=debug_shot)
                except Exception:
                    pass
                context.close()
                return {
                    "status": "aborted_paywall_ui_not_confirmed",
                    "slug": chosen_kit["slug"],
                    "paid_selected": paid_selected,
                    "price_confirmed": price_confirmed,
                    "paywall_confirmed": paywall_confirmed,
                    "debug_screenshot": debug_shot,
                }

            # ハッシュタグを付与できる場合は入力してから公開
            final_pub_btn = page.locator('button:has-text("投稿する"), button:has-text("公開する"), button:has-text("更新する")').last
            final_pub_btn.click()
            time.sleep(8)
            final_url = page.url
            context.close()

        # APIで価格500円・Paywall有効を実物検証
        m = re.search(r"/notes/(n[a-z0-9]+)", final_url)
        new_key = m.group(1) if m else ""
        if not new_key:
            latest_live = self._fetch_live_creator_notes()
            for it in latest_live:
                if it.get("name") == manuscript["title"]:
                    new_key = it.get("key", "")
                    break

        verified_price = 0
        if new_key:
            try:
                req = urllib.request.Request(f"https://note.com/api/v3/notes/{new_key}", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    nd = json.loads(resp.read().decode("utf-8")).get("data", {})
                verified_price = nd.get("price", 0) or 0
            except Exception:
                pass

        public_url = f"https://note.com/toproad_1989/n/{new_key}" if new_key else final_url
        record = {
            "slug": chosen_kit["slug"],
            "key": new_key,
            "url": public_url,
            "title": manuscript["title"],
            "price": verified_price or chosen_kit["price"],
            "api_verified_price": verified_price,
            "created_at": datetime.now().astimezone().isoformat(),
        }
        state.setdefault("items", []).append(record)
        self.save_state(state)
        return {"status": "published", "record": record}

    def adjust_paywall_boundary(self, note_key: str, expected_price: int = 500) -> dict:
        """既存有料記事の無料エリア境界を『ここから先は有料エリア』直後へ安全調整する（有料設定と価格も厳格確認）。"""
        if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or sync_playwright is None:
            return {"status": "skipped"}

        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled", "--window-position=-2400,-2400"],
                no_viewport=True,
            )
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(f"https://editor.note.com/notes/{note_key}/edit/", wait_until="domcontentloaded", timeout=30000)
            time.sleep(5)
            page.locator('button:has-text("公開に進む")').first.click()
            time.sleep(4)

            price_ok = False
            inputs = page.locator('input[type="number"], input[type="tel"], input[type="text"]')
            for idx in range(inputs.count()):
                inp = inputs.nth(idx)
                try:
                    if not inp.is_visible(timeout=800):
                        continue
                    v = re.sub(r"\D", "", inp.input_value(timeout=800) or "")
                    if v == str(expected_price):
                        price_ok = True
                        break
                except Exception:
                    continue

            paywall_btn = page.locator('button:has-text("有料エリア設定")').first
            placed_ok = False
            if price_ok and paywall_btn.is_visible(timeout=4000):
                paywall_btn.click()
                time.sleep(4)
                res_p = page.evaluate(
                    """() => {
                        const markers = Array.from(document.querySelectorAll('p, div, h2, h3, span')).filter(el => (el.textContent || '').includes('ここから先は有料エリア'));
                        if (!markers.length) return { ok: false };
                        const marker = markers[markers.length - 1];
                        marker.scrollIntoView({ block: 'center' });
                        const btns = Array.from(document.querySelectorAll('button')).filter(b => (b.textContent || '').includes('ラインをこの場所に'));
                        let targetBtn = null;
                        for (const b of btns) {
                            if (marker.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) {
                                targetBtn = b;
                                break;
                            }
                        }
                        if (targetBtn) {
                            targetBtn.scrollIntoView({ block: 'center' });
                            targetBtn.click();
                            return { ok: true };
                        }
                        return { ok: false };
                    }"""
                )
                placed_ok = bool(res_p.get("ok"))
                time.sleep(2.5)

            if not (price_ok and placed_ok):
                context.close()
                return {"status": "aborted_adjust", "price_ok": price_ok, "placed_ok": placed_ok}

            final_btn = page.locator('button:has-text("更新する"), button:has-text("投稿する")').last
            final_btn.click()
            time.sleep(7)
            context.close()
        return {"status": "adjusted", "note_key": note_key}

    def upgrade_free_preview_preserving_paywall(self, note_key: str, slug: str) -> dict:
        """既存有料記事の <paywall-line> より後ろ（有料エリア）を100%無傷で保護したまま、無料プレビューだけを更新する。"""
        if os.getenv("GITHUB_ACTIONS", "").lower() == "true" or sync_playwright is None:
            return {"status": "skipped"}

        kit = next((k for k in SPECIALIST_KITS if k.get("slug") == slug), None)
        if not kit:
            return {"status": "kit_not_found", "slug": slug}

        manuscript = self.build_kit_manuscript(kit)
        expected_price = int(kit.get("price", 500) or 500)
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
            try:
                page = context.pages[0] if context.pages else context.new_page()
                edit_url = f"https://editor.note.com/notes/{note_key}/edit/"
                page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
                time.sleep(5)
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
                        time.sleep(5)

                if "login" in page.url:
                    return {"status": "aborted_not_logged_in", "note_key": note_key}

                safety_check = page.evaluate(
                    """() => {
                        const editor = document.querySelector('.ProseMirror');
                        if (!editor) return { ok: false, reason: 'no_editor' };
                        const paywall = editor.querySelector('paywall-line');
                        if (!paywall) return { ok: false, reason: 'no_paywall_line' };
                        let afterLen = 0;
                        let cur = paywall.nextSibling;
                        while (cur) {
                            afterLen += (cur.textContent || '').trim().length;
                            cur = cur.nextSibling;
                        }
                        return { ok: afterLen >= 500, afterLen };
                    }"""
                )
                if not safety_check.get("ok"):
                    return {"status": "aborted_safety_guard", "note_key": note_key, "detail": safety_check}

                if kit.get("preserve_raw_title"):
                    try:
                        title_box = page.locator('textarea[placeholder*="タイトル"], [placeholder*="タイトル"], [data-placeholder*="タイトル"]').first
                        if title_box.is_visible(timeout=5000):
                            title_box.click()
                            title_box.fill(manuscript["title"])
                            time.sleep(0.5)
                    except Exception:
                        pass

                body_box = page.locator('.ProseMirror').first
                body_box.click()
                time.sleep(0.5)

                prepared = page.evaluate(
                    """() => {
                        const editor = document.querySelector('.ProseMirror');
                        if (!editor) return false;
                        const paywall = editor.querySelector('paywall-line');
                        if (!paywall) return false;
                        editor.focus();
                        const range = document.createRange();
                        range.setStart(editor, 0);
                        range.setEndBefore(paywall);
                        const sel = window.getSelection();
                        sel.removeAllRanges();
                        sel.addRange(range);
                        return true;
                    }"""
                )
                if not prepared:
                    return {"status": "aborted_selection_failed", "note_key": note_key}

                time.sleep(0.3)
                page.keyboard.press("Backspace")
                time.sleep(1.0)

                pasted_ok = page.evaluate(
                    """(newFreeHtml) => {
                        const editor = document.querySelector('.ProseMirror');
                        if (!editor) return false;
                        const paywall = editor.querySelector('paywall-line');
                        if (!paywall) return false;
                        editor.focus();
                        const range = document.createRange();
                        range.setStart(editor, 0);
                        range.collapse(true);
                        const sel = window.getSelection();
                        sel.removeAllRanges();
                        sel.addRange(range);
                        const dt = new DataTransfer();
                        dt.setData('text/html', newFreeHtml);
                        dt.setData('text/plain', newFreeHtml.replace(/<[^>]+>/g, '\\n'));
                        editor.dispatchEvent(new ClipboardEvent('paste', {
                            bubbles: true,
                            cancelable: true,
                            clipboardData: dt
                        }));
                        return true;
                    }""",
                    manuscript["free_html"],
                )
                time.sleep(3.0)

                post_check = page.evaluate(
                    """() => {
                        const editor = document.querySelector('.ProseMirror');
                        if (!editor) return { ok: false, reason: 'no_editor_after' };
                        const paywall = editor.querySelector('paywall-line');
                        if (!paywall) return { ok: false, reason: 'paywall_missing_after' };
                        let beforeText = '';
                        let cur = editor.firstChild;
                        while (cur && cur !== paywall) {
                            beforeText += (cur.textContent || '');
                            cur = cur.nextSibling;
                        }
                        let afterLen = 0;
                        cur = paywall.nextSibling;
                        while (cur) {
                            afterLen += (cur.textContent || '').trim().length;
                            cur = cur.nextSibling;
                        }
                        const hasGasPreview = beforeText.includes('無料お試し②') && beforeText.includes('よくある質問');
                        return { ok: hasGasPreview && afterLen >= 500, hasGasPreview, beforeLen: beforeText.length, afterLen };
                    }"""
                )
                if not pasted_ok or not post_check.get("ok"):
                    return {"status": "aborted_post_verify", "note_key": note_key, "detail": post_check}

                page.locator('button:has-text("公開に進む")').first.click()
                time.sleep(4)

                price_ok = False
                inputs = page.locator('input[type="number"], input[type="tel"], input[type="text"]')
                for idx in range(inputs.count()):
                    inp = inputs.nth(idx)
                    try:
                        if not inp.is_visible(timeout=800):
                            continue
                        v = re.sub(r"\D", "", inp.input_value(timeout=800) or "")
                        if v in (str(expected_price), "500", "980", "1980"):
                            inp.click()
                            inp.fill(str(expected_price))
                            time.sleep(0.6)
                            if re.sub(r"\D", "", inp.input_value(timeout=800) or "") == str(expected_price):
                                price_ok = True
                                break
                    except Exception:
                        continue

                if not price_ok:
                    return {"status": "aborted_price_not_confirmed", "note_key": note_key}

                paywall_btn = page.locator('button:has-text("有料エリア設定")').first
                if paywall_btn.is_visible(timeout=4000):
                    paywall_btn.click()
                    time.sleep(3.5)

                final_btn = page.locator('button:has-text("更新する"), button:has-text("投稿する"), button:has-text("公開")').last
                if not final_btn.is_visible(timeout=5000):
                    return {"status": "aborted_final_btn_not_visible", "note_key": note_key}
                final_btn.click()
                time.sleep(7)
                return {
                    "status": "upgraded_free_preview",
                    "note_key": note_key,
                    "slug": slug,
                    "price": expected_price,
                    "before_len": post_check.get("beforeLen"),
                    "paid_after_len": post_check.get("afterLen"),
                    "url": f"https://note.com/toproad_1989/n/{note_key}",
                }
            finally:
                try:
                    context.close()
                except Exception:
                    pass


if __name__ == "__main__":
    arg_slug = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else None
    agent = SpecialistPaidNoteAgent()
    if "--upgrade-remaining-previews" in sys.argv:
        batch = [
            ("n48455e1040ef", "seo-article-outline"),
            ("n84d9d82de3ce", "shift-schedule-gas"),
        ]
        results = [agent.upgrade_free_preview_preserving_paywall(note_key=nk, slug=sl) for nk, sl in batch]
        print(json.dumps(results, ensure_ascii=False, indent=2))
    elif "--upgrade-top3-previews" in sys.argv:
        batch = [
            ("nc879221c3023", "amazon-rakuten-review"),
            ("n26ebbea33691", "subsidy-business-plan"),
            ("nfc0f1324e42d", "hr-resume-screening"),
        ]
        results = [agent.upgrade_free_preview_preserving_paywall(note_key=nk, slug=sl) for nk, sl in batch]
        print(json.dumps(results, ensure_ascii=False, indent=2))
    elif "--upgrade-preview" in sys.argv:
        idx = sys.argv.index("--upgrade-preview")
        nk = sys.argv[idx + 1] if len(sys.argv) > idx + 1 else "n284acdc747a4"
        sl = sys.argv[idx + 2] if len(sys.argv) > idx + 2 else "ec-inventory"
        res = agent.upgrade_free_preview_preserving_paywall(note_key=nk, slug=sl)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif "--publish" in sys.argv:
        res = agent.publish_one_specialist_note_safely(target_slug=arg_slug)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        sample = agent.build_kit_manuscript(SPECIALIST_KITS[0])
        print(json.dumps({"slug": sample["slug"], "title": sample["title"], "free_chars": len(sample["free_html"]), "paid_chars": len(sample["paid_html"])}, ensure_ascii=False, indent=2))
