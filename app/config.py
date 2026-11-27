"""Central configuration. Single source of truth for environment settings.

The AI OS is independent of any connected system (including Aceden):
nothing here references a specific external product.
"""
import re
from functools import lru_cache
from typing import List, Optional

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT = "dev-insecure-secret-change-me-0000000000"


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_name: str = "Aceden AI OS"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./aceden_ai_os.db"
    app_secret_key: str = _INSECURE_DEFAULT
    allowed_origins: str = ""
    # Aceden connector (optional). Single-tenant/dev convenience until Step 4 stores
    # encrypted per-workspace credentials.
    aceden_base_url: Optional[str] = None
    aceden_api_key: Optional[SecretStr] = None
    aceden_timeout_seconds: float = 10.0
    # Auth (Step 4.2)
    access_token_ttl_minutes: int = 60
    remember_me_ttl_days: int = 30                  # F1: lifetime of a token when the user ticks "remember me"
    jwt_issuer: str = "aceden-ai-os"
    # Authentication throttling (14.1). 0 disables the matching limit.
    auth_max_failed_logins: int = 5                 # failures per (email, address) per window; the email-wide limit is 4x this
    auth_lockout_window_seconds: int = 900
    auth_max_requests_per_minute: int = 30          # login + register requests per client address
    trusted_proxy_count: int = 0                    # how many reverse proxies sit in front of the app (0 = none: the direct peer address is used)
    max_request_bytes: int = 4 * 1024 * 1024        # requests declaring a larger Content-Length get 413
    # Old root secrets (comma-separated) still accepted for DECRYPTING credentials after a key change.
    app_secret_key_previous: str = ""
    # Connections (Step 4.5)
    allow_private_connector_hosts: bool = False     # True only for local dev against localhost/LAN
    connection_test_cooldown_seconds: int = 5
    connector_max_calls_per_minute: int = 120       # outbound calls per connection per minute (Step 10.6); 0 = unlimited
    # LLM (Step 5.1). "fake" is offline/deterministic and refused in production.
    llm_provider: str = "fake"
    llm_model: str = "fake-model"
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2
    llm_max_input_chars: int = 40000
    llm_max_output_tokens: int = 1024
    intent_min_confidence: float = 0.5                 # below this, tool/goal intents need clarification
    llm_max_repairs: int = 1                           # structured-output repair attempts
    llm_base_url: Optional[str] = None                 # openai_compatible: e.g. https://api.openai.com/v1
    llm_api_key: Optional[SecretStr] = None
    # One-click connect (U5). A provider is offered only when its client id and secret AND both URLs below are set.
    oauth_redirect_base: Optional[str] = None          # public URL of THIS API, e.g. https://api.example.com
    frontend_url: Optional[str] = None                 # where people land after connecting, e.g. https://app.example.com
    oauth_google_client_id: Optional[str] = None
    oauth_google_client_secret: Optional[SecretStr] = None
    oauth_slack_client_id: Optional[str] = None
    oauth_slack_client_secret: Optional[SecretStr] = None
    oauth_hubspot_client_id: Optional[str] = None
    oauth_hubspot_client_secret: Optional[SecretStr] = None
    oauth_asana_client_id: Optional[str] = None
    oauth_asana_client_secret: Optional[SecretStr] = None
    # Agent runs (Step 6.3). These are CEILINGS: a caller may ask for less, never more.
    agent_run_max_steps: int = 8
    agent_run_max_tool_calls: int = 5
    agent_run_max_llm_calls: int = 8
    agent_run_timeout_seconds: int = 120               # queue wait, and each active stretch of a run
    agent_run_approval_wait_seconds: int = 86400       # how long a run may wait on a human approval
    ai_platform_monthly_cap_units: int = 0             # B3: tokens per workspace per UTC month on the PLATFORM model key; 0 = no cap
    ai_usage_warn_percent: int = 80                    # B3: the usage screen warns from this share of a cap
    # B4 billing (Polar). OFF by default: with billing off nothing changes and AI_PLATFORM_MONTHLY_CAP_UNITS is the only platform cap.
    # B5 email. Backends: disabled (default) | smtp | console (development only). Any provider with SMTP works (Resend, Postmark, SES...).
    email_backend: str = "disabled"
    email_from: Optional[str] = None                   # the sender address, e.g. no-reply@yourdomain.com (must be allowed by your provider)
    email_from_name: str = "Aceden AI OS"
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_username: Optional[str] = None
    smtp_password: Optional[SecretStr] = None
    smtp_security: str = "starttls"                    # starttls (port 587) | ssl (port 465) | none (development only)
    email_timeout_seconds: float = 10.0
    mfa_challenge_ttl_minutes: int = 5                 # C16: how long the code step after a correct password stays open (1-15)
    require_confirmed_email: bool = True              # C12: sensitive workspace actions need a confirmed address (only while email can be sent)
    email_send_attempts: int = 3                       # C11: tries per email for a temporary failure (1 = never retry)
    email_retry_delay_seconds: float = 1.0             # C11: wait before the 2nd try; doubles each time
    password_reset_ttl_minutes: int = 30
    email_verification_ttl_minutes: int = 1440
    invite_ttl_days: int = 7
    approval_alerts_enabled: bool = True
    usage_alerts_enabled: bool = True
    renewal_reminders_enabled: bool = True             # C15: the worker emails owners before a paid plan renews or ends
    renewal_reminder_days: int = 7                     # C15: how many days before the period end (1-30)
    sentry_dsn: Optional[SecretStr] = None             # C4: error tracking. Unset = off. Events are scrubbed of request data, users and secrets before leaving.
    sentry_environment: str = ""                       # defaults to APP_ENV
    operator_alert_email: Optional[str] = None         # C4: where the watchdog writes when the scheduler worker stops (you, not a customer)
    workspace_max_reads_per_minute: int = 600          # C5: requests a workspace may read per minute, all members together; 0 = unlimited
    workspace_max_writes_per_minute: int = 120         # C5: requests that change or start something (including AI runs) per workspace per minute; 0 = unlimited
    redis_url: Optional[SecretStr] = None              # C14: shared counters for the request limits and sign-in throttle across several API processes; unset = per process
    redis_timeout_seconds: float = 0.25                # C14: give up on Redis quickly and count in this process instead
    person_max_reads_per_minute: int = 300             # C13: one person's share of the workspace's reads per minute; 0 = unlimited
    person_max_writes_per_minute: int = 60             # C13: one person's share of the workspace's writes (including AI runs) per minute; 0 = unlimited
    watchdog_repeat_minutes: int = 60                  # while the worker stays down, remind at most this often
    approval_alert_gap_minutes: int = 15
    billing_enabled: bool = False
    polar_api_base: str = "https://api.polar.sh"       # https://sandbox-api.polar.sh for Polar's sandbox
    polar_access_token: Optional[SecretStr] = None
    polar_webhook_secret: Optional[SecretStr] = None
    polar_product_id: Optional[str] = None             # the one paid plan; subscriptions to any other product are ignored
    ai_free_monthly_cap_units: int = 100000            # billing on: platform-key tokens per month for a workspace without a paid plan
    ai_paid_monthly_cap_units: int = 0                 # billing on: the same for a paid workspace; 0 = no cap
    privacy_export_max_rows: int = 5000                # B2: rows per table in a data export; a table over it is cut and listed as truncated
    # Orchestration (Step 7). A CEILING on plan size; a plan may never exceed it.
    plan_max_steps: int = 8
    # Workflows (Step 9). CEILING on steps in one workflow definition.
    workflow_max_steps: int = 10
    workflow_max_definitions: int = 100                # distinct workflow keys per workspace
    workflow_max_active_runs: int = 20                 # pending or running workflow runs per workspace
    workflow_max_event_fanout: int = 10                # workflow runs one event may start
    workflow_max_schedules: int = 20                   # armed schedules per workspace
    workflow_tick_max_schedules: int = 20              # due schedules one scheduler tick fires
    workflow_tick_max_runs: int = 10                   # scheduled/event runs one scheduler tick drives
    scheduler_interval_seconds: int = 60               # A7b: seconds between passes of the scheduler worker (python -m app.workflows.ticker)
    scheduler_max_workspaces: int = 50                 # A7b: workspaces one worker pass serves; the rest wait for the next pass
    # Memory (Step 8). CEILINGS on stored memory.
    memory_max_items: int = 5000                       # active items per workspace
    memory_max_preferences_per_user: int = 50
    # Document ingestion (8.3): ceilings on one uploaded document and on how it is cut up.
    memory_max_document_chars: int = 100000
    memory_max_chunks_per_document: int = 100
    memory_retrieval_max_chars: int = 8000             # total content returned by one retrieval (500-100000)
    memory_prompt_max_chars: int = 3000                # memory text added to ONE model prompt (200-20000)
    memory_prompt_max_hits: int = 5                    # memory hits added to ONE model prompt (1-10)
    memory_chunk_chars: int = 1000                     # target chunk size (max 4000, the memory content limit)

    @field_validator("app_env")
    @classmethod
    def _valid_env(cls, v: str) -> str:
        v = v.lower()
        if v not in {"development", "test", "production"}:
            raise ValueError("APP_ENV must be development, test or production")
        return v

    @field_validator("remember_me_ttl_days")
    @classmethod
    def _valid_remember(cls, v: int) -> int:
        if not 1 <= v <= 90:
            raise ValueError("REMEMBER_ME_TTL_DAYS must be between 1 and 90")
        return v

    @field_validator("access_token_ttl_minutes")
    @classmethod
    def _valid_ttl(cls, v: int) -> int:
        if not 1 <= v <= 1440:
            raise ValueError("ACCESS_TOKEN_TTL_MINUTES must be between 1 and 1440")
        return v

    @field_validator("auth_max_failed_logins")
    @classmethod
    def _valid_auth_failures(cls, v: int) -> int:
        if not 0 <= v <= 100:
            raise ValueError("AUTH_MAX_FAILED_LOGINS must be between 0 and 100")
        return v

    @field_validator("auth_lockout_window_seconds")
    @classmethod
    def _valid_auth_window(cls, v: int) -> int:
        if not 60 <= v <= 86400:
            raise ValueError("AUTH_LOCKOUT_WINDOW_SECONDS must be between 60 and 86400")
        return v

    @field_validator("auth_max_requests_per_minute")
    @classmethod
    def _valid_auth_rpm(cls, v: int) -> int:
        if not 0 <= v <= 10000:
            raise ValueError("AUTH_MAX_REQUESTS_PER_MINUTE must be between 0 and 10000")
        return v

    @field_validator("trusted_proxy_count")
    @classmethod
    def _valid_proxy_count(cls, v: int) -> int:
        if not 0 <= v <= 5:
            raise ValueError("TRUSTED_PROXY_COUNT must be between 0 and 5")
        return v

    @field_validator("max_request_bytes")
    @classmethod
    def _valid_max_bytes(cls, v: int) -> int:
        if not 1024 <= v <= 64 * 1024 * 1024:
            raise ValueError("MAX_REQUEST_BYTES must be between 1024 and 67108864")
        return v

    @field_validator("llm_timeout_seconds")
    @classmethod
    def _valid_llm_timeout(cls, v: float) -> float:
        if not 1 <= v <= 300:
            raise ValueError("LLM_TIMEOUT_SECONDS must be between 1 and 300")
        return v

    @field_validator("intent_min_confidence")
    @classmethod
    def _valid_intent_conf(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("INTENT_MIN_CONFIDENCE must be between 0 and 1")
        return v

    @field_validator("llm_max_repairs")
    @classmethod
    def _valid_llm_repairs(cls, v: int) -> int:
        if not 0 <= v <= 3:
            raise ValueError("LLM_MAX_REPAIRS must be between 0 and 3")
        return v

    @field_validator("llm_max_retries")
    @classmethod
    def _valid_llm_retries(cls, v: int) -> int:
        if not 0 <= v <= 5:
            raise ValueError("LLM_MAX_RETRIES must be between 0 and 5")
        return v

    @field_validator("llm_max_input_chars", "llm_max_output_tokens")
    @classmethod
    def _positive_llm_limit(cls, v: int) -> int:
        if v < 1:
            raise ValueError("LLM limits must be positive")
        return v

    @field_validator("agent_run_max_steps", "agent_run_max_llm_calls")
    @classmethod
    def _valid_run_budget(cls, v: int) -> int:
        if not 1 <= v <= 50:
            raise ValueError("AGENT_RUN_MAX_STEPS / AGENT_RUN_MAX_LLM_CALLS must be between 1 and 50")
        return v

    @field_validator("ai_platform_monthly_cap_units")
    @classmethod
    def _valid_ai_cap(cls, v: int) -> int:
        if not 0 <= v <= 10_000_000_000:
            raise ValueError("AI_PLATFORM_MONTHLY_CAP_UNITS must be between 0 (no cap) and 10000000000")
        return v

    @field_validator("sentry_dsn")
    @classmethod
    def _valid_dsn(cls, v):
        if v is not None and v.get_secret_value().strip():
            raw = v.get_secret_value().strip()
            if not (raw.startswith("https://") and "@" in raw and "\n" not in raw and " " not in raw):
                raise ValueError("SENTRY_DSN must be the https:// DSN from your Sentry project")
            return SecretStr(raw)
        return None

    @field_validator("operator_alert_email")
    @classmethod
    def _valid_operator_email(cls, v):
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not re.fullmatch(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+", v):
            raise ValueError("OPERATOR_ALERT_EMAIL must be one email address")
        return v

    @field_validator("workspace_max_reads_per_minute", "workspace_max_writes_per_minute")
    @classmethod
    def _valid_workspace_rate(cls, v: int) -> int:
        if not 0 <= v <= 1_000_000:
            raise ValueError("WORKSPACE_MAX_READS_PER_MINUTE and WORKSPACE_MAX_WRITES_PER_MINUTE must be between 0 (unlimited) and 1000000")
        return v

    @field_validator("renewal_reminder_days")
    @classmethod
    def _valid_reminder_days(cls, v: int) -> int:
        if not 1 <= v <= 30:
            raise ValueError("RENEWAL_REMINDER_DAYS must be between 1 and 30")
        return v

    @field_validator("mfa_challenge_ttl_minutes")
    @classmethod
    def _valid_mfa_ttl(cls, v: int) -> int:
        if not 1 <= v <= 15:
            raise ValueError("MFA_CHALLENGE_TTL_MINUTES must be between 1 and 15")
        return v

    @field_validator("redis_url")
    @classmethod
    def _valid_redis_url(cls, v):
        if v is not None and v.get_secret_value().strip() and not re.fullmatch(r"rediss?://\S+", v.get_secret_value().strip()):
            raise ValueError("REDIS_URL must start with redis:// or rediss://")
        return v

    @field_validator("redis_timeout_seconds")
    @classmethod
    def _valid_redis_timeout(cls, v: float) -> float:
        if not 0.01 <= v <= 5:
            raise ValueError("REDIS_TIMEOUT_SECONDS must be between 0.01 and 5")
        return v

    @field_validator("person_max_reads_per_minute", "person_max_writes_per_minute")
    @classmethod
    def _valid_person_rate(cls, v: int) -> int:
        if not 0 <= v <= 1_000_000:
            raise ValueError("PERSON_MAX_READS_PER_MINUTE and PERSON_MAX_WRITES_PER_MINUTE must be between 0 (unlimited) and 1000000")
        return v

    @field_validator("watchdog_repeat_minutes")
    @classmethod
    def _valid_watchdog_gap(cls, v: int) -> int:
        if not 5 <= v <= 1440:
            raise ValueError("WATCHDOG_REPEAT_MINUTES must be between 5 and 1440")
        return v

    @field_validator("ai_usage_warn_percent")
    @classmethod
    def _valid_ai_warn(cls, v: int) -> int:
        if not 1 <= v <= 99:
            raise ValueError("AI_USAGE_WARN_PERCENT must be between 1 and 99")
        return v

    @field_validator("plan_max_steps")
    @classmethod
    def _valid_plan_size(cls, v: int) -> int:
        if not 1 <= v <= 20:
            raise ValueError("PLAN_MAX_STEPS must be between 1 and 20")
        return v

    @field_validator("workflow_max_steps")
    @classmethod
    def _valid_workflow_size(cls, v: int) -> int:
        if not 1 <= v <= 20:
            raise ValueError("WORKFLOW_MAX_STEPS must be between 1 and 20")
        return v

    @field_validator("workflow_max_definitions")
    @classmethod
    def _valid_workflow_definitions(cls, v: int) -> int:
        if not 1 <= v <= 1000:
            raise ValueError("WORKFLOW_MAX_DEFINITIONS must be between 1 and 1000")
        return v

    @field_validator("workflow_max_active_runs")
    @classmethod
    def _valid_workflow_active_runs(cls, v: int) -> int:
        if not 1 <= v <= 200:
            raise ValueError("WORKFLOW_MAX_ACTIVE_RUNS must be between 1 and 200")
        return v

    @field_validator("workflow_max_event_fanout")
    @classmethod
    def _valid_workflow_fanout(cls, v: int) -> int:
        if not 1 <= v <= 50:
            raise ValueError("WORKFLOW_MAX_EVENT_FANOUT must be between 1 and 50")
        return v

    @field_validator("workflow_max_schedules", "workflow_tick_max_schedules")
    @classmethod
    def _valid_workflow_schedules(cls, v: int) -> int:
        if not 1 <= v <= 200:
            raise ValueError("WORKFLOW schedule limits must be between 1 and 200")
        return v

    @field_validator("privacy_export_max_rows")
    @classmethod
    def _valid_export_rows(cls, v: int) -> int:
        if not 100 <= v <= 50000:
            raise ValueError("PRIVACY_EXPORT_MAX_ROWS must be between 100 and 50000")
        return v

    @field_validator("scheduler_interval_seconds")
    @classmethod
    def _valid_scheduler_interval(cls, v: int) -> int:
        if not 10 <= v <= 3600:
            raise ValueError("SCHEDULER_INTERVAL_SECONDS must be between 10 and 3600")
        return v

    @field_validator("scheduler_max_workspaces")
    @classmethod
    def _valid_scheduler_workspaces(cls, v: int) -> int:
        if not 1 <= v <= 1000:
            raise ValueError("SCHEDULER_MAX_WORKSPACES must be between 1 and 1000")
        return v

    @field_validator("workflow_tick_max_runs")
    @classmethod
    def _valid_workflow_tick_runs(cls, v: int) -> int:
        if not 1 <= v <= 100:
            raise ValueError("WORKFLOW_TICK_MAX_RUNS must be between 1 and 100")
        return v

    @field_validator("memory_max_items")
    @classmethod
    def _valid_memory_items(cls, v: int) -> int:
        if not 1 <= v <= 100000:
            raise ValueError("MEMORY_MAX_ITEMS must be between 1 and 100000")
        return v

    @field_validator("memory_max_document_chars")
    @classmethod
    def _valid_doc_chars(cls, v: int) -> int:
        if not 1000 <= v <= 2000000:
            raise ValueError("MEMORY_MAX_DOCUMENT_CHARS must be between 1000 and 2000000")
        return v

    @field_validator("memory_max_chunks_per_document")
    @classmethod
    def _valid_doc_chunks(cls, v: int) -> int:
        if not 1 <= v <= 500:
            raise ValueError("MEMORY_MAX_CHUNKS_PER_DOCUMENT must be between 1 and 500")
        return v

    @field_validator("memory_retrieval_max_chars")
    @classmethod
    def _valid_retrieval_chars(cls, v: int) -> int:
        if not 500 <= v <= 100000:
            raise ValueError("MEMORY_RETRIEVAL_MAX_CHARS must be between 500 and 100000")
        return v

    @field_validator("memory_prompt_max_chars")
    @classmethod
    def _valid_prompt_chars(cls, v: int) -> int:
        if not 200 <= v <= 20000:
            raise ValueError("MEMORY_PROMPT_MAX_CHARS must be between 200 and 20000")
        return v

    @field_validator("memory_prompt_max_hits")
    @classmethod
    def _valid_prompt_hits(cls, v: int) -> int:
        if not 1 <= v <= 10:
            raise ValueError("MEMORY_PROMPT_MAX_HITS must be between 1 and 10")
        return v

    @field_validator("memory_chunk_chars")
    @classmethod
    def _valid_chunk_chars(cls, v: int) -> int:
        if not 200 <= v <= 4000:
            raise ValueError("MEMORY_CHUNK_CHARS must be between 200 and 4000")
        return v

    @field_validator("memory_max_preferences_per_user")
    @classmethod
    def _valid_memory_prefs(cls, v: int) -> int:
        if not 1 <= v <= 500:
            raise ValueError("MEMORY_MAX_PREFERENCES_PER_USER must be between 1 and 500")
        return v

    @field_validator("agent_run_max_tool_calls")
    @classmethod
    def _valid_run_tool_budget(cls, v: int) -> int:
        if not 0 <= v <= 25:
            raise ValueError("AGENT_RUN_MAX_TOOL_CALLS must be between 0 and 25")
        return v

    @field_validator("agent_run_timeout_seconds")
    @classmethod
    def _valid_run_timeout(cls, v: int) -> int:
        if not 5 <= v <= 3600:
            raise ValueError("AGENT_RUN_TIMEOUT_SECONDS must be between 5 and 3600")
        return v

    @field_validator("agent_run_approval_wait_seconds")
    @classmethod
    def _valid_run_approval_wait(cls, v: int) -> int:
        if not 60 <= v <= 604800:
            raise ValueError("AGENT_RUN_APPROVAL_WAIT_SECONDS must be between 60 and 604800")
        return v

    @field_validator("log_level")
    @classmethod
    def _valid_level(cls, v: str) -> str:
        v = v.upper()
        if v not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("Invalid LOG_LEVEL")
        return v

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        # Some hosts hand out the legacy "postgres://" scheme.
        if v.startswith("postgres://"):
            return "postgresql://" + v[len("postgres://"):]
        return v

    @model_validator(mode="after")
    def _aceden_guards(self) -> "Settings":
        has_url = bool(self.aceden_base_url)
        has_key = bool(self.aceden_api_key and self.aceden_api_key.get_secret_value().strip())
        if has_url != has_key:
            raise ValueError("ACEDEN_BASE_URL and ACEDEN_API_KEY must be set together")
        if has_url and self.app_env == "production" and not self.aceden_base_url.startswith("https://"):
            raise ValueError("ACEDEN_BASE_URL must use https in production")
        for name in ("oauth_redirect_base", "frontend_url"):
            v = getattr(self, name)
            if v and not v.startswith(("https://", "http://")):
                raise ValueError(f"{name.upper()} must be an http(s) URL")
            if v and self.app_env == "production" and not v.startswith("https://"):
                raise ValueError(f"{name.upper()} must use https in production")
        for fam in ("google", "slack", "hubspot", "asana"):
            has_id = bool(getattr(self, f"oauth_{fam}_client_id"))
            sec = getattr(self, f"oauth_{fam}_client_secret")
            if has_id != bool(sec and sec.get_secret_value().strip()):
                raise ValueError(f"OAUTH_{fam.upper()}_CLIENT_ID and OAUTH_{fam.upper()}_CLIENT_SECRET must be set together")
        return self

    @field_validator("ai_free_monthly_cap_units", "ai_paid_monthly_cap_units")
    @classmethod
    def _valid_plan_cap(cls, v: int) -> int:
        if not 0 <= v <= 10_000_000_000:
            raise ValueError("AI plan caps must be between 0 and 10000000000")
        return v

    @model_validator(mode="after")
    def _email_guards(self) -> "Settings":
        """Email on means email complete; a half-set provider stops the app at start instead of failing on the first reset."""
        if self.email_backend not in ("disabled", "smtp", "console"):
            raise ValueError("EMAIL_BACKEND must be disabled, smtp or console")
        if self.smtp_security not in ("starttls", "ssl", "none"):
            raise ValueError("SMTP_SECURITY must be starttls, ssl or none")
        if not 1 <= self.smtp_port <= 65535:
            raise ValueError("SMTP_PORT must be between 1 and 65535")
        if not 1 <= self.email_timeout_seconds <= 60:
            raise ValueError("EMAIL_TIMEOUT_SECONDS must be between 1 and 60")
        if not 1 <= self.email_send_attempts <= 5:
            raise ValueError("EMAIL_SEND_ATTEMPTS must be between 1 and 5")
        if not 0 <= self.email_retry_delay_seconds <= 30:
            raise ValueError("EMAIL_RETRY_DELAY_SECONDS must be between 0 and 30")
        if not 1 <= self.approval_alert_gap_minutes <= 1440:
            raise ValueError("APPROVAL_ALERT_GAP_MINUTES must be between 1 and 1440")
        if not 1 <= self.invite_ttl_days <= 30:
            raise ValueError("INVITE_TTL_DAYS must be between 1 and 30")
        if not 10 <= self.email_verification_ttl_minutes <= 10080:
            raise ValueError("EMAIL_VERIFICATION_TTL_MINUTES must be between 10 and 10080")
        if not 5 <= self.password_reset_ttl_minutes <= 1440:
            raise ValueError("PASSWORD_RESET_TTL_MINUTES must be between 5 and 1440")
        if self.email_backend == "smtp":
            if not (self.smtp_host or "").strip() or not EMAIL_RE.match((self.email_from or "").strip()):
                raise ValueError("EMAIL_BACKEND=smtp needs SMTP_HOST and a valid EMAIL_FROM")
            if bool(self.smtp_username) != bool(self.smtp_password and self.smtp_password.get_secret_value()):
                raise ValueError("SMTP_USERNAME and SMTP_PASSWORD must be set together")
            if self.app_env == "production" and self.smtp_security == "none":
                raise ValueError("SMTP_SECURITY=none is not allowed in production")
        if self.email_backend != "disabled" and not self.frontend_url:
            raise ValueError("Email needs FRONTEND_URL (the reset link points at the web app)")
        if self.email_backend == "console" and self.app_env == "production":
            raise ValueError("EMAIL_BACKEND=console is for development only (the log would hold reset links)")
        return self

    @model_validator(mode="after")
    def _billing_guards(self) -> "Settings":
        """Billing on means billing complete: a half-configured payment setup must stop the app, never silently grant or deny plans."""
        if self.billing_enabled:
            def has(v): return bool(v and v.get_secret_value().strip())
            if not has(self.polar_access_token) or not has(self.polar_webhook_secret) or not (self.polar_product_id or "").strip() or not self.frontend_url:
                raise ValueError("BILLING_ENABLED needs POLAR_ACCESS_TOKEN, POLAR_WEBHOOK_SECRET, POLAR_PRODUCT_ID and FRONTEND_URL")
        if not self.polar_api_base.startswith("https://"):
            raise ValueError("POLAR_API_BASE must use https")
        return self

    @model_validator(mode="after")
    def _llm_guards(self) -> "Settings":
        if self.llm_provider == "openai_compatible":
            key = self.llm_api_key.get_secret_value().strip() if self.llm_api_key else ""
            if not self.llm_base_url or not key:
                raise ValueError("LLM_BASE_URL and LLM_API_KEY are required for LLM_PROVIDER=openai_compatible")
            if self.app_env == "production" and not self.llm_base_url.startswith("https://"):
                raise ValueError("LLM_BASE_URL must use https in production")
        return self

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.app_env == "production":
            if self.app_secret_key == _INSECURE_DEFAULT or len(self.app_secret_key) < 32:
                raise ValueError("APP_SECRET_KEY must be set (32+ chars) in production")
            if any(len(k) < 32 for k in self.previous_secret_keys):
                raise ValueError("APP_SECRET_KEY_PREVIOUS entries must be 32+ chars")
            if self.database_url.startswith("sqlite"):
                raise ValueError("SQLite is not allowed in production")
            if self.llm_provider == "fake":
                raise ValueError("LLM_PROVIDER=fake is not allowed in production")
            if "*" in self.cors_origins:
                raise ValueError("ALLOWED_ORIGINS must list explicit origins in production (no *)")
            if self.allow_private_connector_hosts:
                raise ValueError("ALLOW_PRIVATE_CONNECTOR_HOSTS cannot be enabled in production")
            if self.connector_max_calls_per_minute == 0:
                raise ValueError("CONNECTOR_MAX_CALLS_PER_MINUTE=0 (unlimited) is not allowed in production")
            if self.workspace_max_reads_per_minute == 0 or self.workspace_max_writes_per_minute == 0:
                raise ValueError("Per-workspace request limits cannot be disabled in production")
            if self.person_max_reads_per_minute == 0 or self.person_max_writes_per_minute == 0:
                raise ValueError("Per-person request limits cannot be disabled in production")
            if self.auth_max_failed_logins == 0 or self.auth_max_requests_per_minute == 0:
                raise ValueError("Authentication throttling cannot be disabled in production")
        return self

    @property
    def aceden_configured(self) -> bool:
        return bool(self.aceden_base_url)

    def __repr_args__(self):                       # 14.4: repr/str of Settings (logs, tracebacks, debuggers) never shows the root secrets
        for name, value in super().__repr_args__():
            yield name, ("***" if name in ("app_secret_key", "app_secret_key_previous") and value else value)

    @property
    def previous_secret_keys(self) -> List[str]:
        return [k.strip() for k in self.app_secret_key_previous.split(",") if k.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
