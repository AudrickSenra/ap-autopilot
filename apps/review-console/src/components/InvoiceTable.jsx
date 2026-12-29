import { Link } from 'react-router-dom';

const STATUS_BADGE = {
  PROCESSING: 'badge--processing',
  AUTO_APPROVED: 'badge--auto-approved',
  NEEDS_REVIEW: 'badge--needs-review',
  APPROVED_PENDING_POSTING: 'badge--approved-pending',
  POSTED: 'badge--posted',
  REJECTED: 'badge--rejected',
  FAILED: 'badge--failed',
};

export function InvoiceTable({ invoices, onStatusChange }) {
  if (invoices.length === 0) {
    return (
      <div className="empty-state">
        <p style={{ fontSize: '1.1rem', color: '#6b7280' }}>No invoices found.</p>
      </div>
    );
  }

  return (
    <table className="table">
      <thead>
        <tr>
          <th>ID</th>
          <th>Invoice</th>
          <th>Vendor</th>
          <th>PO</th>
          <th>Total</th>
          <th>Status</th>
          <th>Confidence</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        {invoices.map((inv) => (
          <tr key={inv.id}>
            <td>
              <code style={{ fontSize: '0.8rem', color: '#6b7280' }}>{inv.id.slice(0, 8)}…</code>
            </td>
            <td>
              <Link to={`/invoices/${inv.id}`}>{inv.invoice_number || '—'}</Link>
            </td>
            <td>{inv.vendor_name_raw || inv.vendor_id || '—'}</td>
            <td>{inv.po_number || '—'}</td>
            <td>
              {inv.total_cents != null ? (
                <span className="money">${(inv.total_cents / 100).toFixed(2)}</span>
              ) : (
                <span style={{ color: '#9ca3af' }}>—</span>
              )}
            </td>
            <td>
              <span className={`badge ${STATUS_BADGE[inv.status] || 'badge--processing'}`}>
                {inv.status.replace(/_/g, ' ')}
              </span>
            </td>
            <td>
              {inv.extraction_confidence != null
                ? `${(inv.extraction_confidence * 100).toFixed(0)}%`
                : '—'}
            </td>
            <td>
              {inv.status === 'NEEDS_REVIEW' && onStatusChange ? (
                <div className="btn-group">
                  <button
                    className="btn btn--success btn--ghost"
                    onClick={() => onStatusChange(inv.id, 'approve')}
                  >
                    Approve
                  </button>
                  <button
                    className="btn btn--danger btn--ghost"
                    onClick={() => onStatusChange(inv.id, 'reject')}
                  >
                    Reject
                  </button>
                </div>
              ) : (
                <Link to={`/invoices/${inv.id}`} className="btn btn--ghost" style={{ padding: '0.25rem 0.5rem', fontSize: '0.8rem' }}>
                  View
                </Link>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
