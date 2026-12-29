package moe.notice.filter.domain

import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.InputStream

/**
 * 叠加在 ONNX 语义模型输出之上的端侧残差微调参数：
 * `z_tuned = z_base + biasDelta + packageBias[pkg] + weightDelta · embedding`
 *
 * 二进制格式（大端序）：
 * "NSMD"、int32 version=1、int64 modelFingerprint、int32 dim、float32 biasDelta、
 * dim × float32 weightDelta、int32 pkgCount、pkgCount × (UTF pkg, float32 bias)。
 */
class SemanticDelta(
    val modelFingerprint: Long,
    val embeddingDim: Int,
    val biasDelta: Float,
    val weightDelta: FloatArray,
    val packageBias: Map<String, Float> = emptyMap(),
) {
    init {
        require(embeddingDim > 0 && weightDelta.size == embeddingDim) {
            "weightDelta ${weightDelta.size} != embeddingDim $embeddingDim"
        }
    }

    val isEmpty: Boolean
        get() = biasDelta == 0f && packageBias.isEmpty() && weightDelta.all { it == 0f }

    fun adjust(baseLogit: Float, embedding: FloatArray, packageName: String = ""): Float {
        if (embedding.size != embeddingDim) return baseLogit
        var z = baseLogit + biasDelta + (packageBias[packageName] ?: 0f)
        for (i in 0 until embeddingDim) {
            z += weightDelta[i] * embedding[i]
        }
        return z
    }

    fun encode(): ByteArray {
        val bos = ByteArrayOutputStream(32 + embeddingDim * 4 + packageBias.size * 32)
        DataOutputStream(bos).use { out ->
            out.write(MAGIC)
            out.writeInt(VERSION)
            out.writeLong(modelFingerprint)
            out.writeInt(embeddingDim)
            out.writeFloat(biasDelta)
            for (v in weightDelta) out.writeFloat(v)
            out.writeInt(packageBias.size)
            for ((pkg, b) in packageBias.entries.sortedBy { it.key }) {
                out.writeUTF(pkg)
                out.writeFloat(b)
            }
        }
        return bos.toByteArray()
    }

    companion object {
        const val FILE_NAME = "semantic_delta.bin"
        private const val VERSION = 1
        private val MAGIC = byteArrayOf('N'.code.toByte(), 'S'.code.toByte(), 'M'.code.toByte(), 'D'.code.toByte())

        fun empty(modelFingerprint: Long, embeddingDim: Int) = SemanticDelta(
            modelFingerprint = modelFingerprint,
            embeddingDim = embeddingDim,
            biasDelta = 0f,
            weightDelta = FloatArray(embeddingDim),
            packageBias = emptyMap(),
        )

        fun decode(input: InputStream): SemanticDelta {
            val din = DataInputStream(input.buffered())
            val magic = ByteArray(4)
            din.readFully(magic)
            require(magic.contentEquals(MAGIC)) { "bad magic" }
            val version = din.readInt()
            require(version == VERSION) { "unsupported version $version" }
            val fingerprint = din.readLong()
            val dim = din.readInt()
            require(dim in 1..4096) { "bad embedding dim $dim" }
            val bias = din.readFloat()
            val weights = FloatArray(dim) { din.readFloat() }
            val pkgCount = din.readInt()
            require(pkgCount in 0..4096) { "bad pkgCount $pkgCount" }
            val pkgBias = LinkedHashMap<String, Float>(pkgCount)
            repeat(pkgCount) {
                val pkg = din.readUTF()
                val v = din.readFloat()
                pkgBias[pkg] = v
            }
            return SemanticDelta(fingerprint, dim, bias, weights, pkgBias)
        }
    }
}
