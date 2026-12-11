'use client'

import { useEffect, useState } from 'react'
import { apiUrl, mediaUrl } from '@/lib/api'
import type { Street } from '@/lib/data'
import type { VisibilityGap } from '@/lib/types'

type Candidate = { id: string; name: string; video_url: string }
type Span = { start_m: number; end_m: number; start_sec: number; end_sec: number }
type Comparison = {
  start_m: number; end_m: number; covered_m: number; remaining_m: number; complete: boolean
  spans: Span[]; verified_at: string | null; original_start_sec: number; original_end_sec: number
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), { cache: 'no-store', ...init })
  const body = await response.json()
  if (!response.ok) throw new Error(body.detail || 'Could not load the repeat pass.')
  return body
}

export default function RepeatPass({ street, gap }: { street: Street; gap: VisibilityGap }) {
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [repeatId, setRepeatId] = useState('')
  const [sameOrigin, setSameOrigin] = useState(false)
  const [result, setResult] = useState<Comparison | null>(null)
  const [selected, setSelected] = useState(0)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    json<Candidate[]>(`/api/videos/${street.id}/repeat-candidates`, { signal: controller.signal })
      .then(setCandidates).catch(() => {
        if (!controller.signal.aborted) setError('Could not load repeat passes.')
      })
    return () => controller.abort()
  }, [street.id])
  const repeat = candidates.find(candidate => candidate.id === repeatId)
  async function compare(verify = false) {
    setBusy(true)
    setError('')
    try {
      const next = await json<Comparison>(`/api/videos/${street.id}/visibility/${gap.id}/repeat`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repeat_id: repeatId, same_origin: sameOrigin, verify }),
      })
      setResult(next)
      if (!verify) setSelected(0)
    } catch (failure) {
      setResult(null)
      setError(failure instanceof Error ? failure.message : 'Comparison failed.')
    } finally {
      setBusy(false)
    }
  }
  const span = result?.spans[selected]
  return <section className="repeat-panel" aria-label="Repeat-pass verification">
    <h4>Repeat-pass verification</h4>
    <div className="visibility-actions">
      <label>Second inspection <select value={repeatId} disabled={busy} onChange={event => {
        setRepeatId(event.target.value); setSameOrigin(false); setResult(null)
      }}>
        <option value="">Choose a scan of this pipe</option>
        {candidates.map(candidate => <option key={candidate.id} value={candidate.id}>{candidate.name}</option>)}
      </select></label>
      <label><input type="checkbox" checked={sameOrigin} disabled={!repeat || busy} onChange={event => {
        setSameOrigin(event.target.checked); setResult(null)
      }} /> Both logs use the same distance origin and metre reference</label>
      <button className="btn ghost" disabled={!repeat || !sameOrigin || busy} onClick={() => void compare()}>Compare passes</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {result && <>
      <p>{result.covered_m.toFixed(2)} m have candidate coverage · {result.remaining_m.toFixed(2)} m still open</p>
      <div className="visibility-track" aria-label="Candidate coverage by metre">
        {result.spans.map((part, index) => <button key={part.start_m} className="visibility-mark defect"
          aria-label={`Play repeat from ${part.start_m.toFixed(2)} to ${part.end_m.toFixed(2)} metres`}
          aria-pressed={selected === index} onClick={() => setSelected(index)}
          style={{
            left: `${100 * (part.start_m - result.start_m) / (result.end_m - result.start_m)}%`,
            width: `${100 * (part.end_m - part.start_m) / (result.end_m - result.start_m)}%`,
          }} />)}
      </div>
      <p>{result.start_m.toFixed(2)}–{result.end_m.toFixed(2)} m along the pipe</p>
      <div className="repeat-players">
        {street.videoUrl && <PassVideo url={street.videoUrl} title="Original flagged stretch"
          start={result.original_start_sec} end={result.original_end_sec} />}
        {repeat && span && <PassVideo key={`${repeat.id}-${selected}`} url={repeat.video_url}
          title="Repeat-pass footage" start={span.start_sec} end={span.end_sec} />}
      </div>
      {result.verified_at ? <p role="status">Repeat pass verified</p> :
        <button className="btn berry" disabled={!result.complete || busy} onClick={() => void compare(true)}>
          Verify repeat pass
        </button>}
    </>}
  </section>
}

function PassVideo({ url, title, start, end }: { url: string; title: string; start: number; end: number }) {
  return <div><p>{title} · {start.toFixed(2)}–{end.toFixed(2)} s</p>
    <video controls preload="metadata" aria-label={title} src={mediaUrl(url)}
      onLoadedMetadata={event => { event.currentTarget.currentTime = start }}
      onPlay={event => {
        const video = event.currentTarget
        if (video.currentTime < start || video.currentTime >= end) video.currentTime = start
      }}
      onTimeUpdate={event => {
        if (event.currentTarget.currentTime >= end) event.currentTarget.pause()
      }} />
  </div>
}
