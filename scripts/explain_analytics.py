from app.db.database import engine
from app.repositories.sqlalchemy_analytics_repository import analytics_queries


def main() -> None:
    with engine.connect() as connection:
        for name, query in analytics_queries().items():
            sql = str(query.compile(dialect=connection.dialect, compile_kwargs={"literal_binds": True}))
            print(f"\n{name}\n{sql}")
            for row in connection.exec_driver_sql(f"EXPLAIN QUERY PLAN {sql}"):
                print(f"  {row[3]}")


if __name__ == "__main__":
    main()
