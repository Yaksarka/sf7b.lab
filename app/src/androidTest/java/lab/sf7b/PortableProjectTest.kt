package lab.sf7b

import android.graphics.Bitmap
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import lab.sf7b.core.*
import org.junit.Assert.*
import org.junit.Test

class PortableProjectTest {
    @Test fun fullRenderIsIdenticalWithOnlyTheArchiveInANewLibrary() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val root = File(context.cacheDir,"portable-"+uid()).also { check(it.mkdir()) }
        try {
            val source = File(root,"original")
            val png = File(source,"assets/source.png")
            check(png.parentFile!!.mkdirs())
            val image = Bitmap.createBitmap(128,96,Bitmap.Config.ARGB_8888)
            for (y in 0 until 96) for (x in 0 until 128) {
                image.setPixel(x,y,android.graphics.Color.argb(x*2,x*2,y*2,63))
            }
            png.outputStream().use { check(image.compress(Bitmap.CompressFormat.PNG,100,it)) }
            image.recycle()
            val font = File(source,"assets/text.ttf")
            File("/system/fonts").listFiles()!!.first { it.extension=="ttf" }.copyTo(font)
            val original = Document(width=128,height=96,name="Portable")
                .addLayer(Layer(id="photo",kind="image",asset="assets/source.png"))
                .addEffect("photo",Effect("invert",seed=712))
                .addEffect("photo",Effect("random_pixelate",algorithmVersion=2,seed=955,mix=.4f))
                .addLayer(Layer(kind="drawing",strokes=listOf(Stroke(listOf(Point(.2f,.2f),Point(.8f,.8f))))))
                .addLayer(Layer(kind="text",text=TextData(text="Test",font="assets/text.ttf"),mask=Mask(base=.6f)))
            fun render(d: Document,dir: File) = SurfacePool(File(root,uid()),persistOnClose=false).use { pool ->
                val sources = AndroidSources(dir,pool,ImageRepository(dir,File(root,uid())))
                val surface = Renderer(pool,sources).render(d,d.width,d.height)
                IntArray(d.width*d.height).also { pixels ->
                    for(y in 0 until d.height) surface.readRow(y).copyInto(pixels,y*d.width)
                }
            }
            val expected = render(original,source)
            assertTrue(expected.any { Pixels.a(it) in 1..254 })
            val assets = ProjectFiles.resourcePaths(original).associateWith { File(source,it).readBytes() }
            val archive = File(root,"only.sf7blab")
            archive.outputStream().use { ProjectFiles(source).pack(original,it) }
            check(source.deleteRecursively())
            val target = File(root,"new")
            val library = ProjectLibrary(target)
            assertTrue(library.list().isEmpty())
            val id = archive.inputStream().use { library.importProject(it) }.entry.id
            check(archive.delete())
            val loaded = ProjectLibrary(target).open(id)
            assertEquals(original,loaded.document)
            assets.forEach { (path,bytes) -> assertArrayEquals(bytes,File(loaded.directory,path).readBytes()) }
            assertArrayEquals(expected,render(loaded.document,loaded.directory))
        } finally { root.deleteRecursively() }
    }
}
