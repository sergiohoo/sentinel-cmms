/**
 * Verifica que TODOS los placeholders de imagen referenciados desde los
 * manuales tengan archivo correspondiente en docs/manual-imagenes/.
 *
 * Si falta alguno → throws Error con la lista completa.
 *
 * Patrón del TODO § 9.3:
 *   manual-imagenes/[ST][U]?-\d+-.*\.png
 *
 * Es la red de seguridad que garantiza que manuales y script Playwright
 * estén sincronizados. Se corre al final del runner y también puede
 * llamarse aislado durante la iteración.
 */
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const REPO_ROOT = path.resolve(process.cwd(), '..')
const MANUAL_FILES = [
  path.join(REPO_ROOT, 'docs', 'MANUAL-USUARIO-SUPERINTENDENTE.md'),
  path.join(REPO_ROOT, 'docs', 'MANUAL-USUARIO-TECNICO.md'),
]
const IMAGES_DIR = path.join(REPO_ROOT, 'docs', 'manual-imagenes')

// Capturamos el nombre de archivo (con extensión) sin la ruta.
// SU- también pega contra `[ST][U]?` (S+U).
const RE = /manual-imagenes\/((?:S|T|SU)-\d{2,3}-[a-z0-9-]+\.png)/gi

interface VerifyResult {
  referenced: string[]
  found: string[]
  missing: string[]
  orphans: string[]
}

export function collectReferenced(): string[] {
  const set = new Set<string>()
  for (const file of MANUAL_FILES) {
    if (!fs.existsSync(file)) {
      throw new Error(`Manual no encontrado: ${file}`)
    }
    const content = fs.readFileSync(file, 'utf-8')
    let m: RegExpExecArray | null
    while ((m = RE.exec(content))) {
      set.add(m[1]!)
    }
  }
  return [...set].sort()
}

export function listOnDisk(): string[] {
  if (!fs.existsSync(IMAGES_DIR)) return []
  return fs
    .readdirSync(IMAGES_DIR)
    .filter(f => f.endsWith('.png'))
    .sort()
}

export function verifyManualScreenshots(opts: { silent?: boolean } = {}): VerifyResult {
  const referenced = collectReferenced()
  const onDisk = listOnDisk()
  const onDiskSet = new Set(onDisk)
  const referencedSet = new Set(referenced)

  const found = referenced.filter(name => onDiskSet.has(name))
  const missing = referenced.filter(name => !onDiskSet.has(name))
  const orphans = onDisk.filter(name => !referencedSet.has(name))

  if (!opts.silent) {
    console.log('═══ Verify manual screenshots ═══')
    console.log(`  Referenced in manuals: ${referenced.length}`)
    console.log(`  Found on disk:         ${found.length}`)
    console.log(`  MISSING:               ${missing.length}`)
    console.log(`  Orphans (in disk, not referenced): ${orphans.length}`)
    if (orphans.length > 0) {
      console.log('  Orphan files (no rompe el verify, sólo aviso):')
      for (const name of orphans) console.log(`    - ${name}`)
    }
  }

  return { referenced, found, missing, orphans }
}

export function failIfMissing(result: VerifyResult): void {
  if (result.missing.length === 0) return
  const lines = result.missing.map(name => `  - ${name}`).join('\n')
  throw new Error(`Missing screenshots (${result.missing.length}):\n${lines}`)
}

// Permite correr aislado: `tsx scripts/manual/verify.ts`
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const result = verifyManualScreenshots()
    failIfMissing(result)
    console.log('✓ Verify OK — todas las capturas referenciadas existen')
  } catch (err) {
    console.error('\n✗ Verify FAILED:\n' + (err as Error).message)
    process.exit(1)
  }
}
