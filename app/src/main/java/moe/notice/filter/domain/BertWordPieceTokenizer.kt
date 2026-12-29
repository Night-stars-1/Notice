package moe.notice.filter.domain

import java.io.BufferedReader
import java.io.InputStream
import java.io.InputStreamReader
import java.text.Normalizer
import java.util.Locale

/**
 * 纯 Kotlin 实现的标准中文 BERT WordPiece 分词器，与 HuggingFace `AutoTokenizer`
 *（`hfl/minirbt-h256` / `bert-base-chinese`，`do_lower_case=True`）输出逐 token 一致。
 */
class BertWordPieceTokenizer(vocabLines: List<String>) {
    private val vocab: HashMap<String, Int> = HashMap(vocabLines.size * 2)

    val unkId: Int
    val clsId: Int
    val sepId: Int
    val padId: Int

    init {
        for (i in vocabLines.indices) {
            val token = vocabLines[i]
            if (token.isNotEmpty()) vocab[token] = i
        }
        padId = vocab["[PAD]"] ?: 0
        unkId = vocab["[UNK]"] ?: 100
        clsId = vocab["[CLS]"] ?: 101
        sepId = vocab["[SEP]"] ?: 102
    }

    data class Encoded(
        val inputIds: LongArray,
        val attentionMask: LongArray,
    )

    fun encode(text: String, maxLength: Int = DEFAULT_MAX_LENGTH): Encoded {
        val limit = (maxLength - 2).coerceAtLeast(0)
        val tokens = ArrayList<Int>(minOf(text.length + 2, maxLength))
        tokens += clsId
        if (limit > 0 && text.isNotEmpty()) {
            val basic = basicTokenize(text)
            outer@ for (tok in basic) {
                val ids = wordpieceTokenize(tok)
                for (id in ids) {
                    if (tokens.size - 1 >= limit) break@outer
                    tokens += id
                }
            }
        }
        tokens += sepId
        val ids = LongArray(tokens.size) { tokens[it].toLong() }
        val mask = LongArray(tokens.size) { 1L }
        return Encoded(ids, mask)
    }

    private fun basicTokenize(text: String): List<String> {
        val cleaned = cleanText(text)
        val spaced = tokenizeChineseChars(cleaned)
        val origTokens = whitespaceTokenize(spaced)
        val splitTokens = ArrayList<String>(origTokens.size * 2)
        for (tok in origTokens) {
            val lowered = stripAccents(tok.lowercase(Locale.ROOT))
            splitOnPunctuation(lowered, splitTokens)
        }
        return splitTokens
    }

    private fun wordpieceTokenize(token: String): List<Int> {
        if (token.isEmpty()) return emptyList()
        if (token.length > MAX_INPUT_CHARS_PER_WORD) return listOf(unkId)
        val out = ArrayList<Int>(4)
        var start = 0
        var isBad = false
        while (start < token.length) {
            var end = token.length
            var curId = -1
            while (start < end) {
                val sub = if (start > 0) "##" + token.substring(start, end) else token.substring(start, end)
                val id = vocab[sub]
                if (id != null) {
                    curId = id
                    break
                }
                end--
            }
            if (curId == -1) {
                isBad = true
                break
            }
            out += curId
            start = end
        }
        return if (isBad) listOf(unkId) else out
    }

    private fun cleanText(text: String): String {
        val sb = StringBuilder(text.length)
        var i = 0
        while (i < text.length) {
            val cp = text.codePointAt(i)
            val charCount = Character.charCount(cp)
            if (cp == 0 || cp == 0xFFFD || isControl(cp)) {
                i += charCount
                continue
            }
            if (isWhitespace(cp)) {
                sb.append(' ')
            } else {
                sb.appendCodePoint(cp)
            }
            i += charCount
        }
        return sb.toString()
    }

