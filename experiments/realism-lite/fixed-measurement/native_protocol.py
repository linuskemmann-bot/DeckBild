"""Internal optional host protocol for an already qualified passive renderer.

Never creates an observer, loads a DLL, opens a game path, writes launch options,
or accepts a producer over IPC. The caller must supply a trusted, qualified
producer and strict shared schema validator. Default production has neither.
Producer contract: begin returns an opaque lease only after runtime identity
and session ownership proof; freeze returns a complete bounded snapshot;
close stops/revokes the lease (idempotent). Lease expiration on host death is
the producer's responsibility. No renderer access is authorized by this class.
"""
import json,re
MAX_BYTES=512*1024
RUN=re.compile(r"[0-9a-f]{32}")
class NativeProtocol:
    def __init__(self,producer=None,validator=None):
        self.producer=producer;self.validator=validator
        self.run=None;self.lease=None;self.frozen=None
    def begin(self,run,selection):
        if self.producer is None or not callable(self.validator):return False
        if not isinstance(run,str) or not RUN.fullmatch(run):return False
        if self.run is not None:return self.run==run and self.lease is not None
        try:
            lease=self.producer.begin(run,dict(selection))
            if lease is None or lease is False:return False
        except (OSError,ValueError,TypeError,RuntimeError):return False
        self.run=run;self.lease=lease;self.frozen=None
        return True
    def advertised(self,run):
        return self.run==run and self.lease is not None
    def snapshot(self,run):
        if not self.advertised(run):raise ValueError("native_host_unavailable")
        if self.frozen is None:
            try:
                raw=self.producer.freeze(self.lease)
                # Freeze a deep immutable-by-convention JSON copy and validate
                # before exposing it across the DeckBild socket.
                data=json.dumps(raw,separators=(",",":"),allow_nan=False).encode()
                if len(data)>MAX_BYTES:raise ValueError("native_receipt_limit")
                value=json.loads(data)
                checked=self.validator(value,run)
                if checked is False:raise ValueError("native_receipt_invalid")
                self.frozen=data
            except (OSError,ValueError,TypeError,KeyError,RuntimeError,OverflowError):
                raise ValueError("native_receipt_invalid") from None
        return json.loads(self.frozen)
    def release(self,run):
        if self.run is None:return True
        if self.run!=run:return False
        try:
            if self.producer.close(self.lease) is False:return False
        except (OSError,ValueError,TypeError,RuntimeError):return False
        self.run=None;self.lease=None;self.frozen=None
        return True
