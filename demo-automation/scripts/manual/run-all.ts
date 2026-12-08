/**
 * Orquestador de la captura del manual.
 *
 *   1. preflight() — verifica seed + endpoints.
 *   2. runSuperintendentManual() — Carlos + Ana, desktop 1440x900.
 *   3. runTechnicianManual() — Juan, mobile 390x844.
 *   4. Renombra los videos generados a nombres canónicos por rol y fecha.
 *   5. verify() — confirma que todas las imágenes referenciadas existen.
 *
 * Si verify reporta missing, exit(1) con la lista. Es la red de seguridad
 * que mantiene manuales y script en sincronía (rule del TODO § 9.3).
 */
import fs from 'node:fs'
import path from 'node:path'

import { log } from '../../helpers/human'
import { MANUAL_VIDEO_DIR } from '../../helpers/manual'
import { preflight } from './preflight'
import { runSuperintendentManual } from './superintendent'
import { runTechnicianManual } from './technician'
import { failIfMissing, verifyManualScreenshots } from './verify'

function today(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/**
 * Renombra el video más reciente de MANUAL_VIDEO_DIR a un nombre canónico.
 * Playwright genera nombres tipo `<random>.webm`; los renombramos a
 * `demo-<role>-<YYYY-MM-DD>.webm` para que sea fácil ubicarlos después.
 *
 * `before` es el listado de videos que existían antes del run; tomamos el
 * primero que no estaba.
 */
function renameLatestVideo(before: Set<string>, role: 'superintendent' | 'technician'): string | null {
  if (!fs.existsSync(MANUAL_VIDEO_DIR)) return null
  const after = fs.readdirSync(MANUAL_VIDEO_DIR).filter(f => f.endsWith('.webm'))
  const newOnes = after.filter(f => !before.has(f))
  if (newOnes.length === 0) {
    log(`(aviso) no se encontró video nuevo para ${role}`)
    return null
  }
  // El más reciente por mtime.
  const candidates = newOnes
    .map(name => ({ name, mtime: fs.statSync(path.join(MANUAL_VIDEO_DIR, name)).mtimeMs }))
    .sort((a, b) => b.mtime - a.mtime)
  const winner = candidates[0]!.name
  const target = `demo-${role}-${today()}.webm`
  const targetPath = path.join(MANUAL_VIDEO_DIR, target)
  // Si target ya existe (re-run del mismo día), agregar sufijo numérico.
  let finalPath = targetPath
  let suffix = 2
  while (fs.existsSync(finalPath)) {
    finalPath = path.join(MANUAL_VIDEO_DIR, `demo-${role}-${today()}-${suffix}.webm`)
    suffix += 1
  }
  fs.renameSync(path.join(MANUAL_VIDEO_DIR, winner), finalPath)
  log(`✓ Video ${role}: ${path.relative(process.cwd(), finalPath)}`)
  return finalPath
}

function snapshotVideoDir(): Set<string> {
  if (!fs.existsSync(MANUAL_VIDEO_DIR)) return new Set()
  return new Set(fs.readdirSync(MANUAL_VIDEO_DIR).filter(f => f.endsWith('.webm')))
}

async function main(): Promise<void> {
  const started = Date.now()

  await preflight()

  const beforeSuper = snapshotVideoDir()
  await runSuperintendentManual()
  renameLatestVideo(beforeSuper, 'superintendent')

  const beforeTech = snapshotVideoDir()
  await runTechnicianManual()
  renameLatestVideo(beforeTech, 'technician')

  log('')
  log('═══ Verificando capturas vs manuales ═══')
  const result = verifyManualScreenshots()
  failIfMissing(result)

  const dt = ((Date.now() - started) / 1000 / 60).toFixed(1)
  log('')
  log(`✓ Manual capture COMPLETO en ${dt} min`)
  log(`  Capturas referenciadas: ${result.referenced.length}`)
  log(`  Capturas en disco:      ${result.found.length}`)
  if (result.orphans.length > 0) {
    log(`  Orphans (limpiar manualmente): ${result.orphans.length}`)
  }
}

main().catch(err => {
  console.error('\n❌ run-all.ts falló:', err.message ?? err)
  process.exit(1)
})
