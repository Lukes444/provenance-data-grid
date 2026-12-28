"""The declared screening subject for the current request, enforced inside the matchers.

Set by the middleware (person_gate) from ?subject=, and by /screen/batch from its body.
- "organization": individual records are removed from every list (a person can't be
  screened by calling them an organization).
- "person": outside the FCRA employment service, only sanctions and export lists are
  checked; health care exclusion and state lists are not (Kidd v. Thomson Reuters
  controls; docs/research/2026-12-27-fcra-analysis.md 3.2).
- None: internal callers (the FCRA employment service, scripts) get unfiltered results.

Matchers run in a thread pool, so install_context_executor() makes run_in_executor
carry the request's context into the worker thread.
"""

import asyncio
import contextvars
from concurrent.futures import ThreadPoolExecutor

SUBJECT: contextvars.ContextVar = contextvars.ContextVar("pdg_screen_subject", default=None)

ORG_NOTE = "subject=organization: records for individuals were removed from these results"
PERSON_NOTE = ("subject=person: outside the employment screening service only sanctions and export lists are checked "
               "for individuals; health care exclusion and state lists were not checked "
               "(https://pdg.neprovenance.com/employment)")


def subject() -> str | None:
    return SUBJECT.get()


class ContextThreadPoolExecutor(ThreadPoolExecutor):
    """run_in_executor(None, fn) runs fn inside a copy of the caller's context."""

    def submit(self, fn, /, *args, **kwargs):
        ctx = contextvars.copy_context()
        return super().submit(ctx.run, fn, *args, **kwargs)


def install_context_executor(max_workers: int | None = None) -> None:
    asyncio.get_running_loop().set_default_executor(ContextThreadPoolExecutor(max_workers=max_workers))
