import { describe, it, expect } from 'vitest'
import { getIndustryBanner, isModuleEnabled } from '../industryProfiles'

describe('isModuleEnabled', () => {
  describe('WATER_UTILITY', () => {
    it('hides lubrication', () => {
      expect(isModuleEnabled('WATER_UTILITY', 'lubrication')).toBe(false)
    })

    it('hides shutdowns', () => {
      expect(isModuleEnabled('WATER_UTILITY', 'shutdowns')).toBe(false)
    })

    it('shows predictive', () => {
      expect(isModuleEnabled('WATER_UTILITY', 'predictive')).toBe(true)
    })

    it('shows inventory', () => {
      expect(isModuleEnabled('WATER_UTILITY', 'inventory')).toBe(true)
    })

    it('shows taxonomy (FailureCode/CauseCode/RemedyCode aplican a sanitaria)', () => {
      expect(isModuleEnabled('WATER_UTILITY', 'taxonomy')).toBe(true)
    })
  })

  describe('MINING_CRUSHING', () => {
    it('shows everything', () => {
      expect(isModuleEnabled('MINING_CRUSHING', 'lubrication')).toBe(true)
      expect(isModuleEnabled('MINING_CRUSHING', 'shutdowns')).toBe(true)
      expect(isModuleEnabled('MINING_CRUSHING', 'predictive')).toBe(true)
    })
  })

  describe('FACILITY_MANAGEMENT', () => {
    it('hides lubrication (lubricantes van como paso de checklist en PM)', () => {
      expect(isModuleEnabled('FACILITY_MANAGEMENT', 'lubrication')).toBe(false)
    })

    it('shows shutdowns (mantenciones anuales chillers/generadores/CI)', () => {
      expect(isModuleEnabled('FACILITY_MANAGEMENT', 'shutdowns')).toBe(true)
    })

    it('shows predictive, inventory, plans, procedures, reports, taxonomy', () => {
      expect(isModuleEnabled('FACILITY_MANAGEMENT', 'predictive')).toBe(true)
      expect(isModuleEnabled('FACILITY_MANAGEMENT', 'inventory')).toBe(true)
      expect(isModuleEnabled('FACILITY_MANAGEMENT', 'plans')).toBe(true)
      expect(isModuleEnabled('FACILITY_MANAGEMENT', 'procedures')).toBe(true)
      expect(isModuleEnabled('FACILITY_MANAGEMENT', 'reports')).toBe(true)
      expect(isModuleEnabled('FACILITY_MANAGEMENT', 'taxonomy')).toBe(true)
    })
  })

  describe('backward compatibility', () => {
    it('defaults to all-enabled for undefined profile', () => {
      expect(isModuleEnabled(undefined, 'lubrication')).toBe(true)
      expect(isModuleEnabled(null, 'shutdowns')).toBe(true)
    })

    it('defaults to all-enabled for unknown profile', () => {
      expect(isModuleEnabled('UNKNOWN_FUTURE_PROFILE', 'lubrication')).toBe(true)
    })

    it('OTHER profile shows everything', () => {
      expect(isModuleEnabled('OTHER', 'lubrication')).toBe(true)
      expect(isModuleEnabled('OTHER', 'shutdowns')).toBe(true)
    })
  })
})

describe('getIndustryBanner', () => {
  it('returns mining config for MINING_CRUSHING', () => {
    const banner = getIndustryBanner('MINING_CRUSHING')
    expect(banner).not.toBeNull()
    expect(banner?.titleKey).toBe('mining.crushing.title')
    expect(banner?.kpiTargets.mtbfKey).toBe('mining.kpiTargets.mtbf')
  })

  it('returns water config for WATER_UTILITY', () => {
    const banner = getIndustryBanner('WATER_UTILITY')
    expect(banner).not.toBeNull()
    expect(banner?.titleKey).toBe('water.utility.title')
    expect(banner?.kpiTargets.mtbfKey).toBe('water.kpiTargets.mtbf')
  })

  it('returns facility config for FACILITY_MANAGEMENT', () => {
    const banner = getIndustryBanner('FACILITY_MANAGEMENT')
    expect(banner).not.toBeNull()
    expect(banner?.titleKey).toBe('facility.title')
    expect(banner?.icon).toBe('apartment')
    expect(banner?.kpiTargets.mtbfKey).toBe('facility.kpiTargets.mtbf')
  })

  it('returns null for undefined / null / unknown profile', () => {
    expect(getIndustryBanner(undefined)).toBeNull()
    expect(getIndustryBanner(null)).toBeNull()
    expect(getIndustryBanner('UNKNOWN_FUTURE_PROFILE')).toBeNull()
    expect(getIndustryBanner('MINING_GRINDING')).toBeNull()
  })
})
