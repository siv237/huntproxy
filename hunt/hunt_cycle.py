"""Functional split of the huntproxy backend."""

import asyncio
import time
from hunt.constants import logger

class HuntCycleMixin:
    async def _hunt_cycle(self):
            try:
                self._canary_task = asyncio.create_task(self._canary_loop())
                await self._hunt_download_phase()
                await self._hunt_blacklist_phase()
                await self._hunt_validate_phase()
                self.phase = self.PHASE_DONE
                self._emit("Hunt cycle complete", "ok")
            except asyncio.CancelledError:
                self._emit("Hunt cancelled", "warn")
            except Exception as e:
                self._emit(f"Hunt error: {e}", "error")
                self.phase = self.PHASE_DONE
                logger.exception("Hunt failed")
            finally:
                self._hunt_running = False
                if self._canary_task is not None and not self._canary_task.done():
                    self._canary_task.cancel()
                self._canary_task = None
                if self.phase not in (self.PHASE_DONE, self.PHASE_IDLE):
                    self.phase = self.PHASE_DONE
                self._save_state()
                # Release the exclusive scheduler pause a manual hunt holds.
                self._end_manual_hunt()

    async def _hunt_download_phase(self):
        self.phase = self.PHASE_DOWNLOAD
        self.phase_started = time.time()
        self._emit("Hunt started", "phase")
        raw = await self._download_sources()
        self.downloaded = len(raw)
        self._emit(f"Downloaded {len(raw)} unique candidates", "info")
        self._hunt_raw = raw

    async def _hunt_blacklist_phase(self):
        self.phase = self.PHASE_BLACKLIST
        self.phase_started = time.time()
        ip_bl_sources = [s for s in self.get_ip_blacklist_sources() if s.get("enabled")]
        bl_sources = [s for s in self.get_blocklist_sources() if s.get("enabled")]
        self.bl_sources_total = len(ip_bl_sources) + len(bl_sources)
        self.bl_sources_done = 0
        self.bl_results = [
            {"id": s["id"], "name": s.get("name", s["id"]), "status": "pending", "count": 0}
            for s in ip_bl_sources + bl_sources
        ]
        self._emit("Downloading IP blacklists...", "info")
        ip_bl_results = await self._download_ip_blacklists()
        self._emit(f"Downloaded {sum(ip_bl_results.values())} IP blacklist entries from {len(ip_bl_results)} sources", "info")
        self._update_bl_progress(ip_bl_sources, ip_bl_results)
        self._emit("Downloading country blocklists...", "info")
        bl_results = await self._download_blocklists()
        self._emit(f"Downloaded {sum(bl_results.values())} blocklist entries from {len(bl_results)} sources", "info")
        self._update_bl_progress(bl_sources, bl_results)

    def _update_bl_progress(self, sources, results):
        for s in sources:
            self.bl_sources_done += 1
            for r in self.bl_results:
                if r["id"] == s["id"]:
                    r["status"] = "ok" if s["id"] in results else "error"
                    r["count"] = results.get(s["id"], 0)
                    break

    async def _hunt_validate_phase(self):
        self.phase = self.PHASE_VALIDATE
        self.phase_started = time.time()
        raw = self._hunt_raw
        self.checking_total = len(raw)
        self.checked = 0
        self.working = 0
        self.new_working = 0
        self.confirmed_working = 0
        self.failed = 0
        self._emit(f"Validating {len(raw)} proxies...", "info")
        await self._validate_all(raw)
        self._update_source_stats()
        await self._pause_event.wait()
        self.phase = self.PHASE_HEALTH
        self.phase_started = time.time()
        self._emit("Initial validation done. Starting health-check loop", "info")

    def _reset_internet_suspect(self, reason: str) -> None:
        self._internet_suspect = False
        self._fail_streak = 0
        self._check_streak = 0
        self._pause_event.set()
        self._emit(reason, "warn")

    async def _auto_pause_if_internet_down(self):
            self._internet_suspect = True
            # Clear the pause event synchronously (no await in between) so that
            # every _check_one task awaiting it actually suspends instead of
            # busy-looping on an already-set event. Otherwise the event loop is
            # starved and the canary below can never resolve -> permanent hang.
            self._pause_event.clear()
            self._emit("Suspect internet down (%d/%d fast fails) — checking canary..." % (self._fail_streak, self._check_streak), "warn")
            resolved = False
            try:
                try:
                    alive = await self.is_internet_alive()
                except Exception:
                    alive = False
                if alive:
                    resolved = True
                    self._reset_internet_suspect("Canary OK — failures are proxy issues, not internet")
                elif self.pause_hunt(manual=False):
                    resolved = True
                else:
                    # No live hunt cycle to pause (scheduled check): the
                    # scheduler's internet gate already stops checks while
                    # offline, and nothing outside a hunt cycle would ever
                    # clear the suspect flag — leaving it set parks every
                    # worker on _pause_event forever.
                    resolved = True
                    self._reset_internet_suspect("Internet suspect but no hunt running — letting scheduled checks continue")
            finally:
                if not resolved:
                    # Cancelled mid-canary (e.g. the scheduler internet gate
                    # cancels the sweep): never leave the flag set with
                    # nobody left to clear it.
                    self._reset_internet_suspect("Internet check cancelled — resuming checks")
