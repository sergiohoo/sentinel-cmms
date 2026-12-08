/**
 * Datos de los tres tenants demo seedeados por
 * `python manage.py seed_phase1_e2e`. Las E2E asumen que ese seed
 * corrió antes de la suite (ver README + `.github/workflows/e2e.yml`).
 *
 * Reset / seed se hacen del lado del backend, no desde Playwright,
 * para evitar acoplar tests al ORM.
 */

export interface DemoUser {
  username: string
  password: string
  role:
    | 'PLATFORM_ADMIN'
    | 'SUPERINTENDENT'
    | 'SUPERVISOR'
    | 'PLANNER'
    | 'TECHNICIAN'
    | 'VIEWER'
  /**
   * Roles adicionales que `seed_phase1_e2e` agrega via UserRoleMembership.
   * No incluye el role primario (ya está en `role`).
   */
  additionalRoles?: Array<DemoUser['role']>
}

export interface DemoTenant {
  code: string
  name: string
  industryProfile:
    | 'MINING_CRUSHING'
    | 'WATER_UTILITY'
    | 'FACILITY_MANAGEMENT'
  password: string
  users: Record<string, DemoUser>
}

export const TENANT_MINING: DemoTenant = {
  code: 'MDN',
  name: 'Minera Demo Norte S.A.',
  industryProfile: 'MINING_CRUSHING',
  password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
  users: {
    superintendent: {
      username: 'carlos.munoz',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'SUPERINTENDENT',
    },
    supervisor: {
      username: 'ana.riquelme',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'SUPERVISOR',
    },
    technician: {
      username: 'juan.perez',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'TECHNICIAN',
    },
  },
}

export const TENANT_WATER: DemoTenant = {
  code: 'AUS',
  name: 'Aguas del Valle Demo',
  industryProfile: 'WATER_UTILITY',
  password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
  users: {
    superintendent: {
      username: 'superintendente.aus',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'SUPERINTENDENT',
    },
    planner: {
      username: 'planner1.aus',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'PLANNER',
    },
  },
}

/**
 * Tenant facility_management (Aeropuerto Demo Sur).
 *
 * `supervisorHvacPlusPlanner` recibe via `seed_phase1_e2e` un
 * UserRoleMembership PLANNER activo (role primario sigue siendo
 * SUPERVISOR). Se usa para validar `effective_roles` en E2E.
 */
export const TENANT_FACILITY: DemoTenant = {
  code: 'CCP',
  name: 'Aeropuerto Demo Sur',
  industryProfile: 'FACILITY_MANAGEMENT',
  password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
  users: {
    superintendent: {
      username: 'superintendente.ccp',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'SUPERINTENDENT',
    },
    supervisorHvac: {
      username: 'supervisor.hvac.ccp',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'SUPERVISOR',
    },
    supervisorElec: {
      username: 'supervisor.elec.ccp',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'SUPERVISOR',
    },
    supervisorHvacPlusPlanner: {
      username: 'supervisor.hvac.ccp',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'SUPERVISOR',
      additionalRoles: ['PLANNER'],
    },
    technician: {
      username: 'tecnico1.ccp',
      password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
      role: 'TECHNICIAN',
    },
  },
}

export const ALL_TENANTS = [TENANT_MINING, TENANT_WATER, TENANT_FACILITY] as const
