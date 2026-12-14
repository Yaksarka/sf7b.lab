package lab.sf7b

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.system.Os
import android.system.OsConstants
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.lifecycle.ViewModelProvider
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import kotlinx.coroutines.runBlocking
import lab.sf7b.core.*
import org.junit.*
import org.junit.Assert.*

class RevisionTest {
    @get:Rule val rule=createAndroidComposeRule<MainActivity>()
    private val model get()=ViewModelProvider(rule.activity)[EditorModel::class.java]
    private val root by lazy { File(rule.activity.cacheDir,"revision-"+uid()).apply { mkdirs() } }
    private val red=0xffff0000.toInt()
    private val blue=0xff0000ff.toInt()
    private val cyan=0xff00ffff.toInt()
    private val yellow=0xffffff00.toInt()

    @Before fun setup() {
        Assume.assumeTrue(InstrumentationRegistry.getInstrumentation().targetContext.packageName=="lab.sf7b.revisioncheck")
        rule.waitUntil(60000) { !model.loading }
    }
    @After fun cleanup() { root.deleteRecursively() }

    private fun fixture(color:Int): Uri {
        val file=File(root,uid()+".png")
        val bitmap=Bitmap.createBitmap(64,48,Bitmap.Config.ARGB_8888)
        bitmap.eraseColor(color)
        file.outputStream().use { check(bitmap.compress(Bitmap.CompressFormat.PNG,100,it)) }
        bitmap.recycle()
        return Uri.fromFile(file)
    }
    private fun action(block:EditorModel.()->Unit) {
        rule.runOnIdle { model.block() }
        rule.waitUntil(60000) { !model.working }
    }
    private fun rendered(doc:Document,color:Int) {
        rule.waitUntil(60000) { model.renderedDocument==doc && !model.rendering && model.bitmap!=null }
        assertEquals(color,model.bitmap!!.getPixel(10,10))
    }
    private fun flush()=runBlocking { model.flushSaves() }
    private fun create():Document {
        val input=fixture(red)
        val previous=model.activeProjectId
        action { importImage(input) }
        assertNotEquals(previous,model.activeProjectId)
        val doc=model.document!!
        rendered(doc,red)
        return doc
    }

    @Test fun lateReplacementCannotOverwriteUndoRedoEvenWithSameDocument() {
        val initial=create()
        val image=initial.layers.single()
        val edited=initial.addEffect(image.id,Effect("invert",seed=452))
        action { commit(edited) }
        rendered(edited,cyan)
        flush()
        val dir=File(model.projectDirectory,"assets")
        val before=dir.list()!!.toSet()
        val replacement=fixture(blue)
        action {
            replaceImage(replacement,image.id)
            assertTrue(working)
            undo()
            redo()
            assertEquals(edited,document)
        }
        flush()
        assertEquals(image.asset,model.document!!.layer(image.id).asset)
        assertEquals(edited,ProjectFiles(model.projectDirectory).load())
        assertEquals(before,dir.list()!!.toSet())
        assertEquals(1,model.undoCount)
        assertEquals(0,model.redoCount)
        rendered(edited,cyan)
    }

    @Test fun replacementReadingBytesCannotWinOverANewerEdit() {
        val doc=create()
        val layer=doc.layers.single()
        val before=File(model.projectDirectory,"assets").list()!!.toSet()
        val pipe=File(root,"delayed.png")
        Os.mkfifo(pipe.path,384)
        val writer=Os.open(pipe.path,OsConstants.O_RDWR,0)
        val next=doc.addEffect(layer.id,Effect("invert",seed=733))
        try {
            rule.runOnIdle { model.replaceImage(Uri.fromFile(pipe),layer.id) }
            val assets=File(model.projectDirectory,"assets")
            rule.waitUntil(15000) { assets.list()!!.toSet()!=before }
            val bytes=File(fixture(blue).path!!).readBytes()
            assertEquals(8,Os.write(writer,bytes,0,8))
            rule.waitUntil(15000) { assets.listFiles()!!.any { it.name !in before && it.length()==8L } }
            rule.runOnIdle { assertTrue(model.working); model.commit(next) }
            assertEquals(bytes.size-8,Os.write(writer,bytes,8,bytes.size-8))
        } finally { Os.close(writer) }
        rule.waitUntil(30000) { !model.working }
        rendered(next,cyan)
        flush()
        assertEquals(next,ProjectFiles(model.projectDirectory).load())
        assertEquals(before,File(model.projectDirectory,"assets").list()!!.toSet())
    }

    private fun slowDraft(doc:Document) {
        val draft=doc.copy(width=1024,height=768)
            .addLayer(Layer(kind="generator",generator=Effect("perlin",seed=System.nanoTime())))
        val cache=rule.activity.cacheDir
        rule.runOnIdle { model.preview(draft) }
        rule.waitUntil(30000) {
            cache.listFiles().orEmpty().any { it.name.startsWith("preview-") && it.listFiles().orEmpty().any { f -> f.extension=="rgba" } }
        }
        assertTrue(model.rendering)
        assertNotEquals(draft,model.renderedDocument)
    }

