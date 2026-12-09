"""One REST weight budget for coroutines and worker threads (review round 2: live calls bypassed it)."""
import asyncio
import threading
import time

from botterter.adapters.ratelimit import WeightLimiter


def test_threads_and_coroutines_draw_from_one_bucket():
    lim = WeightLimiter(600)                 # 10 weight per second, 600 to start
    lim.acquire_blocking(590)                # a worker thread (the live client) takes most of it
    t0 = time.monotonic()

    async def coro():
        await lim.acquire(30)                # needs ~2 s of refill
    asyncio.run(coro())
    assert time.monotonic() - t0 >= 1.5


def test_blocking_acquire_waits_in_a_thread():
    lim = WeightLimiter(1200)                # 20 per second
    lim.acquire_blocking(1200)
    done = []
    th = threading.Thread(target=lambda: (lim.acquire_blocking(10), done.append(time.monotonic())))
    t0 = time.monotonic()
    th.start()
    th.join(5)
    assert done and done[0] - t0 >= 0.4
