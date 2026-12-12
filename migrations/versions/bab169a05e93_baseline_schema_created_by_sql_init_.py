"""baseline: base schema and seed data

Creates fx_rates, custodians and holdings in their final shape (the result of
the former sql/ init scripts) plus seed rows. Databases created before this
change were stamped at this revision and do not re-run it.
Revision ID: bab169a05e93
Revises:
Create Date: 2026-12-07 08:45:37.984236

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "bab169a05e93"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the base schema and seed data (formerly sql/ init scripts)."""
    op.execute("""
        CREATE TABLE fx_rates (
            currency     CHAR(3) PRIMARY KEY,
            rate_to_eur  NUMERIC(20, 8) NOT NULL
        );

        CREATE TABLE custodians (
            id           INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            name         TEXT NOT NULL UNIQUE,
            agent_email  TEXT
        );

        CREATE TABLE holdings (
            isin            CHAR(12)       NOT NULL,
            quantity        NUMERIC(20, 6) NOT NULL,
            price           NUMERIC(20, 6) NOT NULL,
            currency        CHAR(3)        NOT NULL,
            custodian_id    INTEGER        NOT NULL,
            valuation_date  DATE           NOT NULL,
            CONSTRAINT holdings_pkey
                PRIMARY KEY (custodian_id, isin, valuation_date),
            CONSTRAINT holdings_price_positive CHECK (price > 0),
            CONSTRAINT holdings_isin_format
                CHECK (isin ~ '^[A-Z]{2}[A-Z0-9]{9}[0-9]$'),
            CONSTRAINT holdings_currency_fk
                FOREIGN KEY (currency) REFERENCES fx_rates (currency),
            CONSTRAINT holdings_custodian_fk
                FOREIGN KEY (custodian_id) REFERENCES custodians (id)
        );

        INSERT INTO fx_rates (currency, rate_to_eur) VALUES
            ('USD', 0.92), ('EUR', 1.00), ('GBP', 1.17);

        INSERT INTO custodians (name) VALUES
            ('Pershing'), ('Citi'), ('BNY');
    """)


def downgrade() -> None:
    """Drop the base schema."""
    op.execute("""
        DROP TABLE holdings;
        DROP TABLE custodians;
        DROP TABLE fx_rates;
    """)
