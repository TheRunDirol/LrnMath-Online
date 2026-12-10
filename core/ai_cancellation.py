"""Cooperative cancellation shared by Desktop AI worker threads."""

from threading import Event, Thread


class AIRequestCancelled(RuntimeError):
    """Raised when an in-flight AI request is explicitly cancelled."""


class AICancellableWorker:
    def _init_ai_cancellation(self):
        self._cancel_event = Event()
        self._ai_gateway = None

    def bind_ai_gateway(self, gateway):
        self._ai_gateway = gateway
        bind = getattr(gateway, "set_cancel_event", None)
        if bind:
            bind(self._cancel_event)
        if self._cancel_event.is_set():
            self.cancel_ai_request()

    def cancel_ai_request(self):
        self._cancel_event.set()
        request_interruption = getattr(self, "requestInterruption", None)
        if request_interruption:
            request_interruption()
        cancel = getattr(self._ai_gateway, "cancel", None)
        if cancel:
            # SDK/client shutdown can block while a request is unwinding.
            # The cancellation event is set synchronously; transport polling
            # observes it while this best-effort socket/client close runs off
            # the GUI thread.
            def close_active_request():
                try:
                    cancel()
                except Exception:
                    pass
            Thread(target=close_active_request, name="lrnmath-ai-cancel", daemon=True).start()

    def ai_request_cancelled(self):
        return self._cancel_event.is_set() or self.isInterruptionRequested()

    def close_ai_gateway(self):
        close = getattr(self._ai_gateway, "close", None)
        if close:
            try:
                close()
            except Exception:
                pass
        self._ai_gateway = None
