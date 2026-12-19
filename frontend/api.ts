import { DatabaseSync } from 'node:sqlite'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { homedir } from 'node:os'
import type { Connect } from 'vite'

export function createApi(): Connect.NextHandleFunction {
  const folder = join(homedir(), '.blinkbridge')
  mkdirSync(folder, { recursive: true, mode: 0o700 })
  const db = new DatabaseSync(join(folder, 'trials.sqlite'))
  db.exec(
    'CREATE TABLE IF NOT EXISTS trials (id TEXT PRIMARY KEY, mode TEXT, source TEXT, duration INTEGER, valid INTEGER, rejected INTEGER, blocks INTEGER, accidental INTEGER, attempts INTEGER, missed INTEGER, success INTEGER, delay INTEGER)',
  )
  const insert = db.prepare(
    'INSERT OR IGNORE INTO trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
  )
  const results = db.prepare(
    'SELECT * FROM trials ORDER BY rowid DESC LIMIT 500',
  )
  return async (req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff')
    res.setHeader(
      'Permissions-Policy',
      'camera=(self), microphone=(), geolocation=()',
    )
    res.setHeader('X-Frame-Options', 'DENY')
    res.setHeader('Referrer-Policy', 'no-referrer')
    if (!req.url?.startsWith('/api/')) return next()
    res.setHeader('Cache-Control', 'no-store')
    res.setHeader('Content-Type', 'application/json')
    function send(code: number, body: unknown) {
      res.statusCode = code
      res.end(JSON.stringify(body))
    }
    const host = req.headers.host || ''
    if (
      !/^(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$/.test(host) ||
      (req.headers.origin &&
        req.headers.origin !== 'http://' + host &&
        req.headers.origin !== 'https://' + host) ||
      req.headers['sec-fetch-site'] === 'cross-site'
    )
      return send(403, { error: 'Local access only' })
    try {
      if (req.method === 'GET') {
        if (req.url === '/api/health') return send(200, { ready: true })
        if (req.url === '/api/trials') return send(200, results.all())
        if (req.url === '/api/trials.csv') {
          res.setHeader('Content-Type', 'text/csv')
          res.setHeader(
            'Content-Disposition',
            'attachment; filename="blinkbridge-trials.csv"',
          )
          const fields = results.columns().map((c) => c.name)
          res.end(
            [
              fields.join(','),
              ...results
                .all()
                .map((row) => fields.map((k) => row[k]).join(',')),
            ].join('\r\n'),
          )
          return
        }
      }
      if (req.method !== 'POST' || req.url !== '/api/trials')
        return send(404, { error: 'Unknown route' })
      if (req.headers['content-type'] !== 'application/json')
        return send(415, { error: 'JSON required' })
      let body = ''
      for await (const chunk of req) {
        body += chunk
        if (body.length > 2048) return send(413, { error: 'Record too large' })
      }
      const data = JSON.parse(body)
      const {
        id,
        mode,
        source,
        duration,
        valid,
        rejected,
        blocks,
        accidental,
        attempts,
        missed,
        success,
        delay,
      } = data
      const numbers = [
        duration,
        valid,
        rejected,
        blocks,
        accidental,
        attempts,
        missed,
        success,
        delay,
      ]
      if (
        typeof id !== 'string' ||
        !/^([a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12})$/.test(
          id,
        ) ||
        !['Fixed', 'Calibrated', 'Recovery'].includes(mode) ||
        !['Camera', 'Demo'].includes(source) ||
        numbers.some(
          (n) => !Number.isSafeInteger(n) || n < 0 || n > 86400000,
        ) ||
        duration < 1 ||
        accidental > valid ||
        missed > attempts ||
        success > 1 ||
        delay > 4000
      )
        return send(422, { error: 'Invalid trial counts' })
      const saved = insert.run(id, mode, source, ...numbers)
      send(200, { saved: !!saved.changes })
    } catch (error) {
      send(
        error instanceof SyntaxError || error instanceof TypeError ? 400 : 500,
        { error: 'Unable to process trial' },
      )
    }
  }
}
