package lab.sf7b

import android.graphics.BitmapFactory
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import lab.sf7b.core.*
import org.junit.Assert.*
import org.junit.Test

/** Only for the isolated fullcheck package, with synthetic assets in the test APK. */
class PatchworkDeviceTest {
    @Test fun renderReferenceFixtures() {
        val inst = InstrumentationRegistry.getInstrumentation()
        val context = inst.targetContext
        check(context.packageName == "lab.sf7b.fullcheck")
        val root = File(context.cacheDir, uid())
        val repo = ImageRepository(root, File(root, "cache"))
        for (name in listOf("grid", "colors", "pink")) {
            val fixture = if (name == "pink") "grid" else name
            val asset = "assets/$name.png"
            val input = File(root, asset)
            input.parentFile!!.mkdirs()
            inst.context.assets.open("sf7b-reference-$fixture.png").use { stream ->
                input.outputStream().use { stream.copyTo(it) }
            }
            val info = repo.validateImport(asset)
            assertEquals(1280, info.width)
            assertEquals(960, info.height)
            val layer = Layer(kind = "image", asset = asset)
            val base = Catalog.newEffect("patchwork_break")
            val e = if (name != "pink") base else base.copy(
                params = mapOf("mode" to 10f, "thickness" to 100f),
                palette = listOf(0xffff0055.toInt(), -1))
            val doc = Document(width=info.width, height=info.height).addLayer(layer).addEffect(layer.id, e)
            val restored = Codec.decode(Codec.encode(doc))
            assertFalse(GpuRenderer.canAccelerate(restored))
            val file = File(context.cacheDir, "patchwork-$name.png")
            SurfacePool(File(root, name), persistOnClose=false).use { pool ->
                val renderer = Renderer(pool, AndroidSources(root, pool, repo))
                val surface = renderer.render(restored, doc.width, doc.height)
                file.outputStream().use { out ->
                    PngWriter.write(out, doc.width, doc.height, { y ->
                        outputRow(restored, surface, y, doc.width, doc.height, 0)
                    })
                }
            }
            val decoded = BitmapFactory.decodeFile(file.path)
            assertEquals(doc.width, decoded.width)
            assertEquals(doc.height, decoded.height)
            assertTrue(decoded.hasAlpha())
            decoded.recycle()
        }
    }
}
