package moe.notice.filter.domain

import java.io.File
import org.json.JSONArray
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class BertWordPieceTokenizerTest {
    @Test
    fun tokenizesBasicChineseEnglishAndPunctuation() {
        val vocab = listOf(
            "[PAD]", "[UNK]", "[CLS]", "[SEP]",
            "双", "11", "大", "促", "!", "hello", "play", "##ing", "cafe",
        )
        val tok = BertWordPieceTokenizer(vocab)
        val enc = tok.encode("双11大促！Hello Playing Café!")
        // [CLS]=2, 双=4, 11=5, 大=6, 促=7, ！=[UNK](1), hello=9, play=10, ##ing=11, cafe=12, !=8, [SEP]=3
        assertArrayEquals(longArrayOf(2, 4, 5, 6, 7, 1, 9, 10, 11, 12, 8, 3), enc.inputIds)
        assertEquals(enc.inputIds.size, enc.attentionMask.size)
        assertTrue(enc.attentionMask.all { it == 1L })
    }

    @Test
    fun truncatesToMaxLength() {
        val vocab = listOf("[PAD]", "[UNK]", "[CLS]", "[SEP]", "a")
        val tok = BertWordPieceTokenizer(vocab)
        val enc = tok.encode("a a a a a a", maxLength = 5)
        assertArrayEquals(longArrayOf(2, 4, 4, 4, 3), enc.inputIds)
    }

    @Test
    fun matchesHuggingFaceTokenizerParity() {
        val vocabFile = locateAsset("model/vocab.txt")
        val parityStream = javaClass.classLoader!!.getResourceAsStream("model/semantic_parity.json")
        requireNotNull(vocabFile) { "assets/model/vocab.txt not found" }
        requireNotNull(parityStream) { "test resource model/semantic_parity.json not found" }

        val tok = vocabFile.inputStream().use { BertWordPieceTokenizer.load(it) }
        val rows = JSONArray(parityStream.bufferedReader().readText())
        assertTrue(rows.length() >= 10)
        for (i in 0 until rows.length()) {
            val row = rows.getJSONObject(i)
            val formatted = row.getString("formatted")
            val expectedIdsJson = row.getJSONArray("inputIds")
            val expectedIds = LongArray(expectedIdsJson.length()) { expectedIdsJson.getLong(it) }
            val actual = tok.encode(formatted, BertWordPieceTokenizer.DEFAULT_MAX_LENGTH)
            assertArrayEquals("token id mismatch at row $i: $formatted", expectedIds, actual.inputIds)
        }
    }

    private fun locateAsset(relative: String): File? {
        val candidates = listOf(
            File("src/main/assets/$relative"),
            File("app/src/main/assets/$relative"),
        )
        return candidates.firstOrNull { it.exists() }
    }
}
