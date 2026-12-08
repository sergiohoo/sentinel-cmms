import { describe, expect, it } from 'vitest'

import {
  canSubmitCompletion,
  hasFullClassification,
  isCorrective,
  requiresClassification,
} from '@/utils/workOrderClassification'

describe('workOrderClassification helpers', () => {
  it('isCorrective returns true only for CM_* types', () => {
    expect(isCorrective('CM_PLANNED')).toBe(true)
    expect(isCorrective('CM_EMERGENCY')).toBe(true)
    expect(isCorrective('PM_TIME')).toBe(false)
    expect(isCorrective('PDM')).toBe(false)
    expect(isCorrective('IMPROVEMENT')).toBe(false)
    expect(isCorrective(null)).toBe(false)
    expect(isCorrective(undefined)).toBe(false)
  })

  it('requiresClassification mirrors isCorrective', () => {
    expect(requiresClassification({ maintenance_type: 'CM_EMERGENCY' })).toBe(true)
    expect(requiresClassification({ maintenance_type: 'PM_TIME' })).toBe(false)
  })

  it('hasFullClassification needs all three codes', () => {
    expect(hasFullClassification({ failure_code: 'f', cause_code: 'c', remedy_code: 'r' })).toBe(true)
    expect(hasFullClassification({ failure_code: 'f', cause_code: 'c', remedy_code: null })).toBe(false)
    expect(hasFullClassification({ failure_code: null, cause_code: null, remedy_code: null })).toBe(false)
  })

  it('canSubmitCompletion blocks corrective WO without classification', () => {
    expect(canSubmitCompletion({
      maintenance_type: 'CM_PLANNED',
      failure_code: null,
      cause_code: null,
      remedy_code: null,
    })).toBe(false)

    expect(canSubmitCompletion({
      maintenance_type: 'CM_PLANNED',
      failure_code: 'f',
      cause_code: 'c',
      remedy_code: null,
    })).toBe(false)

    expect(canSubmitCompletion({
      maintenance_type: 'CM_PLANNED',
      failure_code: 'f',
      cause_code: 'c',
      remedy_code: 'r',
    })).toBe(true)
  })

  it('canSubmitCompletion always allows preventive WO', () => {
    expect(canSubmitCompletion({
      maintenance_type: 'PM_TIME',
      failure_code: null,
      cause_code: null,
      remedy_code: null,
    })).toBe(true)

    expect(canSubmitCompletion({
      maintenance_type: 'PDM',
      failure_code: null,
      cause_code: null,
      remedy_code: null,
    })).toBe(true)
  })
})
