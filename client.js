window.__ModuleLoader__.load({
  id: '@local/dsh-listener',
  factory(require) {
    const React = require('react')
    const h = React.createElement
    let ReactDOM = null
    try {
      ReactDOM = require('react-dom')
    } catch {
      ReactDOM = null
    }

    const ENDPOINT = 'http://127.0.0.1:8757'
    const STORAGE_KEY = 'dsh-listener:device'
    const WINDOW_KEY = 'dsh-listener:window'
    const MODE_KEY = 'dsh-listener:mode'

    const styles = {
      pill: {
        display: 'inline-flex',
        alignItems: 'center',
        gap: 6,
        height: 30,
        padding: '0 10px',
        borderRadius: 999,
        border: '1px solid var(--dsw-alias-border-l2, rgba(128,128,128,0.35))',
        background: 'transparent',
        color: 'var(--dsw-alias-label-secondary, #666666)',
        font: 'inherit',
        fontSize: 12,
        lineHeight: '16px',
        cursor: 'pointer',
        whiteSpace: 'nowrap',
      },
      pillOn: {
        border: '1px solid var(--dsw-alias-state-business-primary, #2563eb)',
        color: 'var(--dsw-alias-state-business-primary, #2563eb)',
      },
      dot: {
        width: 7,
        height: 7,
        borderRadius: 999,
        background: 'var(--dsw-alias-label-tertiary, #999999)',
      },
      dotOn: {
        background: 'var(--dsw-alias-state-business-primary, #2563eb)',
      },
      panel: {
        position: 'fixed',
        top: 68,
        right: 16,
        width: 420,
        maxWidth: 'calc(100vw - 32px)',
        maxHeight: 'calc(100vh - 140px)',
        display: 'flex',
        flexDirection: 'column',
        borderRadius: 14,
        border: '1px solid var(--dsw-alias-border-l2, rgba(128,128,128,0.35))',
        background: 'var(--dsw-alias-bg-base, #ffffff)',
        boxShadow: '0 18px 48px rgba(0,0,0,0.22)',
        color: 'var(--dsw-alias-label-primary, #111111)',
        font: 'inherit',
        zIndex: 1200,
        overflow: 'hidden',
      },
      head: {
        display: 'flex',
        alignItems: 'center',
        gap: 8,
        padding: '10px 12px',
        borderBottom: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.2))',
      },
      title: { fontSize: 13, fontWeight: 600 },
      sub: {
        fontSize: 11,
        lineHeight: '15px',
        color: 'var(--dsw-alias-label-tertiary, #999999)',
        overflow: 'hidden',
        textOverflow: 'ellipsis',
        whiteSpace: 'nowrap',
      },
      body: {
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
        padding: '10px 12px',
        minHeight: 0,
        flex: 1,
      },
      meter: {
        height: 4,
        borderRadius: 999,
        background: 'var(--dsw-alias-border-l1, rgba(128,128,128,0.2))',
        overflow: 'hidden',
      },
      meterFill: {
        height: '100%',
        borderRadius: 999,
        background: 'var(--dsw-alias-state-business-primary, #2563eb)',
        transition: 'width 160ms linear',
      },
      list: {
        flex: 1,
        minHeight: 120,
        maxHeight: '46vh',
        overflowY: 'auto',
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
        paddingRight: 4,
        scrollbarWidth: 'thin',
      },
      row: { display: 'flex', flexDirection: 'column', gap: 2 },
      time: {
        fontSize: 10,
        letterSpacing: '0.02em',
        color: 'var(--dsw-alias-label-tertiary, #999999)',
      },
      text: { fontSize: 13, lineHeight: '18px', color: 'var(--dsw-alias-label-primary, #111111)' },
      empty: {
        fontSize: 12,
        lineHeight: '17px',
        color: 'var(--dsw-alias-label-tertiary, #999999)',
        padding: '14px 2px',
      },
      foot: {
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        gap: 6,
        padding: '10px 12px',
        borderTop: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.2))',
        background: 'var(--dsw-alias-bg-base, #ffffff)',
      },
      select: {
        height: 28,
        padding: '0 6px',
        borderRadius: 8,
        border: '1px solid var(--dsw-alias-border-l2, rgba(128,128,128,0.35))',
        background: 'transparent',
        color: 'var(--dsw-alias-label-secondary, #666666)',
        font: 'inherit',
        fontSize: 11,
        cursor: 'pointer',
        maxWidth: 190,
      },
      btn: {
        appearance: 'none',
        height: 28,
        padding: '0 10px',
        borderRadius: 8,
        border: '1px solid var(--dsw-alias-border-l2, rgba(128,128,128,0.35))',
        background: 'transparent',
        color: 'var(--dsw-alias-label-primary, #111111)',
        font: 'inherit',
        fontSize: 12,
        cursor: 'pointer',
      },
      primary: {
        border: '1px solid var(--dsw-alias-state-business-primary, #2563eb)',
        background: 'var(--dsw-alias-state-business-primary, #2563eb)',
        color: '#ffffff',
        fontWeight: 600,
      },
      hint: {
        fontSize: 11,
        lineHeight: '15px',
        color: 'var(--dsw-alias-label-tertiary, #999999)',
        flexBasis: '100%',
      },
      error: {
        fontSize: 11,
        lineHeight: '15px',
        color: 'var(--dsw-alias-state-error-primary, #b42318)',
        flexBasis: '100%',
      },
      close: {
        appearance: 'none',
        marginLeft: 'auto',
        width: 24,
        height: 24,
        borderRadius: 8,
        border: 'none',
        background: 'transparent',
        color: 'var(--dsw-alias-label-tertiary, #999999)',
        fontSize: 15,
        cursor: 'pointer',
      },
    }

    function api(path, options) {
      const init = { method: (options && options.method) || 'GET' }
      if (options && options.body) {
        init.headers = { 'content-type': 'application/json' }
        init.body = JSON.stringify(options.body)
      }
      init.signal = typeof AbortSignal !== 'undefined' && AbortSignal.timeout
        ? AbortSignal.timeout(options && options.timeout ? options.timeout : 8000)
        : undefined
      return fetch(`${ENDPOINT}${path}`, init).then(async response => {
        const payload = await response.json().catch(() => ({}))
        return { ok: response.ok, status: response.status, payload }
      })
    }

    function explain(error) {
      const message = error && error.message ? String(error.message) : String(error)
      if (/fetch|network|Failed to fetch|ECONNREFUSED|Load failed|timed out|abort/i.test(message)) {
        return 'Служба слушателя не отвечает'
      }
      return message
    }

    const WINDOWS = [
      { value: 30, label: '30 секунд' },
      { value: 60, label: '1 минута' },
      { value: 120, label: '2 минуты' },
      { value: 300, label: '5 минут' },
    ]

    function buildPrompt(text, seconds) {
      const minutes = seconds >= 60 ? `${Math.round(seconds / 60)} мин` : `${seconds} с`
      return [
        `Что мне ответить? Ниже расшифровка того, что говорил собеседник (последние ~${minutes}).`,
        '',
        '---',
        text,
        '---',
        '',
        'Дай 1–2 варианта короткой живой реплики, как в обычном разговоре. Если из текста не ясен смысл — скажи, что именно уточнить.',
      ].join('\n')
    }

    function WaveIcon(props) {
      return h(
        'svg',
        {
          width: 15,
          height: 15,
          viewBox: '0 0 24 24',
          fill: 'none',
          stroke: 'currentColor',
          strokeWidth: 2,
          strokeLinecap: 'round',
          strokeLinejoin: 'round',
          'aria-hidden': 'true',
        },
        h('path', { d: 'M3 12h2' }),
        h('path', { d: 'M7 8v8' }),
        h('path', { d: 'M11 5v14' }),
        h('path', { d: 'M15 8v8' }),
        h('path', { d: 'M19 12h2' }),
      )
    }

    function ListenerControl(props) {
      const inputActions = props.inputActions
      const [open, setOpen] = React.useState(false)
      const [listening, setListening] = React.useState(false)
      const [device, setDevice] = React.useState(null)
      const [devices, setDevices] = React.useState([])
      const [level, setLevel] = React.useState(-90)
      const [segments, setSegments] = React.useState([])
      const [modelState, setModelState] = React.useState('loading')
      const [modelDevice, setModelDevice] = React.useState('')
      const [error, setError] = React.useState('')
      const [busy, setBusy] = React.useState(false)
      const [hint, setHint] = React.useState('')
      const [partial, setPartial] = React.useState(null)
      const [pending, setPending] = React.useState(0)
      const [recorded, setRecorded] = React.useState(0)
      const [manualBusy, setManualBusy] = React.useState(false)
      const [manualProgress, setManualProgress] = React.useState(0)
      const [mode, setMode] = React.useState(() => {
        try {
          const stored = window.localStorage.getItem(MODE_KEY)
          return stored === 'manual' ? 'manual' : 'auto'
        } catch {
          return 'auto'
        }
      })
      const [windowSec, setWindowSec] = React.useState(() => {
        try {
          const stored = window.localStorage.getItem(WINDOW_KEY)
          return stored ? Number(stored) : 60
        } catch {
          return 60
        }
      })
      const [preferred, setPreferred] = React.useState(() => {
        try {
          return window.localStorage.getItem(STORAGE_KEY) || ''
        } catch {
          return ''
        }
      })

      const sinceRef = React.useRef(0)
      const listRef = React.useRef(null)
      const listeningRef = React.useRef(false)
      const windowRef = React.useRef(windowSec)
      const modeRef = React.useRef(mode)
      React.useEffect(() => {
        modeRef.current = mode
      }, [mode])
      React.useEffect(() => {
        listeningRef.current = listening
      }, [listening])
      React.useEffect(() => {
        windowRef.current = windowSec
        try {
          window.localStorage.setItem(WINDOW_KEY, String(windowSec))
        } catch {
          /* private mode keeps the in-memory choice */
        }
      }, [windowSec])

      const applyState = React.useCallback(payload => {
        if (!payload || typeof payload !== 'object') return
        setListening(Boolean(payload.listening))
        setDevice(payload.device || null)
        setLevel(typeof payload.level_db === 'number' ? payload.level_db : -90)
        if (payload.model_state) setModelState(payload.model_state)
        if (typeof payload.model_device === 'string') setModelDevice(payload.model_device)
        setError(payload.error || '')
        setPending(typeof payload.pending === 'number' ? payload.pending : 0)
        setRecorded(typeof payload.recorded_seconds === 'number' ? payload.recorded_seconds : 0)
        setManualBusy(Boolean(payload.manual_busy))
        setManualProgress(typeof payload.manual_progress === 'number' ? payload.manual_progress : 0)
        setPartial(payload.partial && payload.partial.text ? payload.partial : null)
        // A restarted service starts numbering from 1 again; without this the
        // panel would keep asking for ids above the new counter and stay empty.
        if (typeof payload.next_id === 'number' && payload.next_id <= sinceRef.current) {
          sinceRef.current = 0
          setSegments([])
        }
        const fresh = Array.isArray(payload.segments) ? payload.segments : []
        if (fresh.length > 0) {
          sinceRef.current = fresh[fresh.length - 1].id
          setPartial(null)
          setSegments(previous => {
            const merged = previous.concat(fresh)
            return merged.length > 300 ? merged.slice(merged.length - 300) : merged
          })
        }
      }, [])

      // Poll the service while the panel is open or listening is on.
      React.useEffect(() => {
        if (!open && !listening) return undefined
        let cancelled = false
        const tick = () => {
          api(`/state?since=${sinceRef.current}`, { timeout: 5000 })
            .then(result => {
              if (cancelled) return
              if (!result.ok) {
                setError('Служба слушателя не отвечает')
                return
              }
              applyState(result.payload)
            })
            .catch(error => {
              if (!cancelled) setError(explain(error))
            })
        }
        tick()
        const timer = setInterval(tick, 300)
        return () => {
          cancelled = true
          clearInterval(timer)
        }
      }, [open, listening, applyState])

      // Devices come from the service (loopback endpoints only).
      React.useEffect(() => {
        if (!open) return undefined
        let cancelled = false
        api('/devices')
          .then(result => {
            if (cancelled || !result.ok) return
            const list = Array.isArray(result.payload.devices) ? result.payload.devices : []
            setDevices(list)
          })
          .catch(() => {})
        return () => {
          cancelled = true
        }
      }, [open])

      React.useEffect(() => {
        if (!open || !listRef.current) return
        const node = listRef.current
        node.scrollTop = node.scrollHeight
      }, [segments, partial, open])

      async function start() {
        if (busy) return
        setBusy(true)
        setError('')
        setHint('')
        try {
          const body = { mode }
          if (preferred) body.device = preferred
          const result = await api('/start', { method: 'POST', body })
          if (!result.ok) throw new Error(result.payload.error || `HTTP ${result.status}`)
          sinceRef.current = 0
          setSegments([])
          setOpen(true)
        } catch (failure) {
          setError(explain(failure))
        } finally {
          setBusy(false)
        }
      }

      function pickMode(next) {
        setMode(next)
        try {
          window.localStorage.setItem(MODE_KEY, next)
        } catch {
          /* private mode keeps the in-memory choice */
        }
      }

      async function stop() {
        setBusy(true)
        try {
          await api('/stop', { method: 'POST' })
          setListening(false)
        } catch (failure) {
          setError(explain(failure))
        } finally {
          setBusy(false)
        }
      }

      function copyToClipboard(text) {
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            void navigator.clipboard.writeText(text).catch(() => {})
            return true
          }
        } catch {
          /* clipboard blocked */
        }
        return false
      }

      function submitPrompt(text) {
        const actions = inputActions
        if (!actions) {
          return copyToClipboard(text) ? 'copied' : 'failed'
        }
        try {
          if (typeof actions.setDraft === 'function') {
            actions.setDraft(text)
          } else if (typeof actions.insertText === 'function' && typeof actions.captureInsertion === 'function') {
            actions.insertText(text, actions.captureInsertion())
          } else {
            return copyToClipboard(text) ? 'copied' : 'failed'
          }
          if (typeof actions.submit === 'function') actions.submit()
          return 'sent'
        } catch {
          return 'failed'
        }
      }

      async function ask(seconds) {
        const span = typeof seconds === 'number' ? seconds : windowRef.current
        if (modeRef.current === 'manual' && listeningRef.current) {
          setHint('Режим по кнопке: сначала «Стоп и расшифровать»')
          return
        }
        setBusy(true)
        setHint('')
        try {
          const result = await api(`/transcript?seconds=${span}`, { timeout: 6000 })
          if (!result.ok) throw new Error(result.payload.error || `HTTP ${result.status}`)
          const text = String(result.payload.text || '').trim()
          if (!text) {
            setHint('Пока нечего разбирать: в расшифровке ничего нет')
            return
          }
          const outcome = submitPrompt(buildPrompt(text, span))
          setHint(outcome === 'sent'
            ? 'Запрос отправлен в чат'
            : outcome === 'copied'
              ? 'Поле ввода недоступно — запрос скопирован, вставь через Ctrl+V'
              : 'Не удалось вставить запрос в поле ввода')
        } catch (failure) {
          setError(explain(failure))
        } finally {
          setBusy(false)
        }
      }

      async function copy() {
        try {
          const result = await api(`/transcript?seconds=${windowRef.current}`, { timeout: 6000 })
          const text = String((result.payload && result.payload.text) || '')
          await navigator.clipboard.writeText(text)
          setHint('Расшифровка скопирована')
        } catch (failure) {
          setHint(explain(failure))
        }
      }

      async function clear() {
        try {
          await api('/clear', { method: 'POST' })
          sinceRef.current = 0
          setSegments([])
        } catch (failure) {
          setError(explain(failure))
        }
      }

      // Global shortcut: Ctrl+Alt+Space asks, or starts listening first.
      React.useEffect(() => {
        const onKey = event => {
          if (!event.ctrlKey || !event.altKey || event.code !== 'Space') return
          event.preventDefault()
          event.stopPropagation()
          if (listeningRef.current) {
            if (modeRef.current === 'manual') setHint('Режим по кнопке: нажми «Стоп и расшифровать»')
            else void ask(windowRef.current)
          } else {
            void start()
          }
        }
        window.addEventListener('keydown', onKey, true)
        return () => window.removeEventListener('keydown', onKey, true)
      }, [preferred])

      const ratio = Math.max(0, Math.min(1, (level + 60) / 60))
      const busyLine = pending > 0 ? ` · распознаю ещё ${pending}` : ''
      const status = modelState === 'loading'
        ? 'Загружаю модель распознавания…'
        : modelState === 'failed'
          ? 'Модель не загрузилась'
          : manualBusy
            ? `Расшифровываю запись… ${Math.round(manualProgress * 100)}%`
            : listening
              ? mode === 'manual'
                ? `Пишу${device ? ` · ${device}` : ''} · ${Math.floor(recorded / 60)}:${String(Math.floor(recorded % 60)).padStart(2, '0')}`
                : `Слушаю${device ? `: ${device}` : ''}${busyLine}`
              : 'Выключен'

      const pill = h(
        'button',
        {
          type: 'button',
          onClick: () => setOpen(value => !value),
          style: { ...styles.pill, ...(listening ? styles.pillOn : {}) },
          title: 'Слушатель: расшифровка системного звука (Ctrl+Alt+Space — что ответить)',
          'aria-label': listening ? 'Слушатель: слушаю' : 'Слушатель',
          'aria-pressed': listening,
        },
        h('span', { style: { ...styles.dot, ...(listening ? styles.dotOn : {}) } }),
        h(WaveIcon),
      )

      if (!open) return pill

      const panel = h(
        'div',
        { style: styles.panel, role: 'dialog', 'aria-label': 'Слушатель' },
        h(
          'div',
          { style: styles.head },
          h('span', { style: { ...styles.dot, ...(listening ? styles.dotOn : {}) } }),
          h(
            'div',
            { style: { display: 'flex', flexDirection: 'column', minWidth: 0 } },
            h('div', { style: styles.title }, 'Слушатель'),
            h('div', { style: styles.sub, title: status }, status),
          ),
          h('button', {
            type: 'button',
            style: styles.close,
            onClick: () => setOpen(false),
            title: 'Закрыть',
            'aria-label': 'Закрыть',
          }, '×'),
        ),
        h(
          'div',
          { style: styles.body },
          h('div', { style: styles.meter }, h('div', { style: { ...styles.meterFill, width: `${Math.round(ratio * 100)}%` } })),
          h(
            'div',
            { style: styles.list, ref: listRef },
            segments.length === 0
              ? h('div', { style: styles.empty },
                  listening
                    ? 'Пока тихо. Включи Дискорд, ролик или звонок — реплики появятся здесь сами.'
                    : 'Нажми «Слушать», чтобы расшифровывать звук компьютера (Discord, браузер, плеер).')
              : segments.map(segment => h(
                  'div',
                  { key: segment.id, style: styles.row },
                  h('div', { style: styles.time }, segment.at || ''),
                  h('div', { style: styles.text }, segment.text),
                )),
            partial && partial.text
              ? h(
                  'div',
                  { key: 'partial', style: { ...styles.row, opacity: 0.62 } },
                  h('div', { style: styles.time }, `${partial.at || ''} · распознаю…`),
                  h('div', { style: { ...styles.text, fontStyle: 'italic' } }, partial.text),
                )
              : null,
          ),
        ),
        h(
          'div',
          { style: styles.foot },
          listening
            ? h('button', {
                type: 'button',
                style: { ...styles.btn, opacity: busy ? 0.6 : 1 },
                onClick: () => void stop(),
                disabled: busy,
              }, mode === 'manual' ? 'Стоп и расшифровать' : 'Стоп')
            : h('button', { type: 'button', style: { ...styles.btn, ...styles.primary, opacity: busy ? 0.6 : 1 }, onClick: () => void start(), disabled: busy }, 'Слушать'),
          h(
            'div',
            { style: { display: 'inline-flex', border: '1px solid var(--dsw-alias-border-l2, rgba(128,128,128,0.35))', borderRadius: 9, overflow: 'hidden' }, role: 'group', 'aria-label': 'Режим работы' },
            h('button', {
              type: 'button',
              style: {
                ...styles.btn,
                border: 'none',
                borderRadius: 0,
                opacity: listening && mode !== 'auto' ? 0.45 : 1,
                background: mode === 'auto' ? 'var(--dsw-alias-state-business-primary, #2563eb)' : 'transparent',
                color: mode === 'auto' ? '#ffffff' : 'var(--dsw-alias-label-secondary, #666666)',
              },
              onClick: () => pickMode('auto'),
              disabled: listening,
              title: 'Строки появляются сами по ходу речи',
            }, 'Авто'),
            h('button', {
              type: 'button',
              style: {
                ...styles.btn,
                border: 'none',
                borderRadius: 0,
                opacity: listening && mode !== 'manual' ? 0.45 : 1,
                background: mode === 'manual' ? 'var(--dsw-alias-state-business-primary, #2563eb)' : 'transparent',
                color: mode === 'manual' ? '#ffffff' : 'var(--dsw-alias-label-secondary, #666666)',
              },
              onClick: () => pickMode('manual'),
              disabled: listening,
              title: 'Пишу всё подряд, расшифровка — после «Стоп»',
            }, 'По кнопке'),
          ),
          h(
            'select',
            {
              style: styles.select,
              value: String(windowSec),
              onChange: event => setWindowSec(Number(event.target.value)),
              title: 'Сколько последних секунд отправить',
              'aria-label': 'Окно расшифровки',
            },
            WINDOWS.map(item => h('option', { key: item.value, value: String(item.value) }, item.label)),
          ),
          h('button', {
            type: 'button',
            style: { ...styles.btn, ...styles.primary, opacity: busy ? 0.6 : 1 },
            onClick: () => void ask(),
            disabled: busy,
            title: 'Отправить расшифровку в чат и спросить, что ответить (Ctrl+Alt+Space)',
          }, 'Что ответить?'),
          h('button', { type: 'button', style: styles.btn, onClick: () => void copy(), disabled: busy }, 'Копировать'),
          h('button', { type: 'button', style: styles.btn, onClick: () => void clear(), disabled: busy }, 'Очистить'),
          devices.length > 1
            ? h(
                'select',
                {
                  style: { ...styles.select, maxWidth: '100%' },
                  value: preferred,
                  onChange: event => {
                    const value = event.target.value
                    setPreferred(value)
                    try {
                      window.localStorage.setItem(STORAGE_KEY, value)
                    } catch {
                      /* ignore */
                    }
                  },
                  title: 'Какой звук слушать',
                  'aria-label': 'Устройство',
                },
                h('option', { value: '' }, 'Звук по умолчанию'),
                devices.map(item => h('option', { key: item.id, value: item.id }, item.name)),
              )
            : null,
          error ? h('div', { style: styles.error }, error) : null,
          hint ? h('div', { style: styles.hint }, hint) : null,
        ),
      )

      const portal = ReactDOM && typeof ReactDOM.createPortal === 'function'
        ? ReactDOM.createPortal(panel, document.body)
        : panel
      return h(React.Fragment, null, pill, portal)
    }

    function apply(ctx) {
      // A list slot: `conversation.input.activity` is single-occupant and is
      // already taken by the microphone control, so registering there would
      // hide it. `input.right` keeps the ordinary composer controls intact.
      ctx.slots.inject('conversation.input.right', () =>
        ctx.slots.register(
          {
            name: 'conversation.input.right',
            id: 'listener',
            order: 30,
            inject: () => ({}),
          },
          ListenerControl,
        ),
      )
    }

    return { inject: ['slots'], apply }
  },
})
