"""Persist social video reviews and index clips for platform folders."""

import sqlalchemy as sa
from alembic import op
from app.bookmark_sources import VIDEO_FOLDERS, bookmark_source, clip_identity

revision = "0007_video_reviews"
down_revision = "0006_source_categories"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("bookmarks", sa.Column("clip_identity", sa.Text))
    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            "SELECT id, normalized_url FROM bookmarks WHERE domain LIKE '%tiktok.com' OR domain LIKE '%instagram.com'"
        )
    )
    for batch in rows.partitions(500):
        clips = [
            {"id": item.id, "clip": clip}
            for item in batch
            if (clip := clip_identity(item.normalized_url))
        ]
        if clips:
            conn.execute(sa.text("UPDATE bookmarks SET clip_identity=:clip WHERE id=:id"), clips)
    for key in VIDEO_FOLDERS:
        source = bookmark_source(key)
        owners = sa.text(
            "SELECT user_id FROM bookmarks WHERE domain IN :hosts "
            "GROUP BY user_id HAVING COUNT(DISTINCT clip_identity) >= 5"
        ).bindparams(sa.bindparam("hosts", expanding=True))
        for uid in conn.execute(owners, {"hosts": source.domains}).scalars():
            params = {"uid": uid, "key": key, "name": source.name, "name_key": source.name.casefold()}
            if conn.scalar(
                sa.text("SELECT id FROM categories WHERE user_id=:uid AND site_key=:key"), params
            ):
                continue
            existing = conn.execute(
                sa.text("SELECT id, site_key FROM categories WHERE user_id=:uid AND name_key=:name_key"),
                params,
            ).first()
            if existing:
                if existing.site_key is None:
                    conn.execute(
                        sa.text("UPDATE categories SET site_key=:key WHERE id=:id"),
                        {"id": existing.id, "key": key},
                    )
            else:
                conn.execute(
                    sa.text(
                        "INSERT INTO categories (user_id, name, name_key, icon, color, created_at, site_key) "
                        "VALUES (:uid, :name, :name_key, 'folder', '#2563EB', CURRENT_TIMESTAMP, :key)"
                    ),
                    params,
                )
    op.create_table(
        "video_reviews",
        sa.Column(
            "bookmark_id",
            sa.Integer,
            sa.ForeignKey("bookmarks.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("token", sa.String(32), nullable=False, unique=True),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("summary", sa.Text),
        sa.Column("category_name", sa.String(80)),
        sa.Column("basis", sa.String(120)),
    )


def downgrade():
    op.drop_table("video_reviews")
    op.drop_column("bookmarks", "clip_identity")