    private fun saved(doc:Document,color:Int) {
        flush()
        val dir=model.projectDirectory
        assertEquals(doc,ProjectFiles(dir).load(requireResources=true))
        val thumb=BitmapFactory.decodeFile(File(dir,"thumbnail.png").path)
        assertNotNull(thumb)
        try { assertEquals(color,thumb.getPixel(10,10)) } finally { thumb.recycle() }
    }

    @Test fun latestDraftCancelApplyAndEarlyMaskHistory() {
        val doc=create()
        val id=doc.layers.single().id
        val first=doc.addEffect(id,Effect("invert",seed=7))
        val chain=first.addEffect(id,Effect("invert",seed=9))
        val early=first.layer(id).head
        fun masked(value:Float)=chain.copy(nodes=chain.nodes.map {
            if(it.id==early) it.copy(effect=it.effect.copy(mask=Mask(base=value))) else it
        })
        action { commit(chain) }
        rendered(chain,red)
        saved(chain,red)
        val draft=masked(0f)
        val revision=model.documentRevision
        slowDraft(chain)
        action {
            repeat(40) { preview(masked((it+1)/40f)) }
            preview(draft)
        }
        rendered(draft,cyan)
        assertEquals(revision,model.documentRevision)
        assertEquals(chain,model.document)
        saved(chain,red)
        assertEquals(1,model.undoCount)
        slowDraft(chain)
        action { cancelPreview() }
        rendered(chain,red)
        assertEquals(revision,model.documentRevision)
        assertEquals(1,model.undoCount)
        action { preview(draft); commit(draft); cancelPreview() }
        rendered(draft,cyan)
        assertEquals(2,model.undoCount)
        saved(draft,cyan)
        action { undo() }
        rendered(chain,red)
        assertEquals(1,model.redoCount)
        action { redo() }
        rendered(draft,cyan)
        action { undo(); commit(first) }
        rendered(first,cyan)
        assertEquals(0,model.redoCount)
        saved(first,cyan)
    }

    @Test fun comparisonUsesTheLatestPreviewResolutionWithoutEditingHistory() {
        create()
        val oldQuality=model.quality
        try {
            val doc=Document.canvas(640,480,red)
            action { commit(doc) }
            val revision=model.documentRevision
            for (size in listOf(512,256,512)) {
                action { settings(preview=size) }
                rendered(doc,red)
                assertEquals(size,model.bitmap!!.width)
                assertEquals(size,model.original!!.width)
                assertEquals(revision,model.documentRevision)
                assertEquals(1,model.undoCount)
            }
        } finally { action { settings(preview=oldQuality) } }
    }

    @Test fun sourceSwitchDuringPreviewAndProjectRoundTrip() {
        val doc=create()
        val a=model.activeProjectId
        val id=doc.layers.single().id
        val original=File(model.projectDirectory,doc.layer(id).asset)
        val bytes=original.readBytes()
        val effect=doc.addEffect(id,Effect("invert",seed=572))
        action { commit(effect) }
        rendered(effect,cyan)
        val uri=fixture(blue)
        slowDraft(effect)
        action { replaceImage(uri,id) }
        val replaced=model.document!!
        assertNotEquals(effect.layer(id).asset,replaced.layer(id).asset)
        assertEquals(effect.nodes,replaced.nodes)
        rendered(replaced,yellow)
        assertEquals(blue,model.original!!.getPixel(10,10))
        saved(replaced,yellow)
        action { undo() }
        rendered(effect,cyan)
        assertEquals(red,model.original!!.getPixel(10,10))
        action { redo() }
        rendered(replaced,yellow)
        assertArrayEquals(bytes,original.readBytes())
        val revision=model.documentRevision
        val ids=model.projectEntries.map { it.id }.toSet()
        action { duplicateProject(a) }
        val b=model.projectEntries.single { it.id !in ids }.id
        slowDraft(replaced)
        action { openLibraryProject(b) }
        assertEquals(b,model.activeProjectId)
        assertEquals(0,model.undoCount)
        val copy=model.document!!
        rendered(copy,yellow)
        action { replaceImage(fixture(red),id,a,revision) }
        assertEquals(copy,model.document)
        action { replaceImage(fixture(red),id) }
        val changed=model.document!!
        rendered(changed,cyan)
        saved(changed,cyan)
        slowDraft(changed)
        action { openLibraryProject(a) }
        rendered(replaced,yellow)
        assertEquals(0,model.undoCount)
        assertEquals(0,model.redoCount)
        action { replaceImage(fixture(red),id,a,revision) }
        assertEquals(replaced,model.document)
        saved(replaced,yellow)
        assertEquals(blue,model.original!!.getPixel(10,10))
    }
}
