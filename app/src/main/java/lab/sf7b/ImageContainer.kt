package lab.sf7b

import java.io.DataInputStream
import java.io.File
import java.io.IOException
import java.util.zip.CRC32

// A successful bounds read or scaled preview alone can hide a truncated file.
// Check the copied container once, before it becomes a project resource.
internal fun validateImageContainer(file: File, mime: String, check: () -> Unit) {
    val invalid = "Incomplete or damaged image / Неполное или повреждённое изображение"
    try {
        DataInputStream(file.inputStream().buffered()).use { input ->
            val buffer = ByteArray(65536)
            when (mime) {
                "image/png" -> {
                    input.readLong() // Signature was identified by BitmapFactory.
                    val crc = CRC32()
                    while (true) {
                        check()
                        var remaining = input.readInt()
                        require(remaining >= 0) { invalid }
                        input.readFully(buffer, 0, 4)
                        val end = String(buffer, 0, 4, Charsets.US_ASCII) == "IEND"
                        require(!end || remaining == 0) { invalid }
                        crc.reset()
                        crc.update(buffer, 0, 4)
                        while (remaining > 0) {
                            check()
                            val n = minOf(remaining, buffer.size)
                            input.readFully(buffer, 0, n)
                            crc.update(buffer, 0, n)
                            remaining -= n
                        }
                        require(input.readInt() == crc.value.toInt()) { invalid }
                        if (end) break
                    }
                }
                "image/webp" -> {
                    input.readInt()
                    val riffSize = Integer.reverseBytes(input.readInt()).toLong() and 0xffffffffL
                    require(riffSize + 8 <= file.length()) { invalid }
                }
                "image/jpeg" -> {
                    // Skip APP segments (including embedded thumbnail EOIs) up to first scan.
                    input.readUnsignedShort()
                    while (true) {
                        check()
                        require(input.readUnsignedByte() == 255) { invalid }
                        var marker = input.readUnsignedByte()
                        while (marker == 255) marker = input.readUnsignedByte()
                        val size = input.readUnsignedShort() - 2
                        require(size >= 0) { invalid }
                        input.readFully(buffer, 0, size)
                        if (marker == 0xda) break
                    }
                    var ff = false
                    while (true) {
                        check()
                        val size = input.read(buffer)
                        require(size > 0) { invalid }
                        for (i in 0 until size) {
                            val value = buffer[i].toInt() and 255
                            if (ff && value == 0xd9) return
                            ff = value == 255
                        }
                    }
                }
            }
        }
    } catch (e: IOException) {
        throw IOException(invalid, e)
    }
}
