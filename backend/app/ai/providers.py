import asyncio
import importlib.util
import time
from typing import Dict, List, Optional

from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

from app.ai.base import (
    LLMCallResult,
    LLMProvider,
    LLMProviderError,
    LLMUsage,
    ProviderInfo,
    ProviderName,
    estimate_cost_usd,
)
from app.core.config import Settings

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


def _is_module_available(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def _is_transient_error(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, ConnectionError)):
        return True
    name = type(exc).__name__.lower()
    if any(token in name for token in ("ratelimit", "timeout", "apiconnection", "internalserver", "serviceunavailable")):
        return True
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if isinstance(status_code, int) and status_code in {429, 500, 502, 503, 504}:
        return True
    msg = str(exc).lower()
    if any(marker in msg for marker in ("429", "rate limit", "temporarily unavailable", "503", "504", "timed out")):
        return True
    return False


def _map_provider_exception(
    exc: BaseException,
    provider: str,
    model: str,
    retry_count: int,
) -> LLMProviderError:
    if isinstance(exc, LLMProviderError):
        return exc
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    name = type(exc).__name__.lower()
    msg = str(exc) or type(exc).__name__
    lower_msg = msg.lower()

    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)) or "timeout" in name or "timed out" in lower_msg:
        return LLMProviderError(
            code="PROVIDER_TIMEOUT",
            message=f"{provider} request timed out after retries ({retry_count} retry attempt(s)).",
            status_code=504,
            retry_count=retry_count,
            provider=provider,
            model=model,
        )
    if status_code == 401 or "authentication" in name or "invalid api key" in lower_msg or "api_key_invalid" in lower_msg:
        return LLMProviderError(
            code="PROVIDER_AUTH_ERROR",
            message=f"{provider} authentication failed. Verify the configured API key in backend/.env.",
            status_code=502,
            retry_count=retry_count,
            provider=provider,
            model=model,
        )
    if status_code == 429 or "ratelimit" in name or "rate limit" in lower_msg or "quota" in lower_msg:
        return LLMProviderError(
            code="PROVIDER_RATE_LIMITED",
            message=f"{provider} rate limit or quota exceeded. Please wait and retry.",
            status_code=429,
            retry_count=retry_count,
            provider=provider,
            model=model,
        )
    # Keep error message concise and never echo secret keys
    safe_msg = msg[:300]
    return LLMProviderError(
        code="PROVIDER_ERROR",
        message=f"{provider} generation failed: {safe_msg}",
        status_code=502,
        retry_count=retry_count,
        provider=provider,
        model=model,
    )


class OpenAIProvider:
    name: ProviderName = "openai"
    display_name: str = "OpenAI"

    def __init__(self, api_key: str, default_model: str = DEFAULT_OPENAI_MODEL) -> None:
        self._api_key = (api_key or "").strip()
        self.default_model = (default_model or DEFAULT_OPENAI_MODEL).strip() or DEFAULT_OPENAI_MODEL

    def info(self) -> ProviderInfo:
        sdk_ok = _is_module_available("openai")
        configured = bool(self._api_key)
        if not sdk_ok:
            reason = "OpenAI Python SDK is not installed."
        elif not configured:
            reason = "OPENAI_API_KEY is not configured in backend/.env."
        else:
            reason = None
        return ProviderInfo(
            name=self.name,
            display_name=self.display_name,
            configured=configured,
            available=sdk_ok and configured,
            default_model=self.default_model,
            reason=reason,
        )

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        max_tokens: int = 4096,
        timeout_seconds: int = 60,
        max_retries: int = 2,
    ) -> LLMCallResult:
        meta = self.info()
        target_model = (model or self.default_model).strip() or self.default_model
        if not meta.available:
            raise LLMProviderError(
                code="PROVIDER_UNAVAILABLE",
                message=meta.reason or "OpenAI provider is unavailable.",
                status_code=503,
                provider=self.name,
                model=target_model,
            )

        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self._api_key, timeout=float(timeout_seconds), max_retries=0)
        attempts = max(1, max_retries + 1)
        retry_count = 0
        started = time.perf_counter()

        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(attempts),
                wait=wait_exponential(multiplier=0.5, min=0.5, max=4.0),
                retry=retry_if_exception(_is_transient_error),
                reraise=True,
            ):
                with attempt:
                    if attempt.retry_state.attempt_number > 1:
                        retry_count = attempt.retry_state.attempt_number - 1
                    response = await client.chat.completions.create(
                        model=target_model,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        response_format={"type": "json_object"},
                        max_completion_tokens=max_tokens,
                        temperature=0.2,
                    )
        except Exception as exc:
            raise _map_provider_exception(exc, self.display_name, target_model, retry_count) from exc
        finally:
            await client.close()

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        choice = response.choices[0] if response.choices else None
        raw_text = (choice.message.content if choice and choice.message else "") or ""
        finish_reason = choice.finish_reason if choice else None

        usage_obj = getattr(response, "usage", None)
        prompt_tokens = getattr(usage_obj, "prompt_tokens", None) if usage_obj else None
        completion_tokens = getattr(usage_obj, "completion_tokens", None) if usage_obj else None
        total_tokens = getattr(usage_obj, "total_tokens", None) if usage_obj else None
        if total_tokens is None and prompt_tokens is not None and completion_tokens is not None:
            total_tokens = prompt_tokens + completion_tokens

        usage = LLMUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimate_cost_usd(target_model, prompt_tokens, completion_tokens),
        )
        return LLMCallResult(
            provider=self.name,
            model=getattr(response, "model", None) or target_model,
            raw_text=raw_text,
            usage=usage,
            latency_ms=latency_ms,
            retry_count=retry_count,
            finish_reason=finish_reason,
        )


