import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { InvoiceTable } from '../components/InvoiceTable';

export default function Invoices() {
  const [invoices, setInvoices] = useState([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    loadInvoices();
  }, [statusFilter]);

  async function loadInvoices() {
    setLoading(true);
    try {
      const params = {};
      if (statusFilter) params.status = statusFilter;
      const { data } = await api.listInvoices(params);
      setInvoices(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleStatusChange(id, action) {
    const reviewer = window.prompt('Reviewer name:', 'ap-reviewer');
    if (!reviewer) return;
    const comment = window.prompt('Comment (optional):', '');
    try {
      await api.recordDecision(id, { action, reviewer, comment: comment || null });
      loadInvoices();
    } catch (err) {
      alert('Failed to record decision: ' + err.message);
    }
  }

  if (loading) {
    return <div className="loading">Loading invoices…</div>;
  }
  if (error) {
    return <div className="error-banner">Error loading invoices: {error}</div>;
  }

  const needsReviewCount = invoices.filter((i) => i.status === 'NEEDS_REVIEW').length;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Invoices</h1>
          <p className="page-subtitle">
            Review queue — {needsReviewCount} invoice{needsReviewCount !== 1 ? 's' : ''} need{needsReviewCount !== 1 ? 's' : ''} attention.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          <select
            className="form-input"
            style={{ width: 'auto', maxWidth: '200px' }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">All statuses</option>
            <option value="PROCESSING">Processing</option>
            <option value="NEEDS_REVIEW">Needs review</option>
            <option value="AUTO_APPROVED">Auto-approved</option>
            <option value="POSTED">Posted</option>
            <option value="REJECTED">Rejected</option>
            <option value="FAILED">Failed</option>
          </select>
        </div>
      </div>

      <div className="card">
        <div className="card-body">
          <InvoiceTable invoices={invoices} onStatusChange={handleStatusChange} />
        </div>
      </div>
    </div>
  );
}
