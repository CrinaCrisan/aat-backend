"""reguli demo: blocaje, disponibilitate copii, compatibilitate, grupuri, corecții

Revision ID: a1b2c3d4e5f6
Revises: 6e68748beddc
Create Date: 2026-12-12 21:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "6e68748beddc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # norme terapeut
    op.add_column("users", sa.Column("contract_hours_per_day", sa.Float(), nullable=True))
    op.add_column("users", sa.Column("therapy_hours_per_day", sa.Float(), nullable=True))

    # terapeutul inițial al programării
    op.add_column("appointments", sa.Column("original_therapist_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_appointments_original_therapist", "appointments", "users",
                          ["original_therapist_id"], ["id"])

    # corecții cu istoric
    op.add_column("sessions", sa.Column("start_real_recorded", sa.DateTime(timezone=True), nullable=True))
    op.add_column("sessions", sa.Column("end_real_recorded", sa.DateTime(timezone=True), nullable=True))
    op.add_column("sessions", sa.Column("correction_reason", sa.Text(), nullable=True))
    op.add_column("sessions", sa.Column("corrected_by", sa.Integer(), nullable=True))
    op.add_column("sessions", sa.Column("corrected_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_sessions_corrected_by", "sessions", "users", ["corrected_by"], ["id"])

    op.add_column("exceptions", sa.Column("resolution_note", sa.Text(), nullable=True))

    op.create_table(
        "therapist_blocks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("therapist_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("needs_clarification", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source", sa.String(length=30), nullable=True),
        sa.ForeignKeyConstraint(["therapist_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_therapist_blocks_therapist_id"), "therapist_blocks", ["therapist_id"])

    op.create_table(
        "child_availability",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("child_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.ForeignKeyConstraint(["child_id"], ["children.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_child_availability_child_id"), "child_availability", ["child_id"])

    op.create_table(
        "therapist_children",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("therapist_id", sa.Integer(), nullable=False),
        sa.Column("child_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["child_id"], ["children.id"]),
        sa.ForeignKeyConstraint(["therapist_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("therapist_id", "child_id"),
    )
    op.create_index(op.f("ix_therapist_children_therapist_id"), "therapist_children", ["therapist_id"])
    op.create_index(op.f("ix_therapist_children_child_id"), "therapist_children", ["child_id"])

    op.create_table(
        "forbidden_pairs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("child_a_id", sa.Integer(), nullable=False),
        sa.Column("child_b_id", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["child_a_id"], ["children.id"]),
        sa.ForeignKeyConstraint(["child_b_id"], ["children.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("child_a_id", "child_b_id"),
    )

    op.create_table(
        "day_overrides",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("as_weekday", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("date"),
    )

    op.create_table(
        "group_therapists",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("therapist_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["therapist_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "therapist_id"),
    )
    op.create_index(op.f("ix_group_therapists_group_id"), "group_therapists", ["group_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_group_therapists_group_id"), table_name="group_therapists")
    op.drop_table("group_therapists")
    op.drop_table("day_overrides")
    op.drop_table("forbidden_pairs")
    op.drop_index(op.f("ix_therapist_children_child_id"), table_name="therapist_children")
    op.drop_index(op.f("ix_therapist_children_therapist_id"), table_name="therapist_children")
    op.drop_table("therapist_children")
    op.drop_index(op.f("ix_child_availability_child_id"), table_name="child_availability")
    op.drop_table("child_availability")
    op.drop_index(op.f("ix_therapist_blocks_therapist_id"), table_name="therapist_blocks")
    op.drop_table("therapist_blocks")
    op.drop_column("exceptions", "resolution_note")
    op.drop_constraint("fk_sessions_corrected_by", "sessions", type_="foreignkey")
    for col in ("corrected_at", "corrected_by", "correction_reason", "end_real_recorded",
                "start_real_recorded"):
        op.drop_column("sessions", col)
    op.drop_constraint("fk_appointments_original_therapist", "appointments", type_="foreignkey")
    op.drop_column("appointments", "original_therapist_id")
    op.drop_column("users", "therapy_hours_per_day")
    op.drop_column("users", "contract_hours_per_day")
