export function AuditTimeline({ events = [] }) {
  const sorted = [...events].sort((a, b) => {
    const da = new Date(a.created_at || 0).getTime();
    const db = new Date(b.created_at || 0).getTime();
    return db - da;
  });

  if (sorted.length === 0) {
    return (
      <div className="empty-state" style={{ padding: '1rem' }}>
        <p style={{ color: '#6b7280', fontSize: '0.9rem' }}>No audit events yet.</p>
      </div>
    );
  }

  return (
    <div className="audit-timeline" data-testid="audit-timeline">
      {sorted.map((event) => (
        <div key={event.id} className="audit-event">
          <div className="audit-event-time">
            {new Date(event.created_at).toLocaleString()}
          </div>
          <div className="audit-event-body">
            <div className="audit-event-type">
              {event.event_type.replace(/_/g, ' ')}
              <span className="audit-event-actor">· {event.actor}</span>
            </div>
            <div className="audit-event-payload">
              {typeof event.payload === 'object'
                ? JSON.stringify(event.payload, null, 2)
                : String(event.payload)}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
