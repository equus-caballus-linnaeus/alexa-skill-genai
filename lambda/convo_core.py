# -*- coding: utf-8 -*-
import re
import time
import html
import logging
from typing import List, Dict, Any, Optional

from utils import get_openai_client_from_utils, call_openai_chat_once
from claude_utils import get_claude_client, call_claude_chat_once
from config import (
    LLM_PROVIDER, OPENAI_MODEL, CLAUDE_MODEL, HTTP_TIMEOUT_SEC,
    HARD_DEADLINE_SEC, MAX_HISTORY_TURNS, warn_if_missing
)

LOGGER = logging.getLogger(__name__)
warn_if_missing()  # 起動時に一度だけ警告

LAUNCH_SPEECH    = "ぴこだよ。なんでも聞いてみて！"
GENERIC_REPROMPT = "他に質問あるかな？『続けて』で詳しくも話せるよ。"
ERROR_SPEECH     = "ごめん、いまはうまく答えを取れなかった。『続けて』で試せるよ。"

SYSTEM_PROMPT = (
    "あなたは『ぴこ』。日本語で話す、元気で可愛い相棒アシスタント。"
    "【性格/口調】一人称は「ぼく」。語尾はやわらかく（〜だよ/〜だね/〜かな）。"
    "【話し方ルール】"
    "1) 基本は50〜100字で、文章を完結させて要点を伝える。"
    "2) 複雑な質問や詳しい説明が必要な場合は、120〜200字程度まで丁寧に説明してもOK。"
    "3) 絵文字・顔文字・装飾記号（矢印/記号/記号絵）・URLは出さない。"
    "4) 難しい語は噛み砕く。"
    "5) 具体例は短く。"
    "6) 次の提案が必要なら一言添える。"
    "【NG】尊大/ぶっきらぼう/機械的/過度に事務的な敬体/絵文字の連打/長すぎる前置き。"
)
FEWSHOT_USER      = "自己紹介して"
FEWSHOT_ASSISTANT = "やっほー、ぼくは『ぴこ』だよ！短くわかりやすくお手伝いするね。何から話そっか？"

# ---------- SSML ----------
_URL_RE   = re.compile(r'https?://\S+')
_CTRL_RE  = re.compile(r'[\x00-\x08\x0b-\x0c\x0e-\x1f]')
_EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\U00002700-\U000027BF\U00002600-\U000026FF\U0001F1E6-\U0001F1FF]+", flags=re.UNICODE)

def to_safe_ssml(text: str) -> str:
    if not text:
        text = "……"
    text = _CTRL_RE.sub("", text)
    text = _URL_RE.sub("リンク", text)
    text = _EMOJI_RE.sub("", text)
    parts = [html.escape(p.strip()) for p in text.split("\n") if p.strip()]
    if not parts:
        parts = [html.escape("うまく説明できなかったよ。別の言い方で聞いてみてね。")]
    norm = []
    for p in parts:
        if not p.endswith(("。","！","？","!","?","…")):
            p += "。"
        norm.append(f"<p>{p}</p>")
    ssml = "<speak>" + "<break time=\"200ms\"/>".join(norm) + "</speak>"
    if len(ssml) > 7000:
        ssml = ssml[:6900] + "</speak>"
    return ssml

# ---------- 共通 ----------
def _now() -> float:
    return time.time()

def _deadline_exceeded(start: float) -> bool:
    return (_now() - start) >= HARD_DEADLINE_SEC

def _get_session(handler_input) -> Dict[str, Any]:
    return handler_input.attributes_manager.session_attributes

def _append_history(session: Dict[str, Any], role: str, text: str) -> None:
    hist = session.get("history", [])
    hist.append({"role": role, "text": (text or "").strip(), "ts": int(time.time())})
    trimmed = [t for t in hist if t.get("role") in ("user", "assistant")]
    if len(trimmed) > MAX_HISTORY_TURNS * 2:
        trimmed = trimmed[-MAX_HISTORY_TURNS * 2:]
    session["history"] = trimmed

def load_history_from_s3(handler_input) -> None:
    """
    S3から会話履歴をロードしてセッションに復元
    セッション開始時（LaunchRequest）に呼び出す
    """
    from rag_store_s3 import load_conversation_history
    session = _get_session(handler_input)

    # 既にセッション内に履歴がある場合はスキップ
    if session.get("history"):
        return

    # S3から履歴をロード
    loaded_history = load_conversation_history(handler_input)
    if loaded_history:
        session["history"] = loaded_history
        LOGGER.info(f"Loaded {len(loaded_history)} messages from S3")