    private fun tokenizeChineseChars(text: String): String {
        val sb = StringBuilder(text.length + 16)
        var i = 0
        while (i < text.length) {
            val cp = text.codePointAt(i)
            val charCount = Character.charCount(cp)
            if (isChineseChar(cp)) {
                sb.append(' ')
                sb.appendCodePoint(cp)
                sb.append(' ')
            } else {
                sb.appendCodePoint(cp)
            }
            i += charCount
        }
        return sb.toString()
    }

    private fun whitespaceTokenize(text: String): List<String> {
        val trimmed = text.trim()
        if (trimmed.isEmpty()) return emptyList()
        val out = ArrayList<String>()
        var start = -1
        for (i in trimmed.indices) {
            if (trimmed[i].isWhitespace()) {
                if (start >= 0) {
                    out += trimmed.substring(start, i)
                    start = -1
                }
            } else if (start < 0) {
                start = i
            }
        }
        if (start >= 0) out += trimmed.substring(start)
        return out
    }

    private fun stripAccents(token: String): String {
        val decomposed = Normalizer.normalize(token, Normalizer.Form.NFD)
        var hasMark = false
        for (i in decomposed.indices) {
            if (Character.getType(decomposed[i]) == Character.NON_SPACING_MARK.toInt()) {
                hasMark = true
                break
            }
        }
        if (!hasMark) return token
        val sb = StringBuilder(decomposed.length)
        for (i in decomposed.indices) {
            val c = decomposed[i]
            if (Character.getType(c) != Character.NON_SPACING_MARK.toInt()) sb.append(c)
        }
        return sb.toString()
    }

    private fun splitOnPunctuation(token: String, out: MutableList<String>) {
        var i = 0
        var start = -1
        while (i < token.length) {
            val cp = token.codePointAt(i)
            val charCount = Character.charCount(cp)
            if (isPunctuation(cp)) {
                if (start >= 0) {
                    out += token.substring(start, i)
                    start = -1
                }
                out += token.substring(i, i + charCount)
            } else if (start < 0) {
                start = i
            }
            i += charCount
        }
        if (start >= 0) out += token.substring(start)
    }

    private fun isWhitespace(cp: Int): Boolean {
        if (cp == ' '.code || cp == '\t'.code || cp == '\n'.code || cp == '\r'.code) return true
        return Character.getType(cp) == Character.SPACE_SEPARATOR.toInt()
    }

    private fun isControl(cp: Int): Boolean {
        if (cp == '\t'.code || cp == '\n'.code || cp == '\r'.code) return false
        val type = Character.getType(cp)
        return type == Character.CONTROL.toInt() || type == Character.FORMAT.toInt()
    }

    private fun isPunctuation(cp: Int): Boolean {
        if ((cp in 33..47) || (cp in 58..64) || (cp in 91..96) || (cp in 123..126)) return true
        return when (Character.getType(cp)) {
            Character.DASH_PUNCTUATION.toInt(),
            Character.START_PUNCTUATION.toInt(),
            Character.END_PUNCTUATION.toInt(),
            Character.CONNECTOR_PUNCTUATION.toInt(),
            Character.OTHER_PUNCTUATION.toInt(),
            Character.INITIAL_QUOTE_PUNCTUATION.toInt(),
            Character.FINAL_QUOTE_PUNCTUATION.toInt(),
            -> true
            else -> false
        }
    }

    private fun isChineseChar(cp: Int): Boolean =
        (cp in 0x4E00..0x9FFF) ||
            (cp in 0x3400..0x4DBF) ||
            (cp in 0x20000..0x2A6DF) ||
            (cp in 0x2A700..0x2B73F) ||
            (cp in 0x2B740..0x2B81F) ||
            (cp in 0x2B820..0x2CEAF) ||
            (cp in 0xF900..0xFAFF) ||
            (cp in 0x2F800..0x2FA1F)

    companion object {
        const val DEFAULT_MAX_LENGTH = 128
        private const val MAX_INPUT_CHARS_PER_WORD = 100

        fun load(input: InputStream): BertWordPieceTokenizer {
            val lines = BufferedReader(InputStreamReader(input, Charsets.UTF_8)).readLines()
            return BertWordPieceTokenizer(lines)
        }
    }
}
