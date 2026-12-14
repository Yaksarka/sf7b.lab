package lab.sf7b.core

import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.nio.file.Files
import javax.imageio.ImageIO
import kotlin.math.abs

class PatchworkTest {
    private val base = Catalog.newEffect("patchwork_break")
    private fun effect(mode: Int, intensity: Float = 40f, depth: Int = 0, count: Int = 1) =
        base.copy(params = mapOf("mode" to mode.toFloat(), "intensity" to intensity,
            "depth" to depth.toFloat(), "count" to count.toFloat()))

    private fun raster(e: Effect, w: Int = 101, h: Int = 51, tile: Int = 17, scale: Int = 1,
                       alpha: Int = 255): IntArray {
        val dir = Files.createTempDirectory("patchwork").toFile()
        try {
            return SurfacePool(dir, tile, residentPlanes = false).use { pool ->
                val src = pool.create(w, h)
                for (y in 0 until h) src.writeRow(y, IntArray(w) { x ->
                    Pixels.premul((alpha shl 24) or (x shl 16) or (y shl 8))
                })
                src.seal()
                val out = ReferenceEffects.render(pool, src, e, w, h, w * scale, h * scale)!!
                IntArray(w*h).also { pixels ->
                    for (y in 0 until h) out.readRow(y).copyInto(pixels, y*w)
                }
            }
        } finally { dir.deleteRecursively() }
    }

    @Test fun versionedGeometry() {
        assertEquals(0L, base.seed)
        assertEquals(40f, base.p("intensity"), 0f)
        val old = Effect(base.id, algorithmVersion = 2)
        assertEquals(20f, old.p("intensity"), 0f)
        val original = raster(effect(0, 0f))
        val point = 25*101 + 60
        fun red(e: Effect) = Pixels.r(raster(e)[point])
        assertEquals(72, red(effect(0)))
        assertEquals(28, red(effect(6)))
        assertEquals(55, red(old.copy(params = effect(6).params)))
        assertArrayEquals(original.reversedArray(), raster(effect(6, 0f)))
        for (mode in 0..10) {
            if (mode != 6) assertArrayEquals(original, raster(effect(mode, 0f)))
            assertFalse("mode $mode", original.contentEquals(raster(effect(mode, 100f))))
        }
        val rotated = raster(effect(10))[point]
        assertEquals(50, Pixels.r(rotated))
        assertEquals(35, Pixels.g(rotated))
        for (mode in listOf(2, 5, 7, 8, 9))
            assertTrue(raster(effect(mode)).withIndex().all { (i,c) -> Pixels.g(c) == i/101 })
        assertEquals(32, abs(red(effect(7)) - 60))
        assertEquals(3, abs(red(effect(9, 100f)) - 60))
        assertTrue(raster(effect(3)).withIndex().all { (i, c) -> Pixels.r(c) == i%101 })
    }

    @Test fun cutsUseSourceAlphaAndOnlyFirstSwatch() {
        val cut = base.copy(params = mapOf("regularity" to 100f, "depth" to 1f, "thickness" to 100f),
            palette = listOf(0xffff0055.toInt(), -1))
        val middle = 25*101+50
        for (alpha in listOf(0, 128, 255)) {
            val pixels = raster(cut, alpha = alpha)
            assertEquals(Pixels.premul((alpha shl 24) or 0xff0055), pixels[middle])
            assertTrue(pixels.all { Pixels.a(it) == alpha })
        }
        val semi = raster(cut.copy(palette = listOf(0x80ff0055.toInt(), 0)))
        assertEquals(153, Pixels.r(semi[middle]))
        assertEquals(0, Pixels.r(semi[0]))
        assertEquals(50, Pixels.r(raster(cut.copy(palette = listOf(0, -1)))[middle]))
        assertArrayEquals(raster(effect(0)), raster(cut.copy(params = cut.params + ("depth" to 0f))))
    }

