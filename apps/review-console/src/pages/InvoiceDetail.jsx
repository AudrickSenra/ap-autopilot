import { useEffect, useState } from 'react';
import { Link, useParams, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { AuditTimeline } from '../components/AuditTimeline';

export default function InvoiceDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [invoice, setInvoice] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getInvoice(id)
      .then(({ data }) => setInvoice(data))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [id]);

  async function handleDecision(action) {
    const reviewer = window.prompt('Reviewer name:', 'ap-reviewer');
    if (!reviewer) return;
    const comment = window.prompt('Comment (optional):', '');
    setSaving(true);
    try {
      await api.recordDecision(id, { action, reviewer, comment: comment || null });
      navigate('/invoices');
    } catch (err) {
      alert('Failed to record decision: ' + err.message);
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return <div className="loading">Loading invoice…</div>;
  }
  if (error) {
    return (
      <div>
        <div className="error-banner">{error}</div>
        <Link to="/invoices" className="btn btn--primary">Back to invoices</Link>
      </div>
    );
  }

  const canDecide = invoice.status === 'NEEDS_REVIEW';

  return (
    <div>
      <div className="page-header">
        <Link to="/invoices" className="btn btn--ghost">← Back</Link>
        <div>
          <h1 className="page-title">Invoice {invoice.invoice_number}</h1>
          <p className="page-subtitle">
            <span className={`badge ${invoice.status === 'NEEDS_REVIEW' ? 'badge--needs-review' : 'badge--posted'}`}>
              {invoice.status.replace(/_/g, ' ')}
            </span>
          </p>
        </div>
        {canDecide && (
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button
              className="btn btn--success"
              onClick={() => handleDecision('approve')}
              disabled={saving}
            >
              Approve
            </button>
            <button
              className="btn btn--danger"
              onClick={() => handleDecision('reject')}
              disabled={saving}
            >
              Reject
            </button>
          </div>
        )}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
        <div className="card">
          <div className="card-header"><h2 className="card-title">Extracted fields</h2></div>
          <div className="card-body">
            <table className="table" style={{ fontSize: '0.9rem' }}>
              <tbody>
                <tr><td>Vendor</td><td>{invoice.vendor_name_raw || '—'}</td></tr>
                <tr><td>Vendor ID</td><td>{invoice.vendor_id || '—'}</td></tr>
                <tr><td>Invoice number</td><td>{invoice.invoice_number || '—'}</td></tr>
                <tr><td>Purchase order</td><td>{invoice.po_number || '—'}</td></tr>
                <tr><td>Invoice date</td><td>{invoice.invoice_date || '—'}</td></tr>
                <tr><td>Due date</td><td>{invoice.due_date || '—'}</td></tr>
                <tr><td>Currency</td><td>{invoice.currency || '—'}</td></tr>
                <tr><td>Subtotal</td><td>{invoice.subtotal_cents != null ? `$${(invoice.subtotal_cents / 100).toFixed(2)}` : '—'}</td></tr>
                <tr><td>Tax</td><td>{invoice.tax_cents != null ? `$${(invoice.tax_cents / 100).toFixed(2)}` : '—'}</td></tr>
                <tr><td>Total</td><td>{invoice.total_cents != null ? `$${(invoice.total_cents / 100).toFixed(2)}` : '—'}</td></tr>
                <tr><td>Confidence</td><td>{invoice.extraction_confidence != null ? `${(invoice.extraction_confidence * 100).toFixed(0)}%` : '—'}</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-header"><h2 className="card-title">Validation & agent</h2></div>
          <div className="card-body">
            {(invoice.validation_results || []).length > 0 ? (
              <table className="table" style={{ fontSize: '0.85rem' }}>
                <thead>
                  <tr><th>Code</th><th>Message</th><th>Field</th></tr>
                </thead>
                <tbody>
                  {invoice.validation_results.map((r) => (
                    <tr key={r.code}>
                      <td>{r.code}</td>
                      <td>{r.message}</td>
                      <td>{r.field || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p style={{ color: '#16a34a', fontSize: '0.9rem' }}>No validation issues.</p>
            )}
            <div style={{ marginTop: '1rem' }}>
              <div style={{ fontSize: '0.8rem', fontWeight: '700', color: '#6b7280', textTransform: 'uppercase' }}>Agent rationale</div>
              <p style={{ fontSize: '0.9rem', color: '#374151' }}>{invoice.agent_assessment?.rationale || '—'}</p>
            </div>
          </div>
        </div>
      </div>

      {(invoice.line_items || []).length > 0 && (
        <div className="card" style={{ marginTop: '1rem' }}>
          <div className="card-header"><h2 className="card-title">Line items</h2></div>
          <div className="card-body">
            <table className="table" style={{ fontSize: '0.9rem' }}>
              <thead>
                <tr>
                  <th>Description</th>
                  <th>Qty</th>
                  <th>Unit price</th>
                  <th>Amount</th>
                </tr>
              </thead>
              <tbody>
                {invoice.line_items.map((item, i) => (
                  <tr key={i}>
                    <td>{item.description}</td>
                    <td>{item.quantity}</td>
                    <td>${(item.unit_price_cents / 100).toFixed(2)}</td>
                    <td>${(item.amount_cents / 100).toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card" style={{ marginTop: '1rem' }}>
        <div className="card-header"><h2 className="card-title">Audit timeline</h2></div>
        <div className="card-body">
          <AuditTimeline events={invoice.audit_events || []} />
        </div>
      </div>
    </div>
  );
}
