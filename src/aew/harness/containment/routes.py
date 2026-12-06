"""Where a plan login's relayed requests go, by (harness, provider), and the refusal of a plan login relayed for a
harness it was not issued for.

A key login goes to the provider's API whatever the harness (``netns.UPSTREAMS``, or the execution policy's
``containment.network.upstreams`` override): a provider's key is the provider's. A plan login (a refreshing sign-in
such as ChatGPT's) goes where the pinned harness itself sends that login's requests, which is measured for each
harness and version and can differ between harnesses for one provider: :data:`PLAN_ROUTES`. No plan route is chosen
by provider alone.

A plan login is read from one harness's login store and its token is issued for that harness's route. Relaying it for
a run of another harness, or for a (harness, provider) with no measured route, is refused before anything is sent
(:func:`plan_route`, reason :data:`MISMATCH`): a token sent to a host it was not issued for is rejected upstream.
"""

from __future__ import annotations

from aew.errors import ContainmentUnavailable

MISMATCH = "login_route_mismatch"

# (harness, provider) -> the upstream its plan login's requests go to.
# OpenCode 2.2.6's ChatGPT sign-in issues a token for, and sends it to, OpenAI's API (its ChatGPT provider plugin's
# `resource` and `baseURL`, packages/core/src/plugin/provider/chatgpt.ts at v2.2.6, the same at v2.4.5); the ChatGPT
# Codex backend that 2.0.18's login used rejects that token 401 (`rejected_by_access_enforcement`, measured on the
# Rocky VM, 2026-12-05). The provider-level baseURL alone takes the login's requests to the relay. The contained Lead
# relays the stored login's access token as it is, never refreshing it (ADR-0009, "the ChatGPT plan login goes to
# OpenAI's API").
PLAN_ROUTES: dict[tuple[str, str], str] = {("opencode", "openai"): "https://api.openai.com/v1"}


def plan_upstream(harness: str, provider: str | None) -> str | None:
    """The upstream ``harness``'s plan login for ``provider`` goes to, or None where AEW has measured none."""
    return PLAN_ROUTES.get((harness, provider or ""))


def plan_providers(harness: str) -> frozenset[str]:
    """The providers whose plan login AEW serves on ``harness``."""
    return frozenset(provider for (name, provider) in PLAN_ROUTES if name == harness)


def plan_route(harness: str, provider: str | None, *, login_harness: str) -> str:
    """The upstream a plan login of ``provider``, read from ``login_harness``'s login store, is relayed to for a run of
    ``harness``. Raises ``ContainmentUnavailable`` (reason :data:`MISMATCH`) when the login is another harness's, or
    AEW has measured no plan route for ``harness`` and ``provider``."""
    route = plan_upstream(harness, provider)
    if login_harness != harness:
        why = f"that login is {login_harness}'s, issued for {login_harness}'s route"
    elif route is None:
        why = f"AEW has measured no plan route for {harness} and {provider}"
    else:
        return route
    raise ContainmentUnavailable(
        f"a plan login for {provider} would be relayed for a {harness} run, but {why}; nothing was sent. Use an API "
        f"key for this run (`credential: api_key`), or a plan login of {harness}'s own once AEW serves it",
        reason=MISMATCH, harness=harness, provider=provider, login_harness=login_harness)
