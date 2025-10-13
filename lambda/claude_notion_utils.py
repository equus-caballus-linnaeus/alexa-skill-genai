# -*- coding: utf-8 -*-
"""
Claude整理機能をNotion保存に統合するユーティリティ
Version: 3.8 - Use with_options(timeout=...) for guaranteed timeout
"""
import re
import logging
from typing import Optional, Dict, Any

from claude_utils import get_claude_client, call_claude_chat_once
from config import CLAUDE_MODEL

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.DEBUG)
LOGGER.warning("[CLAUDE_NOTION_UTILS] Module loaded - Version 3.8 WITH_OPTIONS (guaranteed timeout)")
print("[FORCE-PRINT] claude_notion_utils.py Version 3.8 WITH_OPTIONS loaded")

def parse_claude_instruction(content: str) -> Dict[str, Any]:
    """
    contentから指示と本文を抽出

    パターン1: 「指示、内容、以上」形式 (音声用)
      例: 「要約して、今日は天気が良かった、以上」
    パターン2: 「指示して、内容、以上」形式
      例: 「要約して、今日は天気が良かった、以上」
    パターン3: 指示なし → そのまま

    Args:
        content: ユーザーが発話した内容

    Returns:
        {
            'instruction': 指示内容 or None,
            'content': 本文,
            'has_instruction': True/False
        }
    """
    # 強制的にログを出力（複数の方法で）
    print(f"[PARSE-PRINT] Raw input: '{content}'")  # print も試す
    LOGGER.warning(f"[PARSE-WARNING] Raw input: '{content}'")  # WARNING レベルも試す
    LOGGER.info(f"[PARSE] Raw input: '{content}'")

    if not content:
        return {
            'instruction': None,
            'content': '',
            'has_instruction': False
        }

    # パターン1: 「〜して、内容、以上」形式
    # 例: 「要約して、今日は天気が良かった、以上」
    match = re.search(r'^(.+?して)、(.+?)、以上$', content)
    if match:
        LOGGER.info(f"[PARSE] Pattern 1 matched!")
        instruction = match.group(1).strip()  # 「要約して」
        main_content = match.group(2).strip()  # 「今日は天気が良かった」
        return {
            'instruction': instruction,
            'content': main_content,
            'has_instruction': True
        }

    # パターン2: 「〜、内容、以上」形式（「して」なし）
    # 例: 「要約、今日は天気が良かった、以上」
    match = re.search(r'^(.+?)、(.+?)、以上$', content)
    if match:
        LOGGER.info(f"[PARSE] Pattern 2 matched!")
        instruction = match.group(1).strip()
        main_content = match.group(2).strip()
        return {
            'instruction': instruction + 'して',  # 「要約」→「要約して」
            'content': main_content,
            'has_instruction': True
        }

    # パターン3: 指示なし
    LOGGER.info(f"[PARSE] No pattern matched, treating as plain content")
    return {
        'instruction': None,
        'content': content,
        'has_instruction': False
    }

def should_use_claude(parsed_data: Dict[str, Any]) -> bool:
    """
    Claude処理を実行すべきか判断

    判断基準:
      1. 指示がある
      2. 内容が400字以内
      3. 内容が空でない
      4. または指示語（「その内容」等）を含む

    Args:
        parsed_data: parse_claude_instruction()の結果

    Returns:
        True: Claude処理を実行
        False: そのまま保存
    """
    print(f"[FORCE-PRINT] should_use_claude called: {parsed_data}")
    LOGGER.warning(f"[CLAUDE_NOTION] should_use_claude CALLED with: has_instruction={parsed_data['has_instruction']}, content='{parsed_data['content']}'")
    content = parsed_data['content']

    # 指示語パターン（会話履歴参照が必要）
    reference_patterns = ['その内容', 'それ', 'あれ', 'この内容', '前の', '先ほどの']
    has_reference = any(pattern in content for pattern in reference_patterns)

    # 指示語がある場合は、指示がなくてもClaude処理する
    if has_reference:
        LOGGER.info(f"[CLAUDE_NOTION] Reference word detected in content, will use Claude with history")
        return True

    # 指示がない場合はそのまま保存
    if not parsed_data['has_instruction']:
        return False

    # 空の場合は処理しない
    if not content or len(content.strip()) == 0:
        return False

    # 長すぎる場合はそのまま保存（タイムアウトリスク）
    if len(content) > 400:
        LOGGER.info(f"[CLAUDE_NOTION] Content too long ({len(content)} chars), skipping Claude")
        return False

    return True

