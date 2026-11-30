"""DeckBild Lab backend, intentionally unprivileged and independent."""
import asyncio,json,os,sys
from pathlib import Path
import decky
# Decky loads main.py dynamically; resolve only our sibling modules.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from telemetry import Store
class Plugin:
    async def _main(self):
        self.store=Store(Path(decky.DECKY_RUNTIME_DIR)/'reports')
        self.process=None;self.task=None;self.lock=asyncio.Lock();self.enabled=False
    async def _collect(self):
        try:
            while self.enabled:
                self.process=await asyncio.create_subprocess_exec('/usr/bin/python3','-u',str(Path(__file__).with_name('worker.py')),stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,limit=131072)
                try:
                    while self.enabled:
                        try:line=await asyncio.wait_for(self.process.stdout.readline(),timeout=20)
                        except asyncio.TimeoutError:
                            self.store.error='worker_timeout';break
                        if not line:break
                        try:self.store.ingest(json.loads(line))
                        except (ValueError,TypeError):self.store.error='invalid_worker_data'
                finally:
                    await self._terminate()
                    self.store.finish('worker_stopped')
                if self.enabled:
                    self.store.error='worker_restart';await asyncio.sleep(5)
        except asyncio.CancelledError:raise
        except Exception:
            self.store.error='collector_error';self.enabled=False
        finally:
            await self._terminate()
            self.store.finish('stopped')
    async def _terminate(self):
        p=self.process;self.process=None
        if p and p.returncode is None:
            try:p.terminate()
            except ProcessLookupError:pass
            try:await asyncio.wait_for(p.wait(),2)
            except asyncio.TimeoutError:
                try:p.kill()
                except ProcessLookupError:pass
                await p.wait()
    async def set_recording(self,enabled:bool):
        if not isinstance(enabled,bool):raise ValueError('boolean required')
        async with self.lock:
            if enabled and not self.enabled:
                self.enabled=True;self.store.error=None;self.task=asyncio.create_task(self._collect())
            elif not enabled:
                self.enabled=False
                if self.task:
                    self.task.cancel()
                    try:await self.task
                    except asyncio.CancelledError:pass
                    self.task=None
                await self._terminate();self.store.finish('stopped')
        return await self.status()
    async def status(self):
        return {'recording':self.enabled,'session':self.store.report(),'error':self.store.error,'saved':len(list(self.store.path.glob('*.json'))),'effect':'unavailable','upload':'local_only'}
    async def export_reports(self):
        self.store.checkpoint();return self.store.export()
    async def _unload(self):
        if hasattr(self,'lock'):await self.set_recording(False)
    async def _uninstall(self):
        # Do not silently erase reports.
        pass
