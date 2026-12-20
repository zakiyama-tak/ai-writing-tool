"""Gemini API との通信をまとめたモジュール。"""

from __future__ import annotations

from collections.abc import Iterator

import streamlit as st
from google import genai
from google.genai import types


@st.cache_resource(show_spinner=False)
def get_client(api_key: str) -> genai.Client:
    """API キーごとにクライアントを使い回す。"""
    return genai.Client(api_key=api_key)


def to_contents(messages: list[dict]) -> list[types.Content]:
    """[{"role": "user"|"model", "text": "..."}] を Gemini の contents 形式に変換する。"""
    return [
        types.Content(role=m["role"], parts=[types.Part.from_text(text=m["text"])])
        for m in messages
    ]


def stream_generate(
    api_key: str,
    model: str,
    system_instruction: str,
    messages: list[dict],
    temperature: float,
) -> Iterator[str]:
    """テキストを少しずつ返すジェネレーター（st.write_stream にそのまま渡せる）。"""
    client = get_client(api_key)
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temperature,
    )
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=to_contents(messages),
        config=config,
    ):
        if chunk.text:
            yield chunk.text
