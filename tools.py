"""各ライティングツールの定義。

ツールを追加したいときは、このファイルに Tool を1つ書き足して TOOLS に登録するだけでよい。
画面（入力フォーム・結果表示・修正）は app.py が Tool の定義から自動で組み立てる。
左のメニューには TOOLS の順番どおりに並ぶ。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

BASE_SYSTEM = (
    "あなたは日本語の文章作成に長けたプロのライター兼編集者です。"
    "ユーザーの指示に忠実に、そのまま使える完成度の高い文章を作成してください。"
    "前置きや「承知しました」などの挨拶は書かず、成果物だけを Markdown で出力してください。"
    "事実が不明な箇所は推測で断定せず、［要確認：〜］のように明示してください。"
)


@dataclass
class Field:
    """入力フォームの1項目。

    kind: "text" | "textarea" | "select" | "radio" | "multiselect" | "slider" | "checkbox"
    """

    key: str
    label: str
    kind: str = "text"
    options: list[str] = field(default_factory=list)
    default: Any = None
    placeholder: str = ""
    help: str | None = None
    required: bool = False
    height: int = 150
    min_value: int = 1
    max_value: int = 10


@dataclass
class Tool:
    id: str
    name: str
    icon: str
    description: str
    fields: list[Field]
    build_prompt: Callable[[dict], str]
    system_prompt: str = ""
    temperature: float = 0.7
    button_label: str = "生成する"

    @property
    def system_instruction(self) -> str:
        return f"{BASE_SYSTEM}\n\n{self.system_prompt}".strip()


def _opt(label: str, value: Any) -> str:
    """値が空でなければ「- ラベル: 値」の行を返す。"""
    if value is None or value == "" or value == []:
        return ""
    if isinstance(value, list):
        value = "、".join(value)
    return f"- {label}: {value}\n"


# ---------------------------------------------------------------------------
# ブログ記事作成
# ---------------------------------------------------------------------------

def _blog(v: dict) -> str:
    return (
        "以下の条件でブログ記事を書いてください。\n\n"
        f"- テーマ: {v['theme']}\n"
        + _opt("含めたいキーワード", v["keywords"])
        + _opt("想定読者", v["reader"])
        + _opt("文体・トーン", v["tone"])
        + _opt("本文の文字数の目安", v["length"])
        + _opt("記事に含める要素", v["extras"])
        + _opt("補足・要望", v["notes"])
        + "\n# 書き方のルール\n"
        "- 冒頭にタイトル（# 見出し）とリード文を置く\n"
        "- 本文は ## / ### の見出しで構成し、読者が流し読みしやすくする\n"
        "- 具体例・手順・メリットとデメリットなどを適宜入れ、抽象論だけで終わらせない\n"
        "- キーワードは不自然にならない範囲で見出しや本文に含める\n"
    )


BLOG = Tool(
    id="blog",
    name="ブログ記事作成",
    icon="✍️",
    description="テーマとキーワードから、見出し構成つきのブログ記事を書きます。",
    system_prompt="あなたは SEO にも詳しい人気ブロガーです。読者の悩みに寄り添い、最後まで読まれる記事を書きます。",
    temperature=0.8,
    button_label="記事を書く",
    fields=[
        Field("theme", "記事のテーマ", required=True,
              placeholder="例：初心者向け Python の勉強法"),
        Field("keywords", "含めたいキーワード（任意）", placeholder="例：独学, 無料, ロードマップ"),
        Field("reader", "想定読者（任意）", placeholder="例：プログラミング未経験の社会人"),
        Field("tone", "文体・トーン", "select",
              ["親しみやすい（です・ます）", "丁寧・フォーマル", "専門的・論理的", "カジュアル（だ・である）", "熱量高め・エモーショナル"]),
        Field("length", "文字数の目安", "select",
              ["約1,000字", "約2,000字", "約3,000字", "約5,000字"], default="約2,000字"),
        Field("extras", "記事に含める要素", "multiselect",
              ["タイトル案を3つ", "目次", "メタディスクリプション", "まとめ", "CTA（行動喚起）", "FAQ"],
              default=["目次", "まとめ"]),
        Field("notes", "補足・要望（任意）", "textarea", height=100,
              placeholder="例：自分の体験談として書きたい／比較表を入れてほしい"),
    ],
    build_prompt=_blog,
)


# ---------------------------------------------------------------------------
# メール返信
# ---------------------------------------------------------------------------

def _email(v: dict) -> str:
    return (
        "以下の受信メールへの返信文を作成してください。\n\n"
        f"## 受信したメール\n```\n{v['received']}\n```\n\n"
        "## 返信の条件\n"
        f"- 返信で伝えたいこと: {v['intent']}\n"
        + _opt("相手との関係", v["relation"])
        + _opt("トーン", v["tone"])
        + _opt("長さ", v["length"])
        + _opt("差出人（自分）の名前", v["my_name"])
        + f"- 返信案の数: {v['count']}案\n\n"
        "# 出力形式\n"
        "- 各案に「### 案1（〇〇な印象）」のような見出しを付ける\n"
        "- 各案は「件名：」の行から始め、宛名・本文・結び・署名まで含める\n"
        "- 名前など不明な情報は ［相手の名前］ のようなプレースホルダーにする\n"
    )


EMAIL = Tool(
    id="email",
    name="メール返信",
    icon="📧",
    description="受け取ったメールと伝えたい要点から、そのまま送れる返信文を作ります。",
    system_prompt="あなたはビジネスメールの達人です。相手との関係性に合わせた適切な敬語と、失礼のない簡潔な文面を書きます。",
    temperature=0.6,
    button_label="返信文を作る",
    fields=[
        Field("received", "受信したメール", "textarea", required=True, height=200,
              placeholder="返信したいメールの本文を貼り付けてください"),
        Field("intent", "返信で伝えたいこと", "textarea", required=True, height=100,
              placeholder="例：日程はOK。ただし開始を30分遅らせてほしい"),
        Field("relation", "相手との関係", "select",
              ["社外（取引先・お客様）", "社内（上司）", "社内（同僚・部下）", "友人・知人", "初めての相手"]),
        Field("tone", "トーン", "radio", ["とても丁寧", "標準", "カジュアル"], default="標準"),
        Field("length", "長さ", "radio", ["簡潔", "標準", "詳しく"], default="標準"),
        Field("my_name", "自分の名前（任意・署名用）", placeholder="例：山田"),
        Field("count", "返信案の数", "slider", default=2, min_value=1, max_value=3),
    ],
    build_prompt=_email,
)


# ---------------------------------------------------------------------------
# 文章要約
# ---------------------------------------------------------------------------

def _summary(v: dict) -> str:
    return (
        "以下の文章を要約してください。\n\n"
        f"- 形式: {v['format']}\n"
        f"- 分量: {v['length']}\n"
        + _opt("特に注目してほしい観点", v["focus"])
        + "- 原文にない情報は加えない\n\n"
        f"## 原文\n```\n{v['text']}\n```\n"
    )


SUMMARY = Tool(
    id="summary",
    name="文章要約",
    icon="📝",
    description="長い文章・記事・資料を、目的に合った形式で要約します。",
    system_prompt="あなたは要約の専門家です。原文の論旨を正確に保ったまま、重要度の高い情報から簡潔にまとめます。",
    temperature=0.3,
    button_label="要約する",
    fields=[
        Field("text", "要約したい文章", "textarea", required=True, height=300,
              placeholder="ここに文章を貼り付けてください"),
        Field("format", "形式", "select",
              ["箇条書き", "段落（文章）", "3行まとめ", "一文（TL;DR）", "見出し付きレポート", "Q&A形式"]),
        Field("length", "分量", "radio", ["短め", "標準", "詳しめ"], default="標準"),
        Field("focus", "注目する観点（任意）", placeholder="例：結論と数字、自分の仕事に関係する部分"),
    ],
    build_prompt=_summary,
)


# ---------------------------------------------------------------------------
# 文章リライト
# ---------------------------------------------------------------------------

def _rewrite(v: dict) -> str:
    return (
        "以下の文章を書き換えてください。内容・事実は変えずに、表現だけを変えます。\n\n"
        f"- 変換後のスタイル: {v['style']}\n"
        f"- 長さ: {v['length']}\n"
        + _opt("補足・要望", v["notes"])
        + f"\n## 元の文章\n```\n{v['text']}\n```\n\n"
        "書き換えた文章だけを出力してください。"
    )


REWRITE = Tool(
    id="rewrite",
    name="文章リライト",
    icon="🔄",
    description="同じ内容のまま、文体・トーン・長さを書き換えます。",
    temperature=0.7,
    button_label="書き換える",
    fields=[
        Field("text", "元の文章", "textarea", required=True, height=250),
        Field("style", "変換後のスタイル", "select",
              ["丁寧なビジネス文", "やわらかく親しみやすく", "カジュアル・話し言葉", "小学生にもわかるように",
               "専門的・論理的に", "SNS向けに軽く", "説得力を高める", "ユーモアを交えて"]),
        Field("length", "長さ", "radio", ["そのまま", "短く", "長く（肉付け）"], default="そのまま"),
        Field("notes", "補足・要望（任意）", placeholder="例：「させていただく」を多用しない"),
    ],
    build_prompt=_rewrite,
)


# ---------------------------------------------------------------------------
# 翻訳
# ---------------------------------------------------------------------------

def _translate(v: dict) -> str:
    return (
        f"以下の文章を{v['lang']}に翻訳してください。\n\n"
        f"- 訳し方: {v['style']}\n"
        + _opt("補足", v["notes"])
        + f"\n## 原文\n```\n{v['text']}\n```\n\n"
        + ("訳文のあとに「## 翻訳のポイント」として、訳し分けた表現や注意点を箇条書きで説明してください。"
           if v["explain"] else "訳文だけを出力してください。")
    )


TRANSLATE = Tool(
    id="translate",
    name="翻訳",
    icon="🌐",
    description="文脈を汲んだ自然な翻訳。訳のポイント解説も付けられます。",
    system_prompt="あなたはプロの翻訳者です。直訳ではなく、ターゲット言語のネイティブが自然に感じる表現で訳します。",
    temperature=0.3,
    button_label="翻訳する",
    fields=[
        Field("text", "翻訳したい文章", "textarea", required=True, height=250),
        Field("lang", "翻訳先の言語", "select",
              ["英語", "日本語", "中国語（簡体字）", "中国語（繁体字）", "韓国語", "スペイン語", "フランス語", "ドイツ語"]),
        Field("style", "訳し方", "radio", ["自然な意訳", "原文に忠実", "ビジネス向け", "カジュアル"], default="自然な意訳"),
        Field("notes", "補足（任意）", placeholder="例：アメリカの取引先宛てのメール"),
        Field("explain", "翻訳のポイントを解説する", "checkbox", default=False),
    ],
    build_prompt=_translate,
)


# 左のメニューに表示する順番
TOOLS: list[Tool] = [BLOG, EMAIL, SUMMARY, REWRITE, TRANSLATE]
