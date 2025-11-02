"""bootstrap schema from schema.sql"""
from __future__ import annotations
from pathlib import Path
from alembic import op

# revision identifiers, used by Alembic.
revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    # schema.sql лежит на уровень выше migrations/
    schema_path = Path(__file__).resolve().parents[2] / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")
    # Выполняем одним пакетом (psycopg2 понимает многостейтмент)
    op.execute(sql)

def downgrade():
    # На откат: удалим созданные таблицы (в безопасном порядке)
    op.execute("""
        DROP TABLE IF EXISTS summary CASCADE;
        DROP TABLE IF EXISTS job CASCADE;
        DROP TABLE IF EXISTS memory CASCADE;
        DROP TABLE IF EXISTS persona CASCADE;
        DROP TABLE IF EXISTS attachment CASCADE;
        DROP TABLE IF EXISTS message_p_default CASCADE;
        DROP TABLE IF EXISTS message CASCADE;
        DROP TABLE IF EXISTS chat_member CASCADE;
        DROP TABLE IF EXISTS chat CASCADE;
        DROP TABLE IF EXISTS app_user CASCADE;
    """)
