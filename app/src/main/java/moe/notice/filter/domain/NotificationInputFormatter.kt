package moe.notice.filter.domain

/**
 * 与 ml/input_format.py 逐字符一致的通知输入格式化。
 * 将通知标题、正文以及可选的结构化元数据（样式、分类、渠道）整理为语义模型统一输入文本。
 * 无命中元数据时不加任何前缀，保证纯文本场景与评估完全一致。
 */
object NotificationInputFormatter {
    data class Meta(
        val template: String = "",
        val category: String = "",
        val channelId: String = "",
        val hasMessages: Boolean = false,
    )

    private val PROMO_CHANNEL_RE = Regex(
        "(promo|advert|ad_|_ad\\b|ads\\b|marketing|campaign|activity|recommend|rec_|" +
            "push|broadcast|sale|coupon|deal|offer|live|hot|news|feed|notice_ad|operate|运营|推广|活动|营销|推荐|广告|直播)",
        RegexOption.IGNORE_CASE,
    )

    private val SERVICE_CHANNEL_RE = Regex(
        "(chat|msg|message|im_|_im\\b|direct|dm\\b|call|order|trade|pay|payment|bill|" +
            "bank|logistics|express|delivery|trip|ride|flight|train|calendar|alarm|reminder|" +
            "security|auth|verify|otp|system|download|sync|backup|聊天|消息|私信|订单|物流|支付|账单|安全|验证码|日程|提醒)",
        RegexOption.IGNORE_CASE,
    )

    private val PROMO_CATEGORIES = setOf("promo", "recommendation")
    private val MESSAGE_CATEGORIES = setOf("msg", "email", "social", "event", "transport", "status")

    fun metadataTags(meta: Meta?): List<String> {
        if (meta == null) return emptyList()
        val tags = ArrayList<String>(3)
        val tpl = meta.template.trim()
        if (tpl == "BigPictureStyle") {
            tags += "[大图通知]"
        } else if (tpl == "MessagingStyle" || meta.hasMessages) {
            tags += "[会话消息]"
        }

        val cat = meta.category.trim().lowercase()
        if (cat in PROMO_CATEGORIES) {
            tags += "[推广分类]"
        } else if (cat in MESSAGE_CATEGORIES) {
            tags += "[消息分类]"
        }

        val ch = meta.channelId.trim()
        if (ch.isNotEmpty()) {
            if (SERVICE_CHANNEL_RE.containsMatchIn(ch)) {
                tags += "[业务渠道]"
            } else if (PROMO_CHANNEL_RE.containsMatchIn(ch)) {
                tags += "[推广渠道]"
            }
        }
        return tags
    }

    fun combineTitleBody(title: String, body: String): String {
        val t = title.trim()
        val b = body.trim()
        if (t.isEmpty()) return b
        if (b.isEmpty()) return t
        if (b == t || b.startsWith("$t\n")) return b
        return "$t\n$b"
    }

    fun format(
        title: String = "",
        body: String = "",
        meta: Meta? = null,
        rawText: String? = null,
    ): String {
        val text = rawText?.trim() ?: combineTitleBody(title, body)
        val tags = metadataTags(meta)
        if (tags.isEmpty()) return text
        val prefix = tags.joinToString("")
        return if (text.isNotEmpty()) "$prefix $text" else prefix
    }

    fun metaFromDetails(details: NotificationDetails): Meta = Meta(
        template = details.template,
        category = details.category,
        channelId = details.channelId,
        hasMessages = details.messages.isNotEmpty(),
    )

    fun fromRecord(record: NotificationRecord): String = format(
        title = record.title,
        body = record.text,
        meta = metaFromDetails(record.details),
    )
}
