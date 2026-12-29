import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { AuditTimeline } from './AuditTimeline';

describe('AuditTimeline', () => {
  it('renders events newest first', () => {
    const events = [
      { id: '1', event_type: 'received', actor: 'system', created_at: '2026-12-01T10:00:00Z', payload: { x: 1 } },
      { id: '2', event_type: 'auto_approved', actor: 'policy-engine', created_at: '2026-12-01T10:05:00Z', payload: { y: 2 } },
    ];
    render(<AuditTimeline events={events} />);
    expect(screen.getByText(/auto approved/i)).toBeInTheDocument();
    expect(screen.getByText(/received/i)).toBeInTheDocument();
    // Newest first: auto_approved should appear before received in the DOM
    const container = screen.getByTestId('audit-timeline')!.innerHTML;
    const autoApprovedPos = container.indexOf('auto approved');
    const receivedPos = container.indexOf('received');
    expect(autoApprovedPos).toBeGreaterThanOrEqual(0);
    expect(receivedPos).toBeGreaterThanOrEqual(0);
    expect(autoApprovedPos).toBeLessThan(receivedPos);
  });

  it('shows empty state when no events', () => {
    render(<AuditTimeline events={[]} />);
    expect(screen.getByText('No audit events yet.')).toBeInTheDocument();
  });
});
