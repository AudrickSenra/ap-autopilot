export function KpiCard({ value, label, trend }) {
  return (
    <div className="kpi-card">
      <div className="kpi-value">{value}</div>
      <div className="kpi-label">{label}</div>
      {trend && <div style={{ fontSize: '0.8rem', color: '#16a34a', marginTop: '0.25rem' }}>{trend}</div>}
    </div>
  );
}
