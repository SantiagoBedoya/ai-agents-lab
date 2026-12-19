class UserStore:
    def __init__(self):
        self._users = set()

    def delete(self, user_id: int) -> None:
        self._users.discard(user_id)


user_store = UserStore()
