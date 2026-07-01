from app.db import apply_migrations, connect


def main() -> None:
    conn = connect()
    try:
        apply_migrations(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
