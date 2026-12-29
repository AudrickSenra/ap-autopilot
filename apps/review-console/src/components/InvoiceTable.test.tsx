import { describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { InvoiceTable } from './InvoiceTable';

function renderWithRouter(ui) {
  return render(<MemoryRouter>{ui}</MemoryRouter>);
}

describe('InvoiceTable', () => {
  const invoices = [
    {
      id: 'inv-1',
      status: 'NEEDS_REVIEW',
      invoice_number: 'INV-001',
      vendor_name_raw: 'Acme Inc.',
      po_number: 'PO-001',
      total_cents: 10000,
      extraction_confidence: 0.85,
    },
    {
      id: 'inv-2',
      status: 'POSTED',
      invoice_number: 'INV-002',
      vendor_name_raw: 'Globex',
      po_number: 'PO-002',
      total_cents: 20000,
      extraction_confidence: 0.97,
    },
  ];

  it('renders all invoices', () => {
    renderWithRouter(<InvoiceTable invoices={invoices} />);
    expect(screen.getByText('INV-001')).toBeInTheDocument();
    expect(screen.getByText('INV-002')).toBeInTheDocument();
    expect(screen.getByText(/needs review/i)).toBeInTheDocument();
    expect(screen.getByText(/posted/i)).toBeInTheDocument();
  });

  it('shows approve/reject buttons only for NEEDS_REVIEW', () => {
    const onStatusChange = vi.fn();
    renderWithRouter(<InvoiceTable invoices={invoices} onStatusChange={onStatusChange} />);
    expect(screen.getByText(/approve/i)).toBeInTheDocument();
    expect(screen.getByText(/reject/i)).toBeInTheDocument();
    // The POSTED row should not have approve/reject buttons
    const rows = screen.getAllByRole('row');
    expect(rows[2].textContent).not.toContain('Approve');
  });

  it('calls onStatusChange when approving', () => {
    const onStatusChange = vi.fn();
    renderWithRouter(<InvoiceTable invoices={invoices} onStatusChange={onStatusChange} />);
    fireEvent.click(screen.getByText(/approve/i));
    expect(onStatusChange).toHaveBeenCalledWith('inv-1', 'approve');
  });

  it('shows empty state when no invoices', () => {
    render(<InvoiceTable invoices={[]} />);
    expect(screen.getByText('No invoices found.')).toBeInTheDocument();
  });
});
