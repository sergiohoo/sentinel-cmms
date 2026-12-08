/**
 * Centralized logger for Sentinel CMMS frontend.
 *
 * - Always writes to console
 * - Forwards error/warn to Sentry when configured (via @sentry/vue)
 * - Stores recent errors in IndexedDB for offline diagnostics
 *
 * Usage:
 *   import logger from '@/utils/logger'
 *   logger.info('sync completed', { items: 42 })
 *   logger.error('sync failed', error)
 */
import * as Sentry from '@sentry/vue'

type LogLevel = 'debug' | 'info' | 'warn' | 'error'

interface LogEntry {
  level: LogLevel
  message: string
  data?: unknown
  timestamp: string
}

const LOG_STORAGE_KEY = 'sentinel_client_logs'
const LOG_MAX_ENTRIES = 200

function persistLog(entry: LogEntry) {
  try {
    const raw = localStorage.getItem(LOG_STORAGE_KEY)
    const logs: LogEntry[] = raw ? JSON.parse(raw) : []
    logs.push(entry)
    const cutoff = new Date(Date.now() - 7 * 24 * 60 * 60 * 1000).toISOString()
    const trimmed = logs.filter((l) => l.timestamp > cutoff).slice(-LOG_MAX_ENTRIES)
    localStorage.setItem(LOG_STORAGE_KEY, JSON.stringify(trimmed))
  } catch {
    // localStorage might not be available — silently ignore
  }
}

function log(level: LogLevel, message: string, data?: unknown) {
  const entry: LogEntry = {
    level,
    message,
    data: data instanceof Error ? { message: data.message, stack: data.stack } : data,
    timestamp: new Date().toISOString(),
  }

  // Console output
  const consoleFn = level === 'error' ? console.error : level === 'warn' ? console.warn : level === 'debug' ? console.debug : console.info
  consoleFn(`[Sentinel ${level.toUpperCase()}]`, message, data ?? '')

  // Sentry for errors and warnings
  if (level === 'error') {
    if (data instanceof Error) {
      Sentry.captureException(data, { extra: { message } })
    } else {
      Sentry.captureMessage(message, { level: 'error', extra: { data } })
    }
    void persistLog(entry)
  } else if (level === 'warn') {
    Sentry.addBreadcrumb({ category: 'app', message, level: 'warning', data: data as Record<string, unknown> })
    void persistLog(entry)
  }
}

const logger = {
  debug: (message: string, data?: unknown) => log('debug', message, data),
  info: (message: string, data?: unknown) => log('info', message, data),
  warn: (message: string, data?: unknown) => log('warn', message, data),
  error: (message: string, data?: unknown) => log('error', message, data),
}

export default logger
