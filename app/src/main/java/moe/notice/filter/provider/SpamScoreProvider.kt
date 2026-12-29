package moe.notice.filter.provider

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.net.Uri
import android.os.Binder
import android.os.Bundle
import android.os.Process
import moe.notice.filter.ai.SemanticEngineHolder
import moe.notice.filter.domain.NotificationInputFormatter
import moe.notice.filter.domain.SpamExplainer
import moe.notice.filter.domain.SpamFeatures
import moe.notice.filter.domain.SpamJudge

/**
 * 运行在独立 `:ai` 进程中的跨进程语义评分服务：
 * - 仅接受 `system_server`（[Process.SYSTEM_UID]）与本应用自身的调用；
 * - 对外提供 `score` / `embed` / `explain` / `reload_delta` / `warmup` 五个方法；
 * - 让 `system_server` 彻底免于加载 native `.so`，同时隔离主 UI 进程的内存占用。
 */
class SpamScoreProvider : ContentProvider() {
    override fun onCreate(): Boolean = true

    override fun call(method: String, arg: String?, extras: Bundle?): Bundle? {
        val uid = Binder.getCallingUid()
        if (uid != Process.SYSTEM_UID && uid != Process.myUid()) return null
        val ctx = context ?: return null

        return when (method) {
            METHOD_SCORE -> handleScore(ctx, extras ?: Bundle.EMPTY)
            METHOD_EMBED -> handleEmbed(ctx, extras ?: Bundle.EMPTY)
            METHOD_EXPLAIN -> handleExplain(ctx, extras ?: Bundle.EMPTY)
            METHOD_RELOAD_DELTA -> {
                SemanticEngineHolder.reloadDelta(ctx)
                Bundle().apply { putBoolean(KEY_OK, true) }
            }
            METHOD_WARMUP -> {
                val engine = SemanticEngineHolder.acquire(ctx)
                Bundle().apply {
                    putBoolean(KEY_OK, engine != null)
                    if (engine != null) putLong(KEY_FINGERPRINT, engine.modelFingerprint)
                }
            }
            else -> null
        }
    }

    private fun handleScore(ctx: android.content.Context, extras: Bundle): Bundle? {
        val title = extras.getString(KEY_TITLE).orEmpty()
        val body = extras.getString(KEY_BODY).orEmpty()
        val pkg = extras.getString(KEY_PACKAGE).orEmpty()
        val meta = extractMeta(extras)
        val combined = NotificationInputFormatter.combineTitleBody(title, body)
        if (SpamFeatures.normalize(combined).length < SpamJudge.MIN_LENGTH) {
            return Bundle().apply { putBoolean(KEY_TOO_SHORT, true) }
        }
        val engine = SemanticEngineHolder.acquire(ctx) ?: return null
        val res = engine.inferNotification(title, body, pkg, meta)
        val isProtected = SpamJudge.isProtected(combined)
        return Bundle().apply {
            putFloat(KEY_SCORE, res.score)
            putFloat(KEY_LOGIT, res.logit)
            putFloat(KEY_BASE_LOGIT, res.baseLogit)
            putBoolean(KEY_PROTECTED, isProtected)
            putString(KEY_ENGINE, ENGINE_ONNX)
            putLong(KEY_FINGERPRINT, engine.modelFingerprint)
        }
    }

    private fun handleEmbed(ctx: android.content.Context, extras: Bundle): Bundle? {
        val title = extras.getString(KEY_TITLE).orEmpty()
        val body = extras.getString(KEY_BODY).orEmpty()
        val pkg = extras.getString(KEY_PACKAGE).orEmpty()
        val meta = extractMeta(extras)
        val combined = NotificationInputFormatter.combineTitleBody(title, body)
        if (SpamFeatures.normalize(combined).length < SpamJudge.MIN_LENGTH) {
            return Bundle().apply { putBoolean(KEY_TOO_SHORT, true) }
        }
        val engine = SemanticEngineHolder.acquire(ctx) ?: return null
        val res = engine.inferNotification(title, body, pkg, meta)
        return Bundle().apply {
            putFloat(KEY_BASE_LOGIT, res.baseLogit)
            putFloat(KEY_SCORE, res.score)
            putFloatArray(KEY_EMBEDDING, res.embedding)
            putLong(KEY_FINGERPRINT, engine.modelFingerprint)
        }
    }