    @Test fun repeatScaleSeedAndCodec() {
        for (mode in 0..10) {
            for (amount in listOf(-100f, -25f, 20f, 40f, 100f)) {
                val e = effect(mode, amount, 5, 2).let { it.copy(seed = -78123, params = it.params + ("regularity" to 75f)) }
                val d = Document.canvas(67, 89)
                val saved = Codec.decode(Codec.encode(d.addEffect(d.layers.first().id, e)))
                val copy = saved.nodes.single { it.kind == "effect" }.effect
                assertEquals(e, copy)
                assertArrayEquals(raster(e, 67, 89), raster(copy, 67, 89, 31, 2))
            }
        }
        assertFalse(raster(base).contentEquals(raster(base.copy(seed = 1))))
        for ((a,b) in listOf(0 to 1, 7 to 8)) {
            assertArrayEquals(raster(effect(a, depth=6)), raster(effect(b, depth=6)))
            assertFalse(raster(effect(a, depth=6, count=2)).contentEquals(raster(effect(b, depth=6, count=2))))
        }
    }

    @Test fun portableProjectCarriesBothVersionsAndOriginalPixels() {
        val dir = Files.createTempDirectory("patchwork-transfer").toFile()
        try {
            val asset = "assets/grid.png"
            val file = File(dir, asset)
            file.parentFile.mkdirs()
            File("../research/fixtures/sf7b-reference-grid.png").copyTo(file)
            val layer = Layer(kind="image", asset=asset)
            val effects = listOf(Effect(base.id, algorithmVersion=2, seed=91),
                base.copy(seed=Long.MIN_VALUE, palette=listOf(0x80ff0055.toInt(), 0),
                    params=mapOf("thickness" to 73f, "mode" to 9f)))
            val doc = effects.fold(Document(width=1280, height=960).addLayer(layer)) { d, e ->
                d.addEffect(layer.id, e)
            }
            val bytes = java.io.ByteArrayOutputStream()
            ProjectFiles(dir).pack(doc, bytes)
            val target = File(dir, "unpacked")
            val restored = ProjectFiles(target).unpack(bytes.toByteArray().inputStream())
            assertEquals(doc, restored)
            assertArrayEquals(file.readBytes(), File(target, asset).readBytes())
            for (e in effects) {
                val copy = restored.nodes.single { it.kind == "effect" && it.effect.seed == e.seed }.effect
                assertArrayEquals(raster(e), raster(copy))
            }
        } finally { dir.deleteRecursively() }
    }

    @Test fun exportComparisonInputsAndChain() {
        val report = File(System.getProperty("sf7b.reportDir"), "patchwork").apply { mkdirs() }
        for (name in listOf("grid", "colors", "pink")) {
            val fixture = if (name == "pink") "grid" else name
            val image = ImageIO.read(File("../research/fixtures/sf7b-reference-$fixture.png"))
            val w = image.width
            val h = image.height
            val e = if (name != "pink") base else base.copy(
                params = mapOf("mode" to 10f, "thickness" to 100f),
                palette = listOf(0xffff0055.toInt(), -1))
            val layer = Layer(kind = "image", asset = "assets/fixture.png")
            val doc = Document(width=w, height=h).addLayer(layer).addEffect(layer.id, e)
            val dir = Files.createTempDirectory("patchwork-export").toFile()
            try {
                SurfacePool(dir).use { pool ->
                    val provider = object : SourceProvider {
                        override fun image(asset: String): Surface {
                            val src = pool.create(w, h)
                            for (y in 0 until h) src.writeRow(y, IntArray(w) { Pixels.premul(image.getRGB(it, y)) })
                            src.seal()
                            return src
                        }
                        override fun text(layer: Layer, width: Int, height: Int) = error("unexpected text")
                    }
                    val result = Renderer(pool, provider).render(Codec.decode(Codec.encode(doc)), w, h)
                    val file = File(report, "$name.png")
                    file.outputStream().use { PngWriter.write(it, w, h, result::readRow) }
                    val decoded = ImageIO.read(file)
                    assertEquals(w, decoded.width)
                    assertEquals(h, decoded.height)
                    assertTrue(decoded.colorModel.hasAlpha())
                    val chain = doc.addEffect(layer.id, effect(6, 0f))
                    val reflected = Renderer(pool, provider).render(chain, w, h)
                    for (y in 0 until h step 37)
                        assertArrayEquals(result.readRow(h-1-y).reversedArray(), reflected.readRow(y))
                }
            } finally { dir.deleteRecursively() }
        }
    }
}
