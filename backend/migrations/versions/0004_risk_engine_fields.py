"""risk engine account fields

Revision ID: 0004_risk_engine_fields
Revises: 0003_market_reference
Create Date: 2026-11-29 15:30:00.000000

Adds the two account-level limits the Phase 6 risk engine needs:
``max_portfolio_exposure_pct`` and ``max_consecutive_losses``.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_risk_engine_fields"
down_revision: str | None = "0003_market_reference"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "account_settings",
        sa.Column(
            "max_portfolio_exposure_pct",
            sa.Float(),
            nullable=False,
            server_default=sa.text("100.0"),
        ),
    )
    op.add_column(
        "account_settings",
        sa.Column(
            "max_consecutive_losses",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("3"),
        ),
    )


def downgrade() -> None:
    op.drop_column("account_settings", "max_consecutive_losses")
    op.drop_column("account_settings", "max_portfolio_exposure_pct")
