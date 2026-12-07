"""Functional split of the huntproxy backend."""

import asyncio
import time
from hunt.constants import logger
from hunt.check_validation_helpers import CheckValidationHelpersMixin


class _ValidationContext:
    """Shared state for a single _validate_all run.

    Replaces the nonlocal-closure pattern so check_one can be a method
    instead of a nested function (which inflates cyclomatic complexity).
    """
    def __init__(self):
        self.ok_count = 0
        self.fail_count = 0
        self.new_count = 0
        self.confirmed_count = 0
        self.ctr = 0


class CheckValidationMixin(CheckValidationHelpersMixin):
    _SOCKS_PORTS = frozenset({1080, 10808, 9050, 4145})

    def _check_pair_timeout(self) -> float:
        """Hard cap for one _check_proxy/_check_ssl pair.

        Without it a single hung await (e.g. wait_closed on a dead
        connection) parks the worker inside the semaphore forever and
        starves every later sweep.  The slowest bounded path is the MITM
        multi-target probe (~3 targets x connect+handshake+TLS).
        """
        return max(180.0, self.effective_timeout * 12)

    def _detect_protocol(self, addr: str) -> str:
        try:
            p = int(addr.rsplit(":", 1)[1])
            if p in (1080, 10808, 9050):
                return "socks5"
            if p == 4145:
                return "socks4"
        except Exception:
            logger.debug("suppressed", exc_info=True)
        return "http"

    def _merge_check_results(self, results, addr: str) -> dict:
        http_r = results[0]
        ssl_r = results[1]
        if isinstance(http_r, Exception):
            ok, country, supports_connect, mitm_suspect, egress, listen, http_latency, cc, fast_fail = False, "", False, False, {}, {}, 0.0, "", False
        else:
            ok, country, supports_connect, mitm_suspect, egress, listen, http_latency, cc, fast_fail = http_r
        if isinstance(ssl_r, Exception):
            ssl_ok, ssl_country, ssl_cc, ssl_egress, ssl_latency, ssl_supports_connect = False, "", "", {}, 0.0, False
        else:
            ssl_ok, ssl_country, ssl_cc, ssl_egress, ssl_latency, ssl_supports_connect = ssl_r
        if not ok and ssl_ok:
            ok = True
            country = ssl_country
            cc = ssl_cc
            egress = ssl_egress
            http_latency = ssl_latency
            supports_connect = ssl_supports_connect
        elif ok and ssl_ok:
            if not egress and ssl_egress:
                egress = ssl_egress
            if not supports_connect and ssl_supports_connect:
                supports_connect = ssl_supports_connect
        if ok and not self._is_socks_addr(addr) and not supports_connect:
            ok = False
        fraud = results[2] if len(results) > 2 and isinstance(results[2], dict) else {}
        return {
            "ok": ok, "country": country, "supports_connect": supports_connect,
            "mitm_suspect": mitm_suspect, "egress": egress, "listen": listen,
            "http_latency": http_latency, "cc": cc, "fast_fail": fast_fail,
            "ssl_ok": ssl_ok, "ssl_egress": ssl_egress,
            "ssl_supports_connect": ssl_supports_connect,
            "fraud": fraud,
        }

    async def _validate_all(self, proxies: set):
        total = len(proxies)
        if total == 0:
            self._save_state()
            self._save_working_file()
            self._rating_updates_since_save = 0
            self._push_history()
            return
        sem = asyncio.Semaphore(self.parallel)
        lock = asyncio.Lock()
        ctx = _ValidationContext()
        self._fail_streak = 0
        self._check_streak = 0

        # Bounded worker pool: feed addresses through a queue instead of
        # spawning one asyncio.Task per proxy.  With tens of thousands of
        # proxies the former fans out that many coroutines at once (large
        # memory + scheduling cost) while only ``parallel`` ever run
        # concurrently anyway.  Workers pull from the queue until it drains;
        # one None sentinel per worker stops it once all real work is done.
        queue: "asyncio.Queue" = asyncio.Queue()
        for addr in proxies:
            queue.put_nowait(addr)
        for _ in range(max(1, self.parallel)):
            queue.put_nowait(None)

        processed = 0
        complete = asyncio.Event()

        async def worker():
            nonlocal processed
            while True:
                addr = await queue.get()
                try:
                    if addr is None:
                        return
                    await self._check_one(addr, sem, lock, ctx)
                    processed += 1
                    if processed >= total:
                        complete.set()
                finally:
                    queue.task_done()

        workers = [asyncio.ensure_future(worker()) for _ in range(max(1, self.parallel))]
        skip_task = asyncio.ensure_future(self._skip_event.wait())
        complete_task = asyncio.ensure_future(complete.wait())
        overall_timeout = total * (self.effective_timeout + 10) // max(1, self.parallel) + 60
        try:
            done, _pending = await asyncio.wait(
                {complete_task, skip_task}, timeout=overall_timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if skip_task in done and complete_task not in done:
                self._reset_skip()
                self._emit("Validation skipped by user", "warn")
            elif complete_task not in done:
                self._emit("Validation timed out, cancelling stuck tasks", "warn")
            else:
                skip_task.cancel()
        finally:
            # Workers must die with their run.  A worker that outlives the
            # validation (outer cancellation, e.g. hunt cancel) keeps the
            # run's semaphore permits and freezes every later sweep.
            for w in workers:
                w.cancel()
            for t in (skip_task, complete_task):
                if not t.done():
                    t.cancel()
            try:
                # Bounded: a worker stuck in an uncancellable await (e.g.
                # start_tls over a dying tunnel) must not wedge the caller —
                # the scheduler internet gate awaits this on every flap.
                await asyncio.wait(workers, timeout=10)
            except Exception:
                logger.debug("suppressed", exc_info=True)
        self._save_state()
        self._save_working_file()
        self._rating_updates_since_save = 0
        self._push_history()

    async def _check_one(self, addr: str, sem: asyncio.Semaphore, lock: asyncio.Lock, ctx: _ValidationContext):
        wid = ctx.ctr; ctx.ctr += 1
        counted = False
        _proto = self._detect_protocol(addr)
        self._active_checks[wid] = {"addr": addr, "step": "queued", "started": time.time(), "protocol": _proto}
        try:
            while True:
                if self._paused:
                    await self._pause_event.wait()
                if addr in self.blacklist:
                    if await self._handle_blacklisted(addr, lock, counted):
                        return
                self._active_checks[wid] = {"addr": addr, "step": "queued", "started": time.time(), "protocol": _proto}
                async with sem:
                    if self._internet_suspect:
                        await self._pause_event.wait()
                        continue
                    self._active_checks[wid] = {"addr": addr, "step": "connect", "started": time.time(), "protocol": _proto}
                    pair = asyncio.gather(
                        asyncio.create_task(self._check_proxy(addr)),
                        asyncio.create_task(self._check_ssl(addr)),
                        return_exceptions=True,
                    )
                    try:
                        results = await asyncio.wait_for(pair, timeout=self._check_pair_timeout())
                    except asyncio.TimeoutError:
                        results = [asyncio.TimeoutError(), asyncio.TimeoutError()]
                    merged = self._merge_check_results(list(results) + [{}], addr)
                    if merged["fast_fail"] and not merged["ok"] and not merged["ssl_ok"]:
                        if await self._handle_fast_fail(addr, lock, ctx, counted):
                            return
                        # _handle_fast_fail already incremented `checked` for
                        # this address (it only counts when `counted` is
                        # False).  Mark it counted so the internet-suspect
                        # retry below cannot count the same address again.
                        counted = True
                        if self._internet_suspect:
                            await self._pause_event.wait()
                            continue
                        return
                    ok, country, supports_connect, mitm_suspect, egress, listen, http_latency, cc, ssl_ok, _, _ = (
                        merged["ok"], merged["country"], merged["supports_connect"],
                        merged["mitm_suspect"], merged["egress"], merged["listen"],
                        merged["http_latency"], merged["cc"], merged["ssl_ok"],
                        merged["ssl_egress"], merged["ssl_supports_connect"],
                    )
                    speed = await self._measure_check_speed(addr, ok, wid, _proto, country, cc, ssl_ok, supports_connect) if ok else 0.0
                    if await self._record_check_result(addr, ok, country, http_latency, supports_connect,
                                                        mitm_suspect, egress, listen, speed, cc, ssl_ok,
                                                        lock, ctx, counted, merged.get("fraud") or {}):
                        return
                    counted = True
                    if await self._should_retry_after_result():
                        continue
                    return
        finally:
            self._active_checks.pop(wid, None)
