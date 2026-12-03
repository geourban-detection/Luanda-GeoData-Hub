from sqlalchemy import create_engine

from app.catalog.postgres_models import Base


def test_postgres_model_metadata_creates_sqlite_schema(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'catalog-test.sqlite3'}")
    with engine.begin() as connection:
        Base.metadata.create_all(connection)

    table_names = set(Base.metadata.tables)
    assert table_names == {
        "scenes",
        "acquisitions",
        "composites",
        "composite_scenes",
        "analyses",
    }