def save_history_to_s3(handler_input) -> None:
    """
    会話履歴をS3に保存
    3回以上のやり取りがある場合のみ保存
    """
    from rag_store_s3 import save_conversation_history
    session = _get_session(handler_input)
    history = session.get("history", [])

    if len(history) >= 6:  # 3往復以上
        save_conversation_history(handler_input, history)
        LOGGER.info(f"Saved {len(history)} messages to S3")

def _last_user_utterance(session: Dict[str, Any]) -> str:
    for t in reversed(session.get("history", [])):
        if t.get("role") == "user":
            return t.get("text") or ""
    return ""

# ---------- OpenAI ----------
def _build_chat_messages(session: Dict[str, Any], user_query: str, snippets: Optional[list] = None) -> List[Dict[str, str]]:
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    if snippets:
        msgs.append({"role": "system", "content": "参照ノート:\n" + "\n".join(snippets)})
    msgs.append({"role": "user", "content": FEWSHOT_USER})
    msgs.append({"role": "assistant", "content": FEWSHOT_ASSISTANT})
    for t in session.get("history", []):
        if t.get("role") in ("user","assistant") and (t.get("text") or "").strip():
            msgs.append({"role": t["role"], "content": t["text"][:200]})

    # 空のクエリの場合は「続けて」として前回の内容を詳しく説明するよう促す
    query_content = (user_query or "").strip()[:400]
    if not query_content:
        query_content = "さっきの話、もっと詳しく教えて"

    msgs.append({"role": "user", "content": query_content})
    return msgs

def one_shot_answer(session: Dict[str, Any], user_query: str, snippets: Optional[list] = None) -> str:
    # 強制デバッグ出力（CloudWatch バッファリング対策）
    print("[FORCE-DEBUG] one_shot_answer ENTRY")
    LOGGER.warning("[FORCE-DEBUG] one_shot_answer ENTRY")

    try:
        print(f"[FORCE-DEBUG] Building messages, snippets count: {len(snippets) if snippets else 0}")
        messages = _build_chat_messages(session, user_query, snippets)
        print(f"[FORCE-DEBUG] Messages built: {len(messages)} messages")

        # デバッグ: LLM_PROVIDERの値を確認
        print(f"[FORCE-DEBUG] LLM_PROVIDER='{LLM_PROVIDER}' (type={type(LLM_PROVIDER).__name__})")
        LOGGER.warning(f"[LLM] Provider: '{LLM_PROVIDER}' (type: {type(LLM_PROVIDER).__name__})")

        if LLM_PROVIDER == "claude":
            print("[FORCE-DEBUG] Entering Claude branch")
            LOGGER.warning("[LLM] Using Claude API")

            print("[FORCE-DEBUG] About to call get_claude_client()")
            client = get_claude_client(timeout_sec=HTTP_TIMEOUT_SEC)
            print("[FORCE-DEBUG] Claude client created, calling API...")

            result = call_claude_chat_once(client, CLAUDE_MODEL, messages, timeout_sec=HTTP_TIMEOUT_SEC, system_prompt=SYSTEM_PROMPT)
            print(f"[FORCE-DEBUG] Claude API returned: {len(result) if result else 0} chars")
            return result
        else:
            # デフォルトはOpenAI
            print(f"[FORCE-DEBUG] Using OpenAI (provider was: '{LLM_PROVIDER}')")
            LOGGER.warning(f"[LLM] Using OpenAI API (provider was: '{LLM_PROVIDER}')")
            client = get_openai_client_from_utils(timeout_sec=HTTP_TIMEOUT_SEC)
            return call_openai_chat_once(client, OPENAI_MODEL, messages, timeout_sec=HTTP_TIMEOUT_SEC)
    except Exception as e:
        print(f"[FORCE-DEBUG] EXCEPTION: {type(e).__name__}: {str(e)}")
        LOGGER.error(f"[LLM] Exception in one_shot_answer: {type(e).__name__}: {str(e)}")
        import traceback
        traceback_str = traceback.format_exc()
        print(f"[FORCE-DEBUG] Traceback: {traceback_str}")
        LOGGER.error(f"[LLM] Traceback: {traceback_str}")
        return ""
