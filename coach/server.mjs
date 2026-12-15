// The Coach service: openGym's own coach module, served behind our session.
//
// openGym's routes take four helpers rather than reaching into its server, so this
// file is those four and nothing else. The merged backend calls this service with
// the user it has already resolved; nothing else may call it, which is what the
// shared secret is for.
//
// Environment:
//   FU_COACH_SECRET  required; the header the backend sends must match it
//   COACH_PORT       default 8091
//
// Everything the provider needs (which model, which base URL, the disclosure text)
// is openGym's own configuration, set through /api/admin/coach/* by the admin in
// the app, not through this file.

import http from 'node:http'
import { coachRoutes } from './routes.js'
import { publicConfig } from './config.js'

const SECRET = process.env.FU_COACH_SECRET || ''
const PORT = Number(process.env.COACH_PORT || 8091)

if (!SECRET) {
  console.error('FU_COACH_SECRET is not set: refusing to serve the Coach')
  process.exit(2)
}

const json = (res, status, body) => {
  const text = JSON.stringify(body)
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(text),
    'Cache-Control': 'no-store',
  })
  res.end(text)
}

// The body is JSON in every coach route; a route that wants nothing gets {}.
const readBody = async (req) => {
  const chunks = []
  let size = 0
  for await (const chunk of req) {
    size += chunk.length
    if (size > 2 * 1024 * 1024) throw new Error('body too large')
    chunks.push(chunk)
  }
  if (!chunks.length) return {}
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'))
  } catch {
    return {}
  }
}

// The backend has already resolved the session, so the user arrives as a header.
// The shape is the one openGym's own code reads: an id and a name.
const readSession = (req) => {
  const id = req.headers['x-fu-user']
  if (!id) return null
  return { id: String(id), name: String(req.headers['x-fu-user-name'] || ''), admin: req.headers['x-fu-admin'] === '1' }
}

const requireAdmin = (req, res) => {
  const user = readSession(req)
  if (!user) { json(res, 401, { error: 'not signed in' }); return null }
  if (!user.admin) { json(res, 403, { error: 'admin only' }); return null }
  return user
}

const routes = coachRoutes({ json, readBody, readSession, requireAdmin })
const known = Object.keys(routes)

const server = http.createServer(async (req, res) => {
  if (req.headers['x-fu-secret'] !== SECRET) {
    return json(res, 401, { error: 'not the merged backend' })
  }
  if (req.url === '/health') return json(res, 200, { status: 'ok', routes: known.length })

  const path = new URL(req.url, 'http://coach').pathname
  // What the app's /api/config needs to know: whether the Coach is on, and which
  // provider, so its entry appears in the UI only when there is something behind it.
  if (path === '/api/coach/public-config') return json(res, 200, { coach: publicConfig() })
  const key = `${req.method} ${path}`
  const handler = routes[key]
  if (!handler) return json(res, 404, { error: 'no such coach route' })
  try {
    await handler(req, res)
  } catch (problem) {
    console.error('coach route failed', key, problem?.message)
    if (!res.headersSent) json(res, 500, { error: 'the Coach failed' })
  }
})

server.listen(PORT, () => {
  console.log(`coach service on :${PORT}, ${known.length} routes`)
})
