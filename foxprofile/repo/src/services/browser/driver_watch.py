"""Notice when the Playwright driver behind a browser context dies.

The driver is a Node process between the runner and the browser. When it crashes (seen with Playwright 1.62 on
Firefox: "Cannot read properties of undefined (reading '_getChildFrames')" during a navigation), the context never
emits "close": every later call fails with "Connection closed while reading from the driver" while the runner keeps
waiting, so FoxProfile shows the profile as running although nothing can control it. Both runners also wait on
driver_lost() and report BROWSER_CLOSED, so the launcher marks the profile stopped and the next launch starts clean.
"""

import asyncio

PROBE_SECONDS = 15.0


def _error_future(context: object) -> asyncio.Future | None:
    """The transport future Playwright fails when the driver's stdout closes (private API, checked defensively)."""
    impl = getattr(context, "_impl_obj", context)
    transport = getattr(getattr(impl, "_connection", None), "_transport", None)
    fut = getattr(transport, "on_error_future", None)
    return fut if isinstance(fut, asyncio.Future) else None


async def driver_lost(context: object, probe_seconds: float = PROBE_SECONDS) -> str:
    """Wait until the driver connection is gone; return the reason.

    Uses the transport's error future when Playwright exposes it, else probes the driver now and then."""
    fut = _error_future(context)
    if fut is not None:
        try:
            await asyncio.shield(fut)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # the driver stopped
            return str(e) or type(e).__name__
        return "Playwright driver stopped"
    while True:
        await asyncio.sleep(probe_seconds)
        try:
            await context.cookies("https://example.invalid")
        except Exception as e:
            if "connection closed" in str(e).lower():
                return str(e)
