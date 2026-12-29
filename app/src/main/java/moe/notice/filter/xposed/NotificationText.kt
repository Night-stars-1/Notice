package moe.notice.filter.xposed

import android.app.Notification
import android.os.Bundle
import android.os.Parcelable
import moe.notice.filter.domain.NotificationInputFormatter

internal object NotificationText {
    data class Extracted(
        val title: String,
        val body: String,
        val combined: String,
        val hasMessages: Boolean = false,
    )

    fun extract(notification: Notification): Extracted {
        val extras = notification.extras
        if (extras == null) {
            val ticker = notification.tickerText?.toString()?.trim().orEmpty()
            return Extracted(title = ticker, body = "", combined = ticker)
        }
        val title = firstText(
            extras.getCharSequence(Notification.EXTRA_TITLE_BIG),
            extras.getCharSequence(Notification.EXTRA_TITLE),
            notification.tickerText,
        )
        val seen = LinkedHashSet<String>(8)
        if (title.isNotEmpty()) seen += title

        val bodyParts = ArrayList<String>(6)
        // bigText 通常是 text 的展开完整版，优先采集并去重，避免同一段正文被重复拼接两次。
        val bigText = clean(extras.getCharSequence(Notification.EXTRA_BIG_TEXT))
        val shortText = clean(extras.getCharSequence(Notification.EXTRA_TEXT))
        if (bigText.isNotEmpty()) {
            addUnique(bodyParts, seen, bigText)
            if (shortText.isNotEmpty() && !bigText.contains(shortText)) {
                addUnique(bodyParts, seen, shortText)
            }
        } else {
            addUnique(bodyParts, seen, shortText)
        }
        addUnique(bodyParts, seen, clean(extras.getCharSequence(Notification.EXTRA_SUB_TEXT)))
        addUnique(bodyParts, seen, clean(extras.getCharSequence(Notification.EXTRA_INFO_TEXT)))
        addUnique(bodyParts, seen, clean(extras.getCharSequence(Notification.EXTRA_SUMMARY_TEXT)))
        extras.getCharSequenceArray(Notification.EXTRA_TEXT_LINES)?.forEach {
            addUnique(bodyParts, seen, clean(it))
        }
        val msgBefore = bodyParts.size
        appendMessages(bodyParts, seen, extras)
        val hasMessages = bodyParts.size > msgBefore || extras.containsKey(Notification.EXTRA_MESSAGES)

        // 仅当标题和正文都没覆盖 tickerText 时，补充 tickerText
        val ticker = clean(notification.tickerText)
        if (ticker.isNotEmpty() && title.isEmpty() && bodyParts.isEmpty()) {
            addUnique(bodyParts, seen, ticker)
        }

        val body = bodyParts.joinToString("\n")
        val combined = NotificationInputFormatter.combineTitleBody(title, body)
        return Extracted(
            title = title,
            body = body,
            combined = combined,
            hasMessages = hasMessages,
        )
    }

    @Suppress("DEPRECATION")
    private fun appendMessages(parts: MutableList<String>, seen: MutableSet<String>, extras: Bundle) {
        val messages = extras.getParcelableArray(Notification.EXTRA_MESSAGES) ?: return
        for (item in messages) {
            when (item) {
                is Bundle -> addUnique(parts, seen, clean(item.getCharSequence("text")))
                is Parcelable -> appendParcelableMessage(parts, seen, item)
            }
        }
    }

    private fun appendParcelableMessage(parts: MutableList<String>, seen: MutableSet<String>, item: Parcelable) {
        try {
            val text = item.javaClass.methods
                .firstOrNull { it.name == "getText" && it.parameterCount == 0 }
                ?.invoke(item)
            addUnique(parts, seen, clean(text as? CharSequence))
        } catch (_: Throwable) {
            // MessagingStyle.Message 的结构在不同 API 级别间有所差异。
        }
    }

    private fun clean(value: CharSequence?): String = value?.toString()?.trim().orEmpty()

    private fun addUnique(parts: MutableList<String>, seen: MutableSet<String>, text: String) {
        if (text.isNotEmpty() && seen.add(text)) parts += text
    }

    private fun firstText(vararg values: CharSequence?): String {
        for (value in values) {
            val text = clean(value)
            if (text.isNotEmpty()) return text
        }
        return ""
    }
}
