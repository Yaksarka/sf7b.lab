package lab.sf7b

import android.app.Application
import android.graphics.BitmapFactory
import android.net.Uri
import android.util.Log
import androidx.lifecycle.viewModelScope
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import lab.sf7b.core.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.zip.ZipInputStream
import kotlin.math.abs

@RunWith(AndroidJUnit4::class)
class ImportMatrixTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val context = instrumentation.targetContext
    private val inputs by lazy {
        val files = mutableMapOf<String, ByteArray>()
        ZipInputStream(instrumentation.context.assets.open("import41.bin")).use { zip ->
            while (true) {
                val entry = zip.nextEntry ?: break
                files[entry.name] = zip.readBytes()
            }
        }
        files
    }

    @Test fun fullResolutionPngMatchesIndependentReferenceAfterReopen() {
        val cases = inputs.getValue("cases").decodeToString().lines()
        assertEquals(24, cases.size)
        val errors = mutableListOf<String>()
        for (case in cases) {
            val (name,w,h,rgbLimit,alphaLimit) = case.split(" ")
            val dir = File(context.cacheDir, "matrix-${uid()}")
            try {
                val store = ProjectFiles(dir)
                val asset = "assets/input.image"
                val file = File(dir, asset)
                file.writeBytes(inputs.getValue(name))
                val repo = ImageRepository(dir, File(dir, "cache"))
                val info = repo.validateImport(asset)
                assertEquals(name, w.toInt(), info.width)
                assertEquals(name, h.toInt(), info.height)
                val doc = Document(width=info.width, height=info.height)
                    .addLayer(Layer(kind="image",asset=asset))
                store.save(doc)
                val reopened = ProjectFiles(dir).load()!!
                assertEquals(doc, reopened)
                val preview = repo.ensure(asset, 32).second
                assertEquals(32, maxOf(preview.width,preview.height))
                val out = ByteArrayOutputStream()
                SurfacePool(File(dir,"pool")).use { pool ->
                    val rendered = Renderer(pool, AndroidSources(dir,pool,repo))
                        .render(reopened, info.width, info.height)
                    PngWriter.write(out,info.width,info.height,
                        { y -> outputRow(reopened,rendered,y,info.width,info.height) })
                }
                assertArrayEquals(name, inputs.getValue(name), file.readBytes())
                val png = out.toByteArray()
                val bitmap = BitmapFactory.decodeByteArray(png,0,png.size,
                    BitmapFactory.Options().apply { inPremultiplied=false })!!
                val actual = IntArray(info.width*info.height)
                try {
                    assertEquals(info.width, bitmap.width)
                    assertEquals(info.height, bitmap.height)
                    bitmap.getPixels(actual,0,info.width,0,0,info.width,info.height)
                } finally { bitmap.recycle() }
                val expected = inputs.getValue("$name.rgba")
                assertEquals(actual.size*4,expected.size)
                var rgb = 0
                var alpha = 0
                for ((i,pixel) in actual.withIndex()) {
                    val a = pixel ushr 24
                    val ref = expected[i*4+3].toInt() and 255
                    alpha = maxOf(alpha,abs(a-ref))
                    for (c in 0..2) {
                        val value = (pixel ushr (16-8*c)) and 255
                        val target = expected[4*i+c].toInt() and 255
                        rgb = maxOf(rgb,abs((value*a+127)/255 - (target*ref+127)/255))
                    }
                }
                Log.i("Import41", "$name rgb=$rgb alpha=$alpha")
                assertTrue("rgb=$rgb alpha=$alpha",rgb<=rgbLimit.toInt() && alpha<=alphaLimit.toInt())
            } catch (failure: Throwable) {
                if (failure !is AssertionError && failure !is Exception) throw failure
                errors.add("$name: $failure")
            } finally { dir.deleteRecursively() }
        }
        assertTrue(errors.joinToString("\n"), errors.isEmpty())
    }

    @Test fun failedImportsLeaveActiveDocumentAndAssetsIntact() {
        val root = File(context.cacheDir, "failed-${uid()}").also { it.mkdirs() }
        val app = object : Application() {
            init { attachBaseContext(context) }
            override fun getFilesDir() = File(root,"files").also { it.mkdirs() }
            override fun getCacheDir() = File(root,"cache").also { it.mkdirs() }
        }
        lateinit var model: EditorModel
        fun main(action: () -> Unit) = instrumentation.runOnMainSync { action() }
        fun waitIdle() {
            repeat(600) {
                var done = false
                main { done = !model.working && !model.loading }
                if (done) return
                Thread.sleep(50)
            }
            fail("Import timed out")
        }
        main { model = EditorModel(app) }
        try {
            waitIdle()
            val source = File(root,"incoming")
            source.writeBytes(inputs.getValue("png-alpha"))
            main { model.importImage(Uri.fromFile(source)) }
            waitIdle()
            val doc = requireNotNull(model.document) { model.message.orEmpty() }
            val id = model.activeProjectId
            val layer = doc.layers.single()
            val original = File(model.projectDirectory,layer.asset)
            val before = original.readBytes()
            assertArrayEquals(inputs.getValue("png-alpha"),before)
            val bad = mutableMapOf("empty" to byteArrayOf(), "invalid" to "not an image".toByteArray(),
                "animated" to inputs.getValue("animated"))
            bad["bad-crc"] = inputs.getValue("png").clone().apply {
                this[lastIndex] = (last().toInt() xor 1).toByte()
            }
            for (key in listOf("png","jpeg-1","webp-lossless")) {
                val bytes = inputs.getValue(key)
                bad[key] = bytes.copyOf(bytes.size*3/4)
            }
            fun unchanged(label: String) {
                assertNotNull(label,model.message)
                assertEquals(label,id,model.activeProjectId)
                assertEquals(label,doc,model.document)
                assertEquals(label,layer.id,model.activeLayer)
                assertEquals(label,0,model.undoCount)
                runBlocking { model.flushSaves() }
                val reopened = ProjectLibrary(app.filesDir)
                assertEquals(label,id,reopened.activeId())
                assertEquals(label,1,reopened.list().size)
                assertEquals(label,doc,reopened.open(id).document)
                assertArrayEquals(label,before,original.readBytes())
                assertEquals(label,listOf(original.name),original.parentFile!!.list()!!.toList())
                assertFalse(app.cacheDir.list()!!.any { it.startsWith("image-import-") })
            }
            for ((name,bytes) in bad) {
                source.writeBytes(bytes)
                for (mode in 0..2) {
                    main {
                        model.message = null
                        val uri = Uri.fromFile(source)
                        if (mode==2) model.replaceImage(uri,layer.id) else model.importImage(uri,mode==1)
                    }
                    waitIdle()
                    unchanged("$name mode=$mode")
                }
            }
            source.writeBytes(inputs.getValue("jpeg-1"))
            main { model.message=null; model.importImage(Uri.fromFile(source)); model.cancelWork() }
            waitIdle()
            unchanged("cancel")
        } finally {
            main { model.viewModelScope.cancel() }
            root.deleteRecursively()
        }
    }
}
