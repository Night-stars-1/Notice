package moe.notice.filter.ai

import android.content.Context
import android.util.Log
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

/**
 * 在 `:ai` 进程中惰性持有 [SemanticSpamEngine]，带以下内存保护：
 * 1. 按需加载：首次推理请求到来时才加载 ONNX 模型；
 * 2. 自动热更新微调量：检测 `semantic_delta.bin` 修改时间戳变化或收到显式刷新时重新加载；
 * 3. 空闲自动卸载：连续 [IDLE_UNLOAD_MS] 无推理请求时释放 OrtSession，降低后台常驻内存；
 * 4. 内存紧张立即释放：由 Application.onTrimMemory 触发 [release]。
 */
object SemanticEngineHolder {
    private const val TAG = "NoticeAI"
    private const val IDLE_UNLOAD_MS = 10 * 60 * 1000L

    private val lock = Any()
    private val cleaner = Executors.newSingleThreadScheduledExecutor { r ->
        Thread(r, "notice-ai-idle").apply { isDaemon = true }
    }

    private var engine: SemanticSpamEngine? = null
    private var loadedDeltaMtime: Long = -1L
    private var lastUsedAt: Long = 0L
    private var unloadTask: ScheduledFuture<*>? = null

    fun acquire(context: Context): SemanticSpamEngine? {
        val appCtx = context.applicationContext
        synchronized(lock) {
            val current = engine ?: run {
                val t0 = System.currentTimeMillis()
                runCatching {
                    SemanticSpamEngine.fromAssets(appCtx)
                }.onSuccess {
                    Log.i(TAG, "ONNX 语义模型已加载，耗时 ${System.currentTimeMillis() - t0} ms")
                }.onFailure {
                    Log.e(TAG, "ONNX 语义模型加载失败", it)
                }.getOrNull()?.also {
                    engine = it
                    loadedDeltaMtime = -1L
                }
            } ?: return null

            syncDeltaLocked(appCtx, current)
            lastUsedAt = System.currentTimeMillis()
            scheduleIdleUnloadLocked()
            return current
        }
    }

    fun reloadDelta(context: Context) {
        val appCtx = context.applicationContext
        synchronized(lock) {
            val current = engine ?: return
            loadedDeltaMtime = -1L
            syncDeltaLocked(appCtx, current)
        }
    }

    fun release() {
        synchronized(lock) {
            unloadTask?.cancel(false)
            unloadTask = null
            engine?.let {
                runCatching { it.close() }
                Log.i(TAG, "已释放 ONNX 语义模型会话")
            }
            engine = null
            loadedDeltaMtime = -1L
        }
    }

    private fun syncDeltaLocked(context: Context, current: SemanticSpamEngine) {
        val mtime = SemanticDeltaStore.lastModified(context)
        if (mtime == loadedDeltaMtime) return
        val delta = SemanticDeltaStore.read(context)
        current.updateDelta(delta)
        loadedDeltaMtime = mtime
    }

    private fun scheduleIdleUnloadLocked() {
        unloadTask?.cancel(false)
        unloadTask = cleaner.schedule(
            {
                synchronized(lock) {
                    val idle = System.currentTimeMillis() - lastUsedAt
                    if (engine != null && idle >= IDLE_UNLOAD_MS - 1_000L) {
                        engine?.close()
                        engine = null
                        loadedDeltaMtime = -1L
                        Log.i(TAG, "空闲超时，已自动卸载 ONNX 会话释放内存")
                    }
                }
            },
            IDLE_UNLOAD_MS,
            TimeUnit.MILLISECONDS,
        )
    }
}
