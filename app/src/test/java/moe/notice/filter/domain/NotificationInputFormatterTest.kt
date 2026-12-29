package moe.notice.filter.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class NotificationInputFormatterTest {
    @Test
    fun formatsPlainTextWithoutMetadataPrefix() {
        assertEquals("淘宝\n满300减50", NotificationInputFormatter.format(title = "淘宝", body = "满300减50"))
        assertEquals("单行通知", NotificationInputFormatter.format(title = "单行通知", body = "单行通知"))
        assertEquals("纯正文", NotificationInputFormatter.format(title = "", body = "纯正文"))
    }

    @Test
    fun emitsStructuredMetadataTagsInFixedOrder() {
        val promo = NotificationInputFormatter.Meta(
            template = "BigPictureStyle",
            category = "promo",
            channelId = "marketing_push",
        )
        assertEquals(
            listOf("[大图通知]", "[推广分类]", "[推广渠道]"),
            NotificationInputFormatter.metadataTags(promo),
        )
        assertEquals(
            "[大图通知][推广分类][推广渠道] 双11大促\n低至1折",
            NotificationInputFormatter.format(title = "双11大促", body = "低至1折", meta = promo),
        )

        val chat = NotificationInputFormatter.Meta(
            template = "MessagingStyle",
            category = "msg",
            channelId = "chat_message",
            hasMessages = true,
        )
        assertEquals(
            listOf("[会话消息]", "[消息分类]", "[业务渠道]"),
            NotificationInputFormatter.metadataTags(chat),
        )
    }

    @Test
    fun prefersServiceChannelOverPromoChannelWhenAmbiguous() {
        val meta = NotificationInputFormatter.Meta(channelId = "order_push_notify")
        val tags = NotificationInputFormatter.metadataTags(meta)
        assertTrue(tags.contains("[业务渠道]"))
    }
}
