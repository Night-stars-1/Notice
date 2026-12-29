package moe.notice.filter.ai

import android.content.Context
import android.util.Log
import java.io.File
import java.io.FileOutputStream
import moe.notice.filter.domain.SemanticDelta

/**
 * 原子读写 App 私有目录下的 [SemanticDelta]（`semantic_delta.bin`），
 * 供主进程写入、`:ai` 推理进程安全读取。
 */
object SemanticDeltaStore {
    private const val TAG = "NoticeAI"

    fun file(context: Context): File = File(context.applicationContext.filesDir, SemanticDelta.FILE_NAME)

    fun lastModified(context: Context): Long = file(context).takeIf { it.exists() }?.lastModified() ?: 0L

    fun read(context: Context): SemanticDelta? {
        val f = file(context)
        if (!f.exists()) return null
        return runCatching {
            f.inputStream().use { SemanticDelta.decode(it) }
        }.onFailure {
            Log.w(TAG, "读取语义微调量失败", it)
        }.getOrNull()?.takeUnless { it.isEmpty }
    }

    fun write(context: Context, delta: SemanticDelta): Boolean {
        val target = file(context)
        if (delta.isEmpty) {
            runCatching { target.delete() }
            return true
        }
        val tmp = File(target.parentFile, "${SemanticDelta.FILE_NAME}.tmp")
        return runCatching {
            target.parentFile?.mkdirs()
            FileOutputStream(tmp).use { out ->
                out.write(delta.encode())
                out.flush()
                runCatching { out.fd.sync() }
            }
            if (!tmp.renameTo(target)) {
                tmp.copyTo(target, overwrite = true)
                tmp.delete()
            }
            true
        }.onFailure {
            Log.w(TAG, "写入语义微调量失败", it)
            runCatching { tmp.delete() }
        }.getOrDefault(false)
    }

    fun clear(context: Context) {
        runCatching { file(context).delete() }
    }
}
