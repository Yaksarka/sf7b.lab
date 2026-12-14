package lab.sf7b.core

import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.nio.file.Files

class GraphColorTest {
    private val red = -0x10000
    private val green = -0xff0100
    private val blue = -0xffff01
    private val black = 0xff000000.toInt()
    private val grid = intArrayOf(red, green, blue, -1)

    private fun checkPixels(doc: Document, expected: IntArray, warm: Document? = null) {
        val dir = Files.createTempDirectory("graph-colors").toFile()
        try {
            val files = ProjectFiles(File(dir, "project"))
            if (doc.layers.any { it.kind=="image" }) {
                val png = File(files.directory,"assets/grid.png")
                png.parentFile.mkdirs()
                val image = java.awt.image.BufferedImage(2,2,java.awt.image.BufferedImage.TYPE_INT_ARGB)
                image.setRGB(0,0,2,2,grid,0,2)
                javax.imageio.ImageIO.write(image,"png",png)
            }
            fun render(d: Document, cache: NodeRasterCache?): IntArray {
                return SurfacePool(File(dir, uid()), persistOnClose=false).use { pool ->
                    val provider = object : SourceProvider {
                        override fun image(asset: String) = pool.create(2,2).also {
                            val image = javax.imageio.ImageIO.read(File(files.directory,asset))
                            for (y in 0..1) it.writeRow(y,image.getRGB(0,y,2,1,null,0,2))
                            it.seal()
                        }
                        override fun text(layer: Layer, width: Int, height: Int) = error("unused")
                    }
                    val out = Renderer(pool,provider,cache=cache).render(d,d.width,d.height)
                    IntArray(d.width*d.height).also { pixels ->
                        for (y in 0 until d.height) out.readRow(y).copyInto(pixels,y*d.width)
                    }
                }
            }
            assertArrayEquals("original",expected,render(doc,null))
            files.save(doc)
            val restored = ProjectFiles(files.directory).load()!!
            assertEquals(doc,restored)
            assertArrayEquals("restored",expected,render(restored,null))
            val cache = NodeRasterCache(File(dir,"cache"),"graph")
            if (warm != null) render(warm,cache)
            assertArrayEquals("preview",expected,render(restored,cache))
        } finally { dir.deleteRecursively() }
    }

    @Test fun bandingMixAndHiddenReferenceSurviveCacheAndSave() {
        val base = Document.canvas(3,3,red).addLayer(Layer(id="map",color=blue,visible=false))
        val owner = base.layers.first().id
        val source = base.layer("map").head
        val own = base.addEffect(owner,Catalog.newEffect("low_freq_banding"))
        for ((mix, expected) in listOf(0f to red, .5f to 0xff800080.toInt(), 1f to blue)) {
            val dual = own.copy(nodes=own.nodes.map {
                if (it.kind=="effect") it.copy(inputs=it.inputs+source,effect=it.effect.copy(mix=mix)) else it
            })
            checkPixels(dual, IntArray(9) { expected }, own)
            checkPixels(own, IntArray(9) { red }, dual)
            checkPixels(dual.addEffect(owner,Effect("invert")), IntArray(9) { expected xor 0xffffff })
        }
    }

    @Test fun bandingReadsSmallMapEdgesWithoutTransparentPadding() {
        val map = Layer(id="map",kind="image",asset="assets/grid.png",visible=false)
        val base = Document.canvas(6,6,black).addLayer(map)
        fun connected(d: Document): Document {
            val doc = d.addEffect(d.layers.first().id,
                Catalog.newEffect("low_freq_banding").copy(params=mapOf("count" to 1f)))
            return doc.copy(nodes=doc.nodes.map {
                if (it.kind=="effect" && it.effect.supportsReference)
                    it.copy(inputs=it.inputs + d.layer("map").head) else it
            })
        }
        val raw = connected(base)
        // The 2x2 map has first and last centres at 1.5 and 4.5 on a 6x6 canvas.
        val expected = IntArray(36) { i ->
            val x = i%6
            val y = i/6
            val left = x <= 1
            Pixels.mix(if (left) red else green, if (left) blue else -1, (y-1)/3f)
        }
        checkPixels(raw,expected)
        val processed = connected(base.addEffect("map",Effect("invert")))
        // A processed source must still be evaluated through the graph.
        checkPixels(processed, IntArray(36) { i ->
            val y = i/6
            val x = if (i%6 == 0) 0 else 5
            val c = Pixels.mix(if (x==0) red else green, if (x==0) blue else -1, (y-1)/3f)
            val opacity = if (y==0 || y==5) 113 else 170
            Pixels.premul((opacity shl 24) or (c.inv() and 0xffffff))
        }, raw)
    }

    @Test fun switchingSecondSourceToMaskDoesNotReuseItsPixels() {
        val base = Document.canvas(1,1,red).addLayer(Layer(id="map",color=blue,visible=false))
        val d = base.addEffect(base.layers.first().id,Effect("low_freq_banding",algorithmVersion=2))
        val map = d.layer("map").head
        val reference = d.copy(nodes=d.nodes.map { if(it.kind=="effect") it.copy(inputs=it.inputs+map) else it })
        val masked = d.copy(nodes=d.nodes.map { if(it.kind=="effect") it.copy(maskInput=map) else it })
        checkPixels(reference,intArrayOf(blue))
        checkPixels(masked,intArrayOf(red),reference)
        checkPixels(reference,intArrayOf(blue),masked)
    }

