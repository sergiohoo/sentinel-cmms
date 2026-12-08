# PROMPT-DEFERRED-Specialized-Predictive-Reports — Sentinel CMMS

> **Para Claude Code.** Bloque DIFERIDO. NO ejecutar como parte
> del plan principal.
>
> **Disparador comercial:** Cliente con vibration analyst,
> thermography analyst, o lab de aceite dedicado que requiere
> reportes especializados más profundos que los gauges de tendencia.
>
> **Esfuerzo estimado:** 30-60 horas (depende de cuál o cuáles).
>
> **Pre-requisito:** Plan principal completo. MeasurementSeries
> unificado funcionando (Phase 2).

---

## Contexto

El plan principal entrega gráficos de tendencia genéricos para
todas las measurement series. Esto cubre 80% de las necesidades
predictivas. El 20% restante son reportes especializados que
requieren analytics específicos por técnica predictiva.

Tres categorías típicas:

1. **Análisis de vibración** — espectrograma FFT, análisis por
   bandas (LF/MF/HF), trending de RMS, cresta, kurtosis.
2. **Termografía** — imagen termográfica con zonas calientes,
   delta-T, comparación con baseline.
3. **Análisis de aceite** — espectrometría (PPM por elemento),
   ferrografía (partículas magnéticas), TAN/TBN, viscosidad.

Cada categoría es un sub-bloque independiente. Se ejecutan
solo si hay cliente que los pide y paga.

**Antes de hacer cualquier cosa:**
1. Confirmar con cliente cuál de las 3 categorías necesita.
2. Solicitar muestras de los reportes que usa hoy en su sistema
   actual (Word, PDF, Excel) para entender el formato esperado.
3. Solicitar especificaciones técnicas (estándares ISO o ASTM
   que aplican).

Crear rama: `refactor/deferred-specialized-reports-<categoria>`.

## Bloques

### Bloque PRED.1 — Análisis de vibración avanzado
**Esfuerzo: 20-30h** (si se ejecuta este sub-bloque)

#### Tareas

1. **Modelo `VibrationSpectrum`:**
   ```python
   class VibrationSpectrum(models.Model):
       measurement_series = OneToOneField(MeasurementSeries,
                                          on_delete=CASCADE)
       fft_data = JSONField()
       # {frequencies: [...], magnitudes: [...], rpm_at_capture: ...}
       sampling_rate_hz = IntegerField()
       window_type = CharField(choices=...)
       captured_at = DateTimeField()
       analyzer_user = ForeignKey(User, ...)
   ```

2. **Cálculos automáticos en backend** (`scipy.fft`):
   - RMS overall.
   - Peak frequencies (top 5).
   - Bandas: LF (0-10 Hz), MF (10-1000 Hz), HF (1000+ Hz).
   - Indicators: 1xRPM (desbalance), 2xRPM (misalignment),
     bearing frequencies (BPFI, BPFO, BSF, FTF).

3. **UI `VibrationSpectrumPage.vue`:**
   - Gráfico de espectro con marcadores de frecuencias clave.
   - Tabla de top 5 peaks con frecuencia + magnitud.
   - Comparación con espectro previo.
   - Trending de RMS overall.

4. **Reportes PDF** descargables con análisis y conclusiones.

#### Tests

- Cargar FFT data → cálculos correctos.
- Detección de bearing frequencies con datos sintéticos.

### Bloque PRED.2 — Termografía
**Esfuerzo: 15-25h** (si se ejecuta)

#### Tareas

1. **Modelo `ThermographyImage`:**
   ```python
   class ThermographyImage(models.Model):
       measurement_series = ForeignKey(MeasurementSeries, ...)
       image_file = ImageField()
       camera_model = CharField()
       ambient_temp = DecimalField()
       distance_m = DecimalField()
       emissivity = DecimalField()
       captured_at = DateTimeField()
       analyzer_user = ForeignKey(User, ...)
       baseline_image = ForeignKey('self', null=True, ...)
   ```

2. **Soporte de archivos FLIR** (formato R-JPEG con metadata
   térmica). Librería `flirpy` o similar.

3. **UI `ThermographyPage.vue`:**
   - Visualización térmica con paleta configurable
     (iron, rainbow, gray).
   - Zonas marcables con polygon tool.
   - Por zona: temperatura promedio, max, min, delta vs baseline.
   - Comparación side-by-side con imagen baseline.

4. **Análisis automático**:
   - Hot spot detection (clusters > N°C above baseline).
   - Delta-T analysis: si delta > umbral por más de M imágenes
     consecutivas → alerta.

#### Tests

- Upload imagen FLIR → metadata extraída.
- Hot spot detection con imagen sintética.

### Bloque PRED.3 — Análisis de aceite
**Esfuerzo: 15-25h** (si se ejecuta)

#### Tareas

1. **Refinar `OilAnalysisSample`** que ya existe en
   `lubrication/`:
   - Resultados de espectrometría (Fe, Cu, Cr, Pb, Ni, Sn,
     Al, Si, Na, K, etc. en PPM).
   - Ferrografía (large_particles_count, severity_index).
   - TAN (Total Acid Number).
   - TBN (Total Base Number).
   - Viscosity at 40°C and 100°C.
   - Water content (%).
   - Particle count (ISO 4406).

2. **Thresholds por elemento per equipment type** (ya existen
   `OilAnalysisThreshold`).

3. **UI `OilAnalysisReportPage.vue`:**
   - Trending de cada elemento por sample.
   - Indicador visual: verde / amarillo / rojo per elemento.
   - Comparación con thresholds.
   - Diagnóstico automático por reglas:
     - Fe alto + Si alto → contaminación con polvo abrasivo.
     - Cu + Pb altos → desgaste de bronce de bujes.
     - Cr alto → desgaste de pistas de rodamiento.

4. **Integración con FailureMode**: si hay correlación entre
   un elemento alto y un FailureMode conocido, sugerir el
   procedimiento correctivo.

5. **Reportes PDF** estilo "informe de laboratorio" con todos
   los valores, gráficos de trending, y recomendaciones.

#### Tests

- Cargar sample con valores → diagnóstico automático genera
  texto razonable.

---

## Cierre

ADRs:
- ADR-020 Specialized predictive analytics

Smoke con cliente real ~5-8 pruebas por categoría implementada.

Mini-commits ~5-8 por categoría.
