package lab.sf7b

import android.app.Application
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.SystemClock
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import kotlinx.coroutines.runBlocking
import lab.sf7b.core.*
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test

class BandingDeviceTest {
    private val inst = InstrumentationRegistry.getInstrumentation()
    private val app get() = inst.targetContext.applicationContext as Application
    private lateinit var model: EditorModel
    private fun main(block: () -> Unit) = inst.runOnMainSync { block() }
    private fun await(condition: () -> Boolean) {
        val start = SystemClock.elapsedRealtime()
        while (!condition()) {
            check(SystemClock.elapsedRealtime() - start < 120000) { "Timeout: ${model.message}" }
            Thread.sleep(40)
        }
    }

    private fun render(name: String, doc: Document) {
        main { model.commit(doc) }
        await { model.renderedDocument == doc && !model.rendering }
        val preview = model.bitmap!!
        assertEquals(1024, preview.width)
        assertEquals(768, preview.height)
        File(app.cacheDir, "band-$name-preview.png").outputStream().use {
            check(preview.compress(Bitmap.CompressFormat.PNG, 100, it))
        }
        val file = File(app.cacheDir, "band-$name.png")
        val tmp = File(app.cacheDir, "${uid()}.png")
        main { model.export(Uri.fromFile(tmp), doc.width, doc.height, 0) }
        await { !model.working }
        assertTrue(model.message, tmp.length() > 0)
        assertEquals("CPU", model.lastExportBackend)
        val bitmap = BitmapFactory.decodeFile(tmp.path)
        assertEquals(doc.width, bitmap.width)
        assertEquals(doc.height, bitmap.height)
        assertTrue(bitmap.hasAlpha())
        if (name == "g1") {
            for (image in listOf(preview, bitmap)) {
                for (y in 0 until image.height) {
                    assertEquals(0, image.getPixel(0, y) ushr 24)
                    assertEquals(255, image.getPixel(1, y) ushr 24)
                }
            }
        }
        assertTrue(tmp.renameTo(file))
        bitmap.recycle()
    }

    @Test fun previewAndExport() {
        assumeTrue(app.packageName == "lab.sf7b.fullcheck")
        val store = ViewModelStore()
        try {
            main {
                model = ViewModelProvider(store, ViewModelProvider.AndroidViewModelFactory.getInstance(app))[EditorModel::class.java]
            }
            await { !model.loading }
            main { model.newCanvas(1280, 960, 0) }
            await { !model.working }
            assertEquals(1280, model.document!!.width)
            val root = model.projectDirectory
            for (name in listOf("grid", "colors")) {
                val file = File(root, "assets/$name.png")
                inst.context.assets.open("sf7b-reference-$name.png").use { src ->
                    file.outputStream().use { src.copyTo(it) }
                }
            }
            val src = Layer(kind="image", asset="assets/grid.png")
            val ref = Layer(kind="image", asset="assets/colors.png", visible=false)
            val base = Document(width=1280, height=960).addLayer(src).addLayer(ref)
            val effect = Catalog.newEffect("low_freq_banding")
            val one = effect.copy(params=mapOf("reference" to 1f))
            val single = base.addEffect(src.id, one)
            val dual = single.copy(nodes=single.nodes.map {
                if (it.kind == "effect") it.copy(inputs=it.inputs + single.layer(ref.id).head) else it
            })
            render("g4", base.addEffect(src.id, effect))
            render("g1", base.addEffect(src.id, effect.copy(params=mapOf("count" to 1f))))
            render("o4", single)
            render("o2", Codec.decode(Codec.encode(dual)))
            val colors = BitmapFactory.decodeFile(File(root,"assets/colors.png").path)
            val small = Bitmap.createScaledBitmap(colors,320,240,true)
            File(root,"assets/small.png").outputStream().use {
                check(small.compress(Bitmap.CompressFormat.PNG,100,it))
            }
            small.recycle()
            colors.recycle()
            render("small", dual.copy(layers=dual.layers.map {
                if (it.id == ref.id) it.copy(asset="assets/small.png") else it
            }))
            render("repeat", base.addEffect(src.id, effect.copy(seed=Long.MIN_VALUE)))
            for (suffix in listOf(".png", "-preview.png")) {
                assertArrayEquals(File(app.cacheDir, "band-g4$suffix").readBytes(),
                    File(app.cacheDir, "band-repeat$suffix").readBytes())
            }
            runBlocking { model.flushSaves() }
        } finally { main { store.clear() } }
    }
}
