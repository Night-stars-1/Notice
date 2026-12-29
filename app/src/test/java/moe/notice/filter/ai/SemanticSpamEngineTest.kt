package moe.notice.filter.ai

import java.io.File
import moe.notice.filter.domain.NotificationInputFormatter
import moe.notice.filter.domain.SemanticSpamTuner
import org.json.JSONArray
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SemanticSpamEngineTest {
    private fun locateAsset(relative: String): File {
        val candidates = listOf(
            File("src/main/assets/$relative"),
            File("app/src/main/assets/$relative"),
        )
        return candidates.firstOrNull { it.exists() }
            ?: error("Missing asset $relative (cwd=${File(".").absolutePath})")
    }

    @Test
    fun bundledOnnxModelMatchesPythonParityAndBenchmark() {
        val modelBytes = locateAsset(SemanticSpamEngine.ASSET_MODEL).readBytes()
        val vocabFile = locateAsset(SemanticSpamEngine.ASSET_VOCAB)
        val parityStream = javaClass.classLoader!!.getResourceAsStream("model/semantic_parity.json")!!
        val rows = JSONArray(parityStream.bufferedReader().readText())

        vocabFile.inputStream().use { vocab ->
            SemanticSpamEngine.fromBytes(modelBytes, vocab, intraThreads = 2).use { engine ->
                var correct = 0
                for (i in 0 until rows.length()) {
                    val row = rows.getJSONObject(i)
                    val meta = NotificationInputFormatter.Meta(
                        template = row.optString("template"),
                        category = row.optString("category"),
                        channelId = row.optString("channelId"),
                        hasMessages = row.optBoolean("hasMessages", false),
                    )
                    val formatted = NotificationInputFormatter.format(
                        rawText = row.getString("rawText"),
                        meta = meta,
                    )
                    assertEquals("formatted text mismatch row $i", row.getString("formatted"), formatted)

                    val res = engine.infer(formatted)
                    assertEquals(SemanticSpamEngine.EMBEDDING_DIM, res.embedding.size)
                    val expectedScore = row.getDouble("score").toFloat()
                    val expectedLogit = row.getDouble("logit").toFloat()
                    assertEquals("score mismatch row $i: $formatted", expectedScore, res.score, 2e-3f)
                    assertEquals("logit mismatch row $i: $formatted", expectedLogit, res.logit, 2e-2f)

                    val embHead = row.getJSONArray("embeddingHead")
                    for (k in 0 until embHead.length()) {
                        assertEquals(embHead.getDouble(k).toFloat(), res.embedding[k], 5e-3f)
                    }

                    val expectedLabel = row.getInt("expectedLabel")
                    if ((if (res.score >= 0.5f) 1 else 0) == expectedLabel) correct++
                }
                val accuracy = correct.toFloat() / rows.length()
                assertTrue("benchmark accuracy too low: $correct/${rows.length()}", accuracy >= 0.92f)

                // 验证端侧语义微调叠加生效
                val before = engine.infer("某小众App专属签到活动，每日领积分兑换实物")
                val delta = SemanticSpamTuner.fit(
                    modelFingerprint = engine.modelFingerprint,
                    embeddingDim = before.embedding.size,
                    samples = listOf(
                        SemanticSpamTuner.Sample(
                            baseLogit = before.baseLogit,
                            embedding = before.embedding,
                            packageName = "com.test.promo",
                            spam = true,
                        ),
                    ),
                )
                engine.updateDelta(delta)
                val after = engine.infer("某小众App专属签到活动，每日领积分兑换实物", "com.test.promo")
                assertTrue("delta should raise spam score: before=${before.score} after=${after.score}", after.score >= before.score)
                assertTrue("after score should be high: ${after.score}", after.score >= 0.85f)

                // 验证分句语义解释
                val exp = engine.explain("淘宝百亿补贴", "您收藏的降噪耳机直降200元，叠加满300减50今晚24点失效！")
                assertTrue(exp.score > 0.8f)
            }
        }
    }
}
