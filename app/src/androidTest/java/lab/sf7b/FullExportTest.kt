package lab.sf7b

import android.app.Application
import android.net.Uri
import android.os.Debug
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

/** Только отдельная сборка fullcheck. PNG проверяет tools/check-full-export.py. */
class FullExportTest {
    private val inst = InstrumentationRegistry.getInstrumentation()
    private val app get() = inst.targetContext.applicationContext as Application
    private lateinit var model: EditorModel
    private val report get() = File(app.filesDir,"full-export.txt")
    private fun main(action: () -> Unit) = inst.runOnMainSync { action() }
    private fun await(condition: () -> Boolean) {
        val until = SystemClock.elapsedRealtime()+180000
        while (!condition()) {
            check(SystemClock.elapsedRealtime()<until) { "Timeout: ${model.message}" }
            Thread.sleep(50)
        }
    }

    private fun mixed(): Document {
        val dir = model.projectDirectory
        val asset = "assets/input.png"
        File(dir,asset).outputStream().use { stream ->
            PngWriter.write(stream,3000,3000,{ y -> IntArray(3000) { x ->
                when {
                    x<500 -> 0
                    x<2500 -> 0x80800000.toInt()
                    else -> 0xff000000.toInt() or ((x and 255) shl 8) or (y and 255)
                }
            } })
        }
        val font = File("/system/fonts/Roboto-Regular.ttf")
        check(android.graphics.Typeface.createFromFile(font)!=null)
        font.copyTo(File(dir,"assets/font.ttf"))
        var doc = Document(width=3000,height=3000,name="Full 15")
            .addLayer(Layer(id="input",kind="image",asset=asset))
            .addLayer(Layer(id="gradient",kind="generator",transform=Transform(scale=.64f),
                generator=Effect("linear_gradient"),opacity=.45f,mask=Mask(base=.7f)))
        val head = doc.layer("gradient").head
        doc = doc.addEffect("gradient",Effect("invert",seed=731))
        doc = doc.branch("gradient",head,doc.layer("gradient").head,"Screen")
        repeat(2) { i ->
            doc = doc.addLayer(Layer(kind="image",asset=asset,opacity=.24f,blend="Multiply",
                transform=Transform(x=if(i==0) -.12f else .12f,scale=.35f,flipX=i==0)))
            doc = doc.addLayer(Layer(kind="drawing",strokes=listOf(Stroke(listOf(
                Point(.2f,.18f+i*.52f),Point(.8f,.3f+i*.52f)),size=.035f,color=0xb0ef7120.toInt()))))
        }
        repeat(8) { i ->
            doc = doc.addLayer(Layer(kind="solid",color=0x9030a0ff.toInt(),opacity=.6f,
                transform=Transform(x=(i%4-1.5f)*.17f,y=if(i<4) -.24f else .24f,scale=.13f,angle=7f*i),
                blend=BLENDS[i]))
        }
        return doc.addLayer(Layer(kind="text",text=TextData(text="Слои 15",font="assets/font.ttf",size=.09f)))
            .also { assertEquals(15,it.layers.size) }
    }

    private fun large() = Document(width=8193,height=5859,name="Large waves")
        .addLayer(Layer(id="grid",kind="generator",generator=Effect("checker",
            mapOf("size" to 97f/8193),palette=listOf(0,0x80ffffff.toInt()))))
        .addEffect("grid",Effect("waves",mapOf("size" to 413f/8193,"amount" to .31f,"angle" to 0f)))

    private fun scratch() = app.cacheDir.listFiles().orEmpty().filter {
        it.name.startsWith("render-") || it.name.startsWith("output-")
    }.toSet()

    private fun export(doc: Document, name: String, cancelAt: Float? = null) {
        val target = File(app.filesDir,"$name.png")
        if (cancelAt!=null) target.writeText("untouched")
        else if(target.exists()) check(target.delete())
        val prior = scratch()
        val start = SystemClock.elapsedRealtime()
        val runtime = Runtime.getRuntime()
        var peakHeap = 0L
        var peakPss = 0
        var peakScratch = 0L
        var cancelled = 0L
        var next = 0L
        main { model.export(Uri.fromFile(target),doc.width,doc.height,0) }
        while (model.working) {
            val now = SystemClock.elapsedRealtime()
            check(now-start<900000) { "Timeout $name" }
            if(cancelAt!=null && model.progress>=cancelAt && cancelled==0L) {
                cancelled=now
                main { model.cancelWork() }
            }
            if(now>=next) {
                peakHeap=maxOf(peakHeap,runtime.totalMemory()-runtime.freeMemory())
                peakPss=maxOf(peakPss,Debug.getPss().toInt())
                peakScratch=maxOf(peakScratch,(scratch()-prior).sumOf { dir -> dir.walkTopDown().filter { it.isFile }.sumOf { it.length() } })
                next=now+250
            }
            Thread.sleep(25)
        }
        val end=SystemClock.elapsedRealtime()
        report.appendText("$name ms=${end-start} cancelMs=${if(cancelled==0L) 0 else end-cancelled} heap=$peakHeap limit=${runtime.maxMemory()} pssKiB=$peakPss scratch=$peakScratch bytes=${target.length()} backend=${model.lastExportBackend} result=${model.message}\n")
        assertTrue((scratch()-prior).isEmpty())
        assertEquals(doc,ProjectFiles(model.projectDirectory).load(requireResources=true))
        if(cancelAt!=null) {
            assertTrue(cancelled>0)
            assertEquals("untouched",target.readText())
            assertEquals(model.tr("Отменено","Cancelled"),model.message)
        } else {
            assertTrue(model.message,target.length()>100)
            assertEquals("CPU",model.lastExportBackend)
        }
    }

    @Test fun fullResolution() {
        assumeTrue(app.packageName=="lab.sf7b.fullcheck")
        val store = ViewModelStore()
        try {
            main { model=ViewModelProvider(store,ViewModelProvider.AndroidViewModelFactory.getInstance(app))[EditorModel::class.java] }
            await { !model.loading }
            report.writeText("A51\n")
            val onlyLarge=InstrumentationRegistry.getArguments().getString("onlyLarge")=="true"
            for(name in if(onlyLarge) listOf("large") else listOf("mixed","large")) {
                main { model.newCanvas(32,32,0) }
                await { !model.working }
                assertEquals(32,model.document!!.width)
                val doc=if(name=="mixed") mixed() else large()
                main { model.commit(doc) }
                runBlocking { model.flushSaves() }
                await { model.renderedDocument==doc && !model.rendering }
                report.appendText("$name ready ${doc.width}x${doc.height} preview=${model.bitmap!!.width}x${model.bitmap!!.height}\n")
                if(name=="mixed") export(doc,"cancel-render",.05f)
                else export(doc,"cancel-png",.81f)
                export(doc,name)
            }
        } finally { main { store.clear() } }
    }
}