    private fun handleExplain(ctx: android.content.Context, extras: Bundle): Bundle? {
        val title = extras.getString(KEY_TITLE).orEmpty()
        val body = extras.getString(KEY_BODY).orEmpty()
        val pkg = extras.getString(KEY_PACKAGE).orEmpty()
        val meta = extractMeta(extras)
        val top = extras.getInt(KEY_TOP, 5)
        val engine = SemanticEngineHolder.acquire(ctx) ?: return null
        val exp = engine.explain(title, body, pkg, meta, top = top)
        return Bundle().apply {
            putFloat(KEY_SCORE, exp.score)
            putTerms(this, "pos", exp.positives)
            putTerms(this, "neg", exp.negatives)
        }
    }

    private fun extractMeta(extras: Bundle): NotificationInputFormatter.Meta = NotificationInputFormatter.Meta(
        template = extras.getString(KEY_TEMPLATE).orEmpty(),
        category = extras.getString(KEY_CATEGORY).orEmpty(),
        channelId = extras.getString(KEY_CHANNEL_ID).orEmpty(),
        hasMessages = extras.getBoolean(KEY_HAS_MESSAGES, false),
    )

    private fun putTerms(out: Bundle, prefix: String, terms: List<SpamExplainer.Term>) {
        out.putStringArray("${prefix}_text", terms.map { it.text }.toTypedArray())
        out.putFloatArray("${prefix}_contrib", FloatArray(terms.size) { terms[it].contribution })
        out.putIntArray("${prefix}_start", IntArray(terms.size) { terms[it].range.first })
        out.putIntArray("${prefix}_end", IntArray(terms.size) { terms[it].range.last })
    }

    override fun query(
        uri: Uri,
        projection: Array<out String>?,
        selection: String?,
        selectionArgs: Array<out String>?,
        sortOrder: String?,
    ): Cursor? = null

    override fun getType(uri: Uri): String? = null
    override fun insert(uri: Uri, values: ContentValues?): Uri? = null
    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int = 0
    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?): Int = 0

    companion object {
        const val AUTHORITY = "moe.notice.filter.ai"
        val CONTENT_URI: Uri = Uri.parse("content://$AUTHORITY")

        const val METHOD_SCORE = "score"
        const val METHOD_EMBED = "embed"
        const val METHOD_EXPLAIN = "explain"
        const val METHOD_RELOAD_DELTA = "reload_delta"
        const val METHOD_WARMUP = "warmup"

        const val KEY_TITLE = "title"
        const val KEY_BODY = "body"
        const val KEY_PACKAGE = "package"
        const val KEY_TEMPLATE = "template"
        const val KEY_CATEGORY = "category"
        const val KEY_CHANNEL_ID = "channelId"
        const val KEY_HAS_MESSAGES = "hasMessages"
        const val KEY_TOP = "top"

        const val KEY_OK = "ok"
        const val KEY_TOO_SHORT = "tooShort"
        const val KEY_SCORE = "score"
        const val KEY_LOGIT = "logit"
        const val KEY_BASE_LOGIT = "baseLogit"
        const val KEY_PROTECTED = "protected"
        const val KEY_ENGINE = "engine"
        const val KEY_FINGERPRINT = "fingerprint"
        const val KEY_EMBEDDING = "embedding"

        const val ENGINE_ONNX = "onnx"
        const val ENGINE_LOCAL = "local"

        fun readTerms(bundle: Bundle, prefix: String): List<SpamExplainer.Term> {
            val texts = bundle.getStringArray("${prefix}_text") ?: return emptyList()
            val contribs = bundle.getFloatArray("${prefix}_contrib") ?: return emptyList()
            val starts = bundle.getIntArray("${prefix}_start") ?: return emptyList()
            val ends = bundle.getIntArray("${prefix}_end") ?: return emptyList()
            val n = minOf(texts.size, contribs.size, starts.size, ends.size)
            val out = ArrayList<SpamExplainer.Term>(n)
            for (i in 0 until n) {
                out += SpamExplainer.Term(
                    text = texts[i],
                    contribution = contribs[i],
                    range = starts[i]..ends[i],
                )
            }
            return out
        }
    }
}
