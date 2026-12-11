'use client'

import { useEffect, useState, type FormEvent } from 'react'
import { apiUrl, flagVisibilityGap, getVisibility, importDistanceLog, mediaUrl } from '@/lib/api'
import type { Finding, Street } from '@/lib/data'
import type { Job, TimeRange, VisibilityGap, VisibilityScan } from '@/lib/types'
import RepeatPass from '@/components/RepeatPass'

const REASONS = { dark: 'Too dark', blurry: 'Blurry' }

function timecode(seconds: number) {
  const milliseconds = Math.max(0, Math.round(seconds * 1000))
  return `${String(Math.floor(milliseconds / 60_000)).padStart(2, '0')}:${(milliseconds % 60_000 / 1000).toFixed(3).padStart(6, '0')}`
}

function position(range: TimeRange, duration: number) {
  const left = range.start_sec / duration * 100
  return { left: `${Math.min(left, 99.9)}%`, width: `${Math.max(100 * (range.end_sec - range.start_sec) / duration, 0.15)}%` }
}

function rangeLabel(range: TimeRange) {
  return `${timecode(range.start_sec)} – ${timecode(range.end_sec)}`
}

function distanceLabel(gap: VisibilityGap) {
  if (gap.start_m == null || gap.end_m == null) return ''
  return `${gap.start_m.toFixed(2)} → ${gap.end_m.toFixed(2)} m`
}

