package moe.notice.filter.domain

import kotlin.math.abs
import kotlin.math.exp

/**
 * 冻结 ONNX 语义主干，仅在 256 维 L2 归一化语义向量与包名偏置上拟合轻量残差分类头：
 * `z_tuned = z_base + Δbias + Δpkg[pkg] + Δw · embedding`
 *
 * 因为作用在语义空间上，用户标注一条「直播/领券/热搜」推送后，语义接近的同类通知
 * 即使换了措辞或换了 App 也会同步得到修正；同时用较强 L2 正则防止影响无关正常通知。
 */
object SemanticSpamTuner {
    data class Sample(
        val baseLogit: Float,
        val embedding: FloatArray,
        val packageName: String,
        val spam: Boolean,
    )

    fun fit(
        modelFingerprint: Long,
        embeddingDim: Int,
        samples: List<Sample>,
        epochs: Int = 80,
        lr: Float = 0.6f,
        l2Weight: Float = 0.04f,
        l2Pkg: Float = 0.25f,
        l2Bias: Float = 0.5f,
    ): SemanticDelta {
        val valid = samples.filter { it.embedding.size == embeddingDim }
        if (valid.isEmpty()) return SemanticDelta.empty(modelFingerprint, embeddingDim)

        val w = FloatArray(embeddingDim)
        val pkgBias = LinkedHashMap<String, Float>()
        var bias = 0f

        for (epoch in 0 until epochs) {
            val stepLr = lr / (1f + 0.02f * epoch)
            for (s in valid) {
                val y = if (s.spam) 1f else 0f
                val pkg = s.packageName
                var z = s.baseLogit + bias + (if (pkg.isNotEmpty()) pkgBias[pkg] ?: 0f else 0f)
                for (i in 0 until embeddingDim) z += w[i] * s.embedding[i]
                val g = sigmoid(z) - y

                // 更新语义向量权重
                for (i in 0 until embeddingDim) {
                    w[i] -= stepLr * (g * s.embedding[i] + l2Weight * w[i])
                }
                // 温和更新包名偏置与全局偏置（避免单条样本把整个 App 拉偏）
                if (pkg.isNotEmpty()) {
                    val cur = pkgBias[pkg] ?: 0f
                    pkgBias[pkg] = (cur - stepLr * 0.35f * (g + l2Pkg * cur)).coerceIn(-2.0f, 2.0f)
                }
                bias = (bias - stepLr * 0.15f * (g + l2Bias * bias)).coerceIn(-1.5f, 1.5f)
            }
        }

        val cleanedPkg = pkgBias.filterValues { abs(it) >= 1e-4f }
        return SemanticDelta(
            modelFingerprint = modelFingerprint,
            embeddingDim = embeddingDim,
            biasDelta = if (abs(bias) >= 1e-4f) bias else 0f,
            weightDelta = w,
            packageBias = cleanedPkg,
        )
    }

    fun sigmoid(z: Float): Float {
        val zd = z.toDouble()
        return if (zd >= 0) {
            (1.0 / (1.0 + exp(-zd))).toFloat()
        } else {
            val e = exp(zd)
            (e / (1.0 + e)).toFloat()
        }
    }
}
