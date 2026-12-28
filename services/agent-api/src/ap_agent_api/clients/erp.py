"""Client for the ERP Simulator (Node.js/Express).

The Agent API posts approved bills to the ERP Simulator and looks up existing
bills for duplicate detection. All calls require the ERP API key.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx


class ERPClientError(RuntimeError):
    """Raised when the ERP Simulator returns an error or is unreachable."""


@dataclass(frozen=True)
class ERPBillResult:
    bill_id: str
    idempotent_replay: bool
    po_number: str
    po_status: str
    remaining_cents: int


class ERPClient:
    """Thin HTTP client for the ERP Simulator bill/notification APIs."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_seconds: float = 10.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self._client = httpx.Client(base_url=self.base_url, timeout=timeout_seconds)

    def close(self) -> None:
        self._client.close()

    def _headers(self, *, idempotency_key: str | None = None) -> dict[str, str]:
        headers = {"X-API-Key": self.api_key}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def find_bill(
        self,
        vendor_id: str,
        invoice_number: str,
    ) -> list[dict[str, Any]]:
        """Return existing bills for a vendor + invoice number (case-insensitive)."""
        try:
            response = self._client.get(
                "/api/bills",
                params={"vendor_id": vendor_id, "invoice_number": invoice_number},
                headers=self._headers(),
            )
        except httpx.RequestError as exc:
            raise ERPClientError(f"ERP Simulator unreachable: {exc}") from exc
        if response.status_code >= 400:
            raise ERPClientError(
                f"ERP Simulator error {response.status_code}: {response.text}"
            )
        return response.json().get("data", [])

    def post_bill(
        self,
        *,
        idempotency_key: str,
        vendor_id: str,
        invoice_number: str,
        invoice_date: str | None,
        due_date: str | None,
        currency: str,
        po_number: str,
        line_items: list[dict[str, Any]],
        subtotal_cents: int,
        tax_cents: int,
        total_cents: int,
        source_invoice_id: str | None = None,
    ) -> ERPBillResult:
        """Post a bill to the ERP Simulator.

        Returns an ERPBillResult on 201/200. Raises ERPClientError on failure.
        """
        payload: dict[str, Any] = {
            "vendor_id": vendor_id,
            "invoice_number": invoice_number,
            "invoice_date": invoice_date,
            "due_date": due_date,
            "currency": currency,
            "po_number": po_number,
            "line_items": line_items,
            "subtotal_cents": subtotal_cents,
            "tax_cents": tax_cents,
            "total_cents": total_cents,
            "source_invoice_id": source_invoice_id,
        }
        try:
            response = self._client.post(
                "/api/bills",
                json=payload,
                headers=self._headers(idempotency_key=idempotency_key),
            )
        except httpx.RequestError as exc:
            raise ERPClientError(f"ERP Simulator unreachable: {exc}") from exc

        if response.status_code == 409:
            body = response.json()
            code = body.get("error", {}).get("code", "ERP_ERROR")
            message = body.get("error", {}).get("message", "ERP rejected the bill.")
            raise ERPClientError(f"{code}: {message}")
        if response.status_code >= 400:
            raise ERPClientError(
                f"ERP Simulator error {response.status_code}: {response.text}"
            )

        data = response.json().get("data", {})
        bill = data.get("bill", {})
        po = data.get("purchase_order", {})
        return ERPBillResult(
            bill_id=bill.get("id", ""),
            idempotent_replay=response.json().get("meta", {}).get(
                "idempotent_replay", False
            ),
            po_number=po.get("po_number", po_number),
            po_status=po.get("status", "unknown"),
            remaining_cents=po.get("remaining_cents", 0),
        )

    def record_notification(
        self,
        *,
        type: str = "INFO",
        invoice_id: str | None = None,
        recipient: str = "ap-team",
        subject: str,
        message: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Record a notification in the ERP outbox (used for review requests/alerts)."""
        payload: dict[str, Any] = {
            "type": type,
            "invoice_id": invoice_id,
            "recipient": recipient,
            "subject": subject,
            "message": message,
            "metadata": metadata or {},
        }
        try:
            response = self._client.post(
                "/api/notifications",
                json=payload,
                headers=self._headers(),
            )
        except httpx.RequestError as exc:
            raise ERPClientError(f"ERP Simulator unreachable: {exc}") from exc
        if response.status_code >= 400:
            raise ERPClientError(
                f"ERP Simulator error {response.status_code}: {response.text}"
            )
        return response.json().get("data", {})
