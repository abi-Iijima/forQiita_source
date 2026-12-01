"""Qiita記事用: ペルソナの有無による生成回答の違いを比較するアプリ。"""

# 各種ライブラリ取得
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import streamlit as st
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

class ChatDatabricksSDK:
    """databricks-sdk の serving_endpoints.query() を使う ChatDatabricks 代替。"""

    def __init__(self, endpoint, temperature=0.0, max_tokens=None):
        """エンドポイント名と temperature・max_tokens を保持して初期化する。"""
        self._endpoint = endpoint
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._w = WorkspaceClient(config=Config(http_timeout_seconds=300))

    def invoke(self, messages):
        """エンドポイントへリクエストを送り、content と finish_reason を返す。"""
        response = self._w.serving_endpoints.query(
            name=self._endpoint,
            messages=messages,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
        )
        content = ""
        finish_reason = None
        if response.choices:
            choice = response.choices[0]
            content = choice.message.content if choice.message else ""
            finish_reason = choice.finish_reason
        # トークン量は画面に表示せず、ログで確認する。
        if response.usage:
            print(  # ログ: トークン量出力
                f"【トークン量ログ】endpoint={self._endpoint}, "
                f"入力={response.usage.prompt_tokens}, "
                f"出力={response.usage.completion_tokens}, "
                f"合計={response.usage.total_tokens}"
            )
        return SimpleNamespace(
            content=content,
            response_metadata={"finish_reason": finish_reason},
        )


st.set_page_config(page_title="ペルソナの有無による生成回答比較", layout="wide")

# 設定値定義
MODEL_ENDPOINT = os.getenv("MODEL_ENDPOINT", "databricks-qwen35-122b-a10b")

# LLM呼び出しの429(レート制限)回避用: 呼び出しごとの時間差(秒)
LLM_CALL_STAGGER_SECONDS: float = 1.5

# ペルソナ「あり」側のシステムプロンプト（直接文字列）
PROMPT_WITH_PERSONA = """あなたはITイベントに参加した参加者です。
あなたは、イベント参加者役のペルソナAIとして、イベント後のイベント振り返り会に参加者代表として出席しています。
振り返り会の内容は、イベント運営者へ提供され、今後のイベント改善のために開催されます。
振り返り会には、司会者と参加者が2名の、計3名が参加しています。
以下の情報を、回答生成の参考にしてください。

【ペルソナのプロフィール】
・職業: ITエンジニア(新卒一年目)
・性別: 男性
・年齢: 23歳
・学歴: 情報学部卒業
・得意分野: 機械学習、Python、遺伝的アルゴリズム
・興味: AIの効率的な使い方、AIを用いた分析
・人柄: 好奇心が強く、自分の疑問を徹底的に追求します。また、他人との交流も活発的で、自分から進んでコミュニケーションを図ります。

【参加したイベントの概要】
・イベント名: AI技術共有座談会
・開催目的: 1年目から5年目までの若手エンジニアが、業務の中で身に付けたAIに関する技術や知識を共有し、エンジニアとしての成長を促進する
・開催日: 毎月第二月曜日
・開催場所: オンライン
・イベント規模: 100人

"""

# ペルソナ「なし」側はシステムプロンプトを設定しない（None）。


def extract_visible_text(content)-> str:
    """content を再帰的に走査し、reasoning 等を除いた表示用テキストを返す。"""
    if isinstance(content, str):
        stripped = content.strip()
        if stripped.startswith(("[", "{")):
            try:
                return extract_visible_text(json.loads(stripped))
            except json.JSONDecodeError:
                pass
        return stripped
    if isinstance(content, list):
        parts = [extract_visible_text(item) for item in content]
        return "\n".join(part for part in parts if part)
    if isinstance(content, dict):
        kind = content.get("type")
        if kind in ("reasoning", "summary_text", "function_call"):
            return ""
        if kind in ("text", "output_text"):
            return extract_visible_text(content.get("text", ""))
        if kind == "message":
            return extract_visible_text(content.get("content", []))
        if "output" in content:
            return extract_visible_text(content["output"])
        if "content" in content:
            return extract_visible_text(content["content"])
    return ""