class GeminiProvider:
    name: ProviderName = "gemini"
    display_name: str = "Google Gemini"

    def __init__(self, api_key: str, default_model: str = DEFAULT_GEMINI_MODEL) -> None:
        self._api_key = (api_key or "").strip()
        self.default_model = (default_model or DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL

    def info(self) -> ProviderInfo:
        sdk_ok = _is_module_available("google.genai")
        configured = bool(self._api_key)
        if not sdk_ok:
            reason = "google-genai Python SDK is not installed."
        elif not configured:
            reason = "GEMINI_API_KEY is not configured in backend/.env."
        else:
            reason = None
        return ProviderInfo(
            name=self.name,
            display_name=self.display_name,
            configured=configured,
            available=sdk_ok and configured,
            default_model=self.default_model,
            reason=reason,
        )

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        max_tokens: int = 4096,
        timeout_seconds: int = 60,
        max_retries: int = 2,
    ) -> LLMCallResult:
        meta = self.info()
        target_model = (model or self.default_model).strip() or self.default_model
        if not meta.available:
            raise LLMProviderError(
                code="PROVIDER_UNAVAILABLE",
                message=meta.reason or "Google Gemini provider is unavailable.",
                status_code=503,
                provider=self.name,
                model=target_model,
            )

        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self._api_key)
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            max_output_tokens=max_tokens,
            temperature=0.2,
        )
        attempts = max(1, max_retries + 1)
        retry_count = 0
        started = time.perf_counter()

        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(attempts),
                wait=wait_exponential(multiplier=0.5, min=0.5, max=4.0),
                retry=retry_if_exception(_is_transient_error),
                reraise=True,
            ):
                with attempt:
                    if attempt.retry_state.attempt_number > 1:
                        retry_count = attempt.retry_state.attempt_number - 1
                    response = await asyncio.wait_for(
                        client.aio.models.generate_content(
                            model=target_model,
                            contents=user_prompt,
                            config=config,
                        ),
                        timeout=float(timeout_seconds),
                    )
        except Exception as exc:
            raise _map_provider_exception(exc, self.display_name, target_model, retry_count) from exc

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        raw_text = getattr(response, "text", None) or ""

        finish_reason: Optional[str] = None
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            fr = getattr(candidates[0], "finish_reason", None)
            finish_reason = str(fr) if fr is not None else None

        meta_usage = getattr(response, "usage_metadata", None)
        prompt_tokens = getattr(meta_usage, "prompt_token_count", None) if meta_usage else None
        completion_tokens = getattr(meta_usage, "candidates_token_count", None) if meta_usage else None
        total_tokens = getattr(meta_usage, "total_token_count", None) if meta_usage else None
        if total_tokens is None and prompt_tokens is not None and completion_tokens is not None:
            total_tokens = prompt_tokens + completion_tokens

        usage = LLMUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimate_cost_usd(target_model, prompt_tokens, completion_tokens),
        )
        return LLMCallResult(
            provider=self.name,
            model=getattr(response, "model_version", None) or target_model,
            raw_text=raw_text,
            usage=usage,
            latency_ms=latency_ms,
            retry_count=retry_count,
            finish_reason=finish_reason,
        )


class ProviderRegistry:
    def __init__(
        self,
        settings: Settings,
        providers: Optional[Dict[str, LLMProvider]] = None,
    ) -> None:
        self.settings = settings
        if providers is not None:
            self._providers = dict(providers)
        else:
            default_provider = (settings.llm_default_provider or "").strip().lower()
            default_model = (settings.llm_default_model or "").strip()
            openai_default = default_model if default_provider == "openai" and default_model else DEFAULT_OPENAI_MODEL
            gemini_default = default_model if default_provider == "gemini" and default_model else DEFAULT_GEMINI_MODEL
            self._providers = {
                "openai": OpenAIProvider(api_key=settings.openai_api_key, default_model=openai_default),
                "gemini": GeminiProvider(api_key=settings.gemini_api_key, default_model=gemini_default),
            }

    def list_providers(self) -> List[ProviderInfo]:
        return [provider.info() for provider in self._providers.values()]

    def get_provider(self, name: str) -> LLMProvider:
        key = (name or "").strip().lower()
        provider = self._providers.get(key)
        if provider is None:
            raise LLMProviderError(
                code="UNSUPPORTED_PROVIDER",
                message=f"Unsupported AI provider '{name}'. Choose 'openai' or 'gemini'.",
                status_code=400,
                provider=key,
            )
        return provider

    def resolve_default_provider(self) -> Optional[str]:
        configured_default = (self.settings.llm_default_provider or "").strip().lower()
        if configured_default in self._providers and self._providers[configured_default].info().available:
            return configured_default
        for name, provider in self._providers.items():
            if provider.info().available:
                return name
        return configured_default if configured_default in self._providers else None
