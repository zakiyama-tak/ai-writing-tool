"""AI ライティングツール（Streamlit + Gemini API）

起動: streamlit run app.py
"""

from __future__ import annotations

import os
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

from gemini_client import get_client, stream_generate
from tools import TOOLS, Field, Tool

load_dotenv()

APP_TITLE = "AIライティングツール"

st.set_page_config(page_title=APP_TITLE, page_icon="✒️", layout="wide")

# 使うモデルは Gemini 3.5 Flash（無料枠）に固定する
MODEL = "gemini-3.5-flash"
MODEL_LABEL = "Gemini 3.5 Flash"
TEMPERATURE_MODES = {"ツールのおすすめ": None, "控えめ（安定）": 0.3, "標準": 0.7, "多め（独創的）": 1.1}

# Streamlit はページを切り替えると、表示されなかった入力欄の値を消してしまう。
# 「w__」で始まる入力欄の値を毎回入れ直しておくと、ツールを行き来しても入力が残る。
for _k in list(st.session_state.keys()):
    if str(_k).startswith("w__"):
        st.session_state[_k] = st.session_state[_k]


# ---------------------------------------------------------------------------
# サイドバー：共通設定
# ---------------------------------------------------------------------------

@st.cache_data(ttl=3600, show_spinner="API キーを確認しています…")
def check_key(api_key: str) -> bool:
    """API キーで MODEL の情報を取得できるか確認する（文章生成はしないので無料枠を消費しない）。

    キーが無効なら例外になる（例外は cache_data にキャッシュされないので、キーを直せば再確認される）。
    """
    get_client(api_key).models.get(model=MODEL)
    return True


def explain_error(e: Exception) -> str:
    """Gemini API のエラーを、何をすればよいか分かる日本語にする。"""
    msg = str(e)
    if "API_KEY_INVALID" in msg or "API key not valid" in msg:
        return "API キーが無効です。Google AI Studio で取得したキーを貼り直してください。"
    if "RESOURCE_EXHAUSTED" in msg or msg.startswith("429"):
        if "limit: 0" in msg:
            return (f"このキーの無料枠では {MODEL_LABEL}（{MODEL}）を使えないようです（上限が 0 になっています）。"
                    "Google AI Studio で無料枠の対象モデルを確認してください。")
        return "無料枠の利用上限に達しました。1分ほど待つか、翌日（太平洋時間の0時にリセット）にもう一度試してください。"
    if "NOT_FOUND" in msg or msg.startswith("404"):
        return f"モデル {MODEL} が見つかりません。このキーではまだ使えない可能性があります。"
    if "PERMISSION_DENIED" in msg or msg.startswith("403"):
        return f"このキーには {MODEL} を使う権限がありません。"
    return f"エラーが発生しました：{msg}"


def sidebar_settings() -> dict:
    with st.sidebar:
        st.markdown("### ⚙️ 設定")

        # API キー入力欄：入力したキーを最優先で使う。空欄なら .env のキーを使う。
        typed_key = st.text_input(
            "🔑 Gemini API キー", type="password", key="api_key_input",
            placeholder="AIza... を貼り付け",
            help="Google AI Studio で取得したキーを貼り付けてください。",
        ).strip()
        st.caption("[Google AI Studio でキーを取得する ↗](https://aistudio.google.com/apikey)")
        env_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
        api_key = typed_key or env_key

        if not api_key:
            st.warning("API キーを入力してください。")
        else:
            try:
                check_key(api_key)
                source = "入力したキー" if typed_key else ".env のキー"
                st.success(f"✅ {source}で接続できました")
            except Exception as e:
                st.error("❌ " + explain_error(e))

        st.caption(f"🤖 モデル：**{MODEL_LABEL}**（`{MODEL}`・無料枠）")

        temp_label = st.selectbox(
            "表現のバリエーション", list(TEMPERATURE_MODES), key="temp_mode",
            help="「ツールのおすすめ」は、要約・校正は控えめ、アイデア出しは多め、のようにツールごとに自動で調整します。",
        )
        st.divider()
    return {"api_key": api_key, "model": MODEL, "temperature": TEMPERATURE_MODES[temp_label]}


# ---------------------------------------------------------------------------
# 入力フォーム
# ---------------------------------------------------------------------------

def render_field(tool: Tool, f: Field):
    key = f"w__{tool.id}__{f.key}"
    if key not in st.session_state:
        if f.default is not None:
            st.session_state[key] = f.default
        elif f.kind in ("select", "radio"):
            st.session_state[key] = f.options[0]
        elif f.kind == "multiselect":
            st.session_state[key] = []
        elif f.kind == "slider":
            st.session_state[key] = f.min_value
        elif f.kind == "checkbox":
            st.session_state[key] = False
        else:
            st.session_state[key] = ""

    label = f.label + (" *" if f.required else "")
    if f.kind == "text":
        return st.text_input(label, key=key, placeholder=f.placeholder, help=f.help)
    if f.kind == "textarea":
        return st.text_area(label, key=key, placeholder=f.placeholder, help=f.help, height=f.height)
    if f.kind == "select":
        return st.selectbox(label, f.options, key=key, help=f.help)
    if f.kind == "radio":
        return st.radio(label, f.options, key=key, help=f.help, horizontal=True)
    if f.kind == "multiselect":
        return st.multiselect(label, f.options, key=key, help=f.help)
    if f.kind == "slider":
        return st.slider(label, f.min_value, f.max_value, key=key, help=f.help)
    if f.kind == "checkbox":
        return st.checkbox(f.label, key=key, help=f.help)
    raise ValueError(f"未対応の入力タイプ: {f.kind}")


