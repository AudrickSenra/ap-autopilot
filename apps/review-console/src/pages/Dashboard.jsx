import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { KpiCard } from '../components/KpiCard';

export default function Dashboard() {
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.getMetrics()
      .then(({ data }) => setMetrics(data))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="loading">Loading dashboard…</div>;
  }
  if (error) {
    return <div className="error-banner">Error loading dashboard: {error}</div>;
  }

  const counts = metrics?.counts_by_status || {};
  const total = metrics?.total_invoices || 0;
  const stp = metrics?.straight_through_rate != null ? (metrics.straight_through_rate * 100).toFixed(1) : '0.0';
  const posted = counts.POSTED || 0;
  const needsReview = counts.NEEDS_REVIEW || 0;
  const rejected = counts.REJECTED || 0;
  const failed = counts.FAILED || 0;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Dashboard</h1>
          <p className="page-subtitle">Accounts Payable automation metrics and exception overview.</p>
        </div>
        <Link to="/invoices" className="btn btn--primary">
          Go to Invoices
        </Link>
      </div>

      <div className="kpi-grid">
        <KpiCard value={total} label="Total invoices" />
        <KpiCard value={stp + '%'} label="Straight-through rate" />
        <KpiCard value={posted} label="Posted to ERP" />
        <KpiCard value={needsReview} label="Needs review" trend={needsReview > 0 ? 'Requires attention' : 'All clear'} />
        <KpiCard value={rejected} label="Rejected" />
        <KpiCard value={failed} label="Failed" />
      </div>

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">Exceptions by reason</h2>
        </div>
        <div className="card-body">
          {metrics?.exception_reasons && metrics.exception_reasons.length > 0 ? (
            <table className="table">
              <thead>
                <tr>
                  <th>Reason</th>
                  <th>Count</th>
                </tr>
              </thead>
              <tbody>
                {metrics.exception_reasons.map((r) => (
                  <tr key={r.code}>
                    <td>{r.code.replace(/_/g, ' ')}</td>
                    <td>{r.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p style={{ color: '#6b7280', fontSize: '0.9rem' }}>No exception reasons recorded yet.</p>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">Status distribution</h2>
        </div>
        <div className="card-body">
          <table className="table">
            <thead>
              <tr>
                <th>Status</th>
                <th>Count</th>
                <th>Share</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(counts).map(([status, count]) => (
                <tr key={status}>
                  <td>{status.replace(/_/g, ' ')}</td>
                  <td>{count}</td>
                  <td>{total > 0 ? ((count / total) * 100).toFixed(1) + '%' : '0.0%'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
