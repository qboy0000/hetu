"""Separate contact email from the login username."""

from alembic import op
import sqlalchemy as sa

revision = "b8c9d0e1f2a3"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = sa.inspect(op.get_bind()).get_columns("user")
    if any(column["name"] == "email" for column in columns):
        return

    op.add_column("user", sa.Column("email", sa.String(254), nullable=True))
    users = sa.table("user", sa.column("username"), sa.column("email"))
    op.execute(
        users.update()
        .where(users.c.username.like("_%@_%._%"))
        .values(email=users.c.username)
    )


def downgrade() -> None:
    op.drop_column("user", "email")
