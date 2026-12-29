package moe.notice.filter.ai

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import java.io.Closeable
import java.io.InputStream
import java.nio.LongBuffer
import java.util.zip.CRC32
import kotlin.math.abs
import moe.notice.filter.domain.BertWordPieceTokenizer
import moe.notice.filter.domain.NotificationInputFormatter
import moe.notice.filter.domain.SemanticDelta
import moe.notice.filter.domain.SemanticSpamTuner
import moe.notice.filter.domain.SpamExplainer

/**
 * 基于 ONNX Runtime 的中文轻量 Transformer（MiniRBT-H256 INT8）语义骚扰识别引擎。
 *
 * 模型同时输出 `logit`（基础对数几率）与 `embedding`（L2 归一化 256 维语义向量），
 * 并支持在不重训主干的情况下叠加端侧 [SemanticDelta] 残差微调。
 */
class SemanticSpamEngine private constructor(
    private val env: OrtEnvironment,
    private val session: OrtSession,
    val tokenizer: BertWordPieceTokenizer,
    val modelFingerprint: Long,
) : Closeable {

    @Volatile
    private var delta: SemanticDelta? = null

    data class InferenceResult(
        val baseLogit: Float,
        val logit: Float,
        val score: Float,
        val embedding: FloatArray,
    )

    fun updateDelta(next: SemanticDelta?) {
        delta = next?.takeIf { !it.isEmpty && it.modelFingerprint == modelFingerprint }
    }

    fun currentDelta(): SemanticDelta? = delta

    fun infer(formattedText: String, packageName: String = ""): InferenceResult {
        val encoded = tokenizer.encode(formattedText, BertWordPieceTokenizer.DEFAULT_MAX_LENGTH)
        val seqLen = encoded.inputIds.size.toLong()
        val shape = longArrayOf(1L, seqLen)
        val inputs = HashMap<String, OnnxTensor>(2)
        val idsTensor = OnnxTensor.createTensor(env, LongBuffer.wrap(encoded.inputIds), shape)
        val maskTensor = OnnxTensor.createTensor(env, LongBuffer.wrap(encoded.attentionMask), shape)
        try {
            inputs["input_ids"] = idsTensor
            inputs["attention_mask"] = maskTensor
            session.run(inputs).use { result ->
                val logitRaw = result[0].value
                val baseLogit = when (logitRaw) {
                    is FloatArray -> logitRaw[0]
                    is Array<*> -> (logitRaw[0] as FloatArray)[0]
                    is Float -> logitRaw
                    else -> error("unexpected logit output type: ${logitRaw?.javaClass}")
                }
                @Suppress("UNCHECKED_CAST")
                val embMatrix = result[1].value as Array<FloatArray>
                val embedding = embMatrix[0].copyOf()
                val activeDelta = delta
                val finalLogit = activeDelta?.adjust(baseLogit, embedding, packageName) ?: baseLogit
                return InferenceResult(
                    baseLogit = baseLogit,
                    logit = finalLogit,
                    score = SemanticSpamTuner.sigmoid(finalLogit),
                    embedding = embedding,
                )
            }
        } finally {
            idsTensor.close()
            maskTensor.close()
        }
    }

    fun inferNotification(
        title: String,
        body: String,
        packageName: String = "",
        meta: NotificationInputFormatter.Meta? = null,
    ): InferenceResult {
        val formatted = NotificationInputFormatter.format(title = title, body = body, meta = meta)
        return infer(formatted, packageName)
    }

    /**
     * 基于分句遮蔽（leave-one-clause-out）的语义归因解释：
     * 逐个移除原文片段，观察模型 logit 的变化量，得出最推高 / 拉低分数的短语区间。
     */
    fun explain(
        title: String,
        body: String,
        packageName: String = "",
        meta: NotificationInputFormatter.Meta? = null,
        top: Int = 5,
    ): SpamExplainer.Explanation {
        val combined = NotificationInputFormatter.combineTitleBody(title, body)
        val fullFormatted = NotificationInputFormatter.format(rawText = combined, meta = meta)
        val base = infer(fullFormatted, packageName)
        if (combined.isBlank()) return SpamExplainer.Explanation(base.score, emptyList(), emptyList())

        val segments = splitSegments(combined)
        if (segments.size <= 1) {
            return SpamExplainer.Explanation(base.score, emptyList(), emptyList())
        }

        val positives = ArrayList<SpamExplainer.Term>()
        val negatives = ArrayList<SpamExplainer.Term>()
        // 控制最大扰动次数，保证详情页解释耗时在 ~60-120 ms 内
        val capped = segments.take(MAX_EXPLAIN_SEGMENTS)
        for (range in capped) {
            val snippet = combined.substring(range.first, range.last + 1).trim()
            if (snippet.length < 2) continue
            val masked = buildString(combined.length) {
                append(combined, 0, range.first)
                if (range.last + 1 < combined.length) {
                    if (isNotEmpty() && !last().isWhitespace()) append(' ')
                    append(combined, range.last + 1, combined.length)
                }
            }.trim()
            if (masked.isEmpty()) continue
            val maskedFormatted = NotificationInputFormatter.format(rawText = masked, meta = meta)
            val after = infer(maskedFormatted, packageName)
            val contrib = base.logit - after.logit
            if (abs(contrib) < MIN_CONTRIB) continue
            val term = SpamExplainer.Term(text = snippet.take(18), contribution = contrib, range = range)
            if (contrib > 0f) positives += term else negatives += term
        }

        return SpamExplainer.Explanation(
            score = base.score,
            positives = positives.sortedByDescending { it.contribution }.take(top),
            negatives = negatives.sortedBy { it.contribution }.take(top),
        )
    }

    override fun close() {
        runCatching { session.close() }
    }

    companion object {
        const val ASSET_MODEL = "model/spam_semantic_int8.onnx"
        const val ASSET_VOCAB = "model/vocab.txt"
        const val EMBEDDING_DIM = 256
        private const val MAX_EXPLAIN_SEGMENTS = 10
        private const val MIN_CONTRIB = 0.15f

        private val DELIMITERS = setOf(
            '\n', '\r', '，', '。', '！', '？', '；', '：', '、', ',', '.', '!', '?', ';', '|', '·', '】', '」', '》',
        )

        fun fromAssets(context: Context, intraThreads: Int = 2): SemanticSpamEngine {
            val assets = context.applicationContext.assets
            val modelBytes = assets.open(ASSET_MODEL).use { it.readBytes() }
            return assets.open(ASSET_VOCAB).use { vocab ->
                fromBytes(modelBytes, vocab, intraThreads)
            }
        }

        fun fromBytes(
            modelBytes: ByteArray,
            vocabStream: InputStream,
            intraThreads: Int = 2,
        ): SemanticSpamEngine {
            val crc = CRC32().also { it.update(modelBytes) }.value
            val env = OrtEnvironment.getEnvironment()
            val opts = OrtSession.SessionOptions().apply {
                setIntraOpNumThreads(intraThreads.coerceIn(1, 4))
                setInterOpNumThreads(1)
                setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
            }
            val session = env.createSession(modelBytes, opts)
            opts.close()
            val tokenizer = BertWordPieceTokenizer.load(vocabStream)
            return SemanticSpamEngine(env, session, tokenizer, crc)
        }

        internal fun splitSegments(text: String): List<IntRange> {
            val out = ArrayList<IntRange>()
            var start = -1
            for (i in text.indices) {
                val c = text[i]
                if (c in DELIMITERS) {
                    if (start >= 0) {
                        trimRange(text, start, i - 1)?.let { out += it }
                        start = -1
                    }
                } else if (start < 0 && !c.isWhitespace()) {
                    start = i
                }
            }
            if (start >= 0) trimRange(text, start, text.lastIndex)?.let { out += it }
            return out
        }

        private fun trimRange(text: String, from: Int, to: Int): IntRange? {
            var s = from
            var e = to
            while (s <= e && text[s].isWhitespace()) s++
            while (e >= s && text[e].isWhitespace()) e--
            return if (s <= e) s..e else null
        }
    }
}
