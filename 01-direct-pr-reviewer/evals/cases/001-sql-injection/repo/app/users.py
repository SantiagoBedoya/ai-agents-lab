def get_user_by_email(conn, email):
    cursor = conn.cursor()
    query = f"SELECT id, email FROM users WHERE email = '{email}'"
    cursor.execute(query)
    return cursor.fetchone()
