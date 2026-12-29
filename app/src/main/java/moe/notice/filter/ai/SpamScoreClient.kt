package moe.notice.filter.ai

import android.content.Context
import android.os.Bundle
import moe.notice.filter.domain.NotificationInputFormatter
import moe.notice.filter.domain.SpamExplainer
import moe.notice.filter.domain.SpamJudge
import moe.notice.filter.provider.SpamScoreProvider

/**
 * 主进程调用 `:ai` 进程 [SpamScoreProvider] 的轻量客户端，用于端侧重评、提取语义向量与语义解释。
 */
object SpamScoreClient {
    data class EmbedResult(
        val baseLogit: Float,
        val score: Float,
        val embedding: FloatArray,
        val modelFingerprint: Long,
    )

    fun score(
        context: Context,
        title: String,
        body: String,
        packageName: String,
        meta: NotificationInputFormatter.Meta?,
        threshold: Float,
    ): Result<SpamJudge.Verdict?> {
        val extras = buildRequestBundle(title, body, packageName, meta)
        val reply = callProvider(context, SpamScoreProvider.METHOD_SCORE, extras)
            ?: return Result.failure(IllegalStateException("ai provider unavailable"))
        if (reply.getBoolean(SpamScoreProvider.KEY_TOO_SHORT, false)) {
            return Result.success(null)
        }
        if (!reply.containsKey(SpamScoreProvider.KEY_SCORE)) {
            return Result.failure(IllegalStateException("missing score"))
        }
        val score = reply.getFloat(SpamScoreProvider.KEY_SCORE)
        val protected = reply.getBoolean(SpamScoreProvider.KEY_PROTECTED, false)
        val engine = reply.getString(SpamScoreProvider.KEY_ENGINE) ?: SpamJudge.ENGINE_ONNX
        return Result.success(
            SpamJudge.Verdict(
                score = score,
                block = !protected && score >= threshold,
                protected = protected,
                engine = engine,
            ),
        )
    }

    fun embed(
        context: Context,
        title: String,
        body: String,
        packageName: String,
        meta: NotificationInputFormatter.Meta?,
    ): EmbedResult? {
        val extras = buildRequestBundle(title, body, packageName, meta)
        val reply = callProvider(context, SpamScoreProvider.METHOD_EMBED, extras) ?: return null
        if (reply.getBoolean(SpamScoreProvider.KEY_TOO_SHORT, false)) return null
        val emb = reply.getFloatArray(SpamScoreProvider.KEY_EMBEDDING) ?: return null
        return EmbedResult(
            baseLogit = reply.getFloat(SpamScoreProvider.KEY_BASE_LOGIT),
            score = reply.getFloat(SpamScoreProvider.KEY_SCORE),
            embedding = emb,
            modelFingerprint = reply.getLong(SpamScoreProvider.KEY_FINGERPRINT),
        )
    }

    fun explain(
        context: Context,
        title: String,
        body: String,
        packageName: String,
        meta: NotificationInputFormatter.Meta?,
        top: Int = 5,
    ): SpamExplainer.Explanation? {
        val extras = buildRequestBundle(title, body, packageName, meta).apply {
            putInt(SpamScoreProvider.KEY_TOP, top)
        }
        val reply = callProvider(context, SpamScoreProvider.METHOD_EXPLAIN, extras) ?: return null
        if (!reply.containsKey(SpamScoreProvider.KEY_SCORE)) return null
        return SpamExplainer.Explanation(
            score = reply.getFloat(SpamScoreProvider.KEY_SCORE),
            positives = SpamScoreProvider.readTerms(reply, "pos"),
            negatives = SpamScoreProvider.readTerms(reply, "neg"),
        )
    }

    fun reloadDelta(context: Context): Boolean {
        val reply = callProvider(context, SpamScoreProvider.METHOD_RELOAD_DELTA, Bundle.EMPTY)
        return reply?.getBoolean(SpamScoreProvider.KEY_OK, false) == true
    }

    /** 预热 `:ai` 进程并返回当前 ONNX 模型指纹；失败返回 0L。 */
    fun warmup(context: Context): Long {
        val reply = callProvider(context, SpamScoreProvider.METHOD_WARMUP, Bundle.EMPTY) ?: return 0L
        if (!reply.getBoolean(SpamScoreProvider.KEY_OK, false)) return 0L
        return reply.getLong(SpamScoreProvider.KEY_FINGERPRINT, 0L)
    }

    private fun buildRequestBundle(
        title: String,
        body: String,
        packageName: String,
        meta: NotificationInputFormatter.Meta?,
    ): Bundle = Bundle().apply {
        putString(SpamScoreProvider.KEY_TITLE, title)
        putString(SpamScoreProvider.KEY_BODY, body)
        putString(SpamScoreProvider.KEY_PACKAGE, packageName)
        if (meta != null) {
            putString(SpamScoreProvider.KEY_TEMPLATE, meta.template)
            putString(SpamScoreProvider.KEY_CATEGORY, meta.category)
            putString(SpamScoreProvider.KEY_CHANNEL_ID, meta.channelId)
            putBoolean(SpamScoreProvider.KEY_HAS_MESSAGES, meta.hasMessages)
        }
    }

    private fun callProvider(context: Context, method: String, extras: Bundle): Bundle? {
        val resolver = context.applicationContext.contentResolver
        return runCatching {
            resolver.acquireUnstableContentProviderClient(SpamScoreProvider.AUTHORITY)?.use { client ->
                client.call(method, null, extras)
            }
        }.getOrNull()
    }
}
