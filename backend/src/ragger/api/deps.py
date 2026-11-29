from fastapi import Request

from ragger.app_state import AppState


def app_state(request: Request) -> AppState:
    state: AppState = request.app.state.ragger
    return state
