# -*- coding: utf-8 -*-
import os
from typing import Optional, List, Dict
from anthropic import Anthropic, APIError, APITimeoutError, RateLimitError
import httpx

import logging
_logger = logging.getLogger(__name__)

_DEFAULT_HTTP_TIMEOUT = 5.0  # Alexa 8s制限対策：APIタイムアウトは5秒
_MAX_TOKENS = 150            # 柔軟な応答長（プロンプトで長さ制御）

def _get_claude_api_key() -> str:
    """環境変数からAPIキーを取得（遅延評価：config.pyで.envを読み込んだ後に取得）"""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if api_key:
        _logger.info(f"Claude API Key loaded: {api_key[:10]}...{api_key[-4:]}")
    else:
        _logger.error("Claude API Key is empty!")
    return api_key

def get_claude_client(timeout_sec: Optional[float] = None) -> Anthropic:
    print(f"[FORCE-DEBUG] get_claude_client() ENTRY, timeout_sec={timeout_sec}")
    timeout = float(timeout_sec or _DEFAULT_HTTP_TIMEOUT)
    print(f"[FORCE-DEBUG] Timeout set to: {timeout}s")

    api_key = _get_claude_api_key()  # 関数呼び出し時に取得（config.py実行後）
    print(f"[FORCE-DEBUG] API key retrieved: {len(api_key) if api_key else 0} chars")

    # httpx.Timeoutオブジェクトを作成
    print("[FORCE-DEBUG] Creating httpx.Timeout config...")
    timeout_config = httpx.Timeout(
        timeout=timeout,      # 全体のタイムアウト
        connect=timeout,      # 接続タイムアウト
        read=timeout,         # 読み取りタイムアウト
        write=timeout,        # 書き込みタイムアウト
        pool=timeout          # プールタイムアウト
    )
    print("[FORCE-DEBUG] httpx.Timeout config created")

    # Anthropic クライアントに timeout を直接渡す（http_client は渡さない）
    print("[FORCE-DEBUG] Creating Anthropic client...")
    client = Anthropic(api_key=api_key, timeout=timeout_config)
    print("[FORCE-DEBUG] Anthropic client created successfully")
    return client

def call_claude_chat_once(
    client: Anthropic,
    model: str,
    messages: List[Dict[str, str]],
    *,
    timeout_sec: Optional[float] = None,
    max_tokens: int = _MAX_TOKENS,
    system_prompt: Optional[str] = None
) -> str:
    """Claude Messages APIを1回だけ呼ぶ（失敗時は空文字で返す）。"""
    import logging
    logger = logging.getLogger(__name__)

    print("[FORCE-DEBUG] call_claude_chat_once() ENTRY")
    t = float(timeout_sec or _DEFAULT_HTTP_TIMEOUT)
    print(f"[FORCE-DEBUG] timeout={t}s, max_tokens={max_tokens}")
    logger.warning(f"[CLAUDE] Calling Claude API: model={model}, timeout={t}s, max_tokens={max_tokens}")

    try:
        # Anthropic APIはsystem promptを別パラメータとして渡す
        # messagesからsystem roleを除外
        print(f"[FORCE-DEBUG] Processing {len(messages)} messages...")
        logger.info(f"[CLAUDE] Processing messages: count={len(messages)}")
        api_messages = []
        for msg in messages:
            if msg.get("role") == "system":
                # systemメッセージはsystem_promptに統合
                if system_prompt is None:
                    system_prompt = msg.get("content", "")
                else:
                    system_prompt += "\n" + msg.get("content", "")
            else:
                api_messages.append(msg)

        print(f"[FORCE-DEBUG] Prepared {len(api_messages)} API messages")

        # Claude APIの呼び出し
        kwargs = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": api_messages
        }

        if system_prompt:
            kwargs["system"] = system_prompt
            print(f"[FORCE-DEBUG] System prompt length: {len(system_prompt)}")

        # with_options() を使ってタイムアウトを確実に適用
        print(f"[FORCE-DEBUG] About to call with_options(timeout={t})...")
        logger.warning(f"[CLAUDE] Sending request to Claude API with_options(timeout={t}s)...")

        client_with_timeout = client.with_options(timeout=t)
        print("[FORCE-DEBUG] with_options() completed, calling messages.create()...")

        resp = client_with_timeout.messages.create(**kwargs)
        print("[FORCE-DEBUG] messages.create() returned!")
        logger.warning(f"[CLAUDE] Claude API responded")

        # レスポンスからテキストを抽出
        text = ""
        for block in resp.content:
            if hasattr(block, 'text'):
                text += block.text

        text = text.strip()
        print(f"[FORCE-DEBUG] Extracted text: {len(text)} chars")
        logger.info(f"[CLAUDE] Claude API success: response length={len(text)}")
        return text
    except (APITimeoutError, RateLimitError, APIError, Exception) as e:
        print(f"[FORCE-DEBUG] EXCEPTION in call_claude_chat_once: {type(e).__name__}: {str(e)}")
        logger.error(f"[CLAUDE] Claude API Error: {type(e).__name__}: {str(e)}")
        return ""  # 上位で即収束し「続けて」を促す
