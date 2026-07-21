from __future__ import annotations

from pathlib import Path


PLACEHOLDER = "{{ASR_TEXT}}"


class PromptError(ValueError):
    """Raised when a prompt template cannot be used safely."""


def load_prompt_template(path: Path) -> str:
    try:
        template = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise PromptError(f"无法读取提示词文件 {path}：{exc}") from exc
    count = template.count(PLACEHOLDER)
    if count != 1:
        raise PromptError(f"提示词必须包含且只包含一次 {PLACEHOLDER}，当前为 {count} 次")
    return template


def render_prompt(template: str, asr_text: str) -> str:
    if template.count(PLACEHOLDER) != 1:
        raise PromptError(f"提示词必须包含且只包含一次 {PLACEHOLDER}")
    if not isinstance(asr_text, str) or not asr_text.strip():
        raise PromptError("ASR 文本不能为空")
    return template.replace(PLACEHOLDER, asr_text.strip())


def render_format_repair(raw_response: str) -> str:
    return f"""下面是你刚才的判断。直接修复格式，不要展示思考过程，不得重新判断、改变场景结论、开会结论或置信度。总结不超过 60 个汉字，不要重复。

原始输出开始：
{raw_response.strip()}
原始输出结束。

只输出下面三行，不要添加其他文字：
总结：<保留原总结>
开会？：<保留原来的 是 / 否 / 无法判断>
置信度：<保留原来的 0-100%>
"""
