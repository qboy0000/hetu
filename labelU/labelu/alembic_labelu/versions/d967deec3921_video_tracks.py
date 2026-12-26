"""Allow long video tracks in MySQL sample data and pre-annotations."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import LONGTEXT

revision = "d967deec3921"
down_revision = "b8c9d0e1f2a3"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    if conn.dialect.name != "mysql":
        return
    for table in ("task_sample", "task_pre_annotation"):
        column = next(c for c in sa.inspect(conn).get_columns(table) if c["name"] == "data")
        if not isinstance(column["type"], LONGTEXT):
            op.alter_column(table, "data", type_=LONGTEXT(), existing_nullable=column["nullable"],
                            existing_comment=column.get("comment"))


def downgrade():
    # Older versions can read LONGTEXT. Shrinking would truncate existing tracks.
    pass
