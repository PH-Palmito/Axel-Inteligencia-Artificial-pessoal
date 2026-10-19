from threading import local

import requests

_state = local()


def cloud_session() -> requests.Session:
    """Reuse cloud connections without sharing mutable sessions across threads."""
    session = getattr(_state, "session", None)
    if session is None:
        session = requests.Session()
        session.trust_env = False
        _state.session = session
    return session
