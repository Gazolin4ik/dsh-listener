/**
 * Host half of the listener bundle.
 *
 * It owns the lifetime of the local listening service: probes
 * http://127.0.0.1:8757/health on activation and starts `server.py` from the
 * runtime folder when nothing is listening. A slow watchdog restarts the
 * service if it dies. The browser half only talks HTTP, so no Remote/RPC
 * surface is added.
 */
import { spawn } from 'node:child_process'
import { existsSync, openSync } from 'node:fs'
import net from 'node:net'
import { homedir } from 'node:os'
import { join } from 'node:path'

const PORT = Number(process.env.DSH_LISTENER_PORT || 8757)
const RUNTIME = process.env.DSH_LISTENER_HOME || join(homedir(), 'dsh-listener')
const PYTHON =
  process.env.DSH_LISTENER_PYTHON ||
  join(homedir(), 'dsh-voice', '.venv', 'Scripts', 'python.exe')
const SERVER = join(RUNTIME, 'server.py')
const LOG_FILE = join(RUNTIME, 'server.log')

export const name = 'listener'

async function healthy() {
  try {
    const response = await fetch(`http://127.0.0.1:${PORT}/health`, {
      signal: AbortSignal.timeout(4000),
    })
    return response.ok
  } catch {
    return false
  }
}

function portOpen() {
  return new Promise(resolve => {
    const socket = new net.Socket()
    const done = value => {
      socket.destroy()
      resolve(value)
    }
    socket.setTimeout(1500)
    socket.once('connect', () => done(true))
    socket.once('timeout', () => done(false))
    socket.once('error', () => done(false))
    socket.connect(PORT, '127.0.0.1')
  })
}

export function apply(ctx) {
  let child = null
  let lastAttempt = 0
  let finished = false

  const log = (...parts) => {
    try {
      console.log('[listener]', ...parts)
    } catch {
      /* logging must never break activation */
    }
  }

  const ensure = async () => {
    if (finished || child) return
    if (await healthy()) return
    if (await portOpen()) return
    if (!existsSync(PYTHON) || !existsSync(SERVER)) {
      if (Date.now() - lastAttempt > 600000) {
        lastAttempt = Date.now()
        log(`listener runtime is missing: expected ${SERVER} and ${PYTHON}`)
      }
      return
    }
    if (Date.now() - lastAttempt < 20000) return
    lastAttempt = Date.now()
    try {
      const fd = openSync(LOG_FILE, 'a')
      child = spawn(PYTHON, [SERVER], {
        cwd: RUNTIME,
        windowsHide: true,
        stdio: ['ignore', fd, fd],
        env: {
          ...process.env,
          PYTHONIOENCODING: 'utf-8',
          PYTHONUNBUFFERED: '1',
          PYTHONUTF8: '1',
          DSH_LISTENER_PORT: String(PORT),
        },
      })
      child.on('exit', (code, signal) => {
        log(`listener service exited (code=${code}, signal=${signal})`)
        child = null
      })
      child.on('error', error => {
        log(`listener service failed to start: ${error.message}`)
        child = null
      })
      child.unref()
      log(`starting listener service on port ${PORT}`)
    } catch (error) {
      child = null
      log(`unable to spawn listener service: ${error.message}`)
    }
  }

  void ensure()
  const timer = setInterval(() => {
    void ensure()
  }, 30000)
  if (typeof timer.unref === 'function') timer.unref()

  ctx.effect(() => () => {
    finished = true
    clearInterval(timer)
  })
}