def organize_with_claude(instruction: str, content: str, history: list = None) -> Optional[Dict[str, str]]:
    """
    Claudeで内容を整理し、タイトルと本文を生成
    Claudeが会話履歴とユーザーの意図を理解して、適切な形式で返す

    タイムアウト: 3.0秒
    max_tokens: 300

    Args:
        instruction: 整理の指示（例: "要約して"）、Noneの場合もClaudeが判断
        content: 整理する内容、または指示語（「その内容」など）
        history: 会話履歴（指示語を解決するため）

    Returns:
        {"title": タイトル, "content": 本文} or None（失敗時）
    """
    LOGGER.info(f"[CLAUDE_NOTION] organize_with_claude CALLED: instruction='{instruction}', content='{content}', history_len={len(history) if history else 0}")
    try:
        # システムプロンプト（Claudeに判断を任せる）
        system_prompt = (
            "あなたはユーザーの意図を理解して、適切にNotionに保存する内容を生成するアシスタントです。\n"
            "会話履歴とユーザーの指示を見て、以下を判断してください：\n"
            "- 指示語（「その内容」など）がある場合：会話履歴から該当する内容を特定\n"
            "- 整理指示（「要約して」など）がある場合：指示に従って整理\n"
            "- どちらでもない場合：内容をそのまま使用\n"
            "タイトルと本文の長さ・詳細度は、ユーザーの意図に応じて適切に調整してください。\n"
            "\n"
            "必ず以下の形式で返してください:\n"
            "タイトル: [適切なタイトル]\n"
            "---\n"
            "[本文]"
        )

        # 会話履歴を含めたメッセージ構築
        messages = []

        # 履歴がある場合は追加（最新5件のみ、空でないものだけ）
        if history:
            LOGGER.info(f"[CLAUDE_NOTION] Processing {len(history)} history items")
            for idx, item in enumerate(history[-5:]):
                content_text = item.get("text", "")
                role = item.get("role", "user")
                # 空でないメッセージのみ追加
                if content_text and content_text.strip():
                    messages.append({
                        "role": role,
                        "content": content_text
                    })
                    LOGGER.info(f"[CLAUDE_NOTION] Added history[{idx}]: role={role}, content_len={len(content_text)}")
                else:
                    LOGGER.warning(f"[CLAUDE_NOTION] Skipped empty history[{idx}]: role={role}")
        else:
            LOGGER.warning("[CLAUDE_NOTION] No conversation history available")

        # ユーザープロンプト（Claudeに判断を任せる）
        if instruction:
            user_prompt = f"指示: {instruction}\n内容: {content}"
            LOGGER.info(f"[CLAUDE_NOTION] With instruction: '{instruction}', content: '{content}'")
        else:
            user_prompt = f"{content}"
            LOGGER.info(f"[CLAUDE_NOTION] Content only: '{content}'")


        # 最終プロンプトも空でないことを確認
        if user_prompt and user_prompt.strip():
            messages.append({"role": "user", "content": user_prompt})

        # メッセージが空の場合はエラー
        if not messages:
            LOGGER.warning("[CLAUDE_NOTION] No valid messages to send to Claude")
            return None

        # Claude API呼び出し
        LOGGER.info(f"[CLAUDE_NOTION] Organizing: instruction='{instruction}', content_len={len(content)}, messages_count={len(messages)}")

        client = get_claude_client(timeout_sec=3.0)
        organized = call_claude_chat_once(
            client=client,
            model=CLAUDE_MODEL,
            messages=messages,
            timeout_sec=3.0,
            max_tokens=300,  # Claudeの判断で長さを調整できるように余裕を持たせる
            system_prompt=system_prompt
        )

        if organized:
            LOGGER.info(f"[CLAUDE_NOTION] Organization success: {len(organized)} chars")

            # タイトルと本文を分離
            if "タイトル:" in organized and "---" in organized:
                parts = organized.split("---", 1)
                title_line = parts[0].strip()
                content_part = parts[1].strip() if len(parts) > 1 else ""

                # "タイトル: " を除去
                title = title_line.replace("タイトル:", "").strip()

                LOGGER.info(f"[CLAUDE_NOTION] Extracted title: '{title}', content_len: {len(content_part)}")
                return {"title": title, "content": content_part}
            else:
                # フォーマットが正しくない場合はフォールバック
                LOGGER.warning(f"[CLAUDE_NOTION] Format error, using organized text as content")
                # 最初の30文字をタイトルに
                title = organized[:30] if len(organized) > 30 else organized
                return {"title": title, "content": organized}
        else:
            LOGGER.warning(f"[CLAUDE_NOTION] Organization returned empty")
            return None

    except Exception as e:
        LOGGER.warning(f"[CLAUDE_NOTION] Organization failed: {type(e).__name__}: {e}")
        return None  # フォールバックで元の内容を使用
