# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Personal AI writing tool (「AIライティングツール」) built with Python + Streamlit + Gemini API. Single user, intentionally **no database and no authentication**. All UI text and prompts are in Japanese.

## Commands

```powershell
pip install -r requirements.txt     # streamlit, google-genai, python-dotenv
streamlit run app.py                # http://localhost:8501 (or: python -m streamlit run app.py)
```

The API key is entered in the sidebar's password box (`api_key_input`), which is always shown. A typed key takes priority. If the box is empty, the app falls back to `.env` (`GEMINI_API_KEY`, or `GOOGLE_API_KEY`), copied from `.env.example`. A typed key lives only in session state, so a browser reload clears it.

The model is fixed to `gemini-3.5-flash` (the `MODEL` and `MODEL_LABEL` constants in `app.py`) because the user wants to stay on the Gemini free tier. As of 2026-12, Google's pricing page confirmed a free tier only for `gemini-3.5-flash-lite`, and did not list `gemini-3.5-flash`. If the free tier rejects the model, the user sees a 429 error with `limit: 0`, which `explain_error()` reports as "not available on this key's free tier". There is no model picker and no environment override. Do not switch to a paid-only model without asking.

There is no test suite, linter, or build step. To check that pages render, use `streamlit.testing.v1.AppTest`. `AppTest.switch_page` only works with file-based pages, and this app uses callable pages, so to test a page other than the default one, replace `st.navigation` with a stub that picks the page by `url_path` and calls `page._page()`. The default page has an empty `url_path`.

## Architecture

The design is data-driven. **`tools.py` defines what each tool is, and `app.py` is a generic renderer that never mentions specific tools.**

- `tools.py`: a `Tool` has an id, name, icon, description, a list of `Field`s, a `build_prompt(values: dict) -> str`, an optional `system_prompt`, a default `temperature`, and a `button_label`. `Tool.system_instruction` puts the shared `BASE_SYSTEM` prompt in front of the tool's own `system_prompt`. The order of the `TOOLS` list is the order of the left sidebar menu, and its first entry is the default page. To add a tool, define a `Tool` and add it to `TOOLS`. Nothing in `app.py` needs to change unless you need a new `Field.kind`; those are handled in `render_field`.
- `app.py`: builds one `st.Page` per tool (callable pages, `url_path=tool.id`) and passes them to `st.navigation`. The app heading `APP_TITLE` is drawn above `nav.run()`. The sidebar holds the API key, a caption naming the fixed model, and the temperature mode. `check_key()` validates the key with `client.models.get(model=MODEL)`, which generates no text and so uses no generation quota. Success shows ✅ and an exception shows ❌. Successes are cached for 1 hour. Exceptions are deliberately not cached, because `st.cache_data` does not store them, so a corrected key is checked again right away. The temperature mode "ツールのおすすめ" (`None`) means the tool's own `temperature` is used.
- `gemini_client.py`: uses the **`google-genai` SDK** (`from google import genai`), not the deprecated `google-generativeai`. The client is cached per API key with `st.cache_resource`. `stream_generate` takes `[{"role": "user"|"model", "text": ...}]` and yields text chunks for `st.write_stream`.

### Session-state conventions in `app.py`

- **Widget keys are `w__{tool.id}__{field.key}`.** At the top of the script, every `w__*` key is written back to itself. Without this, Streamlit drops the state of widgets that were not rendered, and inputs would be lost when the user switches tools. Because of this, a default value is set by writing `st.session_state[key]` before the widget is created. Widgets must not receive `value=` or `index=`, or Streamlit warns about a widget that has both a default and a Session State value.
- **`conv__{tool.id}` holds the conversation for each tool**: the built prompt, then alternating model and user turns. "追加の指示で修正" (refine) appends the user's instruction and sends the whole conversation, so the edit is multi-turn. "別パターンで再生成" (regenerate) sends only `conv[:1]`. The result shown is always `conv[-1]["text"]`.
- Generation streams into a placeholder, saves the result to `conv__*`, then calls `st.rerun()`. The rerun redraws the result with its tabs and buttons, and avoids showing the output twice in the same run. API errors are caught in `generate()` and shown with `st.error`.
