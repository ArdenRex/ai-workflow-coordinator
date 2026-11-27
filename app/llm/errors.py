"""LLM errors. Messages are generic: never include prompts, completions, URLs or keys."""


class LLMError(Exception):
    code = "llm_error"
    retryable = False


class LLMConfigError(LLMError):
    code = "llm_config_invalid"


class LLMInputError(LLMError):
    code = "llm_input_invalid"


class LLMInputTooLargeError(LLMInputError):
    code = "llm_input_too_large"


class LLMAuthError(LLMError):
    code = "llm_auth_failed"


class LLMRateLimitedError(LLMError):
    code = "llm_rate_limited"
    retryable = True


class LLMTimeoutError(LLMError):
    code = "llm_timeout"
    retryable = True


class LLMUnavailableError(LLMError):
    code = "llm_unavailable"
    retryable = True


class LLMBadResponseError(LLMError):
    code = "llm_bad_response"


class LLMStructuredOutputError(LLMError):
    """The model never produced output that validates against the schema (after bounded repair)."""
    code = "llm_structured_invalid"


class LLMBudgetExceededError(LLMError):
    """The workspace used up its monthly AI allowance (the platform cap or its own cap). Never retried; the call is not made.
    `scope` is "platform" or "workspace" and is the only detail carried."""
    code = "llm_budget_exceeded"

    def __init__(self, scope: str = "workspace"):
        super().__init__("Monthly AI usage limit reached")
        self.scope = scope
