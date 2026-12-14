package lab.sf7b.core

import java.nio.file.Files
import org.junit.Assert.*
import org.junit.Test

class BandingTest {
    private val current = Catalog.newEffect("low_freq_banding")
    private fun rays(count: Int, angle: Float = 0f, half: Boolean = false) = current.copy(
        params=mapOf("count" to count.toFloat(), "angle" to angle, "reference" to if (half) 1f else 0f))

    private fun pixels(e: Effect, w: Int = 5, h: Int = 5, tile: Int = 8,
                       rw: Int = w, rh: Int = h, target: Int = 0xff808080.toInt(),
                       reference: (Int, Int) -> Int): IntArray {
        validateEffect(e)
        val dir = Files.createTempDirectory("banding").toFile()
        try {
            return SurfacePool(dir,tile,residentPlanes=false).use { pool ->
                fun plane(width: Int, height: Int, color: (Int, Int) -> Int): Surface {
                    val s = pool.create(width,height)
                    for (y in 0 until height) s.writeRow(y,IntArray(width) { x -> Pixels.premul(color(x,y)) })
                    s.seal()
                    return s
                }
                val input = plane(w,h) { _,_ -> target }
                val out = ReferenceEffects.render(pool,input,e,w,h,w,h,reference=plane(rw,rh,reference))!!
                IntArray(w*h).also { a -> for (y in 0 until h) out.readRow(y).copyInto(a,y*w) }
            }
        } finally { dir.deleteRecursively() }
    }

    private fun color(x: Int, y: Int) = 0xff000000.toInt() or (x shl 16) or (y shl 8)

    @Test fun defaultsAndVersionLimits() {
        val old = Effect(current.id, algorithmVersion=2)
        assertEquals(12f,old.p("count"),0f)
        assertEquals(.25f,old.p("cell_size"),0f)
        assertEquals(4f,current.p("count"),0f)
        assertEquals(1f,current.p("cell_size"),0f)
        assertFalse(Catalog.definition(current).random)
        for (n in listOf(1,2,4,17,64,65,100)) validateEffect(rays(n))
        for (n in listOf(0,101)) assertThrows(IllegalArgumentException::class.java) { validateEffect(rays(n)) }
        assertThrows(IllegalArgumentException::class.java) { validateEffect(old.copy(params=rays(1).params)) }
    }

    @Test fun axesAndBoundaryHitsIncludeZeroDistance() {
        val east = pixels(rays(1),reference=::color)
        assertEquals(color(4,2),east[12])
        assertEquals(color(0,2),east[10])
        assertEquals(color(4,2),east[14])
        assertEquals(color(2,4),pixels(rays(1,90f),reference=::color)[12])
        assertEquals(color(2,0),pixels(rays(1,-90f),reference=::color)[12])
        assertEquals(color(0,2),pixels(rays(1,180f),reference=::color)[12])
        assertEquals(color(4,4),pixels(rays(1,45f),reference=::color)[12])
        val halfCell = rays(1).copy(params=rays(1).params + ("cell_size" to .5f))
        assertEquals(color(3,2),pixels(halfCell,reference=::color)[12])
        assertEquals(color(2,2),pixels(halfCell.copy(params=halfCell.params + ("offset_x" to .2f)),reference=::color)[12])
    }

    @Test fun distinctSweepsAndFirstTieWins() {
        val black = 0xff000000.toInt()
        fun corners(x: Int,y: Int) = when {
            x == 0 -> black
            y == 4 -> black + 1
            else -> -1
        }
        assertEquals(black,pixels(rays(2),target=black,reference=::corners)[12])
        assertEquals(black+1,pixels(rays(2,half=true),target=black,reference=::corners)[12])
        val red = 0xffff0000.toInt()
        val blue = 0xff0000ff.toInt()
        fun sides(x: Int, y: Int) = if (x > y) red else blue
        assertEquals(red,pixels(rays(2),reference=::sides)[12])
        assertEquals(blue,pixels(rays(2,180f),reference=::sides)[12])
    }

    @Test fun premultipliedDistanceAndIndependentReferenceExtents() {
        val muted = 0x80400000.toInt()
        val full = 0xffff0000.toInt()
        assertEquals(Pixels.premul(muted),pixels(rays(2),target=0x80ff0000.toInt()) { x,_ ->
            if (x==4) muted else full
        }[12])
        assertEquals(color(8,1),pixels(rays(1),rw=9,rh=3,reference=::color)[12])
        assertEquals(color(0,0),pixels(current,w=1,h=1,reference=::color).single())
        assertTrue(pixels(current,rw=1,rh=1) { _,_ -> 0x00ffffff }.all { it==0 })
    }

    @Test fun firstAndLastPreviewColumnsRemainOnTheBoundary() {
        val dir = Files.createTempDirectory("band-preview").toFile()
        try {
            SurfacePool(dir).use { pool ->
                for (w in listOf(17, 31, 64, 101)) {
                    val src = pool.create(w,9)
                    for (y in 0 until 9) src.writeRow(y,IntArray(w) { x -> color(x,y) })
                    src.seal()
                    val out = ReferenceEffects.render(pool,src,rays(1),w,9,101,23)!!
                    assertEquals(color(0,4),out.get(0,4))
                    assertEquals(color(w-1,4),out.get(1,4))
                    assertEquals(color(w-1,4),out.get(w-1,4))
                }
            }
        } finally { dir.deleteRecursively() }
    }

    @Test fun denseSweepHasNoRandomOrTileDependency() {
        for (half in listOf(false,true)) {
            val e = rays(100,17f,half).let { it.copy(params=it.params + mapOf(
                "rotation" to 45f, "cell_size" to .17f, "offset_y" to -.13f)) }
            val a = pixels(e,33,33,reference=::color)
            assertArrayEquals(a,pixels(e.copy(seed=Long.MAX_VALUE),33,33,17,reference=::color))
            assertTrue(a.distinct().size > 1)
        }
    }
}
