from functools import wraps

from flask import abort


def current_user_is_admin() -> bool:
    return False


def require_admin(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user_is_admin():
            abort(403)
        return view(*args, **kwargs)

    return wrapped
