from e2b_desktop import Sandbox
from e2b_desktop.main import _VNCServer

from app.core.config import settings


def connect_desktop(sandbox_id: str, *, timeout: int | None = None) -> Sandbox:
    """Reconnect to a desktop sandbox and restore its stream helper.

    E2B Desktop 2.5.0 inherits reconnect from the base SDK, which does not
    initialize the desktop-specific VNC helper.
    """
    sandbox = Sandbox._cls_connect_sandbox(
        sandbox_id,
        timeout=timeout,
        api_key=settings.e2b_api_key,
    )
    sandbox._display = ":0"
    sandbox._Sandbox__vnc_server = _VNCServer(sandbox)
    return sandbox


def pause_sandbox(sandbox_id: str) -> bool:
    return Sandbox._cls_pause(
        sandbox_id,
        keep_memory=True,
        api_key=settings.e2b_api_key,
    )


def kill_sandbox(sandbox_id: str) -> bool:
    return Sandbox._cls_kill(sandbox_id, api_key=settings.e2b_api_key)


def get_stream_url(sandbox_id: str) -> str:
    sandbox = connect_desktop(sandbox_id)
    try:
        sandbox.stream.start(require_auth=True)
    except RuntimeError as error:
        if "already running" not in str(error).lower():
            raise
        sandbox.stream.stop()
        sandbox.stream.start(require_auth=True)
    auth_key = sandbox.stream.get_auth_key()
    return sandbox.stream.get_url(auth_key=auth_key)
