"""One targeted correction on rejected local reading notes. Never retry an accepted note."""

from __future__ import annotations

import json

from .contract import NotePipeline, ReadResult
from .gloss import key, request
from .review import Review

REVISION: NotePipeline = "reading-editor-v3"

_MESSAGES = {
    "text": "使用完整简短的中文句子",
    "unfinished": "缺少实际主张，不能停在引导语",
    "number": "不能改变或引入数字",
    "quantity": "核对精确的数量、范围和单位",
    "symbol": "核对专业标识符",
    "unverified_expansion": "直接保留原缩写，不要猜测中文全称",
    "study": "保留研究性质",
    "condition": "说明适用条件和例外",
    "conditional": "须写明若引入这一前提，不能自行判定引入与否",
    "beyond": "须保留超出什么范围这一条件",
    "open": "说明具体什么仍待定",
    "lost_open": "明确事项仍待定",
    "consider": "保留考虑这一语气，不可加强为必须执行",
    "evaluation": "评估与采纳分开",
    "optional": "明确写清例外对象的可选性以及其余对象的要求",
    "uncertainty": "保留原文如有或适用时才报告的限制",
    "prohibition": "不得或禁止",
    "negative": "保留否定及其作用对象",
    "example": "示例仅为举例，必须写明例如，勿加强为硬要求",
    "direction": "保留方向和适用对象",
    "band-limit": "写明数值上下界",
    "mandatory": "保留必要性和例外",
    "gap_inference": "只写原文已说的内容，禁止评论解析或缺失，禁止推测尚未确定",
    "invented_condition": "删除原文没有的假设和限制",
    "voice": "准确表达原作者的立场",
}


def edit_request(control: ReadResult, model: str, rejected: tuple[Review, ...]) -> dict:
    if any(not x.issues for x in rejected):
        raise ValueError("passed_note_must_not_be_retried")
    body = request(control, model, tuple(x.point for x in rejected))
    data = json.loads(body["messages"][1]["content"])
    for i, item in enumerate(rejected):
        record = data[key(i)]
        record.pop("limitations")
        record["error_to_fix"] = [_MESSAGES[k] for k in item.issues]
    body["messages"][0]["content"] += """
你正在修订遗漏关键条件的译文。每条务必落实 error_to_fix 的检查要求。重新阅读原文并独立写出修订后的技术陈述，保留要求的条件。不能引入资料没有的前提，不能提及错误、清单、缺失或解析。"""
    body["messages"][1]["content"] = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return body
