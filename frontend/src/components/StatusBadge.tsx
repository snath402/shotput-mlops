const LABELS: Record<string, string> = {
  available: 'Available',
  qualified: 'Qualified',
  insufficient_evidence: 'Insufficient evidence',
  unavailable: 'Unavailable',
}

// One colour language for every quality status in the app.
export default function StatusBadge({ status, reason }: { status: string; reason?: string }) {
  return (
    <span className={`badge badge-${status}`} title={reason}>
      {LABELS[status] ?? status}
    </span>
  )
}