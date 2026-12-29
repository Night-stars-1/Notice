package moe.notice.filter.xposed

import android.content.Context
import android.os.Bundle
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import moe.notice.filter.domain.NotificationInputFormatter
import moe.notice.filter.domain.SpamJudge
import moe.notice.filter.provider.SpamScoreProvider

/**
 * 运行在 `system_server` 中的跨进程语义评分调用器：
 * - 使用 `acquireUnstableContentProviderClient` 调用 `:ai` 进程的 [SpamScoreProvider]，
 *   即使 `:ai` 进程异常退出也绝不会牵连 `system_server`；
 * - 严格限时 [CALL_TIMEOUT_MS]（默认 350 ms），超时或异常时立即返回 [Outcome.Unavailable]，
 *   由调用方无缝降级到 `system_server` 内置纯 Kotlin 模型，并进入短暂退避避免反复阻塞。
 */
internal class RemoteSpamScorer {
    sealed interface Outcome {
        data class Scored(val verdict: SpamJudge.Verdict?) : Outcome
        data object Unavailable : Outcome
    }

    private val worker = Executors.newSingleThreadExecutor { r ->
        Thread(r, "notice-ai-ipc").apply { isDaemon = true }
    }

    @Volatile
    private var backoffUntilMs = 0L

    fun score(
        ctx: Context?,
        title: String,
        body: String,
        packageName: String,
        meta: NotificationInputFormatter.Meta,
        threshold: Float,
    ): Outcome {
        if (ctx == null) return Outcome.Unavailable
        val now = System.currentTimeMillis()
        if (now < backoffUntilMs) return Outcome.Unavailable

        val extras = Bundle().apply {
            putString(SpamScoreProvider.KEY_TITLE, title)
            putString(SpamScoreProvider.KEY_BODY, body)
            putString(SpamScoreProvider.KEY_PACKAGE, packageName)
            putString(SpamScoreProvider.KEY_TEMPLATE, meta.template)
            putString(SpamScoreProvider.KEY_CATEGORY, meta.category)
            putString(SpamScoreProvider.KEY_CHANNEL_ID, meta.channelId)
            putBoolean(SpamScoreProvider.KEY_HAS_MESSAGES, meta.hasMessages)
        }

        val future = try {
            worker.submit(
                Callable<Bundle?> {
                    val client = ctx.contentResolver.acquireUnstableContentProviderClient(SpamScoreProvider.AUTHORITY)
                        ?: return@Callable null
                    try {
                        client.call(SpamScoreProvider.METHOD_SCORE, null, extras)
                    } finally {
                        runCatching { client.close() }
                    }
                },
            )
        } catch (t: Throwable) {
            Xp.log("提交语义评分任务失败", t, mirror = false)
            backoffUntilMs = now + BACKOFF_MS
            return Outcome.Unavailable
        }

        val reply = try {
            future.get(CALL_TIMEOUT_MS, TimeUnit.MILLISECONDS)
        } catch (_: TimeoutException) {
            // 不取消正在冷启动加载模型的调用，让其在后台完成预热；本次通知立刻降级本地模型
            backoffUntilMs = System.currentTimeMillis() + BACKOFF_MS
            Xp.log("语义模型响应超时（>${CALL_TIMEOUT_MS}ms），降级到本地模型", mirror = false)
            return Outcome.Unavailable
        } catch (t: Throwable) {
            backoffUntilMs = System.currentTimeMillis() + BACKOFF_MS
            Xp.log("跨进程调用语义模型失败，降级到本地模型", t, mirror = false)
            return Outcome.Unavailable
        }

        if (reply == null) {
            backoffUntilMs = System.currentTimeMillis() + BACKOFF_MS
            return Outcome.Unavailable
        }
        if (reply.getBoolean(SpamScoreProvider.KEY_TOO_SHORT, false)) {
            return Outcome.Scored(null)
        }
        if (!reply.containsKey(SpamScoreProvider.KEY_SCORE)) {
            backoffUntilMs = System.currentTimeMillis() + BACKOFF_MS
            return Outcome.Unavailable
        }
        val score = reply.getFloat(SpamScoreProvider.KEY_SCORE)
        val combined = NotificationInputFormatter.combineTitleBody(title, body)
        // 双重保险：system_server 侧再次确认验证码硬保护
        val protected = reply.getBoolean(SpamScoreProvider.KEY_PROTECTED, false) || SpamJudge.isProtected(combined)
        val engine = reply.getString(SpamScoreProvider.KEY_ENGINE) ?: SpamJudge.ENGINE_ONNX
        return Outcome.Scored(
            SpamJudge.Verdict(
                score = score,
                block = !protected && score >= threshold,
                protected = protected,
                engine = engine,
            ),
        )
    }

    companion object {
        private const val CALL_TIMEOUT_MS = 350L
        private const val BACKOFF_MS = 10_000L
    }
}
