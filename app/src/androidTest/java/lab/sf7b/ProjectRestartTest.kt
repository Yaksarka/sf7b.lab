package lab.sf7b

import android.graphics.Bitmap
import android.net.Uri
import android.os.Process
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.lifecycle.ViewModelProvider
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import kotlinx.coroutines.runBlocking
import lab.sf7b.core.*
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.BeforeClass
import org.junit.Rule
import org.junit.Test

/** Запускать двумя этапами только в отдельном пакете, см. PROJECT_FORMAT.md. */
class ProjectRestartTest {
    companion object {
        private val context get() = InstrumentationRegistry.getInstrumentation().targetContext
        private val phase get() = InstrumentationRegistry.getArguments().getString("phase")
        private val control get() = File(context.filesDir,"restart-check")
        @JvmStatic @BeforeClass fun prepare() {
            assumeTrue(context.packageName=="lab.sf7b.projectcheck" && phase in listOf("save","restore"))
            if (phase=="restore") return
            val library = ProjectLibrary(context.filesDir)
            if (!control.exists()) {
                check(library.list().isEmpty())
                check(control.mkdir())
            }
            val run = uid()
            File(control,"run").writeText(run)
            repeat(18) { i ->
                val entry = library.create(Document.canvas(48,32,0xff001100.toInt()+i),name="$run-$i")
                File(control,"slot$i").writeText(entry.id)
            }
        }
    }

    @get:Rule val rule = createAndroidComposeRule<MainActivity>()
    private val model get() = ViewModelProvider(rule.activity)[EditorModel::class.java]
    private fun slot(i: Int) = File(control,"slot$i").readText()
    private fun awaitIdle() {
        rule.waitUntil(60000) { !model.loading && !model.working }
        rule.waitForIdle()
    }
    private fun action(block: EditorModel.() -> Unit) {
        rule.runOnIdle { model.block() }
        awaitIdle()
    }
    private fun flush() = runBlocking { model.flushSaves() }
    private fun open(id: String) {
        action { openLibraryProject(id) }
        assertEquals(id,model.activeProjectId)
        assertEquals(0,model.undoCount)
        assertEquals(0,model.redoCount)
    }
    private fun assertState() {
        assertEquals(slot(0),model.activeProjectId)
        assertEquals(File(control,"expected").readText(),Codec.encode(model.document!!))
        val ids = model.projectEntries.map { it.id }.toSet()
        assertTrue((0..17).all { slot(it) in ids })
        assertTrue(slot(18) in ids)
        val projects = File(context.filesDir,"projects")
        fun saved(i: Int) = ProjectFiles(File(projects,slot(i))).load(requireResources=true)!!
        assertEquals(model.document,saved(0))
        assertEquals("B edited",saved(1).name)
        assertEquals("Copy edited",saved(18).name)
        assertEquals(0x80ff0000.toInt(),saved(18).layers.first().color)
        for (i in 2..17) assertEquals(0xff001100.toInt()+i,saved(i).layers.single().color)
        for (i in listOf(0,18)) {
            val asset = File(projects,slot(i)+"/"+saved(i).layers.last().asset)
            assertArrayEquals(File(control,"image-digest").readBytes(),digest(asset))
        }
        rule.waitUntil(60000) { model.renderedDocument==model.document && model.bitmap!=null }
    }
    private fun digest(file: File) = java.security.MessageDigest.getInstance("SHA-256").digest(file.readBytes())

    @Test fun projectsAcrossProcessDeath() {
        awaitIdle()
        if (phase=="restore") {
            assertNotEquals(File(control,"ready").readText(),Process.myPid().toString())
            assertState()
            return
        }
        val grid = rule.onNode(hasScrollToIndexAction())
        grid.performScrollToIndex(15)
        rule.onNodeWithText(model.tr("Все проекты","All projects")).performClick()
        val index = model.projectEntries.indexOfFirst { it.id==slot(0) }
        assertTrue(index>=15)
        grid.performScrollToIndex(index)
        rule.onNodeWithTag("project:"+slot(0)).performClick()
        awaitIdle()
        assertEquals(slot(0),model.activeProjectId)
        val input = File(control,"pixels.png")
        val bitmap = Bitmap.createBitmap(48,32,Bitmap.Config.ARGB_8888)
        bitmap.eraseColor(0x8000ff00.toInt())
        input.outputStream().use { check(bitmap.compress(Bitmap.CompressFormat.PNG,100,it)) }
        bitmap.recycle()
        File(control,"image-digest").writeBytes(digest(input))
        action { importImage(Uri.fromFile(input),asLayer=true) }
        assertEquals(2,model.document!!.layers.size)
        assertTrue(input.delete())
        action {
            val d = document!!
            commit(d.copy(name="A edited").addEffect(d.layers.last().id,
                Effect("invert",seed=739,mask=Mask(base=.5f))))
        }
        val expected = model.document!!
        open(slot(1))
        action { commit(document!!.copy(name="B edited")) }
        open(slot(0))
        assertEquals(expected,model.document)
        val prior = model.projectEntries.map { it.id }.toSet()
        action { duplicateProject(slot(0)) }
        assertEquals(slot(0),model.activeProjectId)
        val copy = model.projectEntries.single { it.id !in prior }.id
        File(control,"slot18").writeText(copy)
        open(copy)
        assertEquals(expected,model.document!!.copy(name=expected.name))
        action {
            val d = document!!
            commit(d.withLayer(d.layers.first().copy(color=0x80ff0000.toInt())).copy(name="Copy edited"))
        }
        open(slot(0))
        assertEquals(expected,model.document)
        action { commit(expected.copy(name="A confirmed")) }
        flush()
        File(control,"expected").writeText(Codec.encode(expected.copy(name="A confirmed")))
        assertState()
        File(control,"ready").writeText(Process.myPid().toString())
        Thread.sleep(90000)
        fail("Expected external process termination")
    }
}
