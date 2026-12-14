package lab.sf7b.core

import java.io.File
import java.nio.file.Files
import org.junit.Assert.*
import org.junit.Test

class ProjectRecoveryTest {
    @Test fun duplicateDoesNotBecomeActiveEvenInBackupIndex() {
        val root = Files.createTempDirectory("duplicate-active").toFile()
        try {
            val lib = ProjectLibrary(root)
            val id = lib.create(Document.canvas(8,8)).id
            val copy = lib.duplicate(id)
            assertEquals(id,lib.activeId())
            File(root,"projects/library.json").writeText("{")
            val restored = ProjectLibrary(root)
            assertEquals(id,restored.activeId())
            assertEquals(setOf(id,copy.id),restored.list().map { it.id }.toSet())
            assertTrue(restored.recoveryNotices.any { it.kind==RecoveryKind.LIBRARY_INDEX })
        } finally { root.deleteRecursively() }
    }

    @Test fun missingNewAssetFallsBackAndNeverReplacesWorkingBackup() {
        val root = Files.createTempDirectory("missing-asset").toFile()
        try {
            val lib = ProjectLibrary(root)
            val initial = Document.canvas(32,16,0x80336699.toInt()).copy(name="Initial")
            val id = lib.create(initial).id
            val dir = lib.open(id).directory
            val asset = File(dir,"assets/new.png")
            asset.writeBytes(byteArrayOf(1,2,3))
            lib.save(id,initial.addLayer(Layer(kind="image",asset="assets/new.png")))
            val backup = File(dir,"last-good.json").readBytes()
            assertTrue(asset.delete())
            val restarted = ProjectLibrary(root)
            assertEquals(initial,restarted.open(id).document)
            assertTrue(restarted.recoveryNotices.any { it.kind==RecoveryKind.DOCUMENT_BACKUP && it.projectId==id })
            restarted.save(id,initial.copy(name="Repaired"))
            assertArrayEquals(backup,File(dir,"last-good.json").readBytes())
            File(dir,"document.json").writeText("{")
            assertEquals(initial,ProjectLibrary(root).open(id).document)
        } finally { root.deleteRecursively() }
    }
}
