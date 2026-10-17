"""projects.description / projects.target_date — collected by the New Project
form (Module: project setup) so a project carries more than just a title.

Revision ID: 0006
Revises: 0005
Create Date: 2026-08-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("projects", sa.Column("target_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "target_date")
    op.drop_column("projects", "description")
