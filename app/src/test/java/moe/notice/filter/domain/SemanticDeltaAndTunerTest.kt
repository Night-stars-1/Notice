package moe.notice.filter.domain

import kotlin.math.abs
import kotlin.math.sqrt
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SemanticDeltaAndTunerTest {
    private fun unitVec(dim: Int, vararg entries: Pair<Int, Float>): FloatArray {
        val v = FloatArray(dim)
        for ((idx, value) in entries) v[idx] = value
        val norm = sqrt(v.sumOf { (it * it).toDouble() }).toFloat()
        if (norm > 0f) for (i in v.indices) v[i] /= norm
        return v
    }

    @Test
    fun deltaRoundTripsBinary() {
        val w = FloatArray(8) { it * 0.25f - 0.5f }
        val delta = SemanticDelta(
            modelFingerprint = 0x12345678L,
            embeddingDim = 8,
            biasDelta = -0.35f,
            weightDelta = w,
            packageBias = mapOf("com.shop.app" to 0.8f, "com.chat.app" to -0.6f),
        )
        val decoded = SemanticDelta.decode(delta.encode().inputStream())
        assertEquals(delta.modelFingerprint, decoded.modelFingerprint)
        assertEquals(delta.embeddingDim, decoded.embeddingDim)
        assertEquals(delta.biasDelta, decoded.biasDelta, 1e-6f)
        assertArrayEquals(delta.weightDelta, decoded.weightDelta, 1e-6f)
        assertEquals(delta.packageBias, decoded.packageBias)
    }

    @Test
    fun semanticTuningGeneralizesToSimilarVectorWithoutHurtingOrthogonalVector() {
        val dim = 16
        val labeledSpam = unitVec(dim, 0 to 1.0f, 1 to 0.2f)
        val similarSpam = unitVec(dim, 0 to 0.95f, 1 to 0.25f, 2 to 0.1f)
        val unrelatedHam = unitVec(dim, 8 to 1.0f)

        val delta = SemanticSpamTuner.fit(
            modelFingerprint = 99L,
            embeddingDim = dim,
            samples = listOf(
                SemanticSpamTuner.Sample(
                    baseLogit = -2.5f,
                    embedding = labeledSpam,
                    packageName = "com.live.app",
                    spam = true,
                ),
            ),
        )

        val tunedLabeled = SemanticSpamTuner.sigmoid(delta.adjust(-2.5f, labeledSpam, "com.live.app"))
        val tunedSimilarOtherApp = SemanticSpamTuner.sigmoid(delta.adjust(-2.0f, similarSpam, "com.other.app"))
        val baseUnrelated = SemanticSpamTuner.sigmoid(-2.5f)
        val tunedUnrelated = SemanticSpamTuner.sigmoid(delta.adjust(-2.5f, unrelatedHam, "com.bank.app"))

        assertTrue("labeled spam should flip high: $tunedLabeled", tunedLabeled >= 0.80f)
        assertTrue("semantically similar unseen app should rise strongly: $tunedSimilarOtherApp", tunedSimilarOtherApp >= 0.65f)
        assertTrue("orthogonal ham should stay low: base=$baseUnrelated tuned=$tunedUnrelated", abs(tunedUnrelated - baseUnrelated) < 0.08f)
    }
}