def clear_inputs(tool: Tool):
    for f in tool.fields:
        st.session_state.pop(f"w__{tool.id}__{f.key}", None)
    st.session_state.pop(f"conv__{tool.id}", None)


# ---------------------------------------------------------------------------
# 生成・結果表示
# ---------------------------------------------------------------------------

def generate(tool: Tool, settings: dict, messages: list[dict], area) -> str | None:
    """ストリーミングで生成して全文を返す。失敗したら None。"""
    temperature = settings["temperature"] if settings["temperature"] is not None else tool.temperature
    try:
        with area.container(border=True):
            text = st.write_stream(
                stream_generate(settings["api_key"], settings["model"], tool.system_instruction, messages, temperature)
            )
        return text if isinstance(text, str) else "".join(map(str, text))
    except Exception as e:  # API キー不正・モデル名違い・レート制限など
        area.error("生成に失敗しました：" + explain_error(e))
        return None


def render_result(tool: Tool, settings: dict):
    conv_key = f"conv__{tool.id}"
    conv = st.session_state.get(conv_key)
    if not conv:
        st.info("左のフォームに入力して「" + tool.button_label + "」を押すと、ここに結果が表示されます。")
        return

    output = conv[-1]["text"]
    st.caption(f"{len(output):,} 文字 ・ 修正回数 {(len(conv) - 2) // 2} 回")
    tab_view, tab_copy = st.tabs(["📄 プレビュー", "📋 コピー用テキスト"])
    with tab_view:
        with st.container(border=True):
            st.markdown(output)
    with tab_copy:
        st.code(output, language=None, wrap_lines=True)
        st.caption("右上のアイコンでクリップボードにコピーできます。")

    c1, c2 = st.columns(2)
    c1.download_button(
        "⬇️ Markdown で保存", output, file_name=f"{tool.id}_{datetime.now():%Y%m%d_%H%M}.md",
        mime="text/markdown", use_container_width=True,
    )
    regenerate = c2.button("🔁 別パターンで再生成", use_container_width=True, key=f"regen__{tool.id}")

    # 追加の指示で修正（会話を続ける）
    with st.form(key=f"refine__{tool.id}", clear_on_submit=True, border=False):
        instruction = st.text_input(
            "✏️ 追加の指示で修正する", placeholder="例：もっと短く／もう少しくだけた感じに／2つ目の見出しを詳しく",
        )
        refine = st.form_submit_button("修正する", use_container_width=True)

    area = st.empty()
    if regenerate:
        new_messages = conv[:1]
        text = generate(tool, settings, new_messages, area)
        if text:
            st.session_state[conv_key] = new_messages + [{"role": "model", "text": text}]
            st.rerun()
    if refine and instruction.strip():
        new_messages = conv + [{"role": "user", "text": instruction.strip()}]
        text = generate(tool, settings, new_messages, area)
        if text:
            st.session_state[conv_key] = new_messages + [{"role": "model", "text": text}]
            st.rerun()


# ---------------------------------------------------------------------------
# ページ
# ---------------------------------------------------------------------------

def tool_page(tool: Tool, settings: dict):
    st.header(f"{tool.icon} {tool.name}")
    st.caption(tool.description)

    left, right = st.columns([5, 6], gap="large")

    with left:
        values = {f.key: render_field(tool, f) for f in tool.fields}
        b1, b2 = st.columns([3, 1])
        run = b1.button(f"✨ {tool.button_label}", type="primary", use_container_width=True, key=f"run__{tool.id}")
        b2.button("クリア", use_container_width=True, key=f"clear__{tool.id}", on_click=clear_inputs, args=(tool,))

    with right:
        st.subheader("結果")
        if run:
            missing = [f.label for f in tool.fields if f.required and not str(values[f.key]).strip()]
            if not settings["api_key"]:
                st.error("サイドバーで Gemini API キーを設定してください。")
            elif missing:
                st.warning("入力してください：" + "、".join(missing))
            else:
                prompt = tool.build_prompt(values)
                messages = [{"role": "user", "text": prompt}]
                text = generate(tool, settings, messages, st.empty())
                if text:
                    st.session_state[f"conv__{tool.id}"] = messages + [{"role": "model", "text": text}]
                    st.rerun()
                return
        render_result(tool, settings)


def main():
    settings = sidebar_settings()

    # 左のメニュー：tools.py の TOOLS の順番どおりに並べる
    pages = [
        st.Page(lambda t=tool: tool_page(t, settings), title=tool.name, icon=tool.icon,
                url_path=tool.id, default=(tool is TOOLS[0]))
        for tool in TOOLS
    ]
    nav = st.navigation(pages)

    st.title(f"✒️ {APP_TITLE}")
    nav.run()


main()