export default function VisibilityTimeline({
  street, job, findings, onFinding,
}: {
  street: Street
  job: Job | null
  findings: Finding[]
  onFinding: (finding: Finding) => void
}) {
  const [scan, setScan] = useState<VisibilityScan | null | undefined>(undefined)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [importing, setImporting] = useState(false)
  const [showImport, setShowImport] = useState(false)
  const [error, setError] = useState('')
  const videoId = street.id
  const jobId = job?.id
  const jobStatus = job?.status
  const scanning = jobStatus === 'queued' || jobStatus === 'running'

  useEffect(() => {
    const controller = new AbortController()
    getVisibility(videoId, controller.signal)
      .then(result => {
        setScan(result)
        setSelectedId(current => result?.gaps.some(gap => gap.id === current) ? current : null)
        setError('')
      })
      .catch(() => {
        if (!controller.signal.aborted) setError('Could not load visibility results.')
      })
    return () => controller.abort()
  }, [videoId, jobId, jobStatus])

  async function update(gap: VisibilityGap) {
    setSaving(true)
    setError('')
    try {
      const saved = await flagVisibilityGap(videoId, gap)
      setScan(current => current && {
        ...current, gaps: current.gaps.map(item => item.id === saved.id ? { ...item, flagged_at: saved.flagged_at } : item),
      })
    } catch {
      setError('Could not save the reinspection flag. Try again.')
    } finally {
      setSaving(false)
    }
  }

  async function uploadLog(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setImporting(true)
    setError('')
    try {
      setScan(await importDistanceLog(videoId, new FormData(event.currentTarget)))
      setShowImport(false)
    } catch (failure) {
      const message = failure instanceof Error ? failure.message : ''
      try {
        setError(JSON.parse(message.slice(message.indexOf('{'))).detail || 'Could not import the camera log.')
      } catch {
        setError('Could not import the camera log.')
      }
    } finally {
      setImporting(false)
    }
  }

  const selected = scan?.gaps.find(gap => gap.id === selectedId)
  const flagged = scan?.gaps.filter(gap => gap.flagged_at).length ?? 0
  const duration = Math.max(scan?.duration_sec || 0, 0.001)
  const checked = scan?.coverage.reduce((seconds, span) => seconds + span.end_sec - span.start_sec, 0) ?? 0

  return (
    <section className="visibility-panel glass" aria-label="Visibility timeline">
      <div className="visibility-heading">
        <div>
          <h3>Visibility timeline</h3>
          {scan && <p>{scan.sample_count} frames sampled · {checked.toFixed(1)} s of {duration.toFixed(1)} s near a sample</p>}
        </div>
        {scan && <div className="visibility-actions">
          <button className="btn ghost" type="button" aria-expanded={showImport} onClick={() => setShowImport(!showImport)}>
            {scan.distance_log ? 'Replace camera log' : 'Import camera log'}
          </button>
          <a className="btn ghost" href={apiUrl(`/api/videos/${videoId}/reinspection.csv`)}>
            Download reinspection CSV{flagged > 0 ? ` (${flagged})` : ''}
          </a>
          {flagged > 0 && <a className="btn berry" href={apiUrl(`/api/videos/${videoId}/reinspection.zip`)}>
            Download offline handoff
          </a>}
        </div>}
      </div>

      {error && <p role="alert" className="visibility-error">{error}</p>}
      {scan?.distance_log && <p className="camera-log-summary">
        {scan.distance_log.pipe_id && `Pipe ${scan.distance_log.pipe_id} · `}
        {scan.distance_log.reading_count} distance readings · {scan.distance_log.filename}
        {scan.distance_log.is_demo && ' · Simulated demo log'}
      </p>}
      {showImport && <form className="camera-log-form" onSubmit={uploadLog}>
        <p>Use a CSV with <code>timestamp_sec</code> from the start of the video and <code>distance_m</code> from the camera log.</p>
        <label>Camera distance CSV <input type="file" name="file" accept=".csv,text/csv" required /></label>
        <label>Pipe ID <input name="pipe_id" maxLength={80} placeholder="Optional" /></label>
        <label><input name="is_demo" type="checkbox" value="true" /> Simulated demo readings</label>
        <button className="btn berry" type="submit" disabled={importing || scanning || saving}>
          {importing ? 'Importing…' : 'Save camera log'}
        </button>
      </form>}
      {scanning && <p role="status">Scanning visibility…</p>}
      {scan === undefined && !error && !scanning && <p>Loading visibility results…</p>}
      {scan === null && !scanning && <p>Run a scan to check this footage for visibility gaps.</p>}
      {scan && (
        <>
          <div className="visibility-lanes">
            <span>Visibility</span>
            <div className="visibility-track" data-testid="visibility-track">
              {scan.coverage.map(span => (
                <i key={span.start_sec} className="visibility-sampled" style={position(span, duration)} />
              ))}
              {scan.gaps.map(gap => (
                <button key={gap.id} type="button" className={`visibility-mark ${gap.reason}`}
                  style={position(gap, duration)}
                  aria-label={`${REASONS[gap.reason]} ${rangeLabel(gap)}`}
                  aria-pressed={selectedId === gap.id}
                  onClick={() => setSelectedId(gap.id)}>
                  {gap.flagged_at ? '✓' : ''}
                </button>
              ))}
            </div>
            <span>Defects</span>
            <div className="visibility-track defects">
              {findings.map(finding => finding.startSeconds != null && (
                <button key={finding.id} type="button" className="visibility-mark defect"
                  style={position({ start_sec: finding.startSeconds, end_sec: finding.endSeconds ?? finding.startSeconds }, duration)}
                  aria-label={`Review defect at ${finding.ts}`} onClick={() => onFinding(finding)} />
              ))}
            </div>
            <div className="visibility-axis" aria-hidden="true">
              {[0, 0.25, 0.5, 0.75, 1].map(fraction => <span key={fraction}>{timecode(duration * fraction)}</span>)}
            </div>
          </div>
          <div className="visibility-legend">
            <span><i className="sampled" /> Sampled</span>
            <span><i className="unverified" /> Away from samples</span>
            <span><i className="dark" /> Too dark</span>
            <span><i className="blurry" /> Blurry</span>
            <span><i className="defect" /> Candidate defect</span>
          </div>
          {scan.gaps.length === 0 && <p>No sustained dark or blurry intervals found in the sampled frames.</p>}
          {scan.gaps.length > 0 && (
            <div className="visibility-gap-list" aria-label="Visibility gaps">
              {scan.gaps.map(gap => (
                <button type="button" key={gap.id} className="btn ghost"
                  aria-pressed={selectedId === gap.id} onClick={() => setSelectedId(gap.id)}>
                  <i className={gap.reason} aria-hidden="true" />
                  {REASONS[gap.reason]} · {rangeLabel(gap)}{distanceLabel(gap) && ` · ${distanceLabel(gap)}`}{gap.flagged_at ? ' · Flagged' : ''}
                </button>
              ))}
            </div>
          )}
        </>
      )}
      {selected && (
        <div className="visibility-evidence" aria-label="Visibility gap evidence">
          <GapPlayer key={selected.id} gap={selected} street={street} />
          <div className="visibility-evidence-info">
            <div className="visibility-heading">
              <h4>{REASONS[selected.reason]}</h4>
              <button type="button" className="btn ghost" aria-label="Close gap evidence" onClick={() => setSelectedId(null)}>Close</button>
            </div>
            <p>{rangeLabel(selected)} · {selected.sample_count} supporting frames</p>
            {distanceLabel(selected) && <p className="visibility-distance">{distanceLabel(selected)} along the pipe</p>}
            <p>
              {selected.reason === 'dark'
                ? `Brightness at the 85th percentile: ${selected.luma_p85.toFixed(0)} / 255`
                : `Sharpness score: ${selected.sharpness.toFixed(1)}`}
              {' · '}Evidence at {timecode(selected.evidence_sec)}
              {selected.evidence_m != null && ` · ${selected.evidence_m.toFixed(2)} m`}
            </p>
            <button type="button" className="btn berry" disabled={saving || scanning || importing}
              onClick={() => void update(selected)}>
              {selected.flagged_at ? 'Remove reinspection flag' : 'Flag for reinspection'}
            </button>
            {selected.flagged_at && <p role="status">Flagged for reinspection</p>}
          </div>
        </div>
      )}
      {selected?.flagged_at && selected.start_m != null && selected.end_m != null && scan?.distance_log?.pipe_id &&
        <RepeatPass key={selected.id} street={street} gap={selected} />}
    </section>
  )
}

function GapPlayer({ gap, street }: { gap: VisibilityGap; street: Street }) {
  const start = Math.max(0, gap.start_sec - 0.35)
  const end = gap.end_sec + 0.35
  const poster = mediaUrl(`/files/frames/${street.id}/${String(gap.evidence_frame).padStart(8, '0')}.jpg`)

  if (!street.videoUrl) return <a href={poster} className="btn ghost">Open evidence frame</a>
  return (
    <video controls playsInline preload="metadata" poster={poster} src={mediaUrl(street.videoUrl)}
      aria-label="Visibility gap clip"
      onLoadedMetadata={event => { event.currentTarget.currentTime = start }}
      onPlay={event => {
        if (event.currentTarget.currentTime >= end || event.currentTarget.currentTime < start) {
          event.currentTarget.currentTime = start
        }
      }}
      onTimeUpdate={event => {
        if (event.currentTarget.currentTime >= end) event.currentTarget.pause()
      }}
    />
  )
}
