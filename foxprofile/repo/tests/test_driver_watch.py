import asyncio
from types import SimpleNamespace

from src.services.browser.driver_watch import driver_lost


def _context_with_transport(fut: asyncio.Future) -> SimpleNamespace:
    transport = SimpleNamespace(on_error_future=fut)
    return SimpleNamespace(
        _impl_obj=SimpleNamespace(_connection=SimpleNamespace(_transport=transport))
    )


def test_driver_lost_returns_when_transport_fails():
    async def go():
        fut = asyncio.get_running_loop().create_future()
        task = asyncio.create_task(driver_lost(_context_with_transport(fut)))
        await asyncio.sleep(0)
        assert not task.done()
        fut.set_exception(Exception("Connection closed while reading from the driver"))
        return await asyncio.wait_for(task, 1)

    assert "Connection closed" in asyncio.run(go())


def test_driver_lost_cancel_leaves_transport_future_alone():
    async def go():
        fut = asyncio.get_running_loop().create_future()
        task = asyncio.create_task(driver_lost(_context_with_transport(fut)))
        await asyncio.sleep(0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return fut.cancelled()

    assert asyncio.run(go()) is False


def test_driver_lost_probes_without_private_api():
    calls = {"n": 0}

    class Context:
        async def cookies(self, _url):
            calls["n"] += 1
            if calls["n"] >= 2:
                raise Exception("Connection closed while reading from the driver")
            return []

    reason = asyncio.run(asyncio.wait_for(driver_lost(Context(), probe_seconds=0.01), 1))
    assert "Connection closed" in reason and calls["n"] == 2