    private fun picture(transform: Transform = Transform(), mask: Mask? = null) =
        Document(width=2,height=2).addLayer(Layer(id="grid",kind="image",
            asset="assets/grid.png",transform=transform,mask=mask))

    @Test fun transformsUsePixelCentersAndTransparentExterior() {
        checkPixels(picture(),grid)
        checkPixels(picture(Transform(x=.5f)),intArrayOf(0,red,0,blue))
        checkPixels(picture(Transform(y=-.5f)),intArrayOf(blue,-1,0,0))
        checkPixels(picture(Transform(angle=90f)),intArrayOf(blue,red,-1,green))
        checkPixels(picture(Transform(flipX=true)),intArrayOf(green,red,-1,blue))
        checkPixels(picture(Transform(flipY=true)),intArrayOf(blue,-1,red,green))
        checkPixels(picture(Transform(scale=2f)),intArrayOf(
            0xff9f4040.toInt(),0xff60bf40.toInt(),0xff6040bf.toInt(),0xff9fbfbf.toInt()))
    }

    @Test fun treeApplyRetainsBandingReferenceAndAllowsExplicitDisconnect() {
        val base = Document.canvas(1,1,red).addLayer(Layer(id="map",color=blue,visible=false))
        val doc = base.addEffect(base.layers.first().id,Effect("low_freq_banding",algorithmVersion=2))
        val effect = doc.nodes.single { it.kind=="effect" }
        val connected = effect.withInputs(effect.inputs.first(),doc.layer("map").head,"")
        assertTrue(connected.supportsSecondInput)
        assertFalse(connected.copy(effect=Effect("low_freq_banding")).supportsSecondInput)
        fun applied(b: String) = doc.copy(nodes=doc.nodes.map {
            if(it.id==connected.id) connected.withInputs(connected.inputs.first(),b,connected.maskInput) else it
        })
        checkPixels(applied(connected.inputs[1]),intArrayOf(blue))
        checkPixels(applied(""),intArrayOf(red))
    }

    @Test fun displacementReadsRedAndGreenFromHiddenSecondSource() {
        fun shifted(color: Int): Document {
            val d = picture().addLayer(Layer(id="map",color=color,visible=false))
                .addEffect("grid",Effect("displacement",mapOf("amount" to 1f)))
            return d.copy(nodes=d.nodes.map {
                if (it.kind=="effect") it.copy(inputs=it.inputs+d.layer("map").head) else it
            })
        }
        checkPixels(shifted(red),IntArray(4){green})
        checkPixels(shifted(green),IntArray(4){blue})
        assertThrows(IllegalArgumentException::class.java) { shifted(red).removeLayer("map") }
    }

    @Test fun allBlendModesAndPartialAlpha() {
        val expected = mapOf("Normal" to 0xc04080, "Multiply" to 0x302060, "Screen" to 0xd0a0e0,
            "Overlay" to 0x6041c0, "Soft Light" to 0x6060c0, "Darken" to 0x404080,
            "Lighten" to 0xc080c0, "Difference" to 0x804040, "Exclusion" to 0xa0807f, "Add" to 0xffc0ff)
        assertEquals(BLENDS.toSet(),expected.keys)
        for ((mode,color) in expected) {
            val d = Document.canvas(1,1,black or 0x4080c0)
                .addLayer(Layer(color=black or 0xc04080,blend=mode))
            checkPixels(d,intArrayOf(black or color))
        }
        val d = Document.canvas(1,1,0x80ff0000.toInt()).addLayer(Layer(color=blue,opacity=.5f))
        checkPixels(d,intArrayOf(0xc0400080.toInt()))
    }

    @Test fun layerEffectAndPaintMasks() {
        checkPixels(picture(mask=Mask(selection="color",color=red,inverted=true)),intArrayOf(0,green,blue,-1))
        val dab = Stroke(listOf(Point(.25f,.25f)),size=.5f,softness=0f)
        checkPixels(picture(mask=Mask(base=0f,strokes=listOf(dab,dab.copy(erase=true,opacity=.5f)))),
            intArrayOf(0x80800000.toInt(),0,0,0))
        val selected = Mask(selection="luma",low=.7f,high=.8f)
        checkPixels(picture().addEffect("grid",Effect("invert",mask=selected)),
            intArrayOf(red,0xffff00ff.toInt(),blue,-1))
    }

    @Test fun sharedSourceBranchesAndMaskSurviveDuplication() {
        val d = picture().addEffect("grid",Effect("invert"))
        val original = "source-grid"
        val mask = Node(kind="mask",layer="grid",inputs=listOf(original),
            maskData=Mask(selection="color",color=blue))
        val masked = d.copy(nodes=d.nodes.map {
            if(it.kind=="effect") it.copy(maskInput=mask.id) else it
        }+mask)
        val branch = masked.branch("grid",original,masked.layer("grid").head,"Difference")
        val expected = intArrayOf(black,black,-1,black)
        checkPixels(branch,expected)
        val copy = branch.duplicateLayer("grid").removeLayer("grid")
        checkPixels(copy,expected)
        checkPixels(branch.removeNode(mask.id),IntArray(4){-1})
    }
}