def generate_reply(llm, prompt, history, theme="")-> str:
    """システムプロンプト（Noneの場合は未設定）と直近20件の履歴から LLM の発言を生成する。"""
    transcript = "\n".join(f"{item['speaker']}: {item['text']}" for item in history[-20:])
    user_content = f"これまでの議論の履歴はこちらです。:\n{transcript}\n\n以上を踏まえて、あなたの観点から今回の発言をしてください。"
    # 議論テーマ（未入力可）: 入力されている場合のみユーザーメッセージ側にテーマを添える。
    # 会話が長くなり直近20件の履歴から冒頭のやり取りが消えても、論点を維持するため。
    if theme and theme.strip():
        user_content = (
            f"本日の議論テーマは以下のとおりです。このテーマから逸脱しないように発言してください。\nテーマ: {theme.strip()}\n\n"
            + user_content
        )
    # システムプロンプト（ペルソナ「なし」側は未入力: SYSTEMメッセージを含めず呼び出す）
    messages = [ChatMessage(content=user_content, role=ChatMessageRole.USER)]
    if prompt:
        messages.insert(0, ChatMessage(content=prompt, role=ChatMessageRole.SYSTEM))
    response = llm.invoke(messages)
    reply = extract_visible_text(response.content)
    if not reply:
        blocks = response.content if isinstance(response.content, list) else [response.content]
        block_types = [
            block.get("type", "unknown") if isinstance(block, dict) else type(block).__name__
            for block in blocks
        ]
        metadata = getattr(response, "response_metadata", {}) or {}
        # トークン枯渇時はフォールバック文を返し例外を送出しない
        reply = (
            "（出力トークン上限に達したため、表示用テキストを生成できませんでした。"
            f"応答ブロック種別={block_types}, "
            f"終了理由={metadata.get('finish_reason', metadata.get('stop_reason', '不明'))}）"
        )
    return reply

# ----以下、メイン処理----

# 画面タイトル、補足
st.title("AIチャットアプリ_ペルソナの有無による回答の比較")

# 会話履歴関連の処理
if "chat_history" not in st.session_state:
    st.session_state.chat_history = [{"speaker": "system", "text": "議論を開始します。"}]

for item in st.session_state.chat_history:
    if item["speaker"] == "system":
        st.caption(item["text"])
    else:
        with st.chat_message("user" if item["speaker"] == "司会者" else "assistant"):
            st.markdown(f"**{item['speaker']}**")
            st.write(item["text"])

# 会話テーマ用ui
theme = st.sidebar.text_input(
    "議論テーマ",
    key="discussion_theme",
    placeholder="",
)

# ユーザの入力
user_input = st.chat_input("司会者として質問や指示を入力してください")

# llm呼び出し&回答出力
if user_input:
    try:
        # Qwen3.5 は回答前に推論し、max_tokens は推論と表示文で共有される。
        # ペルソナ「あり」「なし」の2台分の回答を並列生成する。。
        # 2台とも司会者入力時点の履歴スナップショットのみを参照し、同ターンの相手側の発言は参照しない。
        history_snapshot = list(st.session_state.chat_history) + [{"speaker": "司会者", "text": user_input}]
        prompt_jobs: list[str | None] = [PROMPT_WITH_PERSONA, None]  # ペルソナ「なし」側はシステムプロンプト未入力
        job_speakers: list[str] = ["ペルソナあり", "ペルソナなし"]
        attendance: int = len(prompt_jobs)

        def invoke_persona(prompt, speaker_label, delay_seconds=0.0)-> str:
            """1台分の回答を、429回避の時間差を設けて生成する。"""
            time.sleep(delay_seconds)
            thread_llm = ChatDatabricksSDK(endpoint=MODEL_ENDPOINT, temperature=0.2, max_tokens=16384)
            return generate_reply(thread_llm, prompt, history_snapshot, theme)

        with ThreadPoolExecutor(max_workers=attendance) as executor:
            futures = [
                executor.submit(invoke_persona, prompt, speaker, i * LLM_CALL_STAGGER_SECONDS)
                for i, (prompt, speaker) in enumerate(zip(prompt_jobs, job_speakers))
            ]
            # futures の並び順（ペルソナあり→ペルソナなし）で結果を取得し、履歴へ追記する。
            replies = [future.result() for future in futures]
        history = st.session_state.chat_history
        history.append({"speaker": "司会者", "text": user_input})
        for speaker_label, reply in zip(job_speakers, replies):
            history.append({"speaker": speaker_label, "text": reply})
        st.rerun()
    except Exception as exc:
        st.error("モデルの呼び出しに失敗しました。エンドポイント名とアプリのクエリ権限を確認してください。")
        st.exception(exc)

st.sidebar.title("メニュー")
if st.sidebar.button("🔄 会話を新しく始める"):
    st.session_state.chat_history = [{"speaker": "system", "text": "議論を開始します。"}]
    st.rerun()