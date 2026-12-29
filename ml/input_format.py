"""与 Kotlin 端 NotificationInputFormatter.kt 逐字符一致的通知输入格式化。

把通知的标题、正文及可选结构化元数据（样式、分类、渠道）整理成统一文本，
既保持纯文本场景（无元数据）零前缀，又让语义模型在元数据可用时吃到强信号。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

PROMO_CHANNEL_RE = re.compile(
    r"(promo|advert|ad_|_ad\b|ads\b|marketing|campaign|activity|recommend|rec_|"
    r"push|broadcast|sale|coupon|deal|offer|live|hot|news|feed|notice_ad|operate|运营|推广|活动|营销|推荐|广告|直播)",
    re.IGNORECASE,
)

SERVICE_CHANNEL_RE = re.compile(
    r"(chat|msg|message|im_|_im\b|direct|dm\b|call|order|trade|pay|payment|bill|"
    r"bank|logistics|express|delivery|trip|ride|flight|train|calendar|alarm|reminder|"
    r"security|auth|verify|otp|system|download|sync|backup|聊天|消息|私信|订单|物流|支付|账单|安全|验证码|日程|提醒)",
    re.IGNORECASE,
)

PROMO_CATEGORIES = frozenset({"promo", "recommendation"})
MESSAGE_CATEGORIES = frozenset({"msg", "email", "social", "event", "transport", "status"})


@dataclass(frozen=True)
class NotificationMeta:
    template: str = ""
    category: str = ""
    channel_id: str = ""
    has_messages: bool = False


def metadata_tags(meta: NotificationMeta | None) -> list[str]:
    if meta is None:
        return []
    tags: list[str] = []
    tpl = meta.template.strip()
    if tpl == "BigPictureStyle":
        tags.append("[大图通知]")
    elif tpl == "MessagingStyle" or meta.has_messages:
        tags.append("[会话消息]")

    cat = meta.category.strip().lower()
    if cat in PROMO_CATEGORIES:
        tags.append("[推广分类]")
    elif cat in MESSAGE_CATEGORIES:
        tags.append("[消息分类]")

    ch = meta.channel_id.strip()
    if ch:
        if SERVICE_CHANNEL_RE.search(ch):
            tags.append("[业务渠道]")
        elif PROMO_CHANNEL_RE.search(ch):
            tags.append("[推广渠道]")
    return tags


def combine_title_body(title: str, body: str) -> str:
    t = title.strip()
    b = body.strip()
    if not t:
        return b
    if not b:
        return t
    if b == t or b.startswith(t + "\n"):
        return b
    return f"{t}\n{b}"


def format_notification_input(
    title: str = "",
    body: str = "",
    meta: NotificationMeta | None = None,
    raw_text: str | None = None,
) -> str:
    """生成喂给语义模型的统一文本。

    - 若传入 raw_text，则直接使用（去首尾空白），兼容纯文本评估与 parity 测试。
    - 否则按去重规则合并 title 与 body。
    - 仅当存在命中的结构化元数据标签时，在文本最前面拼接标签前缀 + 空格。
    """
    text = raw_text.strip() if raw_text is not None else combine_title_body(title, body)
    tags = metadata_tags(meta)
    if not tags:
        return text
    prefix = "".join(tags)
    return f"{prefix} {text}" if text else prefix
